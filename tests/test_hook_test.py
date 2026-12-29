import unittest
from datetime import date

from engine import hook_test

S = {"hook_test": {"start": "2026-12-29", "end": "2027-01-12", "after": "card"}}


class HookTestTest(unittest.TestCase):
    def test_alternates_during_the_test(self):
        d = date(2027, 1, 2)
        self.assertEqual([hook_test.opening(S, n, d) for n in range(4)], ["big", "card", "big", "card"])

    def test_outside_the_test_uses_after(self):
        self.assertEqual(hook_test.opening(S, 0, date(2026, 12, 28)), "card")
        self.assertEqual(hook_test.opening(S, 0, date(2027, 1, 13)), "card")
        self.assertEqual(hook_test.opening({"hook_test": {**S["hook_test"], "after": "big"}}, 1, date(2027, 2, 1)), "big")

    def test_no_setting_keeps_todays_opening(self):
        self.assertEqual(hook_test.opening({}, 0, date(2027, 1, 2)), "card")
        self.assertEqual(hook_test.opening({"hook_test": {"start": "bad"}}, 0, date(2027, 1, 2)), "card")


if __name__ == "__main__":
    unittest.main()
