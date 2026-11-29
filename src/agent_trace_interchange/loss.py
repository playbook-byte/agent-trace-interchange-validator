"""Explicit local conversion targets and field-level loss accounting."""

from .graph import validate_graph
from .model import ATTRIBUTE_REGISTRY, FIELD_REGISTRY, parse_events


def evaluate_interchange(payload: dict) -> dict:
    """Convert canonical events or deliberately project them to legacy metadata."""
    if (
        set(payload) - {"schema_version", "events", "target"}
        or not {"schema_version", "events"} <= set(payload)
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != 2
    ):
        raise ValueError("unsupported trace version")
    target = payload.get("target", "canonical-v2")
    if target not in ("canonical-v2", "legacy-spans-v1"):
        raise ValueError("unsupported conversion target")
    events, losses = parse_events(payload["events"])
    validate_graph(events)
    records = [event.record() for event in events]
    if target == "canonical-v2":
        converted = records
        restored, extra_losses = parse_events(converted)
        equal = [event.record() for event in restored] == records and not extra_losses
    else:
        converted = [
            {"span_id": event.id, "parent_span_id": event.parent_id, "operation": event.name}
            for event in events
        ]
        for index, event in enumerate(events):
            for field in ("timestamp_ns", "provenance"):
                losses.append(
                    {"event_index": index, "field": field, "reason": "target_has_no_field"}
                )
            if event.attributes:
                losses.append(
                    {"event_index": index, "field": "attributes", "reason": "target_has_no_field"}
                )
        equal = False
    return {
        "profile": "canonical-trace-interchange-v2",
        "target": target,
        "events": len(events),
        "passed": equal and not losses,
        "round_trip_equal": equal,
        "loss_count": len(losses),
        "losses": losses,
        "converted": converted,
        "supported_fields": FIELD_REGISTRY,
        "supported_attributes": ATTRIBUTE_REGISTRY,
        "official_export_adapters": 0,
    }
