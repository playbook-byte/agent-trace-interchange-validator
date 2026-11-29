"""Canonical local event model with typed, bounded supported metadata."""

import math
import re
from dataclasses import asdict, dataclass

FIELD_REGISTRY = {
    "id": "nonempty identifier",
    "parent_id": "identifier or null",
    "name": "nonempty operation name",
    "timestamp_ns": "nonnegative integer nanoseconds",
    "attributes": "registered typed attributes",
    "provenance": "source profile and record ID",
}
ATTRIBUTE_REGISTRY = {
    "service.name": "string",
    "tool.name": "string",
    "gen_ai.operation.name": "string",
    "gen_ai.request.model": "string",
    "agent.step": "integer",
    "token_count": "integer",
    "success": "boolean",
    "duration_ms": "number",
    "tags": "string_array",
}


@dataclass(frozen=True)
class Event:
    """A validated event; attributes may contain values and are not auto-redacted."""

    id: str
    parent_id: str | None
    name: str
    timestamp_ns: int
    attributes: dict
    provenance: dict

    def record(self) -> dict:
        """Return a fresh JSON-serializable canonical representation."""
        return asdict(self)


def identifier(value: object) -> bool:
    """Recognize bounded local identifiers; these are not official OTLP IDs."""
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


def valid_attribute(value: object, kind: str) -> bool:
    """Check exact JSON types, rejecting booleans where numbers are required."""
    if kind == "string":
        return isinstance(value, str) and len(value) <= 1024
    if kind == "integer":
        return type(value) is int and 0 <= value <= 2**63 - 1
    if kind == "boolean":
        return type(value) is bool
    if kind == "number":
        return type(value) in (int, float) and 0 <= value <= 2**63 - 1 and math.isfinite(value)
    return (
        isinstance(value, list)
        and len(value) <= 64
        and all(isinstance(x, str) and len(x) <= 256 for x in value)
    )


def parse_events(value: object) -> tuple[list[Event], list[dict]]:
    """Validate required fields; explicitly report unsupported fields as losses.

    Loss metadata uses fixed field names and numeric source positions. Unknown
    dynamic keys and their values are not copied into the diagnostic stream.
    """
    if not isinstance(value, list) or not 1 <= len(value) <= 2000:
        raise ValueError("nonempty bounded events required")
    result = []
    losses = []
    seen = set()
    required = set(FIELD_REGISTRY)
    for index, row in enumerate(value):
        if not isinstance(row, dict) or not required <= set(row):
            raise ValueError("missing canonical event fields")
        if (
            not identifier(row["id"])
            or row["id"] in seen
            or (row["parent_id"] is not None and not identifier(row["parent_id"]))
        ):
            raise ValueError("invalid or duplicate event identifier")
        if not isinstance(row["name"], str) or not row["name"] or len(row["name"]) > 256:
            raise ValueError("invalid operation name")
        if type(row["timestamp_ns"]) is not int or not 0 <= row["timestamp_ns"] <= 2**63 - 1:
            raise ValueError("invalid timestamp")
        provenance = row["provenance"]
        if not isinstance(provenance, dict) or set(provenance) != {"source_profile", "record_id"}:
            raise ValueError("invalid event provenance")
        if provenance["source_profile"] not in ("synthetic-v2", "recorded-v2") or not identifier(
            provenance["record_id"]
        ):
            raise ValueError("unsupported source provenance")
        attributes = row["attributes"]
        if (
            not isinstance(attributes, dict)
            or len(attributes) > 64
            or any(not isinstance(k, str) for k in attributes)
        ):
            raise ValueError("invalid attribute map")
        kept = {}
        for attr_index, (key, val) in enumerate(sorted(attributes.items())):
            if key not in ATTRIBUTE_REGISTRY:
                losses.append(
                    {
                        "event_index": index,
                        "field": "attributes",
                        "attribute_index": attr_index,
                        "reason": "unsupported_attribute",
                    }
                )
            elif not valid_attribute(val, ATTRIBUTE_REGISTRY[key]):
                raise ValueError("registered attribute has invalid type")
            else:
                kept[key] = val
        for field_index, _key in enumerate(sorted(set(row) - required)):
            losses.append(
                {
                    "event_index": index,
                    "field": "unsupported_event_field",
                    "source_field_index": field_index,
                    "reason": "unsupported_field",
                }
            )
        seen.add(row["id"])
        result.append(
            Event(
                row["id"],
                row["parent_id"],
                row["name"],
                row["timestamp_ns"],
                kept,
                dict(provenance),
            )
        )
    return result, losses
