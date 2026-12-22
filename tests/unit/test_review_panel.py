"""Phase 5: review panel merge/consensus and eval statistics."""

import unittest

from orchestra.pr.panel import PanelFinding, evaluate_panel_runs, merge_findings, panel_verdict


def _f(reviewer, file, line, category="bug"):
    return PanelFinding(reviewer=reviewer, file=file, line=line, category=category, message="issue")


class TestReviewPanel(unittest.TestCase):
    def test_merge_dedupes_and_marks_consensus(self):
        merged = merge_findings([
            _f("correctness", "a.py", 10),
            _f("security", "a.py", 10),
            _f("scope", "b.py", 3),
        ])
        self.assertEqual(len(merged), 2)
        confirmed = [f for f in merged if f.file == "a.py"][0]
        self.assertTrue(confirmed.consensus)
        self.assertEqual(sorted(confirmed.reviewers), ["correctness", "security"])

    def test_verdict_blocks_on_bug_consensus(self):
        merged = merge_findings([_f("correctness", "a.py", 10), _f("security", "a.py", 10)])
        self.assertEqual(panel_verdict(merged), "block")

    def test_verdict_passes_without_blockers(self):
        merged = merge_findings([_f("scope", "b.py", 3, category="style")])
        self.assertEqual(panel_verdict(merged), "pass")

    def test_eval_stats_catch_rate(self):
        # 2 runs: planted bugs {b1,b2,b3}; run1 caught b1+b2, run2 caught b2
        stats = evaluate_panel_runs([
            {"planted": {"b1", "b2", "b3"}, "caught": {"b1", "b2"}, "false_positives": 1},
            {"planted": {"b1", "b2", "b3"}, "caught": {"b2"}, "false_positives": 0},
        ])
        self.assertEqual(stats["total_planted"], 6)
        self.assertEqual(stats["total_caught"], 3)
        self.assertAlmostEqual(stats["catch_rate"], 0.5)
        self.assertEqual(stats["total_false_positives"], 1)


if __name__ == "__main__":
    unittest.main()
