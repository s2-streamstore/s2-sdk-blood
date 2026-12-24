import unittest

from conformance import (
    EXCLUDED,
    GAPS,
    ROOT,
    audit,
    coverage,
    requirements,
    tagged_rules,
)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.vectors = {
            "dates.json": [{"rule": "D4"}, {"rule": "D4"}],
            "batcher.json": [{"rule": "A5"}],
        }
        self.lines = [
            "batcher.json (synchronous): 1 passed, 0 skipped",
            "batcher.json (linger): 1 passed, 0 skipped",
            "skip dates.json #2 D4 year 9999 — outside signed 64-bit nanoseconds",
            "dates.json: 1 passed, 1 skipped",
        ]

    def test_unique_cases_include_both_batcher_modes(self):
        suites, skips, tested = audit("\n".join(self.lines), self.vectors)
        self.assertEqual(sum(s["passed"] for s in suites), 2)
        self.assertEqual(suites[0]["runs"], 2)
        self.assertEqual(skips[0]["index"], 2)
        self.assertEqual(tested, {"D4", "A5"})

    def test_every_line_is_required_once(self):
        for i, line in enumerate(self.lines):
            with self.subTest(line=line):
                rest = self.lines[:i] + self.lines[i + 1 :]
                for lines in (rest, [*self.lines, line]):
                    with self.assertRaises(ValueError):
                        audit("\n".join(lines), self.vectors)

    def test_mismatches_cannot_hide_missing_cases(self):
        output = "\n".join(self.lines)
        for changed in (
            output.replace("#2", "#3"),
            output.replace("D4", "E3"),
            output.replace("1 passed", "0 passed"),
            output.replace("1 skipped", "0 skipped"),
            output + "\nnew.json: 1 passed, 0 skipped",
        ):
            with self.assertRaises(ValueError):
                audit(changed, self.vectors)
        self.vectors["new.json"] = [{"rule": "A6"}]
        with self.assertRaises(ValueError):
            audit(output, self.vectors)

    def test_all_skipped_cases_supply_no_coverage(self):
        self.vectors["dates.json"][1]["rule"] = "D5"
        output = "\n".join(self.lines).replace("#2 D4", "#2 D5")
        _, _, tested = audit(output, self.vectors)
        self.assertNotIn("D5", tested)
        rules = [*GAPS, *EXCLUDED, "D4", "A5"]
        with self.assertRaisesRegex(ValueError, "D5"):
            coverage(rules, set(), tested, self.vectors)
        self.assertEqual(
            coverage([*rules, "D5"], set(rules), tested, self.vectors), ["D5"]
        )

    def test_offline_producer_fork_counts_without_lite(self):
        self.assertIn("A3", tagged_rules(False))
        self.assertLessEqual(tagged_rules(False), tagged_rules(True))
        # Only the opt-in integration test belongs in the gated file.
        source = (ROOT / "sdk/lite_tests.blood").read_text(encoding="utf-8")
        self.assertEqual(source.count('\ntest "'), 1)

    def test_lettered_rules_and_chapter_boundaries(self):
        spec = "## A. Appending\n9. **State.**\n    - **a. Bytes.**\n## Terms\n1. **Other.**"
        self.assertEqual(requirements(spec), ["A9", "A9a"])
        with self.assertRaises(ValueError):
            requirements(spec + "\n" + spec)
