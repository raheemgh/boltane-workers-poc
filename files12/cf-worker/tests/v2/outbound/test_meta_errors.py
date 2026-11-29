"""test_meta_errors - Meta reply classification: every documented code, the fallbacks, and odd bodies that must not raise.

Level:   L1
Stage:   V2-03A
"""

import ast
import inspect
import json
import unittest
from pathlib import Path

from app.v2.core.errors import ErrorCode, spec_for
from app.v2.outbound import meta_errors
from app.v2.outbound.meta_errors import (
    AUTH_CODES, BSUID_CODES, CLASS_BY_CODE, OPTOUT_CODES, PAYMENT_CODES, PERMANENT_CODES, TEMPORARY_CODES,
    UNSUPPORTED_CODES, WINDOW_CODES, classify_reply, error_object, meta_code, meta_subcode, retry_is_safe,
)

CARD_CODES = {190, 131047, 131030, 100, 131026, 130429, 131056, 131000, 131042, 131050, 131051, 131062}
STATUSES = (400, 401, 403, 404, 429, 500, 503)


def fixtures():
    path = Path(__file__).resolve().parents[1] / "fixtures" / "meta" / "send_replies.json"
    return json.loads(path.read_text(encoding="utf-8"))


def error_body(code, **extra):
    """An error body in the documented shape (message, type, code, error_data, error_subcode, fbtrace_id)."""
    error = {"message": f"(#{code}) test", "type": "OAuthException", "code": code,
             "error_data": {"messaging_product": "whatsapp", "details": "test"}, "error_subcode": 1, "fbtrace_id": "T"}
    error.update(extra)
    return {"error": error}


class ClassifyKnownCodesTest(unittest.TestCase):
    def test_meta_errors__every_fixture_code_gets_its_class(self):
        for item in fixtures()["errors"]:
            got = classify_reply(item["status"], error_body(item["code"]))
            self.assertIs(got, ErrorCode(item["class"]), item["code"])

    def test_meta_errors__a_known_code_classifies_the_same_whatever_the_status(self):
        for item in fixtures()["errors"]:
            for status in STATUSES:
                got = classify_reply(status, error_body(item["code"]))
                self.assertIs(got, ErrorCode(item["class"]), (item["code"], status))

    def test_meta_errors__the_codes_named_by_the_card_are_all_in_the_fixtures_and_the_table(self):
        from_card = {item["code"] for item in fixtures()["errors"] if item["origin"] == "card"}
        self.assertEqual(from_card, CARD_CODES)
        self.assertTrue(CARD_CODES <= set(CLASS_BY_CODE))

    def test_meta_errors__the_documented_rate_limit_example_is_temporary(self):
        example = fixtures()["rate_limit_example"]
        self.assertIs(classify_reply(example["status"], example["body"]), ErrorCode.META_TEMPORARY)
        self.assertEqual(meta_code(example["body"]), 130429)
        self.assertEqual(meta_subcode(example["body"]), 2494055)

    def test_meta_errors__the_class_sets_do_not_overlap(self):
        sets = (AUTH_CODES, WINDOW_CODES, PERMANENT_CODES, TEMPORARY_CODES, PAYMENT_CODES, OPTOUT_CODES,
                UNSUPPORTED_CODES, BSUID_CODES)
        self.assertEqual(sum(len(codes) for codes in sets), len(CLASS_BY_CODE))

    def test_meta_errors__the_auth_range_has_exact_edges(self):
        self.assertIs(classify_reply(400, error_body(200)), ErrorCode.META_AUTH)
        self.assertIs(classify_reply(400, error_body(299)), ErrorCode.META_AUTH)
        self.assertIs(classify_reply(400, error_body(199)), ErrorCode.META_PERMANENT)
        self.assertIs(classify_reply(400, error_body(300)), ErrorCode.META_PERMANENT)

    def test_meta_errors__only_temporary_failures_are_retryable_in_the_taxonomy(self):
        retryable = {c for c in set(CLASS_BY_CODE.values()) if spec_for(c).retryable}
        self.assertEqual(retryable, {ErrorCode.META_TEMPORARY})

    def test_meta_errors__a_code_may_arrive_as_a_digit_string(self):
        self.assertIs(classify_reply(400, error_body("190")), ErrorCode.META_AUTH)
        self.assertEqual(meta_code(error_body("131047")), 131047)


class ClassifyFallbackTest(unittest.TestCase):
    def test_meta_errors__an_unknown_code_follows_the_http_status(self):
        expected = {400: "META_PERMANENT", 401: "META_AUTH", 403: "META_PERMANENT", 404: "META_PERMANENT",
                    408: "META_TEMPORARY", 429: "META_TEMPORARY", 500: "META_TEMPORARY", 502: "META_TEMPORARY",
                    503: "META_TEMPORARY", 499: "META_PERMANENT"}
        for status, name in expected.items():
            self.assertIs(classify_reply(status, error_body(999999)), ErrorCode(name), status)

    def test_meta_errors__a_reply_with_no_json_follows_the_http_status(self):
        for status, name in ((502, "META_TEMPORARY"), (429, "META_TEMPORARY"), (401, "META_AUTH"), (400, "META_PERMANENT")):
            self.assertIs(classify_reply(status, None), ErrorCode(name), status)

    def test_meta_errors__is_transient_makes_an_unknown_code_temporary(self):
        self.assertIs(classify_reply(400, error_body(999999, is_transient=True)), ErrorCode.META_TEMPORARY)
        for junk in (False, "true", 1, None):
            self.assertIs(classify_reply(400, error_body(999999, is_transient=junk)), ErrorCode.META_PERMANENT, junk)

    def test_meta_errors__a_known_code_beats_the_status_and_is_transient(self):
        self.assertIs(classify_reply(500, error_body(100)), ErrorCode.META_PERMANENT)
        self.assertIs(classify_reply(400, error_body(131047, is_transient=True)), ErrorCode.META_WINDOW_CLOSED)
        self.assertIs(classify_reply(401, error_body(131000)), ErrorCode.META_TEMPORARY)

    def test_meta_errors__an_error_object_inside_a_2xx_is_still_an_error(self):
        self.assertIs(classify_reply(200, error_body(131047)), ErrorCode.META_WINDOW_CLOSED)
        self.assertIs(classify_reply(200, error_body(999999)), ErrorCode.META_PERMANENT)

    def test_meta_errors__no_answer_at_all_is_temporary_whatever_else_is_given(self):
        for failure in ("connect", "timeout", "network"):
            self.assertIs(classify_reply(0, None, failure), ErrorCode.META_TEMPORARY, failure)
            self.assertIs(classify_reply(200, error_body(190), failure), ErrorCode.META_TEMPORARY, failure)


class ClassifySuccessTest(unittest.TestCase):
    def test_meta_errors__the_documented_success_shapes_are_not_errors(self):
        for name, item in fixtures()["success"].items():
            self.assertIsNone(classify_reply(item["status"], item["body"]), name)

    def test_meta_errors__any_2xx_without_an_error_object_is_a_success(self):
        for status in (200, 201, 202, 204, 299):
            self.assertIsNone(classify_reply(status, None), status)
            self.assertIsNone(classify_reply(status, {"success": True}), status)

    def test_meta_errors__a_3xx_or_4xx_without_an_error_object_is_never_a_success(self):
        for status in (199, 300, 301, 400, 404):
            self.assertIsNotNone(classify_reply(status, {"success": True}), status)


class OddBodiesTest(unittest.TestCase):
    def test_meta_errors__odd_bodies_never_raise(self):
        bodies = (None, [], "text", 5, True, {}, {"error": "x"}, {"error": []}, {"error": None},
                  {"error": {"code": "abc"}}, {"error": {"code": True}}, {"error": {"code": 1.5}},
                  {"error": {"code": 10 ** 30}}, {"error": {"error_subcode": "x"}})
        for body in bodies:
            for status in (0, 200, 400, 500):
                got = classify_reply(status, body)
                self.assertTrue(got is None or isinstance(got, ErrorCode), (body, status))

    def test_meta_errors__a_bad_code_is_ignored_and_the_status_decides(self):
        self.assertIs(classify_reply(500, {"error": {"code": "abc"}}), ErrorCode.META_TEMPORARY)
        self.assertIs(classify_reply(400, {"error": {"code": True}}), ErrorCode.META_PERMANENT)

    def test_meta_errors__error_object_is_empty_unless_it_is_a_dict(self):
        self.assertEqual(error_object({"error": {"code": 1}}), {"code": 1})
        for body in (None, [], {"error": "x"}, {"error": [1]}):
            self.assertEqual(error_object(body), {})

    def test_meta_errors__code_and_subcode_read_safely(self):
        self.assertEqual((meta_code(error_body(190)), meta_subcode(error_body(190))), (190, 1))
        self.assertEqual((meta_code(None), meta_subcode("x")), (None, None))
        self.assertIsNone(meta_code({"error": {"code": True}}))


class RetrySafetyTest(unittest.TestCase):
    def test_meta_errors__a_retry_is_safe_only_when_no_second_copy_can_appear(self):
        self.assertTrue(retry_is_safe(None))  # Meta answered, so it refused the message
        self.assertTrue(retry_is_safe("connect"))  # the request never left
        self.assertFalse(retry_is_safe("timeout"))
        self.assertFalse(retry_is_safe("network"))
        self.assertFalse(retry_is_safe("anything-new"))

    def test_meta_errors__the_module_imports_nothing_that_could_do_io(self):
        modules = {n.module for n in ast.walk(ast.parse(inspect.getsource(meta_errors))) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(modules, {"app.v2.core.errors", "app.v2.core.safe", "app.v2.ports.http"})


if __name__ == "__main__":
    unittest.main()
