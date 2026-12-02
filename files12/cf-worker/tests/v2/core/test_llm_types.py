"""test_llm_types - L1 tests for the call, usage and result values, and for the usage_events row they fill.

Level:   L1
Stage:   V2-03B
"""

import re
import unittest
from pathlib import Path

from app.v2.core.errors import ErrorCode
from app.v2.core.llm_types import LlmCall, LlmResult, LlmUsage

SQL = Path(__file__).resolve().parents[3] / "sql" / "migrations" / "001_core_schema.sql"
ROW_KEYS = {"model", "provider", "prompt_tokens", "completion_tokens", "cost_usd", "latency_ms", "finish_reason", "error_code"}


def usage_events_columns() -> set[str]:
    """The column names of usage_events, read from migration 001 itself (so the test follows the real schema)."""
    block = re.search(r"create table if not exists usage_events \((.*?)\n\);", SQL.read_text(encoding="utf-8"), re.S)
    return {m.group(1) for m in re.finditer(r"^ {4}([a-z_]+)\s", block.group(1), re.M)} - {"constraint"}


class LlmTypesTest(unittest.TestCase):
    def test_call__repr_hides_key_prompt_and_customer_text(self):
        text = repr(LlmCall("KEY-SECRET", ("a/b",), "SYSTEM-PROMPT", "CUSTOMER-TEXT"))
        for secret in ("KEY-SECRET", "SYSTEM-PROMPT", "CUSTOMER-TEXT"):
            self.assertNotIn(secret, text)

    def test_result__repr_hides_the_reply_text(self):
        self.assertNotIn("REPLY-TEXT", repr(LlmResult(ok=True, text="REPLY-TEXT")))

    def test_usage_row__has_exactly_the_usage_events_columns_it_fills(self):
        row = LlmResult(ok=True).usage_row()
        self.assertEqual(set(row), ROW_KEYS)
        self.assertLessEqual(ROW_KEYS, usage_events_columns())

    def test_usage_row__carries_usage_model_provider_and_error_code(self):
        result = LlmResult(ok=False, error=ErrorCode.LLM_EMPTY, model="m/x", provider="P", finish_reason="length",
                           usage=LlmUsage(10, 20, 5, 0.0004), latency_ms=1234)
        row = result.usage_row()
        self.assertEqual((row["prompt_tokens"], row["completion_tokens"], row["cost_usd"]), (10, 20, 0.0004))
        self.assertEqual((row["model"], row["provider"], row["latency_ms"]), ("m/x", "P", 1234))
        self.assertEqual((row["finish_reason"], row["error_code"]), ("length", "LLM_EMPTY"))

    def test_usage_row__success_has_no_error_code(self):
        self.assertIsNone(LlmResult(ok=True).usage_row()["error_code"])

    def test_usage__plus_sums_each_field_and_none_stays_only_when_both_are_none(self):
        total = LlmUsage(10, None, 3, 0.5).plus(LlmUsage(5, None, None, 0.25))
        self.assertEqual(total, LlmUsage(15, None, 3, 0.75))
        self.assertEqual(LlmUsage().plus(LlmUsage()), LlmUsage())

    def test_result__a_failure_default_has_no_text_and_no_usage(self):
        result = LlmResult(ok=False, error=ErrorCode.LLM_TIMEOUT)
        self.assertEqual((result.text, result.usage, result.attempts), ("", LlmUsage(), 0))


if __name__ == "__main__":
    unittest.main()
