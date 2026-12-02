"""Validate a local metadata trace and round-trip a second local profile."""


def evaluate_legacy(payload):
    """Preserve the original exact three-field metadata profile."""
    events = payload.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("nonempty events are required")
    by_id = {}
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("every event must be an object")
        if set(event) != {"id", "parent_id", "name"}:
            raise ValueError("local profile requires exactly id, parent_id and name")
        if not isinstance(event["id"], str) or not event["id"] or event["id"] in by_id:
            raise ValueError("event IDs must be nonempty and unique")
        if not isinstance(event["name"], str) or not event["name"]:
            raise ValueError("event names must be nonempty")
        if event["parent_id"] is not None and not isinstance(event["parent_id"], str):
            raise ValueError("parent_id must be a string or null")
        by_id[event["id"]] = event
    for event in events:
        seen = {event["id"]}
        parent = event["parent_id"]
        while parent is not None:
            if parent not in by_id:
                raise ValueError("parent reference is missing")
            if parent in seen:
                raise ValueError("trace parent cycle detected")
            seen.add(parent)
            parent = by_id[parent]["parent_id"]
    spans = [
        {"span_id": event["id"], "parent_span_id": event["parent_id"], "operation": event["name"]}
        for event in events
    ]
    restored = [
        {"id": span["span_id"], "parent_id": span["parent_span_id"], "name": span["operation"]}
        for span in spans
    ]
    return {
        "profile": "local-trace-interchange-v1",
        "passed": restored == events,
        "events": len(events),
        "round_trip_equal": restored == events,
        "official_export_adapters": 0,
    }


def evaluate(payload: dict) -> dict:
    """Dispatch explicit canonical profiles; unversioned Day 1 remains strict."""
    if "corpus_profile" in payload:
        from .corpus import evaluate_corpus

        return evaluate_corpus(payload, lambda value: evaluate(value))
    if "adapter_profile" in payload:
        from .adapters import evaluate_export

        return evaluate_export(payload)
    if "schema_version" in payload:
        from .loss import evaluate_interchange

        return evaluate_interchange(payload)
    return evaluate_legacy(payload)
