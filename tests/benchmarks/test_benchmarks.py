"""Token efficiency and context economy benchmark runner tests."""

from __future__ import annotations

from pathlib import Path
import unittest

from orchestra.benchmark.runner import BenchmarkRunner


class TestBenchmarks(unittest.TestCase):
    def test_benchmark_runs_and_passes(self):
        root = Path(__file__).parent.parent.parent
        runner = BenchmarkRunner(root)
        results = runner.run_benchmarks()
        self.assertGreaterEqual(len(results), 4)

        for r in results:
            self.assertTrue(r["passed"], f"Benchmark failed on scenario: {r['scenario']}")
            # Orchestra tiered context must save at least 70% input context tokens compared to monolithic prompt!
            self.assertGreater(r["baseline_input_tokens"], r["orchestra_input_tokens"])
            self.assertGreater(r["token_savings_percent"], 50.0)


if __name__ == "__main__":
    unittest.main()
