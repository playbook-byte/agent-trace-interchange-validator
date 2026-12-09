"""Translate a bounded OTLP/HTTP JSON subset into the existing typed decoder.

The wire encoding uses case-insensitive hex IDs and integer enums. Source SDK
MessageToDict fixtures instead use base64 IDs and string enums. Keeping selectors
separate prevents accidentally accepting one encoding under the other name.
"""

import base64
import re
from copy import deepcopy

PROFILE = "otlp-http-json-2026-12-09-v1"
KINDS = {
    1: "SPAN_KIND_INTERNAL",
    2: "SPAN_KIND_SERVER",
    3: "SPAN_KIND_CLIENT",
    4: "SPAN_KIND_PRODUCER",
    5: "SPAN_KIND_CONSUMER",
}
CODES = {0: "STATUS_CODE_UNSET", 1: "STATUS_CODE_OK", 2: "STATUS_CODE_ERROR"}


def enum_name(value, names):
    """Accept only supported numeric enums; booleans and enum strings are invalid."""
    if type(value) is not int or value not in names:
        raise ValueError("unsupported wire enum")
    return names[value]


def wire_id(value, size):
    """Convert one nonzero, fixed-width wire hex identity to canonical base64."""
    if (
        not isinstance(value, str)
        or re.fullmatch(r"[0-9a-fA-F]{" + str(size * 2) + "}", value) is None
    ):
        raise ValueError("wire hex identity required")
    raw = bytes.fromhex(value)
    if not any(raw):
        raise ValueError("zero wire identity")
    return base64.b64encode(raw).decode("ascii")


def normalize_attributes(rows):
    """Accept exact numeric int64 values as well as protobuf decimal strings."""
    if not isinstance(rows, list):
        raise ValueError("wire attribute list required")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("value"), dict):
            raise ValueError("wire attribute entry required")
        normalize_value(row["value"])


def normalize_value(value):
    """Normalize supported AnyValue integer members without touching user keys."""
    if not isinstance(value, dict):
        raise ValueError("wire AnyValue required")
    if "intValue" in value and type(value["intValue"]) is int:
        if not -(2**63) <= value["intValue"] < 2**63:
            raise ValueError("wire int64 bound exceeded")
        value["intValue"] = str(value["intValue"])
    if "arrayValue" in value:
        array = value["arrayValue"]
        if not isinstance(array, dict) or not isinstance(array.get("values", []), list):
            raise ValueError("wire array required")
        for item in array.get("values", []):
            normalize_value(item)


def normalize_wire(recording):
    """Copy the bounded payload, preserving unknown fields for loss accounting.

    Only known schema paths are translated. This is an offline validator subset,
    not a general OTLP receiver; unsupported fields remain explicit losses.
    """
    output = deepcopy(recording)
    if not isinstance(output, dict) or not isinstance(output.get("resourceSpans"), list):
        raise ValueError("resourceSpans required")
    for group in output["resourceSpans"]:
        if not isinstance(group, dict) or not isinstance(group.get("scopeSpans"), list):
            raise ValueError("scopeSpans required")
        resource = group.get("resource", {})
        if not isinstance(resource, dict):
            raise ValueError("resource object required")
        normalize_attributes(resource.get("attributes", []))
        for scope in group["scopeSpans"]:
            if not isinstance(scope, dict) or not isinstance(scope.get("spans"), list):
                raise ValueError("spans required")
            info = scope.get("scope", {})
            if not isinstance(info, dict):
                raise ValueError("scope object required")
            normalize_attributes(info.get("attributes", []))
            for span in scope["spans"]:
                if not isinstance(span, dict):
                    raise ValueError("span object required")
                span["traceId"] = wire_id(span.get("traceId"), 16)
                span["spanId"] = wire_id(span.get("spanId"), 8)
                if "parentSpanId" in span and span["parentSpanId"] != "":
                    span["parentSpanId"] = wire_id(span["parentSpanId"], 8)
                span["kind"] = enum_name(span.get("kind"), KINDS)
                status = span.setdefault("status", {})
                if not isinstance(status, dict):
                    raise ValueError("status object required")
                status["code"] = enum_name(status.get("code", 0), CODES)
                normalize_attributes(span.get("attributes", []))
    return output
