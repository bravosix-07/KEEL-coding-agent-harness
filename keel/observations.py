"""Structured tool outcomes, argument validation.

Concepts: structured tool orchestration, observation management.

The original dispatcher returns plain strings. Rather than change that
model-facing interface, this module derives a structured (status, category)
from those strings and validates arguments against the registered schemas.
String matching is brittle by nature; the prefixes matched here are the ones
produced by tools.execute and are covered by tests.
"""

PY_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def validate_args(args, function_schema):
    """Return a problem description, or None. Checks required keys and JSON types."""
    params = function_schema.get("parameters", {})
    props = params.get("properties", {})
    missing = [k for k in params.get("required", []) if k not in args]
    if missing:
        return "missing required argument(s): " + ", ".join(missing)
    unknown = [k for k in args if k not in props and (params.get("additionalProperties") is False or (props and "additionalProperties" not in params))]
    if unknown:
        return "unexpected argument(s): " + ", ".join(unknown)
    for key, value in args.items():
        expected = PY_TYPES.get((props.get(key) or {}).get("type"))
        if expected is None:
            continue
        # bool is an int subclass in Python; JSON treats them as distinct.
        if isinstance(value, bool) and expected is not bool:
            return f"argument '{key}' must be {props[key]['type']}"
        if not isinstance(value, expected):
            return f"argument '{key}' must be {props[key]['type']}"
    return None


def classify_result(result):
    """(status, category) from a tool result string."""
    text = result if isinstance(result, str) else str(result)
    if text.startswith("Blocked by policy") or text.startswith("Blocked:"):
        return "blocked", "POLICY_DENIED"
    if text.startswith("The user denied"):
        return "denied", "USER_DENIED"
    if text.startswith("Error: no tool named"):
        return "error", "UNKNOWN_TOOL"
    if text.startswith(("Error: arguments", "Error: invalid arguments", "Error: wrong arguments")) or "needs an argument" in text[:80]:
        return "error", "INVALID_ARGUMENTS"
    if text.startswith("Timed out after"):
        return "error", "TIMEOUT"
    if text.startswith("Error:"):
        return "error", "TOOL_ERROR"
    return "ok", None


def tool_pairing_errors(messages):
    """Violations of the assistant-tool_call / tool-result contract.

    Providers reject a request in which an assistant tool call has no result
    (or a result has no call). Compaction, truncation and interrupts can all
    break this, so it is checked explicitly.
    """
    errors, open_calls = [], {}
    for index, m in enumerate(messages):
        if m.get("role") == "assistant":
            for c in m.get("tool_calls") or []:
                open_calls[c["id"]] = index
        elif m.get("role") == "tool":
            if open_calls.pop(m.get("tool_call_id"), None) is None:
                errors.append(f"tool result at {index} has no matching call")
    errors += [f"tool call {cid} at {i} has no result" for cid, i in open_calls.items()]
    return errors


def repair_pairing(messages, reason="Not executed: the turn ended before this tool ran."):
    """Append stub results for orphaned tool calls so history stays valid."""
    answered = {m.get("tool_call_id") for m in messages if m.get("role") == "tool"}
    added = 0
    for m in list(messages):
        if m.get("role") == "assistant":
            for c in m.get("tool_calls") or []:
                if c["id"] not in answered:
                    messages.append({"role": "tool", "tool_call_id": c["id"], "content": reason})
                    answered.add(c["id"]); added += 1
    return added
