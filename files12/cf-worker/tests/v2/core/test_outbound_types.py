"""test_outbound_types - the outbound value types: the token stays out of repr, values are frozen, no free text fields.

Level:   L1
Stage:   V2-03A
"""

import dataclasses
import unittest

from app.v2.core.errors import ErrorCode
from app.v2.core.outbound_types import MetaAccount, Recipient, SendResult

TOKEN = "TOKEN-SECRET-0001"


class OutboundTypesTest(unittest.TestCase):
    def test_outbound_types__the_token_never_shows_in_repr_or_str(self):
        account = MetaAccount("123456789", TOKEN)
        for shown in (repr(account), str(account), repr([account]), repr({"account": account})):
            self.assertNotIn(TOKEN, shown)
        self.assertIn("123456789", repr(account))

    def test_outbound_types__the_values_are_frozen(self):
        for value in (MetaAccount("1", "t"), Recipient(phone="1"), SendResult(ok=True)):
            name = dataclasses.fields(value)[0].name
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(value, name, "changed")

    def test_outbound_types__a_recipient_may_be_empty_and_compares_by_value(self):
        self.assertEqual(Recipient(), Recipient(None, None))
        self.assertNotEqual(Recipient(phone="1"), Recipient(bsuid="1"))

    def test_outbound_types__send_result_defaults_are_plain(self):
        ok = SendResult(ok=True)
        self.assertIsNone(ok.error)
        self.assertEqual((ok.attempts, ok.elapsed_ms), (0, 0))
        failed = SendResult(ok=False, error=ErrorCode.META_AUTH, meta_code=190)
        self.assertIs(failed.error, ErrorCode.META_AUTH)
        self.assertIsNone(failed.message_id)

    def test_outbound_types__send_result_has_no_field_that_could_hold_a_text_or_a_token(self):
        names = {f.name for f in dataclasses.fields(SendResult)}
        expected = {"ok", "error", "message_id", "http_status", "meta_code", "meta_subcode", "attempts", "elapsed_ms"}
        self.assertEqual(names, expected)


if __name__ == "__main__":
    unittest.main()
