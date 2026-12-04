"""test_non_text - tests for response/non_text.py: answer, acknowledge or ignore each message type.

Level: L1
Stage: V2-04A
"""

import unittest

from app.v2.core import events
from app.v2.response.messages import KEY_NON_TEXT_ACK, MESSAGES
from app.v2.response.non_text import (
    ACKNOWLEDGED_TYPES,
    ACTION_ACK,
    ACTION_ANSWER,
    ACTION_IGNORE,
    ANSWERED_TYPES,
    IGNORED_TYPES,
    NonTextPolicy,
    policy_for,
)


class Partition(unittest.TestCase):
    def test_policy_for__every_message_type_is_decided_exactly_once(self):
        groups = (ANSWERED_TYPES, IGNORED_TYPES, ACKNOWLEDGED_TYPES)
        self.assertEqual(set().union(*groups), set(events.MESSAGE_TYPES))
        self.assertEqual(sum(len(group) for group in groups), len(events.MESSAGE_TYPES))


class Policies(unittest.TestCase):
    def test_policy_for__text_like_types_are_answered(self):
        for kind in (events.TYPE_TEXT, events.TYPE_INTERACTIVE, events.TYPE_BUTTON, events.TYPE_LOCATION):
            self.assertEqual(policy_for(kind), NonTextPolicy(ACTION_ANSWER), kind)

    def test_policy_for__reactions_stickers_and_system_news_get_no_reply(self):
        for kind in (events.TYPE_REACTION, events.TYPE_STICKER, events.TYPE_SYSTEM, events.TYPE_WELCOME):
            self.assertEqual(policy_for(kind), NonTextPolicy(ACTION_IGNORE), kind)

    def test_policy_for__media_and_other_types_get_the_one_fixed_message(self):
        for kind in (events.TYPE_IMAGE, events.TYPE_AUDIO, events.TYPE_VIDEO, events.TYPE_DOCUMENT,
                     events.TYPE_CONTACTS, events.TYPE_ORDER, events.TYPE_UNSUPPORTED):
            self.assertEqual(policy_for(kind), NonTextPolicy(ACTION_ACK, KEY_NON_TEXT_ACK), kind)

    def test_policy_for__the_ack_key_is_a_real_message(self):
        self.assertIn(policy_for(events.TYPE_IMAGE).message_key, MESSAGES)

    def test_policy_for__only_an_ack_names_a_message(self):
        for kind in events.MESSAGE_TYPES:
            policy = policy_for(kind)
            self.assertEqual(policy.message_key is not None, policy.action == ACTION_ACK, kind)

    def test_policy_for__an_unknown_type_is_acknowledged(self):
        for kind in ("future_type", "", "TEXT", None, 5, [], {}):
            self.assertEqual(policy_for(kind), NonTextPolicy(ACTION_ACK, KEY_NON_TEXT_ACK), kind)


if __name__ == "__main__":
    unittest.main()
