"""Comparative experiments: why the mechanisms exist.

Two kinds, kept strictly apart:

  offline   Deterministic, mechanism-level measurements that run WITHOUT a model,
            using Keel's own PrefixTracker / history.cap / history.strip on
            synthetic transcripts. They measure what the mechanism does to the
            request, NOT task success, provider caching, latency or cost.
  compare   Aggregates REAL benchmark result files per experiment arm (label)
            produced by `python -m keel.evaluation ... --label ARM`. This
            needs a live model; no numbers are produced without those files.

    python -m keel.experiments offline [--output results/offline-experiments.json]
    python -m keel.experiments compare baseline=a.json,b.json no_subagent=c.json,d.json
"""
import argparse, json
from pathlib import Path

from . import context_budget, history
from .report import aggregate

SYSTEM = {"role": "system", "content": "You are a coding agent. " + "Stable instructions and tool guidance. " * 160}  # ~6 KB


def _turn_messages(i):
    """History added by one turn: user, assistant tool call, tool result, assistant."""
    return [{"role": "user", "content": f"step {i}: " + "task detail " * 20},
            {"role": "assistant", "content": f"working on step {i} " + "reasoning summary " * 15},
            {"role": "assistant", "content": None, "tool_calls": [{"id": f"c{i}", "function": {"name": "read_file", "arguments": json.dumps({"path": f"f{i}.py"})}}]},
            {"role": "tool", "tool_call_id": f"c{i}", "content": f"file {i} body " * 60}]


def _injection(i):
    # Dynamic fields that really change per call in context.reminder(): time, todos, changed files.
    return {"role": "user", "content": f"<env>\ntime: 2026-01-01 10:{i % 60:02d}\ngit branch: main\n</env>\n<todos>\n{'x' * (40 + 3 * (i % 5))}\n</todos>"}


def prefix_stability(turns=30, compact_at=None):
    """Dynamic context at the SUFFIX (Keel) vs at the PREFIX (after the system prompt).

    Metric: fraction of each request that is byte-identical to the previous
    request in the same stream (local prefix stability). Excludes the first two
    calls, whose comparison baseline is the very first request.
    """
    out = {}
    for arm, at_prefix in (("suffix_injection", False), ("prefix_injection", True)):
        tracker, history_msgs, fractions, unchanged_chars, total_chars = context_budget.PrefixTracker(), [SYSTEM], [], 0, 0
        compaction_dip = None
        for i in range(turns):
            if compact_at and i == compact_at:
                history_msgs = [SYSTEM, {"role": "user", "content": "<summary>" + "handoff note " * 120 + "</summary>"}] + history_msgs[-4:]
            inj = _injection(i)
            request = ([history_msgs[0], inj] + history_msgs[1:]) if at_prefix else history_msgs + [inj]
            r = tracker.compare(request)
            if i >= 2:
                fractions.append(r["prefix_fraction"]); unchanged_chars += r["prefix_chars"]; total_chars += r["total_chars"]
                if compact_at and i == compact_at: compaction_dip = r["prefix_fraction"]
            history_msgs = history_msgs + _turn_messages(i)
        out[arm] = {"mean_prefix_fraction": round(sum(fractions) / len(fractions), 4), "min_prefix_fraction": min(fractions),
                    "chars_reprocessed_share": round(1 - unchanged_chars / total_chars, 4), "calls_measured": len(fractions)}
        if compact_at: out[arm]["fraction_at_compaction_call"] = compaction_dip
    out["note"] = ("LOCAL prefix stability only. A stable local prefix does not guarantee provider cache reuse; "
                   "compare against provider-reported cached_tokens (benchmarks, live).")
    return out


def observation_management(turns=20, output_chars=60_000, calls_per_turn=3):
    """Bounded tool output (cap + strip, the shipped mechanism) vs unbounded.

    Metric: cumulative estimated input tokens over all model calls, and final
    context size. Mechanism-level: says nothing about whether the model succeeds
    with less of the output visible; that needs the live `--cap` arm.
    """
    body = ("line of tool output with some typical content 0123456789\n" * (output_chars // 55 + 1))[:output_chars]
    out = {}
    for arm in ("bounded", "unbounded"):
        messages, cumulative = [SYSTEM], 0
        for i in range(turns):
            messages.append({"role": "user", "content": f"task {i}"})
            for j in range(calls_per_turn):
                call = f"c{i}_{j}"
                messages.append({"role": "assistant", "content": None, "tool_calls": [{"id": call, "function": {"name": "bash", "arguments": "{}"}}]})
                messages.append({"role": "tool", "tool_call_id": call, "content": history.cap(body) if arm == "bounded" else body})
                cumulative += history.estimate(messages)          # one model call sees the whole history
            if arm == "bounded":
                history.strip(messages)                           # end of turn: results shrink to stubs
                history.sweep()
        out[arm] = {"cumulative_input_tokens_est": cumulative, "final_context_tokens_est": history.estimate(messages)}
    out["reduction"] = {"cumulative_input": round(1 - out["bounded"]["cumulative_input_tokens_est"] / out["unbounded"]["cumulative_input_tokens_est"], 4),
                        "final_context": round(1 - out["bounded"]["final_context_tokens_est"] / out["unbounded"]["final_context_tokens_est"], 4)}
    out["note"] = "Token counts are chars/4 estimates on a synthetic transcript; mechanism-level only, no task success measured."
    return out


def run_offline():
    return {"prefix_stability": prefix_stability(turns=30, compact_at=20), "observation_management": observation_management()}


def compare(arms):
    """arms: {label: [result.json, ...]} -> per-arm aggregate (real runs only)."""
    return {label: aggregate([json.loads(Path(f).read_text()) for f in files]) for label, files in arms.items()}


def main():
    p = argparse.ArgumentParser(); sub = p.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("offline"); o.add_argument("--output", type=Path, default=Path("results/offline-experiments.json"))
    c = sub.add_parser("compare"); c.add_argument("arms", nargs="+", help="label=file1.json,file2.json")
    a = p.parse_args()
    if a.cmd == "offline":
        result = run_offline(); a.output.parent.mkdir(parents=True, exist_ok=True); a.output.write_text(json.dumps(result, indent=2)); print(json.dumps(result, indent=2))
    else:
        print(json.dumps(compare({x.split("=", 1)[0]: x.split("=", 1)[1].split(",") for x in a.arms}), indent=2))


if __name__ == "__main__": main()
