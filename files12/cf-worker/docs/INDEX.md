# فهرس الوحدات

مولَّد آلياً بواسطة `python3 tooling/conventions/check_conventions.py --write-docs`؛ لا يُحرَّر يدوياً.

| المسار | الغرض | الطبقة | المرحلة | الأعلام | ملف الاختبار |
|---|---|---|---|---|---|
| src/app/v2/adapters/http_httpx.py | the real HTTP port over httpx: a new client per call, every network failure returned, never raised. | adapters | V2-03A | none | tests/v2/adapters/test_http_httpx.py |
| src/app/v2/adapters/http_stream_httpx.py | the real streaming HTTP port over httpx: a new client per call, every network failure returned. | adapters | V2-03B | none | tests/v2/adapters/test_http_stream_httpx.py |
| src/app/v2/adapters/supabase_rest.py | calls Supabase PostgREST functions over HTTPS and maps every failure to a V2 error code. | adapters | V2-02B | none | tests/v2/adapters/test_supabase_rest.py |
| src/app/v2/adapters/system_clock.py | the real clock for the clock port: time.monotonic and asyncio.sleep. | adapters | V2-03A | none | tests/v2/adapters/test_system_clock.py |
| src/app/v2/adapters/worker_env.py | reads the Worker env into typed V2 settings: the feature flags and the Supabase connection. | adapters | V2-02B | v2_pipeline | tests/v2/adapters/test_worker_env.py |
| src/app/v2/core/errors.py | the single V2 error taxonomy: stable codes, categories, retry and alert hints. | core | V2-01 | none | tests/v2/core/test_errors.py |
| src/app/v2/core/events.py | the typed result of reading one Meta webhook delivery: events, account events, issues. | core | V2-02A | none | tests/v2/core/test_events.py |
| src/app/v2/core/flags.py | the feature-flag registry and the resolver (global list, allowlist, per-store override). | core | V2-01 | none | tests/v2/core/test_flags.py |
| src/app/v2/core/llm_types.py | plain values for one model call: what goes in, what comes out, and the usage row. | core | V2-03B | none | tests/v2/core/test_llm_types.py |
| src/app/v2/core/log_schema.py | the one structured log line per message: allowed fields, value checks, JSON text. | core | V2-01 | none | tests/v2/core/test_log_schema.py |
| src/app/v2/core/outbound_types.py | plain values for sending a WhatsApp message: the account, the recipient, the result. | core | V2-03A | none | tests/v2/core/test_outbound_types.py |
| src/app/v2/core/pii_masking.py | hides phone numbers of any country before text leaves for the model, and puts them back. | core | V2-03B | none | tests/v2/core/test_pii_masking.py |
| src/app/v2/core/safe.py | small readers for untrusted JSON that never raise: dict, list, text, int, number. | core | V2-02A | none | tests/v2/core/test_safe.py |
| src/app/v2/core/store_config.py | validates the per-store settings columns added by migration 001. | core | V2-01 | none | tests/v2/core/test_store_config.py |
| src/app/v2/inbound/content.py | reads what one Meta message carries: text, reply title, location, media, reaction, system, ... | domain | V2-02A | none | tests/v2/inbound/test_content.py |
| src/app/v2/inbound/identity.py | reads who sent a message or who a status went to: phone, BSUID, parent BSUID, username, name. | domain | V2-02A | none | tests/v2/inbound/test_identity.py |
| src/app/v2/inbound/inbox.py | the durable inbox: which events are kept (ADR-10) and thin calls to the four database functions. | domain | V2-02B | none | tests/v2/inbound/test_inbox.py |
| src/app/v2/inbound/normalizer.py | turns one Meta webhook delivery into typed events. Never raises. | domain | V2-02A | none | tests/v2/inbound/test_normalizer.py |
| src/app/v2/llm/client.py | one model call under a deadline: mask, build, stream, judge, retry once, restore. Returns, never raises. | domain | V2-03B | none | tests/v2/llm/test_client.py |
| src/app/v2/llm/outcome.py | judges one attempt: a usable reply, or one V2 error code; whether another try is worth it. | domain | V2-03B | none | tests/v2/llm/test_outcome.py |
| src/app/v2/llm/request.py | builds the OpenRouter chat request: flags, model chain, token policy, validation, body and headers. | domain | V2-03B | llm_reasoning_off, llm_provider_sort_latency, llm_data_collection_deny | tests/v2/llm/test_request.py |
| src/app/v2/llm/stream_parser.py | reads an OpenRouter chat stream line by line: text, finish reason, model, provider, usage, errors. | domain | V2-03B | none | tests/v2/llm/test_stream_parser.py |
| src/app/v2/outbound/meta_errors.py | what a Meta reply to a send means: success, or one V2 error class, and whether a retry is safe. | domain | V2-03A | none | tests/v2/outbound/test_meta_errors.py |
| src/app/v2/outbound/meta_sender.py | sends a WhatsApp text, or marks a message read with a typing indicator, through the Graph API. | domain | V2-03A | none | tests/v2/outbound/test_meta_sender.py |
| src/app/v2/pipeline/build.py | wires the adapters to the ports: the only pipeline module allowed to import adapters. | pipeline | V2-02B | none | tests/v2/pipeline/test_build.py |
| src/app/v2/pipeline/entry.py | the one door V1 uses to offer a verified webhook delivery to V2: store it, or step aside. | pipeline | V2-02B | v2_pipeline | tests/v2/pipeline/test_entry.py |
| src/app/v2/ports/clock.py | the clock port: a monotonic time reading and an async sleep. | ports | V2-03A | none | tests/v2/ports/test_clock.py |
| src/app/v2/ports/db.py | the database port: one call to a database function. | ports | V2-02B | none | tests/v2/ports/test_db.py |
| src/app/v2/ports/http.py | the HTTP port: one JSON POST, and what came back (or why nothing did). | ports | V2-03A | none | tests/v2/ports/test_http.py |
| src/app/v2/ports/http_stream.py | the streaming HTTP port: one JSON POST whose answer is read line by line. | ports | V2-03B | none | tests/v2/ports/test_http_stream.py |
| src/app/v2/response/formatting.py | turns the Markdown a model writes into text that WhatsApp shows as intended. | domain | V2-04A | none | tests/v2/response/test_formatting.py |
| src/app/v2/response/language.py | picks ar or en for a customer message, and the store's language when the evidence is thin. | domain | V2-04A | none | tests/v2/response/test_language.py |
| src/app/v2/response/limits.py | the customer message length limit, counted in characters (replaces the length/4 token guess). | domain | V2-04A | none | tests/v2/response/test_limits.py |
| src/app/v2/response/messages.py | the fixed customer messages in Arabic and English, which error gets which, and the footer. | domain | V2-04A | none | tests/v2/response/test_messages.py |
| src/app/v2/response/non_text.py | what to do with each kind of WhatsApp message: answer it, acknowledge it once, or stay silent. | domain | V2-04A | none | tests/v2/response/test_non_text.py |
| src/app/v2/response/trimming.py | cuts a reply the model left unfinished at its last full sentence, and fits text to WhatsApp. | domain | V2-04A | none | tests/v2/response/test_trimming.py |
| tooling/conventions/check_conventions.py | the V2 conventions checker: runs every rule and generates the docs. | tooling | V2-00B | none | tests/v2/conventions/test_check_conventions.py |
| tooling/conventions/conv_config.py | constants of the conventions checker: layers, limits, vocabularies. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_docs.py | generates docs/INDEX.md and docs/KNOWLEDGE_MAP.md, checks them, exports Knowledge. | tooling | V2-00B | none | tests/v2/conventions/test_conv_docs.py |
| tooling/conventions/conv_flags.py | feature-flag rules: registry shape, registered use, header Flags (5.7). | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_header.py | checks the mandatory module docstring header (section 2). | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_layers.py | checks that imports respect the layer table (section 3). | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_layout.py | repo layout rules: folders inside the map, SQL migrations paired with rollbacks. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_metrics.py | size and complexity limits: file, function, nesting, params, branches. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_model.py | data types, path classification and source loading for the checker. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_rules_code.py | AST rules: import-time effects, print, except handlers, free-text errors. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_rules_content.py | content rules: TODO ids, secrets, select *, logged text, naming. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/conventions/conv_testkit.py | builds throw-away repo trees so the checker's rules can be tested. | tooling | V2-00B | none | tests/v2/conventions/test_conv_rules.py |
| tooling/installers/build_installer.py | packs a staged file tree into one self-contained install_v2_<nn>.py. | tooling | V2-00B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_00b.py | installs the V2-00B files all-or-nothing (generated by build_installer). | tooling | V2-00B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_01.py | installs the V2-01 files all-or-nothing and prints proof (hand-written, see docs/stages/V2-01.md). | tooling | V2-01 | none | tests/v2/installers/test_install_v2_01.py |
| tooling/installers/install_v2_02a.py | installs the V2-02A files all-or-nothing (generated by build_installer). | tooling | V2-02A | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_02b.py | installs the V2-02B files all-or-nothing (generated by build_installer). | tooling | V2-02B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_03a.py | installs the V2-03A files all-or-nothing (generated by build_installer). | tooling | V2-03A | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_03b.py | installs the V2-03B files all-or-nothing (generated by build_installer). | tooling | V2-03B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_03b_fix1.py | installs the V2-03B files all-or-nothing (generated by build_installer). | tooling | V2-03B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_03b_fix2.py | installs the V2-03B files all-or-nothing (generated by build_installer). | tooling | V2-03B | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/install_v2_04a.py | installs the V2-04A files all-or-nothing (generated by build_installer). | tooling | V2-04A | none | tests/v2/installers/test_build_installer.py |
| tooling/installers/installer_template.py | all-or-nothing installer logic reused by every install_v2_<nn>.py. | tooling | V2-00B | none | tests/v2/installers/test_installer_template.py |
| tooling/local-test-support/v2_inbox_model.py | reference model of the inbox SQL functions, a fake database port, and the shared scenarios. | tooling | V2-02B | none | tests/v2/inbound/test_inbox.py |
| tooling/local-test-support/v2_llm_fakes.py | a hand-moved clock, a scripted streaming port and an OpenRouter-shaped SSE builder for tests. | tooling | V2-03B | none | tests/v2/llm/test_client.py |
| tooling/local-test-support/v2_outbound_fakes.py | a scripted fake HTTP port and a hand-moved clock for the outbound tests. | tooling | V2-03A | none | tests/v2/outbound/test_meta_sender.py |
