"""test_language - tests for response/language.py: ar or en from the customer text, else the store language.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.response.language import (
    ARABIC,
    DEFAULT_LANGUAGE,
    ENGLISH,
    MAX_SCAN,
    detect_language,
    normalize_language,
    pick_language,
    scan,
)

ARABIC_SAMPLES = (
    "السلام عليكم كم سعر البيتزا؟",
    "شو عندكم اليوم؟",  # Levantine
    "ايش عندكم من العروض",  # Gulf
    "عايز اطلب برجر",  # Egyptian
    "مَرْحَباً بِكُمْ",  # with diacritics
    "بدي 2 pizza large",  # Arabic with English product words
    "هل المتجر مفتوح؟ ok",
)
ENGLISH_SAMPLES = (
    "What is the price of the pizza?",
    "Hello, do you deliver today?",
    "can you tell me if you are open",
    "I want to order a burger please",
    "Is the menu available?",
)
THIN_SAMPLES = ("", "   ", "123", "😊👍", "hello", "menu", "price?", "ok", "?!", "+963 944 000 000")
ARABIZI_SAMPLES = ("3ndak menu?", "kifak 7abibi shu el price", "sa7 el 3aroud", "ana bdi 2alb menu", "marhaba 3ndkon delivery")


class Detect(unittest.TestCase):
    def test_detect_language__arabic_text_is_arabic(self):
        for text in ARABIC_SAMPLES:
            self.assertEqual(detect_language(text), ARABIC, text)

    def test_detect_language__clear_english_is_english(self):
        for text in ENGLISH_SAMPLES:
            self.assertEqual(detect_language(text), ENGLISH, text)

    def test_detect_language__thin_evidence_gives_none(self):
        for text in THIN_SAMPLES:
            self.assertIsNone(detect_language(text), text)

    def test_detect_language__arabizi_is_never_english(self):
        for text in ARABIZI_SAMPLES:
            self.assertNotEqual(detect_language(text), ENGLISH, text)

    def test_detect_language__english_with_times_and_units_is_english(self):
        self.assertEqual(detect_language("Are you open at 2pm or 5pm for the 3rd order?"), ENGLISH)
        self.assertEqual(detect_language("I need 5kg of rice and the price please"), ENGLISH)

    def test_detect_language__english_with_one_arabic_word_stays_english(self):
        self.assertEqual(detect_language("I want to order a large pizza يلا please"), ENGLISH)

    def test_detect_language__arabic_with_a_couple_of_english_words_is_arabic(self):
        self.assertEqual(detect_language("بدي large pizza please"), ARABIC)

    def test_detect_language__other_latin_languages_are_not_english(self):
        self.assertIsNone(detect_language("bonjour, quel est le prix de la pizza"))
        self.assertIsNone(detect_language("merhaba fiyat nedir"))

    def test_detect_language__not_a_string_gives_none(self):
        for value in (None, 5, [], {}, b"hello"):
            self.assertIsNone(detect_language(value))


class Scan(unittest.TestCase):
    def test_scan__counts_words_by_kind(self):
        found = scan("بدي what is 3ndak")
        self.assertEqual((found.arabic_words, found.latin_words, found.english_words, found.arabizi_words), (1, 3, 2, 1))

    def test_scan__only_the_first_part_of_a_long_text_is_read(self):
        found = scan("كلمة " * 2000)
        self.assertLessEqual(found.arabic_words, MAX_SCAN)

    def test_scan__diacritics_do_not_split_words(self):
        self.assertEqual(scan("مَرْحَباً").arabic_words, 1)

    def test_scan__apostrophe_stays_inside_a_word(self):
        self.assertEqual(scan("don't").latin_words, 1)

    def test_scan__not_a_string_is_empty(self):
        self.assertEqual(scan(None).latin_words, 0)


class Pick(unittest.TestCase):
    def test_pick_language__clear_text_beats_the_store_default(self):
        self.assertEqual(pick_language("What is the price please", "ar"), ENGLISH)
        self.assertEqual(pick_language("كم السعر", "en"), ARABIC)

    def test_pick_language__thin_text_uses_the_store_default(self):
        self.assertEqual(pick_language("😊", "en"), ENGLISH)
        self.assertEqual(pick_language("hello", "ar"), ARABIC)
        self.assertEqual(pick_language("3ndak menu", "ar"), ARABIC)
        self.assertEqual(pick_language("3ndak menu", "en"), ENGLISH)

    def test_pick_language__bad_default_falls_back_to_arabic(self):
        for default in (None, "fr", "", 5, ["en"]):
            self.assertEqual(pick_language("😊", default), DEFAULT_LANGUAGE)

    def test_pick_language__default_argument_is_arabic(self):
        self.assertEqual(pick_language("😊"), ARABIC)

    def test_normalize_language__only_supported_codes_pass(self):
        self.assertEqual(normalize_language("en"), ENGLISH)
        self.assertEqual(normalize_language("ar"), ARABIC)
        for value in ("EN", "fr", None, 1, ["ar"]):
            self.assertEqual(normalize_language(value), ARABIC)


if __name__ == "__main__":
    unittest.main()
