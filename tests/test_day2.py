"""Typed fields, local timestamp invariants, provenance and explicit loss evidence."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from agent_trace_interchange.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class DayTwoTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "examples/day2.json").read_text())

    def test_canonical_round_trip_preserves_typed_fields(self):
        report = evaluate(self.payload)
        self.assertTrue(report["passed"])
        self.assertEqual(report["converted"], self.payload["events"])
        self.assertEqual(report["loss_count"], 0)

    def test_legacy_projection_reports_each_dropped_metadata_field(self):
        self.payload["target"] = "legacy-spans-v1"
        report = evaluate(self.payload)
        self.assertFalse(report["passed"])
        self.assertEqual(report["loss_count"], 6)
        self.assertNotIn("timestamp_ns", report["converted"][0])

    def test_unknown_dynamic_attribute_is_loss_without_value_disclosure(self):
        self.payload["events"][0]["attributes"]["private@example.invalid"] = "private-prompt"
        report = evaluate(self.payload)
        self.assertFalse(report["passed"])
        self.assertEqual(report["loss_count"], 1)
        self.assertNotIn("private", json.dumps(report))

    def test_unknown_top_event_field_is_not_silently_dropped(self):
        self.payload["events"][0]["prompt"] = "private"
        report = evaluate(self.payload)
        self.assertEqual(report["losses"][0]["reason"], "unsupported_field")
        self.assertFalse(report["passed"])

    def test_timestamp_boolean_negative_and_skew_rejected(self):
        for value in [True, -1, 99]:
            row = deepcopy(self.payload)
            row["events"][1]["timestamp_ns"] = value
            with self.assertRaises(ValueError):
                evaluate(row)

    def test_attribute_types_are_not_coerced(self):
        for key, value in [
            ("agent.step", True),
            ("success", 1),
            ("tags", [1]),
            ("duration_ms", float("inf")),
        ]:
            row = deepcopy(self.payload)
            row["events"][0]["attributes"][key] = value
            with self.assertRaises(ValueError):
                evaluate(row)

    def test_empty_tags_are_preserved(self):
        self.payload["events"][0]["attributes"]["tags"] = []
        self.assertEqual(evaluate(self.payload)["converted"][0]["attributes"]["tags"], [])

    def test_provenance_requires_known_profile_and_record_id(self):
        self.payload["events"][0]["provenance"] = {
            "source_profile": "official-otel",
            "record_id": "x",
        }
        with self.assertRaises(ValueError):
            evaluate(self.payload)

    def test_reordering_does_not_change_parent_validity(self):
        self.payload["events"].reverse()
        self.assertTrue(evaluate(self.payload)["passed"])

    def test_cycle_and_dangling_parent_are_rejected(self):
        for parent in ["missing", "tool"]:
            row = deepcopy(self.payload)
            row["events"][0]["parent_id"] = parent
            with self.assertRaises(ValueError):
                evaluate(row)

    def test_invalid_version_and_target_are_rejected(self):
        for key, value in [("schema_version", True), ("schema_version", 3), ("target", "otlp")]:
            row = deepcopy(self.payload)
            row[key] = value
            with self.assertRaises(ValueError):
                evaluate(row)
