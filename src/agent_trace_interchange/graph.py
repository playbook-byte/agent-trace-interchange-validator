"""Parent/reference/cycle and local point-event timestamp invariants."""

from .model import Event


def validate_graph(events: list[Event]) -> None:
    """Reject missing parents, cycles and children that precede their parent.

    Event input order is not semantic. Timestamp values are points in one local
    clock domain; cross-clock skew reconciliation is intentionally unsupported.
    """
    by_id = {event.id: event for event in events}
    for event in events:
        seen = {event.id}
        parent = event.parent_id
        while parent is not None:
            if parent not in by_id:
                raise ValueError("missing parent")
            if parent in seen:
                raise ValueError("trace cycle")
            seen.add(parent)
            parent = by_id[parent].parent_id
        if event.parent_id is not None and event.timestamp_ns < by_id[event.parent_id].timestamp_ns:
            raise ValueError("child timestamp precedes parent")
