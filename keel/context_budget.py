"""Complete request budgeting and prefix-stability measurement.

Concept: context engineering + inference (prefix-cache) engineering.

Problem 1 - history.fit() budgets only `messages`, but the provider receives
system prompt + tool schemas + history + observations + late-injected context.
Tool schemas alone can be thousands of tokens, so a "fits" verdict on messages
can still overflow. measure()/fit_request() budget the whole request.

Problem 2 - the late-injection design claims the prompt prefix stays stable.
PrefixTracker measures that claim locally: the fraction of the new request that
is byte-identical to the previous request in the same stream. This is LOCAL
prefix stability. It does not prove the provider reused a cache; compare with
provider-reported cached_tokens, which is recorded separately.

Token counts are chars/4 estimates (same heuristic as history.estimate); the
provider-reported prompt_tokens is the ground truth and is logged next to it so
estimator error is itself measurable.
"""
import hashlib
import json

from . import config, history

PER_MESSAGE_OVERHEAD = 4  # rough provider framing tokens per message (role markers etc.)


def tokens(obj):
    return len(json.dumps(obj, default=str)) // 4


def measure(messages, tools):
    """Token estimate by request component."""
    parts = {"system": 0, "history": 0, "tool_observations": 0, "dynamic": 0}
    for i, m in enumerate(messages):
        t = tokens(m)
        role = m.get("role")
        if role == "system":
            parts["system"] += t
        elif role == "tool":
            parts["tool_observations"] += t
        elif role == "user" and str(m.get("content", "")).startswith("<env>"):
            parts["dynamic"] += t  # the late-injected block (context.reminder)
        else:
            parts["history"] += t
    parts["tool_schemas"] = tokens(tools or [])
    parts["overhead"] = PER_MESSAGE_OVERHEAD * len(messages)
    total = sum(parts.values())
    return {
        "est_tokens": total, "components": parts,
        "window": config.CONTEXT_WINDOW, "reserve_output": config.REQUEST_RESERVE,
        "available": config.CONTEXT_WINDOW - config.REQUEST_RESERVE,
    }


def fit_request(messages, tools):
    """Hard limit: drop whole old tool results until the *whole* request fits.

    Content is replaced, never removed, so every tool_call keeps its result and
    the pairing contract holds. The locked (compacted) prefix is untouched.
    """
    limit = config.CONTEXT_WINDOW - config.REQUEST_RESERVE
    dropped = 0
    for m in messages[history.locked(messages):]:
        if measure(messages, tools)["est_tokens"] <= limit:
            break
        if m.get("role") == "tool" and len(m.get("content") or "") > len(f"{history.TRIMMED} dropped to fit the context window.]"):
            m["content"] = f"{history.TRIMMED} dropped to fit the context window.]"
            dropped += 1
    return dropped


def emergency_shrink(messages):
    """Overflow recovery after a provider rejection: shrink everything unlocked."""
    return history.strip(messages) + _drop_all_tool_results(messages)


def _drop_all_tool_results(messages):
    n = 0
    for m in messages[history.locked(messages):]:
        if m.get("role") == "tool" and "dropped to fit" not in (m.get("content") or ""):
            m["content"] = f"{history.TRIMMED} dropped after a context overflow.]"; n += 1
    return n


def _h(message):
    return hashlib.sha256(json.dumps(message, sort_keys=True, default=str).encode()).hexdigest()


class PrefixTracker:
    """Compare each request with the previous one in the same stream.

    A stream is identified by its system prompt, so a subagent's requests are
    not compared against the parent's.
    """

    def __init__(self):
        self.previous = {}

    def compare(self, messages):
        key = _h(messages[0]) if messages else "empty"
        sizes = [len(json.dumps(m, default=str)) for m in messages]
        hashes = [_h(m) for m in messages]
        prev = self.previous.get(key)
        self.previous[key] = (hashes, sizes)
        total = sum(sizes) or 1
        if prev is None:
            return {"prefix_messages": 0, "prefix_chars": 0, "prefix_fraction": 0.0, "first_in_stream": True,
                    "prefix_fingerprint": None, "total_chars": total}
        common = 0
        for a, b in zip(prev[0], hashes):
            if a != b:
                break
            common += 1
        chars = sum(sizes[:common])
        return {"prefix_messages": common, "prefix_chars": chars, "prefix_fraction": round(chars / total, 4),
                "first_in_stream": False, "total_chars": total,
                "prefix_fingerprint": hashlib.sha256("".join(hashes[:common]).encode()).hexdigest()[:12]}
