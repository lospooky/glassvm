from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


RUNNER_PATH = Path(__file__).resolve().parents[1] / "run_paper.py"
SPEC = importlib.util.spec_from_file_location("glassvm_paper_runner", RUNNER_PATH)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class PaperRunnerTests(unittest.TestCase):
    def test_release_pin_and_machine_set_are_explicit(self) -> None:
        self.assertEqual(runner.GLASSVM_VERSION, "0.4.0")
        self.assertEqual(runner.MACHINE_VERSION, "0.3.4")
        self.assertEqual(runner.MACHINES, ("chip8", "pico8", "tic80"))
        self.assertEqual(sum(count for _, count in runner.STAGES), 2238)
        self.assertIn("glassvm-machines", runner.DISTRIBUTION_VERSIONS)

    def test_default_results_are_outside_both_source_checkouts(self) -> None:
        self.assertNotEqual(
            runner.DEFAULT_RESULTS_ROOT,
            runner.GLASSVM_ROOT,
        )
        self.assertNotEqual(
            runner.DEFAULT_RESULTS_ROOT,
            runner.DEFAULT_MACHINES_ROOT,
        )

    def test_scheduled_sources_stay_outside_the_checkouts(self) -> None:
        self.assertFalse(runner.DEFAULT_RESULTS_ROOT.is_relative_to(runner.GLASSVM_ROOT))
        self.assertFalse(runner.DEFAULT_RESULTS_ROOT.is_relative_to(runner.DEFAULT_MACHINES_ROOT))


if __name__ == "__main__":
    unittest.main()
