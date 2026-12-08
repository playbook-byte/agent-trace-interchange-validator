"""Release inventory must detect tampering, missing files and corpus drift."""

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_manifest", ROOT / "tools/release_manifest.py"
)
manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manifest)


class ReleaseTests(unittest.TestCase):
    def test_shipped_fixture_inventory_matches(self):
        self.assertTrue(manifest.validate(ROOT)["passed"])

    def test_tampered_fixture_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("examples", "benchmarks", "release"):
                shutil.copytree(ROOT / name, root / name)
            (root / "examples/day5.json").write_text("{}")
            with self.assertRaises(ValueError):
                manifest.validate(root)

    def test_uninventoried_file_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("examples", "benchmarks", "release"):
                shutil.copytree(ROOT / name, root / name)
            (root / "examples/unreviewed.json").write_text("{}")
            with self.assertRaises(ValueError):
                manifest.validate(root)

    def test_corpus_denominators_not_inferred_from_status_only(self):
        row = json.loads((ROOT / "release/fixture-manifest.json").read_text())
        self.assertEqual(row["corpus"]["cases"], sum(row["corpus"]["status_counts"].values()))
        self.assertEqual(row["corpus"]["cases"], row["corpus"]["matched_cases"])

    def test_release_versions_match(self):
        matrix = json.loads((ROOT / "release/profile-matrix.json").read_text())
        self.assertEqual(matrix["release_version"], "0.5.0rc1")
        self.assertIn("version = 0.5.0rc1", (ROOT / "setup.cfg").read_text())


class CrossProfileTests(unittest.TestCase):
    def test_common_fields_match_and_source_only_metadata_stays_explicit(self):
        spec = importlib.util.spec_from_file_location(
            "compare_exports", ROOT / "tools/compare_exports.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        report = module.compare(ROOT)
        self.assertTrue(report["passed"])
        self.assertEqual(report["common_field_checks"], 22)
        self.assertTrue(
            all("scope" in r["noncommon_metadata_differences"] for r in report["results"])
        )

    def test_comparator_preserves_boolean_integer_types(self):
        spec = importlib.util.spec_from_file_location(
            "compare_exports", ROOT / "tools/compare_exports.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertNotEqual(module.canonical(True), module.canonical(1))
