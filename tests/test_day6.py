"""Wire/protobuf encoding separation and typed normalization regression checks."""

import copy
import json
import unittest
from pathlib import Path

from agent_trace_interchange.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class WireTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "examples/day6.json").read_text())

    def span(self, payload=None):
        return (payload or self.payload)["recording"]["resourceSpans"][0]["scopeSpans"][0]["spans"][
            0
        ]

    def test_upper_and_lower_hex_normalize_identically(self):
        result = evaluate(self.payload)
        for group in self.payload["recording"]["resourceSpans"]:
            for scope in group["scopeSpans"]:
                for row in scope["spans"]:
                    for key in ("traceId", "spanId", "parentSpanId"):
                        if row.get(key):
                            row[key] = row[key].lower()
        self.assertEqual(evaluate(self.payload), result)
        self.assertTrue(result["passed"])
        self.assertEqual(
            result["converted"][0]["provenance"]["source_profile"], self.payload["adapter_profile"]
        )

    def test_source_encoding_not_mislabelled(self):
        source = json.loads((ROOT / "examples/day3-otlp.json").read_text())
        source["adapter_profile"] = self.payload["adapter_profile"]
        with self.assertRaises(ValueError):
            evaluate(source)
        self.payload["adapter_profile"] = "otel-python-otlp-protobuf-json-1.27.0-v1"
        with self.assertRaises(ValueError):
            evaluate(self.payload)

    def test_invalid_enums(self):
        for value in (True, "SPAN_KIND_INTERNAL", 0, 6, 1.0):
            payload = copy.deepcopy(self.payload)
            self.span(payload)["kind"] = value
            with self.assertRaises(ValueError):
                evaluate(payload)

    def test_numeric_attributes_and_timestamps(self):
        expected = evaluate(self.payload)["converted"]
        span = self.span()
        span["startTimeUnixNano"] = int(span["startTimeUnixNano"])
        for attr in span["attributes"]:
            if "intValue" in attr["value"]:
                attr["value"]["intValue"] = int(attr["value"]["intValue"])
        self.assertEqual(evaluate(self.payload)["converted"], expected)

    def test_signed_int64_bounds(self):
        for number in (-(2**63), 2**63 - 1):
            self.span()["attributes"] = [{"key": "integer", "value": {"intValue": number}}]
            self.assertTrue(evaluate(self.payload)["passed"])
        self.span()["attributes"][0]["value"]["intValue"] = 2**63
        with self.assertRaises(ValueError):
            evaluate(self.payload)

    def test_unknown_fields_explicitly_reported(self):
        self.span()["vendor_extension"] = "do not echo"
        report = evaluate(self.payload)
        self.assertFalse(report["passed"])
        self.assertEqual(report["loss_count"], 1)
        self.assertNotIn("do not echo", json.dumps(report))

    def test_bad_hex_and_zero(self):
        for value in ("00" * 16, "0x" + "11" * 16, "G" * 32, "1" * 31):
            self.span()["traceId"] = value
            with self.assertRaises(ValueError):
                evaluate(self.payload)

    def test_parent_and_duration_rules_preserved(self):
        self.span()["endTimeUnixNano"] = "0"
        with self.assertRaises(ValueError):
            evaluate(self.payload)

    def test_false_parent_is_not_absent(self):
        for value in (False, 0, None, []):
            self.span()["parentSpanId"] = value
            with self.assertRaises(ValueError):
                evaluate(self.payload)

    def test_hex_letters_are_case_insensitive(self):
        from agent_trace_interchange.wire import wire_id

        self.assertEqual(wire_id("aBcD" * 8, 16), wire_id("ABCD" * 8, 16))
