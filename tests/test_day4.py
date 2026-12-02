"""Thirty trace contracts with exact loss denominators and sensitive-data limits."""

import json
import unittest
from pathlib import Path

from agent_trace_interchange.core import evaluate

ROOT = Path(__file__).resolve().parents[1]


class DayFourTests(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT / "examples/day4.json").read_text())

    def test_thirty_distinct_traces_and_status_partitions(self):
        rows = self.p["cases"]
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({json.dumps(c["input"], sort_keys=True) for c in rows}), 30)
        r = evaluate(self.p)
        self.assertTrue(r["passed"], [x for x in r["results"] if not x["matched"]])
        self.assertEqual(r["expected_status_counts"], {"pass": 10, "fail": 10, "invalid": 10})

    def test_exact_loss_receipts_and_valid_conversion_denominator(self):
        r = evaluate(self.p)
        self.assertEqual(r["field_loss"]["conversion_reports"], 20)
        self.assertEqual(r["field_loss"]["loss_records"], 15)
        self.assertEqual(sum(r["field_loss"]["by_reason"].values()), 15)

    def test_sensitive_aggregate_omits_values_but_conversion_is_not_redaction(self):
        r = evaluate(self.p)
        self.assertNotIn("SYNTHETIC_TRACE_PRIVATE", json.dumps(r))
        row = next(c for c in self.p["cases"] if c["category"] == "sensitive_supported_attribute")
        self.assertIn("SYNTHETIC_TRACE_PRIVATE", json.dumps(evaluate(row["input"])))

    def test_unknown_field_payload_absent(self):
        for row in self.p["cases"]:
            if row["category"] in (
                "unknown_attribute",
                "unknown_event_field",
                "unknown_export_context",
            ):
                output = json.dumps(evaluate(row["input"]))
                self.assertNotIn("SYNTHETIC_UNKNOWN_TRACE", output)
                self.assertNotIn("SYNTHETIC_CONTEXT_PRIVATE", output)

    def test_wrong_loss_annotation_is_not_overwritten(self):
        row = next(c for c in self.p["cases"] if c["category"] == "legacy_projection_loss")
        row["checks"]["/loss_count"] = 0
        self.assertFalse(evaluate(self.p)["passed"])

    def test_unsupported_profile_and_corpus_recursion_rejected(self):
        self.p["cases"][0]["input"] = {"corpus_profile": "nested"}
        with self.assertRaises(ValueError):
            evaluate(self.p)

    def test_timed_runner_reports_observed_samples(self):
        from agent_trace_interchange.corpus import evaluate_corpus

        self.p["cases"] = self.p["cases"][:2]
        r = evaluate_corpus(self.p, evaluate, measure_latency=True)
        self.assertTrue(r["passed"])
        self.assertEqual(r["latency_ns"]["samples"], 2)
        self.assertGreaterEqual(r["latency_ns"]["max"], r["latency_ns"]["min"])
