"""test_limits - tests for response/limits.py: the customer message length limit in characters.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.response.limits import MAX_INPUT_CHARS, InputCheck, check_input


class CheckInput(unittest.TestCase):
    def test_check_input__the_limit_is_what_v1_accepted_in_practice(self):
        self.assertEqual(MAX_INPUT_CHARS, 1200)

    def test_check_input__a_normal_message_passes(self):
        self.assertEqual(check_input("كم سعر البيتزا؟"), InputCheck(True, 15, 1200))

    def test_check_input__exactly_at_the_limit_passes_and_one_more_fails(self):
        self.assertTrue(check_input("a" * 1200).ok)
        self.assertFalse(check_input("a" * 1201).ok)

    def test_check_input__arabic_counts_by_characters_not_by_a_token_guess(self):
        self.assertTrue(check_input("ك" * 1200).ok)
        self.assertFalse(check_input("ك" * 1201).ok)

    def test_check_input__surrounding_whitespace_is_not_counted(self):
        self.assertEqual(check_input("  hello \n").length, 5)
        self.assertTrue(check_input(" " * 5000 + "x").ok)

    def test_check_input__the_result_carries_length_and_limit(self):
        result = check_input("a" * 1500, limit=1000)
        self.assertEqual((result.ok, result.length, result.limit), (False, 1500, 1000))

    def test_check_input__not_a_string_counts_as_empty(self):
        for value in (None, 5, [], {}, b"abc"):
            self.assertEqual(check_input(value), InputCheck(True, 0, 1200))


if __name__ == "__main__":
    unittest.main()
