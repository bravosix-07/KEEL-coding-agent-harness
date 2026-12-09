"""Live-model smoke test: python -m keel.smoke

Checks the things scripted tests cannot: that YOUR endpoint authenticates,
returns structured tool calls, reports usage (and cached tokens), and that errors map to Keel's categories. Spends a few cents.
Prints a JSON report. Exit 0 only if the REQUIRED checks pass.
Nothing here is a benchmark; it proves wiring, not agent quality.
"""
import json, sys, time

from . import config, inference

ADD_TOOL = [{"type": "function", "function": {"name": "add", "description": "Add two integers.", "parameters": {
    "type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}}}]


def _try(fn):
    start = time.perf_counter()
    try:
        value = fn(); return {"ok": True, "seconds": round(time.perf_counter() - start, 2), **value}
    except Exception as exc:  # noqa: BLE001
        cat, retry = inference.classify(exc); return {"ok": False, "category": cat, "retryable": retry, "error": str(exc)[:200]}


def run(client, model):
    ask = lambda **kw: client.chat.completions.create(model=model, **kw)
    report = {"model": model, "base_url": config.BASE_URL}

    def basic():
        r = ask(messages=[{"role": "user", "content": "Reply with the single word: ready"}]); inference.check_response(r)
        return {"usage": inference.normalize_usage(r)}
    def tool():
        r = ask(messages=[{"role": "user", "content": "Use the add tool to compute 17 + 25."}], tools=ADD_TOOL)
        calls = inference.check_response(r).tool_calls or []
        args = json.loads(calls[0].function.arguments) if calls else None
        return {"tool_call_returned": bool(calls), "arguments_valid": args == {"a": 17, "b": 25} or (args is not None and set(args) == {"a", "b"})}
    def cache():
        prefix = "Reference material. " + "The quick brown fox jumps over the lazy dog. " * 400
        usages = []
        for _ in range(2):
            r = ask(messages=[{"role": "system", "content": prefix}, {"role": "user", "content": "Say ok."}]); usages.append(inference.normalize_usage(r))
        return {"first": usages[0], "second": usages[1], "cached_tokens_reported": usages[1]["cached_tokens"] is not None,
                "note": "None means the provider does not report cached tokens (unknown, not zero); small/uncached prompts may legitimately report 0."}
    def bad_model():
        try: client.chat.completions.create(model=model + "-does-not-exist", messages=[{"role": "user", "content": "hi"}])
        except Exception as exc:  # noqa: BLE001
            cat, retry = inference.classify(exc); return {"category": cat, "retryable": retry}
        return {"category": None, "note": "endpoint accepted an invalid model name"}

    report["basic_completion"] = _try(basic); report["structured_tool_call"] = _try(tool)
    report["usage_and_cache"] = _try(cache); report["error_classification"] = _try(bad_model)
    report["required_passed"] = bool(report["basic_completion"]["ok"] and report["structured_tool_call"].get("tool_call_returned"))
    return report


def main():
    from .llm import get_client
    if not (config.BASE_URL and config.API_KEY): sys.exit("Set BASE_URL, API_KEY (and MODEL) first; see README.")
    report = run(get_client(), config.MODEL); print(json.dumps(report, indent=2)); sys.exit(0 if report["required_passed"] else 1)


if __name__ == "__main__": main()
