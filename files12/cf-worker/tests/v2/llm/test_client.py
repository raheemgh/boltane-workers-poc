"""test_client - L1 tests for one model call: masking, flags, retry, deadline, usage, failures. Fake port, fake clock.

Level:   L1
Stage:   V2-03B
"""

import json
import unittest

from app.v2.core.errors import ErrorCode as E
from app.v2.core.llm_types import LlmCall
from app.v2.llm.client import MAX_ATTEMPTS, LlmClient, run_once
from app.v2.llm.request import OPENROUTER_URL, LlmFlags
from app.v2.ports.http_stream import FAIL_CONNECT, FAIL_TIMEOUT, StreamEnd
from v2_llm_fakes import FakeClock, FakeStreamPort, cut, down, http, mid_stream_error, ok, sse

MODEL = "deepseek/deepseek-v4-flash"
USAGE = {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.0002, "completion_tokens_details": {"reasoning_tokens": 0}}


def make(steps):
    clock = FakeClock()
    port = FakeStreamPort(steps, StreamEnd, clock)
    return LlmClient(port, clock), port, clock


def call(**changes):
    values = {"api_key": "k", "models": (MODEL,), "system_prompt": "sys", "user_text": "hi"}
    values.update(changes)
    return LlmCall(**values)


class HappyPathTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete__a_good_answer_fills_every_field_of_the_result(self):
        client, port, _ = make([ok(sse(["أهلاً", " بك"], usage=USAGE), advance=2.0)])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.text, result.error, result.finish_reason), (True, "أهلاً بك", None, "stop"))
        self.assertEqual((result.model, result.provider, result.http_status, result.attempts), (MODEL, "DeepInfra", 200, 1))
        self.assertEqual((result.usage.prompt_tokens, result.usage.completion_tokens, result.usage.cost_usd), (100, 50, 0.0002))
        self.assertEqual((result.latency_ms, result.first_token_ms, result.generation_id), (2000, 2000, "gen-test-1"))
        self.assertEqual(result.usage_row()["cost_usd"], 0.0002)
        self.assertEqual((len(port.calls), port.calls[0]["url"]), (1, OPENROUTER_URL))
        self.assertEqual(port.calls[0]["headers"]["Authorization"], "Bearer k")

    async def test_complete__the_phone_number_is_masked_going_out_and_restored_coming_back(self):
        client, port, _ = make([ok(sse(["سأتصل على [PHONE_1] غداً"]))])
        result = await client.complete(call(system_prompt="مطعمنا: 0999123456", user_text="رقمي 0999 123 456"))
        sent = port.calls[0]["body"]["messages"]
        self.assertEqual(sent[1]["content"], "رقمي [PHONE_1]")
        self.assertNotIn("0999 123 456", json.dumps(port.calls[0]["body"], ensure_ascii=False))
        self.assertEqual(sent[0]["content"], "مطعمنا: 0999123456")  # the store's own prompt is never masked
        self.assertEqual(result.text, "سأتصل على 0999 123 456 غداً")

    async def test_complete__the_flags_shape_the_request_body(self):
        client, port, _ = make([ok(sse(["x"]))])
        await client.complete(call(), LlmFlags(True, True, True))
        body = port.calls[0]["body"]
        self.assertEqual(body["reasoning"], {"enabled": False})
        self.assertEqual(body["provider"], {"sort": "latency", "data_collection": "deny", "allow_fallbacks": True})

    async def test_complete__a_reply_cut_by_the_token_cap_is_ok_but_marked_truncated(self):
        client, _, _ = make([ok(sse(["نص مقطوع"], finish="length"))])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.truncated, result.finish_reason), (True, True, "length"))

    async def test_complete__the_reply_is_trimmed_and_unknown_placeholders_stay_text(self):
        client, _, _ = make([ok(sse(["  \n[PHONE_9] مرحبا \n"]))])
        self.assertEqual((await client.complete(call())).text, "[PHONE_9] مرحبا")

    async def test_complete__generation_id_falls_back_to_the_response_header(self):
        lines = ['data: {"choices":[{"delta":{"content":"x"},"finish_reason":"stop"}]}', "data: [DONE]"]
        client, _, _ = make([dict(ok(lines), generation_id="gen-header")])
        self.assertEqual((await client.complete(call())).generation_id, "gen-header")


class RetryTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete__a_503_is_retried_once_after_a_pause_and_the_second_answer_wins(self):
        client, port, clock = make([http(503, advance=1.0), ok(sse(["تمام"], usage=USAGE))])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.text, result.attempts, len(port.calls)), (True, "تمام", 2, 2))
        self.assertEqual(clock.sleeps, [0.5])

    async def test_complete__the_usage_of_a_failed_attempt_is_added_to_the_good_one(self):
        wasted = sse([], finish="length", thinking="hmm", usage={"prompt_tokens": 100, "completion_tokens": 300, "cost": 0.0003,
                                                                  "completion_tokens_details": {"reasoning_tokens": 300}})
        client, _, _ = make([ok(wasted), ok(sse(["تمام"], usage=USAGE))])
        result = await client.complete(call())
        self.assertEqual((result.usage.prompt_tokens, result.usage.completion_tokens, result.usage.reasoning_tokens), (200, 350, 300))
        self.assertAlmostEqual(result.usage.cost_usd, 0.0005)

    async def test_complete__an_empty_answer_retries_with_the_failed_model_moved_to_the_back(self):
        client, port, _ = make([ok(sse([], model="a/one")), ok(sse(["تمام"], model="b/two"))])
        result = await client.complete(call(models=("a/one", "b/two")))
        self.assertEqual(port.calls[0]["body"]["models"], ["a/one", "b/two"])
        self.assertEqual(port.calls[1]["body"]["models"], ["b/two", "a/one"])
        self.assertEqual((result.ok, result.model), (True, "b/two"))

    async def test_complete__an_error_in_the_middle_of_the_stream_is_a_failure_and_a_retry_can_fix_it(self):
        client, _, _ = make([ok(mid_stream_error(["نصف"], code=502)), ok(sse(["رد كامل"]))])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.text, result.attempts), (True, "رد كامل", 2))

    async def test_complete__a_stream_closed_with_no_end_marker_is_a_failure_never_a_partial_reply(self):
        client, _, _ = make([ok(sse(["نص"], finish=None, done=False)), ok(sse(["نص"], finish=None, done=False))])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.text, result.error, result.http_status, result.attempts), (False, "", E.LLM_UPSTREAM, 200, 2))

    async def test_complete__a_cut_connection_is_retried(self):
        client, _, _ = make([cut(sse(["نص"], done=False)[:6], FAIL_CONNECT), ok(sse(["رد كامل"]))])
        self.assertEqual((await client.complete(call())).text, "رد كامل")

    async def test_complete__refusals_and_bad_requests_are_not_retried(self):
        for status, code in ((401, E.LLM_AUTH), (402, E.LLM_AUTH), (400, E.LLM_UPSTREAM), (403, E.LLM_UPSTREAM), (404, E.LLM_UPSTREAM)):
            client, port, _ = make([http(status, {"error": {"code": status}})])
            result = await client.complete(call())
            self.assertEqual((result.ok, result.error, result.http_status, result.attempts, len(port.calls)), (False, code, status, 1, 1), status)

    async def test_complete__a_400_on_a_chain_retries_without_the_model_the_error_names(self):
        body = {"error": {"code": 400, "message": "nonexistent/model-xyz is not a valid model ID"}}
        client, port, _ = make([http(400, body, advance=0.2), ok(sse(["تمام"]))])
        result = await client.complete(call(models=("nonexistent/model-xyz", MODEL)))
        self.assertEqual(port.calls[0]["body"]["models"], ["nonexistent/model-xyz", MODEL])
        self.assertEqual((port.calls[1]["body"]["model"], "models" in port.calls[1]["body"]), (MODEL, False))
        self.assertEqual((result.ok, result.text, result.attempts, result.model), (True, "تمام", 2, MODEL))

    async def test_complete__a_400_naming_a_later_model_keeps_the_first_and_drops_the_named_one(self):
        body = {"error": {"code": 400, "message": "bad/model is not a valid model ID"}}
        client, port, _ = make([http(400, body), ok(sse(["تمام"]))])
        result = await client.complete(call(models=(MODEL, "bad/model", "other/model")))
        self.assertEqual(port.calls[1]["body"]["models"], [MODEL, "other/model"])
        self.assertTrue(result.ok)

    async def test_complete__a_400_that_names_no_model_retries_without_the_first(self):
        client, port, _ = make([http(400, {"error": {"message": "Invalid request"}}), ok(sse(["تمام"]))])
        result = await client.complete(call(models=("a/one", MODEL)))
        self.assertEqual((port.calls[1]["body"]["model"], result.ok), (MODEL, True))

    async def test_complete__a_second_400_ends_the_call_with_the_last_error(self):
        client, port, _ = make([http(400), http(400)])
        result = await client.complete(call(models=("a/one", "b/two", MODEL)))
        self.assertEqual((result.ok, result.error, result.http_status, result.attempts), (False, E.LLM_UPSTREAM, 400, 2))
        self.assertEqual(port.calls[1]["body"]["models"], ["b/two", MODEL])

    async def test_complete__a_credit_error_inside_the_stream_is_not_retried(self):
        client, port, _ = make([ok(mid_stream_error(code=402))])
        result = await client.complete(call())
        self.assertEqual((result.error, len(port.calls)), (E.LLM_AUTH, 1))

    async def test_complete__two_failures_end_with_the_last_error_and_no_text(self):
        client, port, _ = make([http(503), http(502)])
        result = await client.complete(call())
        self.assertEqual((result.ok, result.text, result.error, result.http_status, result.attempts), (False, "", E.LLM_UPSTREAM, 502, 2))
        self.assertLessEqual(len(port.calls), MAX_ATTEMPTS)

    async def test_complete__the_request_count_never_exceeds_the_attempt_cap(self):
        client, port, _ = make([http(503)] * 6)
        await client.complete(call())
        self.assertEqual(len(port.calls), MAX_ATTEMPTS)


class DeadlineTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete__the_first_attempt_gets_60_percent_and_the_second_what_is_left(self):
        client, port, _ = make([down(FAIL_TIMEOUT, advance=12.0), down(FAIL_TIMEOUT, advance=7.5)])
        result = await client.complete(call())
        self.assertAlmostEqual(port.calls[0]["timeout"], 12.0)
        self.assertAlmostEqual(port.calls[1]["timeout"], 7.5)
        self.assertEqual((result.error, result.attempts, result.latency_ms), (E.LLM_TIMEOUT, 2, 20000))

    async def test_complete__no_second_attempt_starts_with_less_than_five_seconds_left(self):
        client, port, clock = make([http(503, advance=16.0)])
        result = await client.complete(call())
        self.assertEqual((result.attempts, len(port.calls), clock.sleeps), (1, 1, []))

    async def test_complete__a_deadline_that_passed_in_the_first_attempt_is_a_timeout_without_a_retry(self):
        client, port, _ = make([down(FAIL_TIMEOUT, advance=20.0)])
        result = await client.complete(call())
        self.assertEqual((result.error, result.attempts, len(port.calls)), (E.LLM_TIMEOUT, 1, 1))

    async def test_complete__the_deadline_defaults_and_is_clamped(self):
        for asked, first_attempt in ((None, 12.0), (100, 15.0), (0.2, 0.6), (0, 12.0), ("x", 12.0), (True, 12.0)):
            client, port, _ = make([ok(sse(["x"]))])
            await client.complete(call(deadline_s=asked))
            self.assertAlmostEqual(port.calls[0]["timeout"], first_attempt, msg=repr(asked))

    async def test_complete__latency_counts_every_attempt_and_the_pause_between_them(self):
        client, _, _ = make([http(503, advance=1.0), ok(sse(["x"]), advance=2.0)])
        self.assertEqual((await client.complete(call())).latency_ms, 3500)


class InvalidCallTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete__a_call_that_cannot_be_sent_makes_no_request(self):
        cases = [({"api_key": ""}, E.CONFIG_MISSING), ({"models": ("bad",)}, E.CONFIG_INVALID), ({"user_text": " "}, E.INTERNAL_BUG)]
        for changes, code in cases:
            client, port, _ = make([])
            result = await client.complete(call(**changes))
            self.assertEqual((result.ok, result.error, result.text, result.attempts, port.calls), (False, code, "", 0, []), changes)


class RunOnceTest(unittest.IsolatedAsyncioTestCase):
    async def test_run_once__reading_stops_at_done_and_the_connection_is_closed_early(self):
        lines = sse(["a"], usage=USAGE) + ["data: junk after the end"]
        clock = FakeClock()
        port = FakeStreamPort([ok(lines, advance=1.5)], StreamEnd, clock)
        run = await run_once(port, clock, OPENROUTER_URL, {}, {}, 10.0)
        self.assertTrue(run.end.stopped)
        self.assertEqual(run.end.lines, lines.index("data: [DONE]") + 1)  # nothing after the marker was read
        self.assertEqual((run.verdict.ok, run.elapsed_ms, run.first_token_ms), (True, 1500, 1500))


if __name__ == "__main__":
    unittest.main()
