"""Compaction metrics: compression and a deterministic information-retention proxy.

Retention here means: of the file paths the agent touched before compaction,
what fraction still appears in the compacted context (summary or kept tail),
and whether the original user goal survived. It is a proxy, not semantic
understanding; it can reveal gross loss but cannot prove the summary is good.
"""
import json
import time
from pathlib import Path

from . import history
from .runtime import ACTIVE

GLOBAL_DIR = Path.home() / ".agents" / "runs"


def touched_paths(messages):
    paths = set()
    for m in messages:
        for c in m.get("tool_calls") or []:
            try:
                p = json.loads(c["function"]["arguments"]).get("path")
            except (ValueError, AttributeError, TypeError):
                continue
            if isinstance(p, str):
                paths.add(p)
    return paths


def _text(messages):
    return "\n".join((m.get("content") or "") if isinstance(m.get("content"), str) else json.dumps(m.get("content")) for m in messages)


def retention(before, after):
    paths = touched_paths(before)
    blob = _text(after)
    kept = {p for p in paths if p in blob}
    first_user = next((m.get("content") for m in before if m.get("role") == "user" and isinstance(m.get("content"), str)), None)
    return {
        "paths_before": len(paths), "paths_retained": len(kept),
        "path_retention": (len(kept) / len(paths)) if paths else None,
        "goal_retained": (first_user[:80] in blob) if first_user else None,
    }


def compaction_record(before, after):
    b, a = history.estimate(before), history.estimate(after)
    return {"messages_before": len(before), "messages_after": len(after),
            "est_tokens_before": b, "est_tokens_after": a,
            "compression_ratio": round(a / b, 4) if b else None, **retention(before, after)}


def record(event, **data):
    """Log to the active task, or to a session-level file when none is active."""
    task = ACTIVE.get()
    if task:
        task.emit(event, **data)
        return
    GLOBAL_DIR.mkdir(parents=True, exist_ok=True)
    with (GLOBAL_DIR / "session-events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(event=event, task_id="session", state="-", elapsed=0, ts=time.time(), **data), default=str) + "\n")
