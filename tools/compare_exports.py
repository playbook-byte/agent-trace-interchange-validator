"""Compare common typed fields from the two actually captured SDK export formats."""

import json
from pathlib import Path

from agent_trace_interchange.core import evaluate

ROOT = Path(__file__).resolve().parents[1]
COMMON = (
    "trace_id",
    "id",
    "parent_id",
    "name",
    "start_ns",
    "end_ns",
    "kind",
    "status",
    "status_message",
    "attributes",
    "resource",
)


def canonical(value):
    """Compare finite JSON without equating booleans to integer zero/one."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def compare(root):
    """Return identity-indexed common-field checks and explicit source-only metadata."""
    decoded = {}
    for kind in ("console", "otlp"):
        source = json.loads((root / "examples" / ("day3-" + kind + ".json")).read_text())
        report = evaluate(source)
        if not report["passed"]:
            raise ValueError("recorded export has conversion loss or invalid data")
        decoded[kind] = {(r["trace_id"], r["id"]): r for r in report["converted"]}
    identities = set(decoded["console"]) | set(decoded["otlp"])
    rows = []
    for identity in sorted(identities):
        left, right = decoded["console"].get(identity), decoded["otlp"].get(identity)
        matched = left is not None and right is not None
        fields = {
            field: matched and canonical(left[field]) == canonical(right[field]) for field in COMMON
        }
        rows.append(
            {
                "record_index": len(rows),
                "common_fields": fields,
                "noncommon_metadata_differences": [
                    field
                    for field in ("scope", "flags", "trace_state")
                    if matched and canonical(left[field]) != canonical(right[field])
                ],
                "passed": all(fields.values()),
            }
        )
    return {
        "profile": "recorded-sdk-common-field-comparison-v1",
        "passed": bool(rows) and all(r["passed"] for r in rows),
        "records": len(rows),
        "common_field_checks": len(rows) * len(COMMON),
        "results": rows,
        "sources": ["otel-python-console-1.27.0-v1", "otel-python-otlp-protobuf-json-1.27.0-v1"],
        "scope": "common typed span fields only; no full-source lossless round trip or upstream certification",
    }


if __name__ == "__main__":
    result = compare(ROOT)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["passed"] else 1)
