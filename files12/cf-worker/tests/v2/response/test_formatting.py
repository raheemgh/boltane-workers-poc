"""test_formatting - tests for response/formatting.py: Markdown in, WhatsApp text out.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.response.formatting import MAX_FORMAT_CHARS, to_whatsapp


class BoldAndEmphasis(unittest.TestCase):
    def test_to_whatsapp__double_star_becomes_single_star(self):
        self.assertEqual(to_whatsapp("**x**"), "*x*")

    def test_to_whatsapp__double_underscore_becomes_single_star(self):
        self.assertEqual(to_whatsapp("__x__"), "*x*")

    def test_to_whatsapp__bold_inside_arabic_text(self):
        self.assertEqual(to_whatsapp("هذا **مهم** جداً"), "هذا *مهم* جداً")

    def test_to_whatsapp__triple_star_loses_the_inner_stars(self):
        self.assertEqual(to_whatsapp("***x***"), "*x*")

    def test_to_whatsapp__single_star_is_left_as_whatsapp_bold(self):
        self.assertEqual(to_whatsapp("هذا *مهم*"), "هذا *مهم*")

    def test_to_whatsapp__arithmetic_stars_are_not_emphasis(self):
        self.assertEqual(to_whatsapp("5*2 and 3*4"), "5*2 and 3*4")

    def test_to_whatsapp__unclosed_bold_is_left_alone(self):
        self.assertEqual(to_whatsapp("**bold"), "**bold")

    def test_to_whatsapp__double_tilde_becomes_single_tilde(self):
        self.assertEqual(to_whatsapp("~~old~~ new"), "~old~ new")

    def test_to_whatsapp__escaped_markers_lose_the_backslash(self):
        self.assertEqual(to_whatsapp("\\*x\\*"), "*x*")

    def test_to_whatsapp__long_unclosed_span_is_not_matched(self):
        text = "**" + "a" * 300 + "**"
        self.assertEqual(to_whatsapp(text), text)


class Headings(unittest.TestCase):
    def test_to_whatsapp__heading_becomes_a_bold_line(self):
        self.assertEqual(to_whatsapp("# العنوان\nنص"), "*العنوان*\nنص")

    def test_to_whatsapp__heading_levels_and_closing_hashes(self):
        self.assertEqual(to_whatsapp("### Title ###"), "*Title*")

    def test_to_whatsapp__bold_inside_heading_is_not_doubled(self):
        self.assertEqual(to_whatsapp("## **Title**"), "*Title*")

    def test_to_whatsapp__empty_heading_is_dropped(self):
        self.assertEqual(to_whatsapp("# **\nنص"), "نص")

    def test_to_whatsapp__hash_without_space_is_text(self):
        self.assertEqual(to_whatsapp("#1 choice"), "#1 choice")


class Lists(unittest.TestCase):
    def test_to_whatsapp__every_bullet_style_becomes_a_dash(self):
        self.assertEqual(to_whatsapp("* a\n+ b\n- c\n• d"), "- a\n- b\n- c\n- d")

    def test_to_whatsapp__task_list_boxes_are_dropped(self):
        self.assertEqual(to_whatsapp("- [ ] a\n- [x] b"), "- a\n- b")

    def test_to_whatsapp__numbered_list_uses_a_dot(self):
        self.assertEqual(to_whatsapp("1) a\n2. b"), "1. a\n2. b")

    def test_to_whatsapp__indented_items_are_flattened(self):
        self.assertEqual(to_whatsapp("- a\n    - b"), "- a\n- b")

    def test_to_whatsapp__bold_line_is_not_a_bullet(self):
        self.assertEqual(to_whatsapp("**a** b"), "*a* b")

    def test_to_whatsapp__negative_number_is_not_a_bullet(self):
        self.assertEqual(to_whatsapp("-5 degrees"), "-5 degrees")

    def test_to_whatsapp__quote_is_kept(self):
        self.assertEqual(to_whatsapp("> note"), "> note")


class TablesRulesAndLinks(unittest.TestCase):
    def test_to_whatsapp__table_becomes_a_header_line_and_list_lines(self):
        table = "| الصنف | السعر |\n|---|---|\n| بيتزا | 5$ |\n| برغر | 4$ |"
        self.assertEqual(to_whatsapp(table), "*الصنف — السعر*\n- بيتزا — 5$\n- برغر — 4$")

    def test_to_whatsapp__table_row_alone_is_a_list_line(self):
        self.assertEqual(to_whatsapp("| a | b |"), "- a — b")

    def test_to_whatsapp__horizontal_rules_are_dropped(self):
        self.assertEqual(to_whatsapp("a\n---\nb\n***\nc"), "a\nb\nc")

    def test_to_whatsapp__link_becomes_label_and_url(self):
        self.assertEqual(to_whatsapp("[الموقع](https://a.com/x)"), "الموقع: https://a.com/x")

    def test_to_whatsapp__link_whose_label_is_the_url_shows_it_once(self):
        self.assertEqual(to_whatsapp("[https://a.com](https://a.com)"), "https://a.com")

    def test_to_whatsapp__image_becomes_alt_and_url(self):
        self.assertEqual(to_whatsapp("![صورة](https://a.com/i.png)"), "صورة: https://a.com/i.png")

    def test_to_whatsapp__plain_url_is_untouched(self):
        self.assertEqual(to_whatsapp("see https://a.com/menu_1.html now"), "see https://a.com/menu_1.html now")


class CodeHtmlAndShape(unittest.TestCase):
    def test_to_whatsapp__code_span_is_protected(self):
        self.assertEqual(to_whatsapp("use `**x**` here"), "use `**x**` here")

    def test_to_whatsapp__code_block_is_protected_and_loses_its_language_name(self):
        block = "```python\n# not a heading\n**not bold**\n```"
        self.assertEqual(to_whatsapp(block), "```\n# not a heading\n**not bold**\n```")

    def test_to_whatsapp__unclosed_code_fence_is_left_as_text(self):
        self.assertEqual(to_whatsapp("```\ncode"), "```\ncode")

    def test_to_whatsapp__html_break_and_tags(self):
        self.assertEqual(to_whatsapp("a<br>b <b>c</b>"), "a\nb c")

    def test_to_whatsapp__angle_brackets_in_prose_stay(self):
        self.assertEqual(to_whatsapp("a < b and <3"), "a < b and <3")

    def test_to_whatsapp__blank_line_runs_shrink_to_one(self):
        self.assertEqual(to_whatsapp("a\n\n\n\n\nb"), "a\n\nb")

    def test_to_whatsapp__windows_line_breaks_are_normalized(self):
        self.assertEqual(to_whatsapp("a\r\nb\rc"), "a\nb\nc")

    def test_to_whatsapp__trailing_spaces_and_edges_are_trimmed(self):
        self.assertEqual(to_whatsapp("  \n a   \n b  \n\n"), "a\n b")

    def test_to_whatsapp__private_use_markers_in_the_input_cannot_forge_code(self):
        self.assertEqual(to_whatsapp("a\ue000" + "0\ue001 b"), "a0 b")

    def test_to_whatsapp__whatsapp_native_text_is_a_fixed_point(self):
        text = "*عنوان*\n- بيتزا — 5$\n1. أول\n> ملاحظة\n_مائل_ و ~شطب~ و `كود`"
        self.assertEqual(to_whatsapp(text), text)

    def test_to_whatsapp__emoji_and_arabic_punctuation_survive(self):
        text = "أهلاً بك! 😊 كيف أساعدك؟"
        self.assertEqual(to_whatsapp(text), text)


class Safety(unittest.TestCase):
    def test_to_whatsapp__not_a_string_gives_empty(self):
        for value in (None, 5, [], {}, b"x"):
            self.assertEqual(to_whatsapp(value), "")

    def test_to_whatsapp__blank_gives_empty(self):
        self.assertEqual(to_whatsapp("  \n\t "), "")

    def test_to_whatsapp__input_is_cut_at_the_limit(self):
        self.assertEqual(len(to_whatsapp("a" * (MAX_FORMAT_CHARS + 500))), MAX_FORMAT_CHARS)

    def test_to_whatsapp__pathological_input_still_returns(self):
        for text in ("**a " * 2000, "[x](" * 2000, "~~a " * 2000, "```" * 2000, "|" * 4000):
            self.assertIsInstance(to_whatsapp(text), str)


if __name__ == "__main__":
    unittest.main()
