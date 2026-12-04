"""test_messages - tests for response/messages.py: fixed messages, error mapping, branding footer.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.core.errors import Category, ErrorCode, spec_for
from app.v2.response.messages import (
    BRANDING_URL,
    ERROR_KEYS,
    KEY_BUDGET_BLOCKED,
    KEY_LIMIT_REACHED,
    KEY_NON_TEXT_ACK,
    KEY_RATE_LIMITED,
    KEY_TEMPORARY_FAILURE,
    KEY_TOO_LONG,
    MESSAGES,
    branding_footer,
    key_for_error,
    message,
    message_for_error,
    with_footer,
)

ALL_KEYS = (
    KEY_TEMPORARY_FAILURE, KEY_RATE_LIMITED, KEY_BUDGET_BLOCKED, KEY_LIMIT_REACHED, KEY_TOO_LONG, KEY_NON_TEXT_ACK,
)


def _has_arabic(text):
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


class Texts(unittest.TestCase):
    def test_messages__six_keys_each_in_both_languages(self):
        self.assertEqual(set(MESSAGES), set(ALL_KEYS))
        for key, texts in MESSAGES.items():
            self.assertEqual(set(texts), {"ar", "en"}, key)

    def test_messages__arabic_texts_are_arabic_and_english_texts_are_not(self):
        for key, texts in MESSAGES.items():
            self.assertTrue(_has_arabic(texts["ar"]), key)
            self.assertFalse(_has_arabic(texts["en"]), key)

    def test_messages__texts_are_short_and_never_empty(self):
        for key, texts in MESSAGES.items():
            for text in texts.values():
                self.assertTrue(20 < len(text) <= 200, (key, len(text)))

    def test_messages__the_limit_message_does_not_reveal_the_monthly_plan(self):
        for language in ("ar", "en"):
            text = MESSAGES[KEY_LIMIT_REACHED][language].lower()
            for word in ("monthly", "month", "plan", "شهري", "شهر", "باقة", "اشتراك"):
                self.assertNotIn(word, text)

    def test_message__returns_the_text_for_key_and_language(self):
        self.assertEqual(message(KEY_TOO_LONG, "en"), MESSAGES[KEY_TOO_LONG]["en"])
        self.assertEqual(message(KEY_TOO_LONG, "ar"), MESSAGES[KEY_TOO_LONG]["ar"])

    def test_message__default_language_is_arabic(self):
        self.assertEqual(message(KEY_TOO_LONG), MESSAGES[KEY_TOO_LONG]["ar"])

    def test_message__unknown_language_gives_arabic(self):
        for language in ("fr", None, 3, ["en"]):
            self.assertEqual(message(KEY_TOO_LONG, language), MESSAGES[KEY_TOO_LONG]["ar"])

    def test_message__unknown_key_gives_the_temporary_failure_text(self):
        for key in ("nope", None, 5, ["x"], {}):
            self.assertEqual(message(key, "en"), MESSAGES[KEY_TEMPORARY_FAILURE]["en"])


class ErrorMapping(unittest.TestCase):
    def test_error_keys__every_error_code_is_decided(self):
        self.assertEqual(set(ERROR_KEYS), set(ErrorCode))

    def test_error_keys__every_mapped_key_exists(self):
        for code, key in ERROR_KEYS.items():
            self.assertTrue(key is None or key in MESSAGES, code)

    def test_key_for_error__gate_errors(self):
        self.assertEqual(key_for_error(ErrorCode.GATE_RATE_LIMITED), KEY_RATE_LIMITED)
        self.assertEqual(key_for_error(ErrorCode.GATE_CAP_REACHED), KEY_LIMIT_REACHED)
        self.assertEqual(key_for_error(ErrorCode.GATE_COST_GUARD), KEY_BUDGET_BLOCKED)

    def test_key_for_error__a_blocked_customer_gets_nothing(self):
        self.assertIsNone(key_for_error(ErrorCode.GATE_BLOCKED))
        self.assertIsNone(message_for_error(ErrorCode.GATE_BLOCKED, "ar"))

    def test_key_for_error__every_llm_and_internal_failure_gets_the_apology(self):
        for code in ErrorCode:
            if spec_for(code).category in (Category.LLM, Category.INTERNAL):
                self.assertEqual(key_for_error(code), KEY_TEMPORARY_FAILURE, code)

    def test_key_for_error__sending_failures_get_nothing(self):
        for code in ErrorCode:
            if spec_for(code).category is Category.META:
                self.assertIsNone(key_for_error(code), code)

    def test_key_for_error__a_value_that_is_not_an_error_code_gets_nothing(self):
        for value in (None, "GATE_BLOCKED", 5, [], {}):
            self.assertIsNone(key_for_error(value))
            self.assertIsNone(message_for_error(value, "ar"))

    def test_message_for_error__gives_the_text_in_the_language(self):
        self.assertEqual(message_for_error(ErrorCode.LLM_TIMEOUT, "en"), MESSAGES[KEY_TEMPORARY_FAILURE]["en"])


class Footer(unittest.TestCase):
    def test_branding_url__is_the_github_pages_site_until_a_domain_exists(self):
        self.assertEqual(BRANDING_URL, "https://raheemgh.github.io/Boltane/")

    def test_branding_footer__text_follows_the_language(self):
        self.assertEqual(branding_footer("ar"), "🤖 مدعوم من Boltane — " + BRANDING_URL)
        self.assertEqual(branding_footer("en"), "🤖 Powered by Boltane — " + BRANDING_URL)

    def test_branding_footer__the_url_can_be_replaced(self):
        self.assertTrue(branding_footer("en", "https://boltane.example/").endswith("https://boltane.example/"))

    def test_branding_footer__a_bad_url_falls_back(self):
        for url in (None, "", "   ", 5, ["x"]):
            self.assertTrue(branding_footer("en", url).endswith(BRANDING_URL), url)

    def test_branding_footer__braces_in_the_url_do_not_break_formatting(self):
        self.assertTrue(branding_footer("en", "https://a.example/{x}").endswith("https://a.example/{x}"))

    def test_with_footer__adds_the_footer_after_a_blank_line(self):
        footer = branding_footer("en")
        self.assertEqual(with_footer("Hello.", footer), "Hello.\n\n" + footer)

    def test_with_footer__a_long_reply_is_cut_so_the_total_fits(self):
        footer = branding_footer("en")
        reply = "This is a sentence that is fairly long. " * 30
        combined = with_footer(reply, footer, limit=300)
        self.assertLessEqual(len(combined), 300)
        self.assertTrue(combined.endswith(footer))
        self.assertTrue(combined.split("\n\n")[0].endswith("."))

    def test_with_footer__an_empty_reply_gives_only_the_footer(self):
        footer = branding_footer("ar")
        for reply in ("", "  ", None):
            self.assertEqual(with_footer(reply, footer), footer)


if __name__ == "__main__":
    unittest.main()
