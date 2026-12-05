"""Unit test verifying runtime type hint resolution on BudgetManager."""

import typing
import unittest

from orchestra.budget.manager import BudgetManager, BudgetLimit


class TestBudgetHints(unittest.TestCase):
    def test_get_remaining_type_hints(self):
        hints = typing.get_type_hints(BudgetManager.get_remaining)
        self.assertIn("return", hints)
        self.assertEqual(hints["return"], typing.Dict[str, typing.Any])


if __name__ == "__main__":
    unittest.main()
