"""test_stream_parser - L1 tests for reading an OpenRouter stream: text, finish, usage, cost, provider, errors.

Level:   L1
Stage:   V2-03B
"""

import json
import math
import unittest
from pathlib import Path

from app.v2.core.llm_types import LlmUsage
from app.v2.llm.stream_parser import StreamParser, parse_usage
from v2_llm_fakes import mid_stream_error, sse

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openrouter" / "stream_docs_shapes.json"
SHAPES = json.loads(FIXTURE.read_text(encoding="utf-8"))


def read(lines):
    """Feed all lines; return (parsed, the line numbers at which the parser said stop)."""
    parser, stops = StreamParser(), []
    for number, line in enumerate(lines):
        if parser.feed(line):
            stops.append(number)
    return parser.outcome(), stops


class DocsShapesTest(unittest.TestCase):
    def test_usage_chunk_with_a_content_free_choice__is_read_and_the_stream_ends_at_done(self):
        parsed, stops = read(SHAPES["usage_chunk_with_choice"])
        self.assertEqual((parsed.text, parsed.finish_reason, parsed.done), ("أهلاً بك", "stop", True))
        self.assertEqual((parsed.model, parsed.provider), ("deepseek/deepseek-v4-flash", "DeepInfra"))
        self.assertTrue(parsed.generation_id.startswith("gen-"))
        self.assertEqual(parsed.usage, LlmUsage(412, 96, 0, 0.0001294))
        self.assertEqual(stops, [len(SHAPES["usage_chunk_with_choice"]) - 2])

    def test_usage_chunk_with_empty_choices__is_read_too(self):
        parsed, _ = read(SHAPES["usage_chunk_empty_choices"])
        self.assertEqual((parsed.text, parsed.finish_reason, parsed.usage.cost_usd), ("أهلاً بك", "stop", 0.0001294))

    def test_midstream_error_with_a_text_code__stops_the_stream_and_has_no_numeric_code(self):
        parsed, stops = read(SHAPES["midstream_error_string_code"])
        self.assertIsNotNone(parsed.error)
        self.assertIsNone(parsed.error.code)
        self.assertEqual((parsed.text, parsed.finish_reason, len(stops)), ("", "error", 1))

    def test_midstream_error_after_some_text__keeps_the_text_and_the_numeric_code(self):
        parsed, stops = read(SHAPES["midstream_error_numeric_code"])
        self.assertEqual((parsed.text, parsed.error.code, len(stops)), ("نص جزئي", 502, 1))


class LineHandlingTest(unittest.TestCase):
    def test_comments_and_blank_lines__are_ignored(self):
        parsed, stops = read([": OPENROUTER PROCESSING", "", ":", "   "])
        self.assertEqual((parsed.events, parsed.skipped, parsed.text, stops), (0, 0, "", []))

    def test_unreadable_lines__are_counted_and_do_not_stop_the_stream(self):
        lines = ["data: {not json", "garbage", "data: [1, 2]", "data: 7", *sse(["ok"])]
        parsed, _ = read(lines)
        self.assertEqual((parsed.skipped, parsed.text), (4, "ok"))

    def test_a_bare_json_error_line__is_read_like_an_error_event(self):
        parsed, stops = read([json.dumps({"error": {"code": 429, "message": "slow down"}})])
        self.assertEqual((parsed.error.code, stops), (429, [0]))

    def test_data_prefix__works_with_and_without_a_space(self):
        parsed, stops = read(['data:{"choices":[{"delta":{"content":"a"}}]}', "data:[DONE]"])
        self.assertEqual((parsed.text, parsed.done, stops), ("a", True, [1]))

    def test_lines_that_are_not_text__never_raise(self):
        parser = StreamParser()
        for line in (None, b"data: [DONE]", 5, ["x"]):
            self.assertFalse(parser.feed(line))
        self.assertFalse(parser.outcome().done)

    def test_odd_event_shapes__never_raise(self):
        events = [{"choices": "x"}, {"choices": [None]}, {"choices": [{"delta": "x"}]}, {"usage": "x"}, {"error": "x"},
                  {"choices": [{"delta": {"content": 5}, "finish_reason": 7}]}, {"id": 5, "model": None, "provider": []}]
        parsed, _ = read(["data: " + json.dumps(event) for event in events])
        self.assertEqual((parsed.text, parsed.finish_reason, parsed.model, parsed.error), ("", None, None, None))


class ContentTest(unittest.TestCase):
    def test_text_pieces__join_in_order_and_only_the_first_choice_counts(self):
        event = {"choices": [{"delta": {"content": "B"}}, {"delta": {"content": "X"}}]}
        parsed, _ = read(["data: " + json.dumps({"choices": [{"delta": {"content": "A"}}]}), "data: " + json.dumps(event)])
        self.assertEqual(parsed.text, "AB")

    def test_has_text__turns_true_with_the_first_text(self):
        parser = StreamParser()
        parser.feed('data: {"choices":[{"delta":{"content":""}}]}')
        self.assertFalse(parser.has_text)
        parser.feed('data: {"choices":[{"delta":{"content":"x"}}]}')
        self.assertTrue(parser.has_text)

    def test_finish_reason__the_last_real_value_wins_and_null_is_ignored(self):
        lines = ['data: {"choices":[{"delta":{},"finish_reason":"length"}]}', 'data: {"choices":[{"delta":{},"finish_reason":null}]}']
        self.assertEqual(read(lines)[0].finish_reason, "length")

    def test_thinking__is_noticed_but_never_becomes_reply_text(self):
        parsed, _ = read(sse([], finish="length", thinking="let me think", usage={"completion_tokens": 300}))
        self.assertEqual((parsed.text, parsed.saw_reasoning, parsed.finish_reason), ("", True, "length"))

    def test_mid_stream_error_builder__matches_what_the_parser_reads(self):
        parsed, stops = read(mid_stream_error(["half"], code=503, kind="provider_unavailable"))
        self.assertEqual((parsed.text, parsed.error.code, parsed.error.kind, len(stops)), ("half", 503, "provider_unavailable", 1))


class UsageTest(unittest.TestCase):
    def test_parse_usage__reads_tokens_reasoning_and_cost(self):
        usage = {"prompt_tokens": 40, "completion_tokens": "20", "cost": 3, "completion_tokens_details": {"reasoning_tokens": 12}}
        self.assertEqual(parse_usage(usage), LlmUsage(40, 20, 12, 3.0))

    def test_parse_usage__values_the_database_would_refuse_are_dropped(self):
        usage = {"prompt_tokens": -1, "completion_tokens": 2**40, "cost": -0.5, "completion_tokens_details": {"reasoning_tokens": True}}
        self.assertEqual(parse_usage(usage), LlmUsage())

    def test_parse_usage__cost_that_is_not_a_finite_amount_is_dropped(self):
        for cost in (math.nan, math.inf, "0.5", None, 10**7, [1]):
            self.assertIsNone(parse_usage({"cost": cost}).cost_usd, cost)

    def test_parse_usage__zero_cost_is_kept_because_free_models_report_zero(self):
        self.assertEqual(parse_usage({"cost": 0}).cost_usd, 0.0)

    def test_usage__an_answer_with_no_usage_object_reports_none(self):
        self.assertIsNone(read(sse(["x"]))[0].usage)

    def test_usage__the_last_usage_object_wins(self):
        lines = ['data: {"usage":{"prompt_tokens":1}}', 'data: {"usage":{"prompt_tokens":2}}']
        self.assertEqual(read(lines)[0].usage.prompt_tokens, 2)


if __name__ == "__main__":
    unittest.main()
