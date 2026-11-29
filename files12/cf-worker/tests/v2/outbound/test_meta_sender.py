"""test_meta_sender - the Meta sender: request shape, refusals, results, retry rules, and the deadline.

Level:   L1
Stage:   V2-03A
"""

import unittest

from app.v2.core.errors import ErrorCode
from app.v2.core.outbound_types import MetaAccount, Recipient
from app.v2.outbound.meta_sender import (
    BACKOFF_SECONDS, GRAPH_API_VERSION, MAX_ATTEMPTS, SEND_BUDGET_SECONDS, SEND_TIMEOUT_SECONDS,
    TYPING_TIMEOUT_SECONDS, MetaSender,
)
from v2_outbound_fakes import FakeClock, FakeHttp, Reply, error_reply, ok_reply

TOKEN = "TOKEN-SECRET-0001"
NUMBER_ID = "123456789012345"
ACCOUNT = MetaAccount(NUMBER_ID, TOKEN)
PHONE = Recipient(phone="96399123456")
BSUID = Recipient(bsuid="US.13491208655302741918")
URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{NUMBER_ID}/messages"
TIMEOUT = Reply(failure="timeout")
CONNECT = Reply(failure="connect")
SERVER_ERROR = error_reply(131000, status=500)


def make(*script, **options):
    clock = FakeClock()
    http = FakeHttp(clock, *script)
    return MetaSender(http, clock, **options), http, clock


class TextRequestTest(unittest.IsolatedAsyncioTestCase):
    async def test_meta_sender__a_text_to_a_phone_is_the_documented_request(self):
        sender, http, _ = make(ok_reply())
        await sender.send_text(ACCOUNT, PHONE, "مرحبا")
        call = http.calls[0]
        self.assertEqual(call["url"], URL)
        self.assertEqual(call["headers"], {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
        self.assertEqual(call["timeout"], SEND_TIMEOUT_SECONDS)
        self.assertEqual(call["body"], {
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": "96399123456",
            "type": "text", "text": {"preview_url": False, "body": "مرحبا"},
        })

    async def test_meta_sender__a_text_to_a_bsuid_uses_recipient_and_leaves_to_out(self):
        sender, http, _ = make(ok_reply())
        await sender.send_text(ACCOUNT, BSUID, "hi")
        body = http.calls[0]["body"]
        self.assertEqual(body["recipient"], "US.13491208655302741918")
        self.assertNotIn("to", body)

    async def test_meta_sender__the_phone_wins_when_both_are_known(self):
        sender, http, _ = make(ok_reply())
        await sender.send_text(ACCOUNT, Recipient(phone="96399123456", bsuid="US.1349"), "hi")
        body = http.calls[0]["body"]
        self.assertEqual(body["to"], "96399123456")
        self.assertNotIn("recipient", body)

    async def test_meta_sender__an_unusable_phone_falls_back_to_the_bsuid(self):
        sender, http, _ = make(ok_reply())
        await sender.send_text(ACCOUNT, Recipient(phone="+96399", bsuid="US.1349"), "hi")
        self.assertEqual(http.calls[0]["body"]["recipient"], "US.1349")

    async def test_meta_sender__the_graph_version_can_be_chosen(self):
        sender, http, _ = make(ok_reply(), version="v23.0")
        await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual(http.calls[0]["url"], f"https://graph.facebook.com/v23.0/{NUMBER_ID}/messages")

    async def test_meta_sender__the_text_loses_nul_characters_and_is_cut_at_the_whatsapp_limit(self):
        sender, http, _ = make(ok_reply(), ok_reply())
        await sender.send_text(ACCOUNT, PHONE, "a\x00b")
        await sender.send_text(ACCOUNT, PHONE, "x" * 5000)
        self.assertEqual(http.calls[0]["body"]["text"]["body"], "ab")
        self.assertEqual(len(http.calls[1]["body"]["text"]["body"]), 4096)


class RefusalTest(unittest.IsolatedAsyncioTestCase):
    async def refused(self, account=ACCOUNT, to=PHONE, text="hi"):
        sender, http, _ = make()
        result = await sender.send_text(account, to, text)
        self.assertEqual(http.calls, [], "a refused send must not make a request")
        self.assertFalse(result.ok)
        self.assertEqual((result.attempts, result.http_status), (0, None))
        return result.error

    async def test_meta_sender__no_usable_recipient_is_a_bug_and_sends_nothing(self):
        for to in (Recipient(), Recipient(phone="12"), Recipient(phone="abc", bsuid="a b"), Recipient(bsuid="")):
            self.assertIs(await self.refused(to=to), ErrorCode.INTERNAL_BUG)

    async def test_meta_sender__an_empty_or_blank_or_non_text_message_is_a_bug_and_sends_nothing(self):
        for text in ("", "   \n", None, 5, "\x00"):
            self.assertIs(await self.refused(text=text), ErrorCode.INTERNAL_BUG, repr(text))

    async def test_meta_sender__a_missing_token_or_number_id_is_config_missing(self):
        for account in (MetaAccount(NUMBER_ID, ""), MetaAccount(NUMBER_ID, None), MetaAccount("", TOKEN),
                        MetaAccount(None, TOKEN)):
            self.assertIs(await self.refused(account=account), ErrorCode.CONFIG_MISSING)

    async def test_meta_sender__a_malformed_token_or_number_id_is_config_invalid(self):
        for account in (MetaAccount(NUMBER_ID, "has space"), MetaAccount(NUMBER_ID, "line\nbreak-token"),
                        MetaAccount("12/../x", TOKEN), MetaAccount("12ab34", TOKEN), MetaAccount(NUMBER_ID, "abc")):
            self.assertIs(await self.refused(account=account), ErrorCode.CONFIG_INVALID, account.phone_number_id)


class ResultTest(unittest.IsolatedAsyncioTestCase):
    async def test_meta_sender__an_accepted_text_returns_the_message_id_and_the_counters(self):
        sender, _, _ = make((ok_reply("wamid.ABC123"), 1.25))
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertEqual((result.message_id, result.http_status), ("wamid.ABC123", 200))
        self.assertEqual((result.attempts, result.elapsed_ms), (1, 1250))

    async def test_meta_sender__a_reply_to_a_bsuid_without_wa_id_is_still_a_success(self):
        reply = Reply(200, {"messaging_product": "whatsapp", "contacts": [{"input": "US.1349", "user_id": "US.1349"}],
                            "messages": [{"id": "wamid.B1"}]})
        sender, _, _ = make(reply)
        result = await sender.send_text(ACCOUNT, BSUID, "hi")
        self.assertEqual((result.ok, result.message_id), (True, "wamid.B1"))

    async def test_meta_sender__a_2xx_without_a_message_list_is_ok_with_no_id(self):
        for body in ({"success": True}, None, {"messages": []}, {"messages": ["x"]}, {"messages": [{"id": 5}]}):
            sender, _, _ = make(Reply(200, body))
            result = await sender.send_text(ACCOUNT, PHONE, "hi")
            self.assertEqual((result.ok, result.message_id), (True, None), body)

    async def test_meta_sender__a_refusal_keeps_meta_code_subcode_and_status(self):
        sender, _, _ = make(error_reply(131047, error_subcode=2494073))
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.ok, result.error), (False, ErrorCode.META_WINDOW_CLOSED))
        self.assertEqual((result.meta_code, result.meta_subcode, result.http_status), (131047, 2494073, 400))
        self.assertIsNone(result.message_id)

    async def test_meta_sender__each_class_comes_through_and_none_but_temporary_is_retried(self):
        cases = ((190, "META_AUTH"), (131047, "META_WINDOW_CLOSED"), (100, "META_PERMANENT"),
                 (131042, "META_PAYMENT"), (131050, "META_OPTOUT"), (131051, "META_UNSUPPORTED"),
                 (131062, "META_BSUID"))
        for code, name in cases:
            sender, http, _ = make(error_reply(code))
            result = await sender.send_text(ACCOUNT, PHONE, "hi")
            self.assertIs(result.error, ErrorCode(name), code)
            self.assertEqual((result.attempts, len(http.calls)), (1, 1), code)

    async def test_meta_sender__the_result_never_holds_the_token_or_the_text(self):
        sender, _, _ = make(ok_reply(), error_reply(190))
        for text in ("my secret order 42", "another private text"):
            result = await sender.send_text(ACCOUNT, PHONE, text)
            shown = repr(result)
            self.assertNotIn(TOKEN, shown)
            self.assertNotIn(text, shown)


class MarkReadTypingTest(unittest.IsolatedAsyncioTestCase):
    async def test_meta_sender__mark_read_and_typing_is_one_request_with_the_documented_body(self):
        sender, http, _ = make(Reply(200, {"success": True}))
        result = await sender.mark_read_typing(ACCOUNT, "wamid.IN1")
        self.assertTrue(result.ok)
        self.assertEqual(len(http.calls), 1)
        self.assertEqual(http.calls[0]["url"], URL)
        self.assertEqual(http.calls[0]["timeout"], TYPING_TIMEOUT_SECONDS)
        self.assertEqual(http.calls[0]["body"], {
            "messaging_product": "whatsapp", "status": "read", "message_id": "wamid.IN1",
            "typing_indicator": {"type": "text"},
        })

    async def test_meta_sender__the_typing_indicator_is_never_retried(self):
        sender, http, clock = make(SERVER_ERROR, ok_reply())
        result = await sender.mark_read_typing(ACCOUNT, "wamid.IN1")
        self.assertIs(result.error, ErrorCode.META_TEMPORARY)
        self.assertEqual((result.attempts, len(http.calls), clock.slept), (1, 1, []))

    async def test_meta_sender__a_token_problem_shows_up_on_the_typing_call_too(self):
        sender, _, _ = make(error_reply(190))
        result = await sender.mark_read_typing(ACCOUNT, "wamid.IN1")
        self.assertIs(result.error, ErrorCode.META_AUTH)

    async def test_meta_sender__a_bad_message_id_or_account_sends_nothing(self):
        for account, message_id, error in ((ACCOUNT, "", ErrorCode.INTERNAL_BUG), (ACCOUNT, None, ErrorCode.INTERNAL_BUG),
                                           (ACCOUNT, "has space", ErrorCode.INTERNAL_BUG),
                                           (MetaAccount(NUMBER_ID, ""), "wamid.IN1", ErrorCode.CONFIG_MISSING)):
            sender, http, _ = make()
            result = await sender.mark_read_typing(account, message_id)
            self.assertEqual((result.error, http.calls), (error, []), message_id)


class RetryTest(unittest.IsolatedAsyncioTestCase):
    async def test_meta_sender__a_server_error_then_success_is_one_retry_after_the_backoff(self):
        sender, http, clock = make(SERVER_ERROR, ok_reply("wamid.R2"))
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.ok, result.message_id, result.attempts), (True, "wamid.R2", 2))
        self.assertEqual(clock.slept, [BACKOFF_SECONDS])
        self.assertEqual(http.calls[0]["body"], http.calls[1]["body"])

    async def test_meta_sender__two_temporary_failures_end_as_temporary_with_two_attempts(self):
        sender, http, _ = make(SERVER_ERROR, error_reply(130429))
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.ok, result.error, result.attempts), (False, ErrorCode.META_TEMPORARY, 2))
        self.assertEqual((result.meta_code, len(http.calls)), (130429, 2))

    async def test_meta_sender__refusals_that_a_retry_cannot_fix_are_not_retried(self):
        for code in (190, 131047, 100, 131042, 131050, 131051, 131062, 999999):
            sender, http, _ = make(error_reply(code), ok_reply())
            result = await sender.send_text(ACCOUNT, PHONE, "hi")
            self.assertFalse(result.ok)
            self.assertEqual(len(http.calls), 1, code)

    async def test_meta_sender__a_connection_that_never_opened_is_retried(self):
        sender, http, _ = make(CONNECT, ok_reply())
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.ok, result.attempts, len(http.calls)), (True, 2, 2))

    async def test_meta_sender__a_timeout_or_network_error_is_not_retried_so_no_double_reply(self):
        for failure in (TIMEOUT, Reply(failure="network")):
            sender, http, _ = make(failure, ok_reply())
            result = await sender.send_text(ACCOUNT, PHONE, "hi")
            self.assertEqual((result.ok, result.error, result.attempts), (False, ErrorCode.META_TEMPORARY, 1))
            self.assertEqual((len(http.calls), result.http_status), (1, None))

    async def test_meta_sender__retry_unsure_also_retries_after_a_timeout(self):
        sender, http, _ = make(TIMEOUT, ok_reply(), retry_unsure=True)
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.ok, result.attempts, len(http.calls)), (True, 2, 2))

    async def test_meta_sender__the_pause_doubles_and_the_attempts_are_capped_at_three(self):
        sender, http, clock = make(SERVER_ERROR, SERVER_ERROR, SERVER_ERROR, SERVER_ERROR, max_attempts=9)
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.attempts, len(http.calls), MAX_ATTEMPTS), (3, 3, 3))
        self.assertEqual(clock.slept, [0.5, 1.0])

    async def test_meta_sender__zero_or_negative_attempts_still_make_one_request(self):
        for wanted in (0, -4):
            sender, http, _ = make(SERVER_ERROR, ok_reply(), max_attempts=wanted)
            result = await sender.send_text(ACCOUNT, PHONE, "hi")
            self.assertEqual((result.attempts, len(http.calls)), (1, 1))

    async def test_meta_sender__one_attempt_can_be_asked_for(self):
        sender, http, clock = make(SERVER_ERROR, ok_reply(), max_attempts=1)
        await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((len(http.calls), clock.slept), (1, []))


class DeadlineTest(unittest.IsolatedAsyncioTestCase):
    async def test_meta_sender__a_deadline_already_passed_sends_nothing(self):
        for offset in (-5.0, 0.0, 0.5):
            sender, http, clock = make(ok_reply())
            result = await sender.send_text(ACCOUNT, PHONE, "hi", deadline=clock.monotonic() + offset)
            self.assertEqual((result.ok, result.error), (False, ErrorCode.INTERNAL_DEADLINE), offset)
            self.assertEqual((result.attempts, http.calls), (0, []), offset)

    async def test_meta_sender__an_attempt_never_runs_past_the_deadline(self):
        sender, http, clock = make(ok_reply(), ok_reply())
        await sender.send_text(ACCOUNT, PHONE, "hi", deadline=clock.monotonic() + 2.5)
        await sender.send_text(ACCOUNT, PHONE, "hi", deadline=clock.monotonic() + 60.0)
        self.assertEqual([c["timeout"] for c in http.calls], [2.5, SEND_TIMEOUT_SECONDS])

    async def test_meta_sender__no_retry_when_the_time_left_cannot_hold_the_pause_and_an_attempt(self):
        sender, http, clock = make((SERVER_ERROR, 7.0), ok_reply())
        result = await sender.send_text(ACCOUNT, PHONE, "hi", deadline=clock.monotonic() + 8.0)
        self.assertEqual((result.error, result.attempts, len(http.calls), clock.slept), (ErrorCode.META_TEMPORARY, 1, 1, []))

    async def test_meta_sender__a_retry_that_still_fits_is_made(self):
        sender, http, clock = make((SERVER_ERROR, 5.0), ok_reply())
        result = await sender.send_text(ACCOUNT, PHONE, "hi", deadline=clock.monotonic() + 8.0)
        self.assertEqual((result.ok, result.attempts, clock.slept), (True, 2, [BACKOFF_SECONDS]))
        self.assertEqual(http.calls[1]["timeout"], 2.5)  # only 8 - 5 - 0.5 seconds were left

    async def test_meta_sender__without_a_deadline_the_budget_is_fifteen_seconds(self):
        sender, http, _ = make((SERVER_ERROR, 8.0), ok_reply())
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((SEND_BUDGET_SECONDS, result.ok, result.attempts), (15.0, True, 2))
        self.assertEqual(http.calls[1]["timeout"], 6.5)  # 15 - 8 - 0.5 seconds were left for the second attempt

    async def test_meta_sender__elapsed_time_counts_the_calls_and_the_pause(self):
        sender, _, _ = make((SERVER_ERROR, 1.0), (ok_reply(), 1.0))
        result = await sender.send_text(ACCOUNT, PHONE, "hi")
        self.assertEqual((result.attempts, result.elapsed_ms), (2, 2500))

    async def test_meta_sender__the_sender_keeps_no_state_between_calls(self):
        sender, http, _ = make(error_reply(190), ok_reply("wamid.N2"))
        first = await sender.send_text(ACCOUNT, PHONE, "one")
        second = await sender.send_text(ACCOUNT, PHONE, "two")
        self.assertEqual((first.ok, second.ok, second.attempts, second.message_id), (False, True, 1, "wamid.N2"))
        self.assertEqual([c["body"]["text"]["body"] for c in http.calls], ["one", "two"])


if __name__ == "__main__":
    unittest.main()
