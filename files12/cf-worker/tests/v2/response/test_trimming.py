"""test_trimming - tests for response/trimming.py: cut at the last full sentence, fit to the limit.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.response.trimming import MIN_KEEP, REPLY_LIMIT, ends_cleanly, fit_to_limit, trim_to_last_sentence


class EndsCleanly(unittest.TestCase):
    def test_ends_cleanly__full_stops_in_both_scripts(self):
        for text in ("Done.", "Done!", "Done?", "تم.", "تم!", "هل تريد؟", "Done…", "تم۔"):
            self.assertTrue(ends_cleanly(text), text)

    def test_ends_cleanly__closing_marks_after_the_stop(self):
        for text in ('He said "yes."', "(see menu.)", "تم.)", "**تم.**"):
            self.assertTrue(ends_cleanly(text), text)

    def test_ends_cleanly__emoji_or_currency_ending_counts(self):
        for text in ("شكراً لك 😊", "Pizza 5$", "خصم 10%", "Thanks. 😊"):
            self.assertTrue(ends_cleanly(text), text)

    def test_ends_cleanly__a_cut_word_does_not(self):
        for text in ("We have burg", "عندنا بيتز", "We have burgers,", "Items:", "Total 12"):
            self.assertFalse(ends_cleanly(text), text)

    def test_ends_cleanly__empty_and_non_text_count_as_clean(self):
        for value in ("", "   ", None, 5, []):
            self.assertTrue(ends_cleanly(value))


class TrimToLastSentence(unittest.TestCase):
    def test_trim_to_last_sentence__drops_the_unfinished_tail(self):
        text = "We have burgers and pizza today. The burger costs five dollars and the pizz"
        self.assertEqual(trim_to_last_sentence(text), "We have burgers and pizza today.")

    def test_trim_to_last_sentence__arabic_question_mark_and_comma(self):
        text = "هل تريد الطلب الآن؟ لدينا بيتزا، برغر، وسل"
        self.assertEqual(trim_to_last_sentence(text), "هل تريد الطلب الآن؟")

    def test_trim_to_last_sentence__a_clean_ending_is_kept_whole(self):
        text = "We have burgers. Pizza 5$"
        self.assertEqual(trim_to_last_sentence(text), text)

    def test_trim_to_last_sentence__decimal_point_is_not_a_sentence_end(self):
        text = "The first one is nice. The price is 3.5 dollars and the secon"
        self.assertEqual(trim_to_last_sentence(text), "The first one is nice.")

    def test_trim_to_last_sentence__url_dots_are_not_sentence_ends(self):
        text = "Our menu is on www.example.com/menu.html and the opening ho"
        self.assertEqual(trim_to_last_sentence(text, min_keep=10), "Our menu is on www.example.com/menu.html and the opening")

    def test_trim_to_last_sentence__a_list_is_cut_at_a_complete_item(self):
        text = "We offer:\n- Burger 4$\n- Pizza 5$\n- Sal"
        self.assertEqual(trim_to_last_sentence(text, min_keep=5), "We offer:\n- Burger 4$\n- Pizza 5$")

    def test_trim_to_last_sentence__a_dangling_lead_in_goes_with_the_cut(self):
        text = "Welcome to our store, we are happy to help.\nOur items:\n- Bur"
        self.assertEqual(trim_to_last_sentence(text), "Welcome to our store, we are happy to help.")

    def test_trim_to_last_sentence__closing_quote_stays_with_its_sentence(self):
        text = 'He said "we are open today." And then the sto'
        self.assertEqual(trim_to_last_sentence(text), 'He said "we are open today."')

    def test_trim_to_last_sentence__no_sentence_end_cuts_at_the_last_word(self):
        text = "we have burgers and pizza and salads and many more thin"
        self.assertEqual(trim_to_last_sentence(text), "we have burgers and pizza and salads and many more")

    def test_trim_to_last_sentence__a_tiny_first_sentence_is_not_worth_a_cut(self):
        text = "Hi. We have many kinds of burgers and the best pizz"
        self.assertEqual(trim_to_last_sentence(text), "Hi. We have many kinds of burgers and the best")

    def test_trim_to_last_sentence__no_ellipsis_is_added(self):
        self.assertNotIn("…", trim_to_last_sentence("one two three four five six seven eight nine ten ele"))
        self.assertNotIn("...", trim_to_last_sentence("one two three four five six seven eight nine ten ele"))

    def test_trim_to_last_sentence__short_text_without_boundary_is_kept(self):
        self.assertEqual(trim_to_last_sentence("hello wor", min_keep=MIN_KEEP), "hello wor")

    def test_trim_to_last_sentence__not_a_string_gives_empty(self):
        for value in (None, 5, [], {}):
            self.assertEqual(trim_to_last_sentence(value), "")

    def test_trim_to_last_sentence__trailing_whitespace_is_removed(self):
        self.assertEqual(trim_to_last_sentence("Done now.  \n\n"), "Done now.")


class FitToLimit(unittest.TestCase):
    def test_fit_to_limit__short_text_is_unchanged_apart_from_edges(self):
        self.assertEqual(fit_to_limit("  hello  "), "hello")

    def test_fit_to_limit__long_text_is_cut_at_a_sentence_within_the_limit(self):
        text = "First sentence here. Second sentence here. Third sentence here."
        fitted = fit_to_limit(text, limit=45)
        self.assertEqual(fitted, "First sentence here. Second sentence here.")
        self.assertLessEqual(len(fitted), 45)

    def test_fit_to_limit__reserve_leaves_room_for_a_footer(self):
        text = "First sentence here. Second sentence here."
        self.assertEqual(fit_to_limit(text, limit=45, reserve=10), "First sentence here.")

    def test_fit_to_limit__the_result_never_passes_the_limit(self):
        for limit in (1, 5, 20, 50):
            self.assertLessEqual(len(fit_to_limit("word " * 100, limit=limit)), limit)

    def test_fit_to_limit__default_limit_is_the_whatsapp_text_limit(self):
        self.assertEqual(REPLY_LIMIT, 4096)
        self.assertLessEqual(len(fit_to_limit("كلمة. " * 2000)), REPLY_LIMIT)

    def test_fit_to_limit__negative_reserve_and_tiny_limit_do_not_raise(self):
        self.assertLessEqual(len(fit_to_limit("abc def", limit=0, reserve=-5)), 1)

    def test_fit_to_limit__not_a_string_gives_empty(self):
        self.assertEqual(fit_to_limit(None), "")


if __name__ == "__main__":
    unittest.main()
