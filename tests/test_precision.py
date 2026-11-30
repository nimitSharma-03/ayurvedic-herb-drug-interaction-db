"""Tests for hdi.precision: precision by trigger group from curator verdicts.

The figures are checked against the curation sheet itself rather than against
numbers typed into this file, so a re-curation changes the expected values and
the test together. The one fixed point is the Wilson interval, which is checked
against values worked by hand.
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hdi import precision, stats
from hdi.lexicon import TRIGGER_LEXICON

ROOT = Path(__file__).resolve().parent.parent


def _sheet_rows():
    with open(precision.SHEET_PATH, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class WilsonIntervalTests(unittest.TestCase):
    def test_known_values(self):
        # 28 of 84: p = 0.333; worked by hand, Wilson 95% is 0.2418 to 0.4395.
        low, high = precision.wilson_interval(28, 84)
        self.assertAlmostEqual(low, 0.2418, places=3)
        self.assertAlmostEqual(high, 0.4395, places=3)

    def test_empty_sample_is_undefined_not_zero(self):
        self.assertEqual(precision.wilson_interval(0, 0), (None, None))

    def test_bounds_stay_in_unit_interval(self):
        for successes, total in ((0, 1), (1, 1), (0, 30), (30, 30)):
            low, high = precision.wilson_interval(successes, total)
            self.assertGreaterEqual(low, 0.0)
            self.assertLessEqual(high, 1.0)
            self.assertLessEqual(low, successes / total)
            self.assertGreaterEqual(high, successes / total)


class PrecisionReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = precision.load_sheet()
        cls.report = precision.evaluate(cls.rows)

    def test_every_candidate_was_reviewed(self):
        self.assertEqual(self.report["overall"]["reviewed"], len(_sheet_rows()))

    def test_overall_matches_the_sheet(self):
        verdicts = [row["verdict"].strip().lower() for row in _sheet_rows()]
        overall = self.report["overall"]
        self.assertEqual(overall["confirmed"], verdicts.count("confirmed"))
        self.assertEqual(overall["rejected"], verdicts.count("rejected"))
        self.assertEqual(overall["unclear"], verdicts.count("unclear"))
        self.assertAlmostEqual(
            overall["precision"], round(verdicts.count("confirmed") / len(verdicts), 4)
        )

    def test_groups_partition_the_sheet(self):
        total = sum(entry["reviewed"] for entry in self.report["by_trigger_group"])
        self.assertEqual(total, self.report["overall"]["reviewed"])

    def test_every_lexicon_group_is_listed(self):
        listed = {entry["trigger_group"] for entry in self.report["by_trigger_group"]}
        self.assertEqual(listed, set(TRIGGER_LEXICON))

    def test_group_that_never_fired_has_no_precision(self):
        for entry in self.report["by_trigger_group"]:
            if entry["reviewed"] == 0:
                self.assertIsNone(entry["precision"])
                self.assertEqual(entry["precision_ci95"], [None, None])

    def test_unclear_counts_against_headline_precision(self):
        for entry in self.report["by_trigger_group"]:
            if entry["reviewed"]:
                self.assertEqual(
                    entry["precision"], round(entry["confirmed"] / entry["reviewed"], 4)
                )

    def test_recall_is_explicitly_unmeasured(self):
        self.assertIs(self.report["recall_measured"], False)
        self.assertIn("not measured", self.report["recall_note"])

    def test_committed_json_is_current(self):
        self.assertTrue(precision.OUTPUT_PATH.exists(), "run `python -m hdi.precision`")
        on_disk = json.loads(precision.OUTPUT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(on_disk, json.loads(json.dumps(self.report)))

    def test_blank_verdict_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sheet.csv"
            rows = _sheet_rows()[:3]
            rows[1]["verdict"] = ""
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(ValueError):
                precision.load_sheet(path)


class StatsExposesPrecisionTests(unittest.TestCase):
    def test_precision_block_is_served(self):
        report = stats.precision()
        self.assertIsNotNone(report)
        self.assertIn("by_trigger_group", report)
        self.assertFalse(report["recall_measured"])

    def test_missing_file_is_null_with_a_note(self):
        with mock.patch.object(stats, "PRECISION_PATH", ROOT / "data" / "processed" / "nope.json"):
            stats._cache.pop(str(stats.PRECISION_PATH), None)
            self.assertIsNone(stats.precision())


if __name__ == "__main__":
    unittest.main()
