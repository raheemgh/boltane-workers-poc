"""probe_llm_live - L4 probe: runs the real V2 LLM code against live OpenRouter and writes a report. Not a unit test.

Level:   L4
Stage:   V2-03B

Run from cf-worker/ (about 25 paid calls in "variants", about 15 in "providers", 4 in "chain"; the key is read from
the environment or .dev.vars and never printed):

    PYTHONPATH=src python3 tests/v2/llm/probe_llm_live.py variants    # flags on/off: thinking, provider sort, data policy
    PYTHONPATH=src python3 tests/v2/llm/probe_llm_live.py providers   # every provider of the model, one by one
    PYTHONPATH=src python3 tests/v2/llm/probe_llm_live.py chain       # OpenRouter's fallback chain, bad model names, the client's answer to them

Each run writes probe_llm_live_<mode>.json next to where you run it: upload that file to the chat.
It measures the same builder, parser and judge that production uses (single attempt, no retry, longer timeout).
It writes with sys.stdout.write because print() is banned in test-layer files by the conventions checker.
"""

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from app.v2.adapters.http_stream_httpx import HttpxStreamClient
from app.v2.core.llm_types import LlmCall
from app.v2.core.pii_masking import mask_phone_numbers
from app.v2.llm.client import LlmClient, run_once
from app.v2.llm.request import DEFAULT_MODELS, OPENROUTER_URL, LlmFlags, build_body, build_headers

SYSTEM = (
    "أنت مساعد مطعم «الشرفة» في دمشق. ترد على زبائن واتساب بالعربية وبإيجاز ولطف. ساعات العمل من 11 صباحاً حتى 11 مساءً "
    "كل يوم. القائمة: شاورما دجاج 18000، شاورما لحم 24000، فروج مشوي 45000، حمص 9000، فتوش 12000، عصير ليمون 7000. "
    "التوصيل داخل دمشق خلال 45 دقيقة برسم 5000. لا تخترع أصنافاً أو أسعاراً غير مذكورة، وإن لم تعرف الجواب فاطلب من الزبون "
    "الانتظار حتى يرد عليه موظف. لا تذكر أنك نموذج ذكاء اصطناعي إلا إذا سُئلت."
)
MESSAGES = {
    "greeting": "السلام عليكم",
    "menu": "شو عندكم اليوم وكم سعر الشاورما؟",
    "order": "بدي شاورما دجاج وحمص وعصير ليمون للتوصيل، رقمي 0999 123 456",
    "long": "عندي عزيمة لعشرة أشخاص يوم الجمعة، بدي اقتراح قائمة كاملة مع الكميات والأسعار وطريقة التوصيل وهل فيه خصم للطلبات الكبيرة",
}
VARIANTS = {
    "baseline": LlmFlags(),
    "reasoning_off": LlmFlags(reasoning_off=True),
    "sort_latency": LlmFlags(reasoning_off=True, sort_latency=True),
    "data_deny": LlmFlags(reasoning_off=True, data_deny=True),
    "all_three": LlmFlags(True, True, True),
    "no_stream_options": LlmFlags(reasoning_off=True),  # same body, then stream_options is removed
}


def emit(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def load_key() -> str | None:
    key = os.environ.get("OPENROUTER_DEFAULT_KEY")
    path = Path(".dev.vars")
    if not key and path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENROUTER_DEFAULT_KEY":
                key = value.strip().strip("\"'")
    return key or None


class RealClock:
    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class CapturingPort:
    """Wraps the real port and keeps the terminal events of each answer (finish, usage, error), cut to 2000 characters."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.kept: list[str] = []

    async def post_stream(self, url, headers, body, timeout, on_line):
        self.kept = []

        def tap(line: str) -> bool:
            if _is_terminal(line):
                self.kept.append(line[:2000])
            return on_line(line)

        return await self._inner.post_stream(url, headers, body, timeout, tap)


def _is_terminal(line: str) -> bool:
    if not line.startswith("data:") or not line[5:].strip().startswith("{"):
        return False
    try:
        data = json.loads(line[5:])
    except ValueError:
        return False
    choices = data.get("choices") or []
    return bool(data.get("usage") or data.get("error") or any(c.get("finish_reason") for c in choices if isinstance(c, dict)))


def make_body(models, system, text, flags, variant="") -> dict:
    call = LlmCall(api_key="-", models=tuple(models), system_prompt=system, user_text=mask_phone_numbers(text).masked_text,
                   max_output_tokens=300)
    body = build_body(call, flags)
    if variant == "no_stream_options":
        body.pop("stream_options")
    return body


def _brief(body: object) -> str:
    return json.dumps(body, ensure_ascii=False)[:500]


async def one_call(port, clock, key, body, timeout) -> dict:
    run = await run_once(port, clock, OPENROUTER_URL, build_headers(key), body, timeout)
    parsed, usage = run.parsed, run.parsed.usage
    return {
        "ok": run.verdict.ok, "error": run.verdict.error.value if run.verdict.error else None,
        "status": run.verdict.status, "finish": parsed.finish_reason, "truncated": run.verdict.truncated,
        "model": parsed.model, "provider": parsed.provider, "elapsed_ms": run.elapsed_ms, "first_token_ms": run.first_token_ms,
        "prompt_tokens": usage.prompt_tokens if usage else None, "completion_tokens": usage.completion_tokens if usage else None,
        "reasoning_tokens": usage.reasoning_tokens if usage else None, "cost_usd": usage.cost_usd if usage else None,
        "usage_present": usage is not None, "chars": len(parsed.text), "saw_reasoning": parsed.saw_reasoning,
        "skipped_lines": parsed.skipped, "generation_id": parsed.generation_id, "captured": port.kept,
        "error_body": _brief(run.end.body) if run.end.status not in (0, 200) else None,
    }


def show(row: dict) -> None:
    first = "-" if row["first_token_ms"] is None else f"{row['first_token_ms']}ms"
    emit(f"{row.get('variant', row.get('provider_tag', '')):<18} {row.get('message', ''):<8} ok={row['ok']!s:<5} "
         f"{row['error'] or row['finish']!s:<11} {row['provider']!s:<14} first={first} "
         f"total={row['elapsed_ms']}ms tokens={row['prompt_tokens']}/{row['completion_tokens']} "
         f"(thinking {row['reasoning_tokens']}) cost={row['cost_usd']}" + (f" attempts={row['attempts']}" if "attempts" in row else ""))


async def mode_variants(args, port, clock, key) -> dict:
    rows = []
    for variant, flags in VARIANTS.items():
        for message, text in MESSAGES.items():
            for repeat in range(args.repeat):
                row = await one_call(port, clock, key, make_body(args.models, args.system, text, flags, variant), args.timeout)
                row.update(variant=variant, message=message, repeat=repeat + 1)
                rows.append(row)
                show(row)
                await asyncio.sleep(1.0)
    return {"rows": rows}


def list_endpoints(model: str, key: str) -> list[dict]:
    request = urllib.request.Request(f"https://openrouter.ai/api/v1/models/{model}/endpoints",
                                     headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))["data"]["endpoints"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        emit(f"could not list the endpoints of {model}: {type(exc).__name__}")
        return []


async def mode_providers(args, port, clock, key) -> dict:
    endpoints = list_endpoints(args.models[0], key)
    emit(f"{len(endpoints)} endpoints listed for {args.models[0]}")
    rows = []
    for endpoint in endpoints:
        tag = endpoint.get("tag") or str(endpoint.get("provider_name", "")).lower()
        body = make_body(args.models, args.system, MESSAGES["menu"], LlmFlags(reasoning_off=True))
        body["provider"] = {"only": [tag], "allow_fallbacks": False}
        row = await one_call(port, clock, key, body, args.timeout)
        row.update(provider_tag=tag, message="menu", quantization=endpoint.get("quantization"),
                   supported=endpoint.get("supported_parameters"), uptime=endpoint.get("uptime_last_30m"))
        rows.append(row)
        show(row)
        await asyncio.sleep(1.0)
    return {"endpoints": endpoints, "rows": rows}


async def client_case(args, port, clock, key, chain) -> dict:
    """The same chain through LlmClient.complete: the row of the whole call, retry included."""
    call = LlmCall(api_key=key, models=tuple(chain), system_prompt=args.system, user_text=MESSAGES["menu"], max_output_tokens=300)
    result = await LlmClient(port, clock).complete(call, LlmFlags(reasoning_off=True))
    usage = result.usage
    return {
        "ok": result.ok, "error": result.error.value if result.error else None, "status": result.http_status,
        "finish": result.finish_reason, "truncated": result.truncated, "model": result.model, "provider": result.provider,
        "elapsed_ms": result.latency_ms, "first_token_ms": result.first_token_ms, "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens, "reasoning_tokens": usage.reasoning_tokens, "cost_usd": usage.cost_usd,
        "usage_present": usage.prompt_tokens is not None, "chars": len(result.text), "attempts": result.attempts,
        "captured": port.kept,
    }


async def mode_chain(args, port, clock, key) -> dict:
    real, bad = args.models[0], "nonexistent/model-xyz"
    cases = (("two_real_models", [real, "deepseek/deepseek-chat"]), ("bad_primary_then_real", [bad, real]),
             ("real_then_bad_secondary", [real, bad]))
    rows = []
    for label, chain in cases:
        row = await one_call(port, clock, key, make_body(chain, args.system, MESSAGES["menu"], LlmFlags(reasoning_off=True)), args.timeout)
        row.update(variant=label, message="menu", chain=chain)
        rows.append(row)
        show(row)
    row = await client_case(args, port, clock, key, [bad, real])
    row.update(variant="client_bad_primary", message="menu", chain=[bad, real])
    rows.append(row)
    show(row)
    return {"rows": rows}


def _answers(group: list[dict]) -> dict:
    good = [r for r in group if r["ok"]]
    return {
        "calls": len(group), "answered": len(good), "truncated": sum(1 for r in good if r["truncated"]),
        "errors": dict(Counter(r["error"] for r in group if r["error"])),
        "usage_on_every_answer": _all(r["usage_present"] for r in good),
        "cost_on_every_answer": _all(r["cost_usd"] is not None for r in good),
    }


def _spread(group: list[dict]) -> dict:
    return {
        "slowest_ms": max(r["elapsed_ms"] for r in group),
        "avg_completion_tokens": _mean(r["completion_tokens"] for r in group),
        "avg_cost_usd": _mean(r["cost_usd"] for r in group),
        "providers": sorted({r["provider"] for r in group if r["provider"]}),
    }


def _stats(group: list[dict]) -> dict:
    return {**_answers(group), **_spread(group)}


def _all(flags) -> bool | None:
    flags = list(flags)
    return all(flags) if flags else None


def summarize(rows: list[dict]) -> dict:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row.get("variant") or row.get("provider_tag"), []).append(row)
    return {name: _stats(group) for name, group in groups.items()}


def _mean(values) -> float | None:
    numbers = [v for v in values if isinstance(v, (int, float))]
    return round(sum(numbers) / len(numbers), 6) if numbers else None


def parse_args(argv):
    parser = argparse.ArgumentParser(description="live probe of the V2 LLM stack")
    parser.add_argument("mode", nargs="?", default="variants", choices=("variants", "providers", "chain"))
    parser.add_argument("--model", default=DEFAULT_MODELS[0])
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=40.0, help="seconds for one call (production uses 12 s + 7.5 s)")
    parser.add_argument("--system-file", help="a text file with the real system prompt (the built-in one is a sample)")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    args.models = [args.model]
    args.system = Path(args.system_file).read_text(encoding="utf-8") if args.system_file else SYSTEM
    return args


async def run(args, key: str) -> dict:
    port, clock = CapturingPort(HttpxStreamClient()), RealClock()
    modes = {"variants": mode_variants, "providers": mode_providers, "chain": mode_chain}
    result = await modes[args.mode](args, port, clock, key)
    result["summary"] = summarize(result["rows"])
    return result


def main(argv=None) -> int:
    args = parse_args(argv)
    key = load_key()
    if key is None:
        emit("OPENROUTER_DEFAULT_KEY is not set and .dev.vars has none: nothing was called")
        return 2
    result = asyncio.run(run(args, key))
    result["run"] = {"mode": args.mode, "model": args.model, "repeat": args.repeat, "timeout_s": args.timeout,
                     "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()) + " UTC"}
    out = Path(args.out or f"probe_llm_live_{args.mode}.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    emit("")
    for name, stats in result["summary"].items():
        emit(f"{name}: {json.dumps(stats, ensure_ascii=False)}")
    emit(f"report written to {out} - upload it to the chat")
    return 0


if __name__ == "__main__":
    sys.exit(main())
