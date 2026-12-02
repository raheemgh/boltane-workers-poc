"""test_outcome - L1 tests for judging one attempt: usable reply or one error code, retry rule, model rotation.

Level:   L1
Stage:   V2-03B
"""

import unittest

from app.v2.core.errors import ErrorCode
from app.v2.llm.outcome import Verdict, code_for_status, error_message, judge, next_models, without_bad_models, worth_retry
from app.v2.llm.stream_parser import ParsedStream, StreamError
from app.v2.ports.http_stream import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT, StreamEnd

GOOD = ParsedStream(text="مرحبا", finish_reason="stop", done=True)
E = ErrorCode


def judged(end=None, **parsed):
    return judge(end or StreamEnd(status=200), ParsedStream(**parsed))


class JudgeTest(unittest.TestCase):
    def test_judge__a_finished_reply_is_ok(self):
        verdict = judge(StreamEnd(status=200), GOOD)
        self.assertEqual((verdict.ok, verdict.error, verdict.truncated, verdict.status), (True, None, False, 200))

    def test_judge__finish_length_is_ok_but_truncated(self):
        verdict = judged(text="نص مقطوع", finish_reason="length", done=True)
        self.assertEqual((verdict.ok, verdict.truncated), (True, True))

    def test_judge__content_filter_is_truncated_too(self):
        self.assertTrue(judged(text="x", finish_reason="content_filter", done=True).truncated)

    def test_judge__a_reply_with_no_done_marker_but_a_finish_reason_is_ok(self):
        self.assertTrue(judged(text="x", finish_reason="stop", done=False).ok)

    def test_judge__a_reply_with_done_but_no_finish_reason_is_ok(self):
        self.assertTrue(judged(text="x", finish_reason=None, done=True).ok)

    def test_judge__text_with_no_end_marker_at_all_is_cut_off_silently(self):
        verdict = judged(text="نص ناقص")
        self.assertEqual((verdict.ok, verdict.error), (False, E.LLM_UPSTREAM))

    def test_judge__no_text_is_empty_even_with_a_finish_reason(self):
        for text in ("", "  \n"):
            self.assertEqual(judged(text=text, finish_reason="stop", done=True).error, E.LLM_EMPTY)

    def test_judge__thinking_that_used_the_whole_cap_is_empty(self):
        verdict = judged(text="", finish_reason="length", saw_reasoning=True, done=True)
        self.assertEqual((verdict.ok, verdict.error), (False, E.LLM_EMPTY))

    def test_judge__an_error_inside_the_stream_fails_even_when_text_came_first(self):
        verdict = judged(text="نص جزئي", error=StreamError(502), finish_reason="error")
        self.assertEqual((verdict.ok, verdict.error, verdict.status), (False, E.LLM_UPSTREAM, 502))

    def test_judge__an_error_inside_the_stream_with_no_code_counts_as_a_200_failure(self):
        verdict = judged(error=StreamError(None))
        self.assertEqual((verdict.error, verdict.status), (E.LLM_UPSTREAM, 200))

    def test_judge__a_credit_error_inside_the_stream_is_an_auth_error(self):
        self.assertEqual(judged(error=StreamError(402)).error, E.LLM_AUTH)

    def test_judge__finish_reason_error_without_an_error_object_fails(self):
        self.assertEqual(judged(text="x", finish_reason="error", done=True).error, E.LLM_UPSTREAM)

    def test_judge__a_connection_cut_after_some_text_is_not_a_reply(self):
        end = StreamEnd(status=200, failure=FAIL_NETWORK, lines=3)
        self.assertEqual(judge(end, ParsedStream(text="نص", finish_reason=None)).error, E.LLM_UPSTREAM)

    def test_judge__the_deadline_passing_mid_stream_is_a_timeout(self):
        end = StreamEnd(status=200, failure=FAIL_TIMEOUT, lines=3)
        self.assertEqual(judge(end, ParsedStream(text="نص")).error, E.LLM_TIMEOUT)

    def test_judge__a_failure_after_done_is_ignored_because_everything_had_arrived(self):
        self.assertTrue(judge(StreamEnd(status=200, failure=FAIL_NETWORK), GOOD).ok)

    def test_judge__no_answer_at_all(self):
        cases = [(FAIL_TIMEOUT, E.LLM_TIMEOUT), (FAIL_CONNECT, E.LLM_UPSTREAM), (FAIL_NETWORK, E.LLM_UPSTREAM), (None, E.LLM_UPSTREAM)]
        for failure, code in cases:
            verdict = judge(StreamEnd(status=0, failure=failure), ParsedStream())
            self.assertEqual((verdict.error, verdict.status), (code, None), failure)

    def test_judge__http_status_decides_the_code(self):
        table = {401: E.LLM_AUTH, 402: E.LLM_AUTH, 408: E.LLM_TIMEOUT, 429: E.LLM_UPSTREAM, 500: E.LLM_UPSTREAM,
                 502: E.LLM_UPSTREAM, 503: E.LLM_UPSTREAM, 400: E.LLM_UPSTREAM, 403: E.LLM_UPSTREAM, 404: E.LLM_UPSTREAM}
        for status, code in table.items():
            verdict = judge(StreamEnd(status=status, body={"error": {}}), ParsedStream())
            self.assertEqual((verdict.error, verdict.status), (code, status), status)
        self.assertEqual(code_for_status(None), E.LLM_UPSTREAM)


class RetryTest(unittest.TestCase):
    def test_worth_retry__a_good_reply_never(self):
        self.assertFalse(worth_retry(Verdict(True, status=200)))

    def test_worth_retry__transient_failures_yes(self):
        yes = [Verdict(False, E.LLM_EMPTY, status=200), Verdict(False, E.LLM_TIMEOUT, status=200),
               Verdict(False, E.LLM_TIMEOUT, status=None), Verdict(False, E.LLM_UPSTREAM, status=None),
               Verdict(False, E.LLM_UPSTREAM, status=200)]
        yes += [Verdict(False, E.LLM_UPSTREAM, status=s) for s in (408, 429, 500, 502, 503, 504, 524, 529)]
        for verdict in yes:
            self.assertTrue(worth_retry(verdict), verdict)

    def test_worth_retry__refusals_and_bad_requests_no(self):
        no = [Verdict(False, E.LLM_AUTH, status=401), Verdict(False, E.LLM_AUTH, status=402)]
        no += [Verdict(False, E.LLM_UPSTREAM, status=s) for s in (400, 403, 404, 413, 422)]
        no += [Verdict(False, E.CONFIG_INVALID), Verdict(False, E.INTERNAL_BUG)]
        for verdict in no:
            self.assertFalse(worth_retry(verdict), verdict)

    def test_worth_retry__a_400_is_worth_one_more_try_only_on_a_chain(self):
        bad = Verdict(False, E.LLM_UPSTREAM, status=400)
        self.assertTrue(worth_retry(bad, ("a/one", "b/two")))
        self.assertFalse(worth_retry(bad, ("a/one",)))
        self.assertFalse(worth_retry(bad))


class RotationTest(unittest.TestCase):
    CHAIN = ("a/one", "b/two", "c/three")

    def test_next_models__the_model_that_gave_an_empty_answer_goes_last(self):
        self.assertEqual(next_models(self.CHAIN, Verdict(False, E.LLM_EMPTY, status=200), "a/one"), ("b/two", "c/three", "a/one"))

    def test_next_models__a_mid_stream_failure_rotates_too(self):
        self.assertEqual(next_models(self.CHAIN, Verdict(False, E.LLM_UPSTREAM, status=200), "b/two"), ("a/one", "c/three", "b/two"))

    def test_next_models__an_http_error_does_not_rotate(self):
        self.assertEqual(next_models(self.CHAIN, Verdict(False, E.LLM_UPSTREAM, status=503), "a/one"), self.CHAIN)

    def test_next_models__one_model_or_an_unknown_model_changes_nothing(self):
        verdict = Verdict(False, E.LLM_EMPTY, status=200)
        self.assertEqual(next_models(("a/one",), verdict, "a/one"), ("a/one",))
        self.assertEqual(next_models(self.CHAIN, verdict, None), self.CHAIN)
        self.assertEqual(next_models(self.CHAIN, verdict, "z/zzz"), self.CHAIN)

    def test_next_models__a_400_leaves_out_the_model_the_message_names(self):
        body = {"error": {"code": 400, "message": "b/two is not a valid model ID"}}
        self.assertEqual(next_models(self.CHAIN, Verdict(False, E.LLM_UPSTREAM, status=400), None, body), ("a/one", "c/three"))

    def test_next_models__a_400_that_names_nobody_leaves_out_the_first(self):
        verdict = Verdict(False, E.LLM_UPSTREAM, status=400)
        for body in (None, "x", {"error": "x"}, {"error": {"message": 5}}, {"error": {"message": "Invalid request"}}):
            self.assertEqual(next_models(self.CHAIN, verdict, None, body), ("b/two", "c/three"), body)

    def test_next_models__a_400_on_one_model_changes_nothing(self):
        self.assertEqual(next_models(("a/one",), Verdict(False, E.LLM_UPSTREAM, status=400), None, None), ("a/one",))

    def test_without_bad_models__never_leaves_the_chain_empty(self):
        body = {"error": {"message": "a/one and b/two and c/three are all invalid"}}
        self.assertEqual(without_bad_models(self.CHAIN, body), ("c/three",))

    def test_without_bad_models__a_name_inside_a_longer_name_is_not_named(self):
        body = {"error": {"message": "a/one-pro is not a valid model ID"}}
        self.assertEqual(without_bad_models(("a/one", "a/one-pro"), body), ("a/one",))

    def test_error_message__only_a_text_message_counts(self):
        self.assertEqual(error_message({"error": {"message": "boom"}}), "boom")
        for body in (None, "x", [], {"error": 5}, {"error": {"message": 5}}):
            self.assertEqual(error_message(body), "")


if __name__ == "__main__":
    unittest.main()
