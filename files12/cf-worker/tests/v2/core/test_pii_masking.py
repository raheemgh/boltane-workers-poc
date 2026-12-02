"""test_pii_masking - L1 tests: the V2 phone masking gives V1's answer on a fixed table, and the documented cases.

Level:   L1
Stage:   V2-03B
"""

import importlib.util
import json
import random
import unittest
from pathlib import Path

from app.v2.core.pii_masking import mask_phone_numbers

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "tests" / "v2" / "fixtures" / "pii" / "masking_cases.json"
V1_FILE = ROOT / "src" / "app" / "services" / "pii_masking.py"
ALPHABET = list("0123456789" * 6) + list(" " * 4) + list("+-.()" * 2) + list("abcxyz") + list("وا") + list("٠١٢٣٤٥٦٧٨٩") + ["\u00a0", ","]


class PiiMaskingTest(unittest.TestCase):
    def test_table__every_case_gives_v1_answer(self):
        cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
        self.assertGreaterEqual(len(cases), 100)
        for case in cases:
            result = mask_phone_numbers(case["in"])
            self.assertEqual(result.masked_text, case["out"], case["in"])
            self.assertEqual(result._found, case["found"], case["in"])

    def test_restore__puts_the_original_numbers_back(self):
        text = "رقمي +971 50 123 4567 وللطوارئ 0999 123 456"
        result = mask_phone_numbers(text)
        self.assertEqual(result.masked_text, "رقمي [PHONE_1] وللطوارئ [PHONE_2]")
        self.assertEqual(result.restore("سأتصل على [PHONE_2] ثم [PHONE_1]"), "سأتصل على 0999 123 456 ثم +971 50 123 4567")

    def test_restore__text_without_placeholders_is_unchanged(self):
        self.assertEqual(mask_phone_numbers("hello").restore("no numbers here"), "no numbers here")

    def test_mask__arabic_indic_and_persian_digits_are_numbers_too(self):
        self.assertEqual(mask_phone_numbers("٠٩٩٩١٢٣٤٥٦").masked_text, "[PHONE_1]")
        self.assertEqual(mask_phone_numbers("۰۹۹۹۱۲۳۴۵۶").masked_text, "[PHONE_1]")

    def test_mask__a_number_glued_to_an_arabic_letter_is_found(self):
        self.assertEqual(mask_phone_numbers("0999123456وشكرا").masked_text, "[PHONE_1]وشكرا")

    def test_mask__two_numbers_side_by_side_are_masked_separately(self):
        self.assertEqual(mask_phone_numbers("0999123456 0988123456").masked_text, "[PHONE_1] [PHONE_2]")

    def test_mask__prices_dates_and_short_numbers_are_left_alone(self):
        for text in ("1,250,000", "25-12-2026", "2026-12-25", "10:30", "192.168.1.1", "order 12345678", "السعر 25000"):
            self.assertEqual(mask_phone_numbers(text).masked_text, text, text)

    def test_mask__card_numbers_get_no_special_handling_only_the_phone_rules_apply(self):
        # Known gap, same as V1 (stage V2-20 widens the masking): a grouped 16-digit number loses its first 12 digits.
        self.assertEqual(mask_phone_numbers("4111 1111 1111 1111").masked_text, "[PHONE_1] 1111")
        self.assertEqual(mask_phone_numbers("4111111111111111").masked_text, "4111111111111111")

    def test_mask__v1_known_leak_is_closed(self):
        self.assertEqual(mask_phone_numbers("07911 123456").masked_text, "[PHONE_1]")  # v1 once gave "07[PHONE_1]"

    @unittest.skipUnless(V1_FILE.is_file(), "V1 pii_masking.py is not in this tree")
    def test_random_strings__same_answer_as_the_v1_file(self):
        spec = importlib.util.spec_from_file_location("v1_pii_masking", V1_FILE)
        v1 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v1)
        rng = random.Random(20261130)
        for _ in range(3000):
            text = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 40)))
            old, new = v1.mask_phone_numbers(text), mask_phone_numbers(text)
            self.assertEqual((new.masked_text, new._found), (old.masked_text, old._found), repr(text))


if __name__ == "__main__":
    unittest.main()
