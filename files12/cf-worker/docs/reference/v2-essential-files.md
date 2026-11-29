# V2.0 — الملفات الأساسية: ما يبقى في Knowledge وما يُرفع لكل مرحلة

**الحالة:** مسودة للموافقة. تُنفَّذ في V2-00 (يدوي).
**القياس (2026-11-09):** Knowledge فيه **63 ملفاً = 679,640 بايت (≈680KB)**. كل ملف منها يُحمَّل داخل سياق **كل** محادثة في المشروع قبل أن نكتب حرفاً. هذا السبب الأول لامتلاء النوافذ، والتخفيف هنا أكبر توفير نملكه.

---

## 1) نتيجة القياس والقرار لكل مجموعة

| المجموعة | عدد | الحجم (بايت) | القرار |
|---|---|---|---|
| كود V1 على Workers + المخطط (القسم 2) | 14 | 92,703 | **يبقى** (مع استبدال ملفين بنسخة المستودع الحالية) |
| اختبارات Workers `cfw_test_*` | 15 | 307,647 | يُحذف من Knowledge، يبقى في المستودع، يُرفع للمرحلة التي تحتاجه (القسم 4) |
| اختبارات Render الأصلية `test_*.py` | 3 | 34,206 | يُحذف (النسخ المكيَّفة في `cfw_test_*` هي المرجع) |
| أدوات ومسابر (`cfw_tooling_*` و`cfw_stage7_*` و`cfw_probe_*`) | 5 | 39,236 | يُحذف، يُرفع عند الحاجة |
| مسارات التشخيص المؤقتة `cfw_routers_debug_*` | 4 | 30,885 | يُحذف (غير منشورة، وتحمّلها اختبارات المراحل 2–3 بالمسار من المستودع) |
| ملفات Render الأصلية (`config.py` و`main.py` و`routers_*` و`services_*` و`Dockerfile.txt` و`DEPLOYMENT.md` و`env_example.txt` و`requirements.txt`) | 13 | 60,640 | يُحذف. Render مرجع تاريخي فقط |
| وثائق (`00-file-map.md` ومحاضر المراحل 4–7 وخطط المرحلة 6 وقالب الميزات) | 9 | 115,455 | يُحذف. خلاصتها داخل ملف التدقيق ومحاضر V2؛ `00-file-map.md` يُستبدل بنسخة مختصرة في V2-01 |
| `cfw_dev_vars_example.txt` | 1 | 687 | يُحذف |

**الهدف بعد التخفيف:** كود V1 + المخطط (≈93KB) + وثيقتان جديدتان (`v2-conventions.md` و`v2-essential-files.md` ≈20KB) ≈ **113KB**، أي نحو 17% مما هو عليه الآن. (قدّرت المرحلة السابقة 104KB؛ هذا هو الرقم المقيس بالقائمة الفعلية.)

> **قبل أي حذف:** تأكد أن كل ملف موجود في المستودع (git) أو في أرشيف مضغوط خارج المشروع، مثل `knowledge-archive-2026-11.zip`. الحذف من Knowledge لا يمسّ المستودع، لكنه لا رجعة فيه من جهة المشروع إن لم يكن لديك نسخة.

---

## 2) ما يبقى في Knowledge (14 ملفاً)

| الملف في Knowledge | موضعه في المستودع (`cf-worker/`) | بايت | ملاحظة |
|---|---|---|---|
| `cfw_routers_webhook.py` | `src/app/routers/webhook.py` | 19,367 | مجمّد؛ نقطة اختيار V1/V2 (مرحلة V2-08) |
| `cfw_services_ai_client.py` | `src/app/services/ai_client.py` | 20,384 | مرجع لـ V2-03B |
| `cfw_services_supabase_client.py` | `src/app/services/supabase_client.py` | 12,621 | **استبدله بنسخة المستودع الحالية** (نسخة Knowledge قديمة: تستعمل `supabase`، والمستودع يستعمل `postgrest`) |
| `cfw_config.py` | `src/app/config.py` | 7,755 | |
| `cfw_services_pii_masking.py` | `src/app/services/pii_masking.py` | 8,380 | |
| `cfw_services_token_limits.py` | `src/app/services/token_limits.py` | 5,490 | |
| `cfw_services_meta_client.py` | `src/app/services/meta_client.py` | 1,898 | |
| `cfw_main__4_.py` | `src/app/main.py` | 1,813 | أعد تسميته `cfw_main.py` (حذف اللاحقة `__4_`) |
| `worker_ctx.py` | `src/app/worker_ctx.py` | 1,843 | |
| `cfw_entry.py` | `src/entry.py` | 563 | |
| `cfw_wrangler.jsonc` | `wrangler.jsonc` | 335 | |
| `cfw_pyproject.toml` | `pyproject.toml` | 878 | **استبدله بنسخة المستودع** (فيه `supabase` قديماً) |
| `cfw_routers_health.py` | `src/app/routers/health.py` | 361 | |
| `stores_table.sql` | (الجذر) `stores_table.sql` | 11,015 | المخطط المرجعي حتى V2-01 |

المجموع الحالي 92,703 بايت، ويتغيّر قليلاً بعد استبدال الملفين.
**يضاف:** `v2-conventions.md` (نظام الاتفاقيات) و`v2-essential-files.md` (هذا الملف).

---

## 3) ملفات ناقصة لم تُرفع إلى Knowledge (ذُكرت في الخطط)

لا أراها في Knowledge ولا أستطيع افتراض محتواها. أطلبها حين تحتاجها المرحلة المذكورة:

| الملف | تحتاجه | ملاحظة |
|---|---|---|
| `boltane_database_reference.md` (مرجع مخطط الجداول من جهة البوت الإداري) | V2-01 و V2-21 | مصدر الحقيقة لأعمدة البوت الإداري |
| `handoff-for-admin-bot-chat.md` | V2-07 و V2-21 | عقد التصفير الشهري وتنبيه 100% |
| `core-engine-extension-rules.md` | V2-01 | قواعد التوسعة التي وضعتها أنت (الأعلام false) |
| ملف الباقات والتسعير الذي ستكتبه | V2-19 | ينتظر أسماء الباقات النهائية |
| ملف الإضافات (add-ons) | V2-19 | |
| مواصفات البوت الإداري الحالية (أعمدة `notified_*` و`cancelled_at`) | V2-07 و V2-21 | |

---

## 4) ما يُرفع إلى محادثة كل مرحلة (المرحلة 0)

يُرفع من المستودع **داخل المحادثة** (لا إلى Knowledge). المرحلة نفسها تطلب أي ملف آخر تحتاجه بمساره الكامل، فلا تُعدَّل ملفات لم تُرَ. المراحل بعد البوابة 0 تُكتب قوائمها عند البوابة السابقة لها.

| المرحلة | ما يُرفع (مسارات داخل `cf-worker/`) | لماذا |
|---|---|---|
| V2-00 | لا شيء (عمل يدوي) | تنفيذ هذا التخفيف |
| V2-01 | `tooling/local-test-support/memory_supabase.py` · `test_stage2_supabase_real.py` · الملفات الناقصة 1 و3 أعلاه | نمط المحاكي الداخلي وسكربت اختبار قاعدة حقيقية |
| V2-02 | `test_stage6_meta_sim.py` | بنّاؤو حمولات Meta وأسلوب السيناريوهات |
| V2-03A | `src/app/v2/core/errors.py` و`src/app/v2/core/flags.py` و`src/app/v2/adapters/supabase_rest.py` مع اختبارات الثلاثة · `docs/stages/V2-02B.md` · `tooling/installers/build_installer.py` و`installer_template.py` | رموز الأخطاء وسجل الأعلام ونمط المحوّل والمثبّت |
| V2-03B | `test_stage4_offline.py` · `probe_stage4_tokens.py` · `src/app/services/ai_client.py` · `src/app/services/pii_masking.py` · `docs/stages/V2-03A.md` · `docs/reference/v2-audit-flaws-and-speed.md` · `errors.py` و`flags.py` ومثبّتا المراحل (إن لم تكن في Knowledge) | تمثيل البث المتدفق ونمط المسبار، مرجع V1 للـLLM وقناع PII، وتوزيع معرّفات العيوب بين 03A و03B |
| V2-04 | (يكفي Knowledge) | |
| V2-05 | `test_stage5_firewall.py` · `tooling/local-test-support/memory_supabase.py` | جدار الاستخدام والمحاكي |
| V2-06 | نفسها كـ V2-05 | |
| V2-07 | الملفان الناقصان 2 و6 | تنبيهات وعقد البوت الإداري |
| V2-08 | وحدات V2 الناتجة من V2-02…V2-07 (كلها من المستودع) | التجميع |
| V2-09 | `test_stage5_firewall.py` · `test_stage6_meta_sim.py` · `test_stage6_routes.py` · `test_package_system.py` · `test_usage_protection.py` · `stage7_run_suite.py` | إعادة تشغيل الانحدار |
| V2-10 | `test_stage4_real.py` (فيه رسائل M01–M10 والسيستم برومبت الحقيقي) · `probe_stage4_tokens.py` | حزمة التقييم |
| V2-11 | `test_stage6_deployed.py` · `test_webhook_timing.py` · `stage7_test_store.py` | قياس على Worker منشور |

---

## 5) قواعد لمنع عودة الانتفاخ

1. **سقف Knowledge: 150KB** في أي وقت. إن اقترب منه، تُحذف قبل أي إضافة.
2. **كود V2 لا يدخل Knowledge افتراضياً.** يدخل فقط ما تحتاجه مراحل لاحقة لتقرأه (واجهات `core/` و`ports/` غالباً، لا التنفيذات). كل محادثة مرحلة تقرر في آخر رسالة: «ما يضاف إلى Knowledge» و«ما يُحذف منه».
3. **ما سوى ذلك يُرفع داخل المحادثة** عند الحاجة بمساره الكامل.
4. **أسماء الملفات المسطّحة** (لأن Knowledge بلا مجلدات): تُحدَّد بالقاعدة في `v2-conventions.md` القسم 8. وملف `docs/KNOWLEDGE_MAP.md` (يولَّد آلياً بعد V2-00B) يربط كل اسم مسطّح بمساره في المستودع.
5. **لا لواحق رفع** مثل `__1_` و`__4_` في الأسماء. أزلها عند الرفع.
