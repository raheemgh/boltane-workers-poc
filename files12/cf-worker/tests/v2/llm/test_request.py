"""test_request - L1 tests for the OpenRouter request: flags, model chain, token policy, validation, body, headers.

Level:   L1
Stage:   V2-03B
"""

import itertools
import unittest

from app.v2.core.errors import ErrorCode
from app.v2.core.flags import DEFAULT_SETTINGS, REGISTRY, parse_settings
from app.v2.core.llm_types import LlmCall
from app.v2.llm.request import (
    DEFAULT_MAX_OUTPUT_TOKENS,
    DEFAULT_MODELS,
    MAX_OUTPUT_TOKENS_CEILING,
    LlmFlags,
    build_body,
    build_headers,
    output_cap,
    resolve_llm_flags,
    resolve_models,
    validate_call,
)

MODEL = "deepseek/deepseek-v4-flash"


def call(**changes):
    values = {"api_key": "key", "models": (MODEL,), "system_prompt": "sys", "user_text": "hi"}
    values.update(changes)
    return LlmCall(**values)


class BodyTest(unittest.TestCase):
    def test_build_body__all_flags_off_is_exactly_the_v1_body_shape(self):
        self.assertEqual(build_body(call(), LlmFlags()), {
            "model": MODEL,
            "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}],
            "max_tokens": 300, "stream": True, "stream_options": {"include_usage": True},
        })

    def test_build_body__reasoning_off_sends_enabled_false_and_nothing_else_new(self):
        body = build_body(call(), LlmFlags(reasoning_off=True))
        self.assertEqual(body["reasoning"], {"enabled": False})
        self.assertNotIn("provider", body)

    def test_build_body__sort_latency_sets_provider_sort_with_fallbacks_allowed(self):
        body = build_body(call(), LlmFlags(sort_latency=True))
        self.assertEqual(body["provider"], {"sort": "latency", "allow_fallbacks": True})
        self.assertNotIn("reasoning", body)

    def test_build_body__data_deny_sets_data_collection_deny(self):
        self.assertEqual(build_body(call(), LlmFlags(data_deny=True))["provider"],
                         {"data_collection": "deny", "allow_fallbacks": True})

    def test_build_body__the_three_flags_share_one_provider_object(self):
        body = build_body(call(), LlmFlags(True, True, True))
        self.assertEqual(body["provider"], {"sort": "latency", "data_collection": "deny", "allow_fallbacks": True})
        self.assertEqual(body["reasoning"], {"enabled": False})

    def test_build_body__fallbacks_are_never_switched_off_in_any_flag_combination(self):
        for bits in itertools.product((False, True), repeat=3):
            provider = build_body(call(), LlmFlags(*bits)).get("provider")
            self.assertTrue(provider is None or provider["allow_fallbacks"] is True, bits)

    def test_build_body__one_model_uses_model_and_a_chain_uses_models(self):
        self.assertEqual(build_body(call(), LlmFlags())["model"], MODEL)
        body = build_body(call(models=(MODEL, "other/model")), LlmFlags())
        self.assertEqual(body["models"], [MODEL, "other/model"])
        self.assertNotIn("model", body)

    def test_build_body__a_repeated_model_keeps_only_its_first_place(self):
        self.assertEqual(build_body(call(models=("a/b", "c/d", "a/b")), LlmFlags())["models"], ["a/b", "c/d"])

    def test_build_body__the_customer_text_is_sent_as_given_the_caller_masks_it(self):
        body = build_body(call(user_text="[PHONE_1] please"), LlmFlags())
        self.assertEqual(body["messages"][1]["content"], "[PHONE_1] please")


class TokenPolicyTest(unittest.TestCase):
    def test_output_cap__default_ceiling_and_bad_values(self):
        cases = [(None, 300), (50, 50), (1000, 1000), (5000, MAX_OUTPUT_TOKENS_CEILING), (0, 300), (-5, 300),
                 (True, 300), ("900", 300), (12.5, 300)]
        for requested, expected in cases:
            self.assertEqual(output_cap(requested), expected, requested)
        self.assertEqual(DEFAULT_MAX_OUTPUT_TOKENS, 300)

    def test_build_body__max_tokens_is_sent_on_every_call_even_when_nothing_is_asked(self):
        for requested in (None, 0, 120, 99999):
            self.assertIn("max_tokens", build_body(call(max_output_tokens=requested), LlmFlags()))
        self.assertEqual(build_body(call(max_output_tokens=99999), LlmFlags())["max_tokens"], MAX_OUTPUT_TOKENS_CEILING)


class ValidationTest(unittest.TestCase):
    def test_validate_call__a_good_call_passes(self):
        self.assertIsNone(validate_call(call()))
        self.assertIsNone(validate_call(call(models=("~anthropic/claude-sonnet-latest", "nvidia/nemotron-3.5-lightning:free"))))

    def test_validate_call__missing_things_are_config_missing(self):
        for changes in ({"api_key": ""}, {"models": ()}, {"system_prompt": "  "}):
            self.assertEqual(validate_call(call(**changes)), ErrorCode.CONFIG_MISSING, changes)

    def test_validate_call__malformed_things_are_config_invalid(self):
        bad = ({"models": ("no-slash",)}, {"models": ("a/b c",)}, {"models": (MODEL, "")}, {"models": ("a/b\n",)},
               {"api_key": "key\nX-Evil: 1"}, {"api_key": "k" * 600})
        for changes in bad:
            self.assertEqual(validate_call(call(**changes)), ErrorCode.CONFIG_INVALID, changes)

    def test_validate_call__an_empty_customer_text_is_an_internal_bug(self):
        self.assertEqual(validate_call(call(user_text=" \n")), ErrorCode.INTERNAL_BUG)


class FlagsAndModelsTest(unittest.TestCase):
    def test_flags__the_three_are_registered_and_default_false(self):
        for name in ("llm_reasoning_off", "llm_provider_sort_latency", "llm_data_collection_deny"):
            self.assertIs(REGISTRY[name].default, False)

    def test_resolve_llm_flags__nothing_set_means_all_off(self):
        self.assertEqual(resolve_llm_flags(DEFAULT_SETTINGS), LlmFlags())

    def test_resolve_llm_flags__the_global_list_turns_flags_on(self):
        settings = parse_settings("llm_reasoning_off, llm_data_collection_deny", None)
        self.assertEqual(resolve_llm_flags(settings), LlmFlags(reasoning_off=True, data_deny=True))

    def test_resolve_llm_flags__a_store_can_turn_one_on_or_off_for_itself(self):
        settings = parse_settings("llm_reasoning_off", None)
        mine = resolve_llm_flags(settings, store_features={"llm_reasoning_off": False, "llm_provider_sort_latency": True})
        self.assertEqual(mine, LlmFlags(reasoning_off=False, sort_latency=True))

    def test_resolve_models__the_stores_model_goes_first_without_repeats(self):
        self.assertEqual(resolve_models(None), DEFAULT_MODELS)
        self.assertEqual(resolve_models("a/b"), ("a/b", MODEL))
        self.assertEqual(resolve_models(MODEL), (MODEL,))
        self.assertEqual(resolve_models("", ("x/y", "z/w")), ("x/y", "z/w"))

    def test_build_headers__bearer_key_and_json(self):
        self.assertEqual(build_headers("k1"), {"Authorization": "Bearer k1", "Content-Type": "application/json"})


if __name__ == "__main__":
    unittest.main()
