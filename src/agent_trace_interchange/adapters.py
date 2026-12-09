"""Normalize captured SDK exports and an explicit offline wire subset.

Protobuf MessageToDict encodes bytes as base64; this is deliberately NOT the
OTLP/HTTP JSON transport profile, whose identifiers have different encoding.
"""

import base64
import binascii
import json
import math
import re
from datetime import datetime, timezone

from .wire import PROFILE as WIRE_PROFILE
from .wire import normalize_wire

PROFILES = {
    "otel-python-console-1.27.0-v1",
    "otel-python-otlp-protobuf-json-1.27.0-v1",
    WIRE_PROFILE,
}
KINDS = {"INTERNAL", "SERVER", "CLIENT", "PRODUCER", "CONSUMER"}


def fields(row, allowed, path, losses):
    """Report unknown field locations without emitting dynamic names or values."""
    if not isinstance(row, dict):
        raise ValueError("export object required")
    for index, _ in enumerate(sorted(set(row) - set(allowed))):
        losses.append({"path": path, "source_field_index": index, "reason": "unsupported_field"})


def uint(value, maximum=2**63 - 1):
    """Decode exact nonnegative JSON integers or protobuf decimal strings."""
    if type(value) is str and re.fullmatch(r"0|[1-9][0-9]{0,19}", value):
        value = int(value)
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("invalid unsigned integer")
    return value


def identity(value, size, encoding):
    """Validate exact nonzero IDs in the explicitly selected export encoding."""
    if not isinstance(value, str):
        raise ValueError("span identity required")
    if encoding == "hex":
        if not re.fullmatch("0x[0-9a-f]{" + str(size * 2) + "}", value):
            raise ValueError("invalid console ID")
        result = value[2:]
    else:
        try:
            raw = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("invalid protobuf bytes encoding") from exc
        if len(raw) != size or base64.b64encode(raw).decode() != value:
            raise ValueError("invalid protobuf identity length")
        result = raw.hex()
    if int(result, 16) == 0:
        raise ValueError("zero identity is invalid")
    return result


def iso_ns(value):
    """Parse UTC ISO timestamps with integer arithmetic, preserving up to 9 digits."""
    match = (
        re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", value)
        if isinstance(value, str)
        else None
    )
    if match is None:
        raise ValueError("UTC ISO timestamp required")
    moment = datetime.strptime(match[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    delta = moment - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return uint((delta.days * 86400 + delta.seconds) * 10**9 + int((match[2] or "").ljust(9, "0")))


def attribute(value):
    """Accept finite scalar or homogeneous scalar-array OTel attribute values."""
    if isinstance(value, str) and len(value) <= 4096:
        return value
    if type(value) is bool or type(value) is int and -(2**63) <= value < 2**63:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if isinstance(value, list) and len(value) <= 128:
        if any(isinstance(v, (list, dict)) for v in value) or len({type(v) for v in value}) > 1:
            raise ValueError("homogeneous scalar attribute array required")
        return [attribute(v) for v in value]
    raise ValueError("unsupported attribute value")


def attrs(value, proto=False):
    """Decode attributes, rejecting duplicate keys before they can be overwritten."""
    if proto:
        if not isinstance(value, list) or len(value) > 128:
            raise ValueError("bounded protobuf attributes required")
        result = {}
        for row in value:
            if not isinstance(row, dict) or set(row) != {"key", "value"}:
                raise ValueError("invalid attribute record")
            key = row["key"]
            if not isinstance(key, str) or key in result or not 1 <= len(key) <= 256:
                raise ValueError("invalid or duplicate attribute key")
            result[key] = any_value(row["value"])
        return result
    if (
        not isinstance(value, dict)
        or len(value) > 128
        or any(not isinstance(k, str) or not 1 <= len(k) <= 256 for k in value)
    ):
        raise ValueError("bounded attribute map required")
    return {k: attribute(v) for k, v in value.items()}


def any_value(value):
    """Decode the scalar/array subset of protobuf AnyValue without type guessing."""
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("one AnyValue member required")
    kind, val = next(iter(value.items()))
    if kind == "intValue":
        if not isinstance(val, str) or not re.fullmatch(r"-?(0|[1-9][0-9]{0,18})", val):
            raise ValueError("decimal int64 string required")
        return attribute(int(val))
    if kind in {"stringValue", "boolValue", "doubleValue"}:
        expected = {"stringValue": str, "boolValue": bool, "doubleValue": float}[kind]
        if type(val) is not expected and not (kind == "doubleValue" and type(val) is int):
            raise ValueError("typed AnyValue mismatch")
        return attribute(float(val) if kind == "doubleValue" else val)
    if kind == "arrayValue" and isinstance(val, dict) and set(val) <= {"values"}:
        rows = val.get("values", [])
        if not isinstance(rows, list) or len(rows) > 128:
            raise ValueError("bounded attribute array required")
        if any(not isinstance(r, dict) or len(r) != 1 or "arrayValue" in r for r in rows):
            raise ValueError("nested arrays unsupported")
        return attribute([any_value(r) for r in rows])
    raise ValueError("unsupported AnyValue member")


def nonportable(row, path, losses, proto):
    """Report unrepresented events/links and already dropped source data."""
    for field in ("events", "links"):
        rows = row.get(field, [])
        if not isinstance(rows, list) or len(rows) > 1000:
            raise ValueError("bounded source events and links required")
        if rows:
            losses.append(
                {"path": path + "/" + field, "reason": "unsupported_content", "count": len(rows)}
            )
    if proto:
        for field in ("droppedAttributesCount", "droppedEventsCount", "droppedLinksCount"):
            count = uint(row.get(field, 0), 2**32 - 1)
            if count:
                losses.append(
                    {"path": path + "/" + field, "reason": "source_already_dropped", "count": count}
                )


def decode_console(recording, losses):
    """Convert actual ConsoleSpanExporter JSON objects to span records."""
    if not isinstance(recording, list) or not 1 <= len(recording) <= 2000:
        raise ValueError("bounded console records required")
    records = []
    for index, row in enumerate(recording):
        path = f"/records/{index}"
        fields(
            row,
            {
                "name",
                "context",
                "parent_id",
                "start_time",
                "end_time",
                "kind",
                "status",
                "attributes",
                "events",
                "links",
                "resource",
            },
            path,
            losses,
        )
        context, resource, status = row.get("context"), row.get("resource"), row.get("status")
        fields(context, {"trace_id", "span_id", "trace_state"}, path + "/context", losses)
        fields(resource, {"attributes", "schema_url"}, path + "/resource", losses)
        fields(status, {"status_code", "description"}, path + "/status", losses)
        if status.get("status_code") not in {"UNSET", "OK", "ERROR"}:
            raise ValueError("unknown span status")
        kind = row.get("kind")
        if kind not in {"SpanKind." + k for k in KINDS}:
            raise ValueError("unsupported span kind")
        nonportable(row, path, losses, False)
        records.append(
            {
                "trace_id": identity(context.get("trace_id"), 16, "hex"),
                "id": identity(context.get("span_id"), 8, "hex"),
                "parent_id": None
                if row.get("parent_id") is None
                else identity(row["parent_id"], 8, "hex"),
                "name": row.get("name"),
                "start_ns": iso_ns(row.get("start_time")),
                "end_ns": iso_ns(row.get("end_time")),
                "kind": kind.split(".")[1],
                "status": status["status_code"],
                "status_message": status.get("description", ""),
                "attributes": attrs(row.get("attributes", {})),
                "resource": attrs(resource.get("attributes", {})),
                "resource_schema_url": resource.get("schema_url", ""),
                "scope": None,
                "trace_state": context.get("trace_state", "[]"),
                "flags": None,
                "provenance": {
                    "source_profile": "otel-python-console-1.27.0-v1",
                    "record_index": index,
                },
            }
        )
    return records


def decode_proto(recording, losses):
    """Convert MessageToDict of SDK encode_spans (base64 IDs, decimal int64s)."""
    fields(recording, {"resourceSpans"}, "/", losses)
    groups = recording.get("resourceSpans")
    if not isinstance(groups, list) or not 1 <= len(groups) <= 2000:
        raise ValueError("resourceSpans required")
    records = []
    for gi, group in enumerate(groups):
        path = f"/resourceSpans/{gi}"
        fields(group, {"resource", "scopeSpans", "schemaUrl"}, path, losses)
        resource = group.get("resource", {})
        fields(resource, {"attributes", "droppedAttributesCount"}, path + "/resource", losses)
        count = uint(resource.get("droppedAttributesCount", 0), 2**32 - 1)
        if count:
            losses.append(
                {"path": path + "/resource", "reason": "source_already_dropped", "count": count}
            )
        scopes = group.get("scopeSpans")
        if not isinstance(scopes, list) or len(scopes) > 2000:
            raise ValueError("scopeSpans required")
        for si, scope_group in enumerate(scopes):
            spath = path + f"/scopeSpans/{si}"
            fields(scope_group, {"scope", "spans", "schemaUrl"}, spath, losses)
            scope = scope_group.get("scope", {})
            fields(
                scope,
                {"name", "version", "attributes", "droppedAttributesCount"},
                spath + "/scope",
                losses,
            )
            count = uint(scope.get("droppedAttributesCount", 0), 2**32 - 1)
            if count:
                losses.append(
                    {"path": spath + "/scope", "reason": "source_already_dropped", "count": count}
                )
            normalized_scope = {
                "name": scope.get("name", ""),
                "version": scope.get("version", ""),
                "attributes": attrs(scope.get("attributes", []), True),
                "schema_url": scope_group.get("schemaUrl", ""),
            }
            rows = scope_group.get("spans")
            if not isinstance(rows, list) or len(rows) > 2000:
                raise ValueError("bounded spans required")
            for pi, row in enumerate(rows):
                rpath = spath + f"/spans/{pi}"
                fields(
                    row,
                    {
                        "traceId",
                        "spanId",
                        "parentSpanId",
                        "traceState",
                        "name",
                        "kind",
                        "startTimeUnixNano",
                        "endTimeUnixNano",
                        "attributes",
                        "status",
                        "events",
                        "links",
                        "flags",
                        "droppedAttributesCount",
                        "droppedEventsCount",
                        "droppedLinksCount",
                    },
                    rpath,
                    losses,
                )
                status = row.get("status", {})
                fields(status, {"code", "message"}, rpath + "/status", losses)
                code = status.get("code", "STATUS_CODE_UNSET")
                kind = row.get("kind")
                if code not in {
                    "STATUS_CODE_UNSET",
                    "STATUS_CODE_OK",
                    "STATUS_CODE_ERROR",
                } or kind not in {"SPAN_KIND_" + k for k in KINDS}:
                    raise ValueError("unsupported protobuf enum")
                nonportable(row, rpath, losses, True)
                records.append(
                    {
                        "trace_id": identity(row.get("traceId"), 16, "base64"),
                        "id": identity(row.get("spanId"), 8, "base64"),
                        "parent_id": None
                        if not row.get("parentSpanId")
                        else identity(row["parentSpanId"], 8, "base64"),
                        "name": row.get("name"),
                        "start_ns": uint(row.get("startTimeUnixNano")),
                        "end_ns": uint(row.get("endTimeUnixNano")),
                        "kind": kind.removeprefix("SPAN_KIND_"),
                        "status": code.removeprefix("STATUS_CODE_"),
                        "status_message": status.get("message", ""),
                        "attributes": attrs(row.get("attributes", []), True),
                        "resource": attrs(resource.get("attributes", []), True),
                        "resource_schema_url": group.get("schemaUrl", ""),
                        "scope": normalized_scope,
                        "trace_state": row.get("traceState", ""),
                        "flags": uint(row.get("flags", 0), 2**32 - 1),
                        "provenance": {
                            "source_profile": "otel-python-otlp-protobuf-json-1.27.0-v1",
                            "record_index": len(records),
                        },
                    }
                )
                if len(records) > 2000:
                    raise ValueError("span count exceeded")
    if not records:
        raise ValueError("nonempty spans required")
    return records


def validate_spans(records):
    """Validate composite identities, closed parent graphs and same-clock ordering."""
    by_id = {}
    for row in records:
        key = (row["trace_id"], row["id"])
        if key in by_id or row["end_ns"] < row["start_ns"]:
            raise ValueError("duplicate span or negative duration")
        for field in ("name", "status_message", "resource_schema_url", "trace_state"):
            if (
                not isinstance(row[field], str)
                or len(row[field]) > 4096
                or field == "name"
                and not row[field]
            ):
                raise ValueError("invalid span metadata")
        if row["scope"] is not None and any(
            not isinstance(row["scope"][k], str) or len(row["scope"][k]) > 4096
            for k in ("name", "version", "schema_url")
        ):
            raise ValueError("invalid scope metadata")
        by_id[key] = row
    for row in records:
        parent = row["parent_id"]
        seen = {row["id"]}
        while parent is not None:
            key = (row["trace_id"], parent)
            if key not in by_id or parent in seen:
                raise ValueError("missing parent or span cycle")
            seen.add(parent)
            if by_id[key]["start_ns"] > row["start_ns"]:
                raise ValueError("child precedes parent")
            parent = by_id[key]["parent_id"]


def evaluate_export(payload):
    """Validate a recorded SDK export and expose every supported/lost field."""
    if (
        set(payload) != {"schema_version", "adapter_profile", "recording"}
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != 2
        or payload["adapter_profile"] not in PROFILES
    ):
        raise ValueError("unsupported export profile")
    # Bound direct Python callers too, without reflecting source content in errors.

    def bound(value, depth=0, budget=None):
        if budget is None:
            budget = [0]
        budget[0] += 1
        if depth > 32 or budget[0] > 100000:
            raise ValueError("export structural bound exceeded")
        if isinstance(value, dict):
            if any(not isinstance(k, str) for k in value):
                raise ValueError("JSON keys required")
            for v in value.values():
                bound(v, depth + 1, budget)
        elif isinstance(value, list):
            for v in value:
                bound(v, depth + 1, budget)
        elif (
            type(value) not in (str, int, float, bool, type(None))
            or type(value) is float
            and not math.isfinite(value)
        ):
            raise ValueError("finite export JSON required")

    bound(payload["recording"])
    losses = []
    recording = payload["recording"]
    wire = payload["adapter_profile"] == WIRE_PROFILE
    if wire:
        recording = normalize_wire(recording)
    records = (decode_console if "console" in payload["adapter_profile"] else decode_proto)(
        recording, losses
    )
    if wire:
        for row in records:
            row["provenance"]["source_profile"] = WIRE_PROFILE
    validate_spans(records)
    restored = json.loads(json.dumps(records, allow_nan=False, sort_keys=True))
    equal = restored == records
    return {
        "profile": "recorded-sdk-span-interchange-v1",
        "adapter_profile": payload["adapter_profile"],
        "passed": equal and not losses,
        "events": len(records),
        "round_trip_equal": equal,
        "loss_count": len(losses),
        "losses": losses,
        "converted": records,
        "official_export_adapters": 2,
        "compatibility_claim": (
            "local authored OTLP/HTTP JSON subset; no transport/live acceptance"
            if wire
            else "local recorded SDK subsets; no upstream endorsement"
        ),
        "console_timestamp_resolution_ns": 1000
        if "console" in payload["adapter_profile"]
        else None,
    }
