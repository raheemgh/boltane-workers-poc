"""test_live_captures - L1 tests on real OpenRouter lines captured by the L4 probe (2026-12-01): the parser and the 400 rule.

Level:   L1
Stage:   V2-03B
"""

import json
import unittest
from pathlib import Path

from app.v2.core.errors import ErrorCode as E
from app.v2.core.llm_types import LlmUsage
from app.v2.llm.outcome import Verdict, error_message, judge, next_models
from app.v2.llm.stream_parser import StreamParser
from app.v2.ports.http_stream import StreamEnd

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "openrouter" / "stream_live_capture.json"
LIVE = json.loads(FIXTURE.read_text(encoding="utf-8"))
BAD = "nonexistent/model-xyz"
REAL = "deepseek/deepseek-v4-flash"


class LiveCaptureTest(unittest.TestCase):
    def test_terminal_chunks__the_real_finish_and_usage_lines_are_read(self):
        parser = StreamParser()
        stops = [parser.feed(line) for line in LIVE["terminal_chunks"]]
        parsed = parser.outcome()
        self.assertEqual(stops, [False, False])
        self.assertEqual((parsed.finish_reason, parsed.model, parsed.provider, parsed.text), ("stop", REAL, "Wafer", ""))
        self.assertTrue(parsed.generation_id.startswith("gen-"))
        self.assertEqual(parsed.usage, LlmUsage(201, 43, 0, 0.00003143))

    def test_terminal_chunks__text_plus_the_real_lines_and_done_is_a_good_reply(self):
        parser = StreamParser()
        parser.feed('data: {"choices":[{"delta":{"content":"مرحبا"}}]}')
        for line in [*LIVE["terminal_chunks"], "data: [DONE]"]:
            parser.feed(line)
        verdict = judge(StreamEnd(status=200), parser.outcome())
        self.assertEqual((verdict.ok, verdict.truncated), (True, False))

    def test_bad_model_400__the_real_message_names_the_model(self):
        self.assertEqual(error_message(LIVE["error_body_bad_model"]), f"{BAD} is not a valid model ID")

    def test_bad_model_400__the_bad_model_is_left_out_wherever_it_stands(self):
        verdict = Verdict(False, E.LLM_UPSTREAM, status=400)
        for chain in ((BAD, REAL), (REAL, BAD), (REAL, BAD, "other/model")):
            left = tuple(m for m in chain if m != BAD)
            self.assertEqual(next_models(chain, verdict, None, LIVE["error_body_bad_model"]), left, chain)


if __name__ == "__main__":
    unittest.main()
