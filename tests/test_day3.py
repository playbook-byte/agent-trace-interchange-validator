"""Actual captured SDK export regressions and explicit information-loss cases."""

import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path

from agent_trace_interchange.adapters import iso_ns
from agent_trace_interchange.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


def fixture(kind):
    return json.loads((ROOT / "examples" / ("day3-" + kind + ".json")).read_text())


class ExportTests(unittest.TestCase):
    def test_captured_profiles_pass_and_preserve_types(self):
        for kind in ["console", "otlp"]:
            r = evaluate(fixture(kind))
            self.assertTrue(r["passed"])
            self.assertIs(type(r["converted"][0]["attributes"]["success"]), bool)
            self.assertIs(type(r["converted"][0]["attributes"]["agent.step"]), int)

    def test_capture_file_hashes(self):
        receipt = json.loads((ROOT / "examples/capture-provenance.json").read_text())
        for name, expected in receipt["fixtures"].items():
            self.assertEqual(
                hashlib.sha256((ROOT / "examples" / name).read_bytes()).hexdigest(), expected
            )

    def test_cross_export_core_equivalence(self):
        a = evaluate(fixture("console"))["converted"]
        b = evaluate(fixture("otlp"))["converted"]
        for x, y in zip(a, b, strict=True):
            for k in [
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
            ]:
                self.assertEqual(x[k], y[k], k)

    def test_unknown_nested_fields_are_masked_losses(self):
        p = fixture("console")
        p["recording"][0]["context"]["private-key"] = "hidden"
        r = evaluate(p)
        self.assertFalse(r["passed"])
        self.assertNotIn("private-key", json.dumps(r))
        self.assertNotIn("hidden", json.dumps(r))

    def test_events_and_links_are_explicitly_unsupported(self):
        for key in ["events", "links"]:
            p = fixture("console")
            p["recording"][0][key] = [{"private": "content"}]
            r = evaluate(p)
            self.assertFalse(r["passed"])
            self.assertEqual(r["losses"][0]["count"], 1)

    def test_missing_parent_and_cycle(self):
        for parent in ["0x0000000000000009", "0x0000000000000002"]:
            p = fixture("console")
            p["recording"][1]["parent_id"] = parent
            with self.assertRaises(ValueError):
                evaluate(p)

    def test_duplicate_span_and_negative_duration(self):
        p = fixture("console")
        p["recording"].append(deepcopy(p["recording"][0]))
        with self.assertRaises(ValueError):
            evaluate(p)
        p = fixture("console")
        p["recording"][0]["end_time"] = "2023-11-14T22:13:19Z"
        with self.assertRaises(ValueError):
            evaluate(p)

    def test_nanos_without_float_rounding(self):
        self.assertEqual(iso_ns("2023-11-14T22:13:20.123456789Z"), 1700000000123456789)

    def test_invalid_ids_and_encoding_confusion(self):
        for value in ["0x0000000000000000", "not-an-id"]:
            p = fixture("console")
            p["recording"][0]["context"]["span_id"] = value
            with self.assertRaises(ValueError):
                evaluate(p)
        p = fixture("otlp")
        p["recording"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"] = (
            "1234567890abcdef1234567890abcdef"
        )
        with self.assertRaises(ValueError):
            evaluate(p)

    def test_dropped_data_is_not_a_clean_pass(self):
        p = fixture("otlp")
        p["recording"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["droppedEventsCount"] = 3
        r = evaluate(p)
        self.assertFalse(r["passed"])
        self.assertEqual(r["losses"][0]["count"], 3)

    def test_duplicate_attribute_keys_rejected(self):
        p = fixture("otlp")
        row = p["recording"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        row["attributes"].append(deepcopy(row["attributes"][0]))
        with self.assertRaises(ValueError):
            evaluate(p)

    def test_boolean_timestamp_and_nonfinite_attribute_rejected(self):
        p = fixture("otlp")
        row = p["recording"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        row["startTimeUnixNano"] = True
        with self.assertRaises(ValueError):
            evaluate(p)
        p = fixture("console")
        p["recording"][0]["attributes"]["x"] = float("nan")
        with self.assertRaises(ValueError):
            evaluate(p)
