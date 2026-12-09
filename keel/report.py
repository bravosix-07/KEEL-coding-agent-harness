"""Aggregate measured benchmark results without inventing missing values.

Denominators (stated, not implied):
  runs                    every result file supplied
  infrastructure_blocked  runs that could not exercise the agent; EXCLUDED from success_rate
  scored_runs             runs - infrastructure_blocked
  success_rate            independent successes / scored_runs   (None if scored_runs == 0)
  cache_hit_ratio         sum(cached_tokens) / sum(prompt_tokens) over runs where BOTH are known
Unknown values stay None; they are never averaged in as zero.
"""
import argparse, json
from collections import Counter
from pathlib import Path
from statistics import mean


def _mean(values):
    values = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return mean(values) if values else None


def aggregate(results, input_price=None, output_price=None):
    n = len(results)
    if not n: raise ValueError('At least one benchmark result is required')
    blocked = [r for r in results if r.get('status') == 'infrastructure_blocked']
    scored = [r for r in results if r.get('status') != 'infrastructure_blocked']
    report = {'runs': n, 'infrastructure_blocked': len(blocked), 'scored_runs': len(scored),
              'success_rate': (sum(r.get('success') is True for r in scored) / len(scored)) if scored else None,
              'success_rate_denominator': 'scored runs (excludes infrastructure_blocked)'}
    for key in ('duration', 'llm_calls', 'tool_calls', 'repair_iterations', 'tokens', 'cached_tokens', 'model_latency', 'permission_denials'):
        report['mean_' + key] = _mean(r.get(key) for r in scored)
    both = [(r['cached_tokens'], sum(e['usage']['prompt_tokens'] for e in r.get('events', []) if e.get('event') == 'LLMCallCompleted' and isinstance((e.get('usage') or {}).get('prompt_tokens'), int)))
            for r in scored if isinstance(r.get('cached_tokens'), int)]
    report['cache_hit_ratio'] = (sum(c for c, _ in both) / sum(p for _, p in both)) if both and sum(p for _, p in both) else None
    report['self_verified_but_independent_failed'] = sum(bool(r.get('self_verified_but_independent_failed')) for r in scored)
    report['failure_categories'] = dict(sum((Counter(r.get('failure_categories') or {}) for r in scored), Counter()))
    report['outcomes'] = dict(Counter(r.get('agent_outcome') for r in scored if r.get('agent_outcome')))
    costs = []
    for r in scored:
        usage = [e['usage'] for e in r.get('events', []) if e.get('event') == 'LLMCallCompleted' and e.get('usage')]
        if input_price is not None and output_price is not None and usage and all(isinstance(u.get(k), int) for u in usage for k in ('prompt_tokens', 'completion_tokens')):
            costs.append(sum(u['prompt_tokens'] * input_price + u['completion_tokens'] * output_price for u in usage) / 1e6)
    report['estimated_cost_usd'] = sum(costs) if scored and len(costs) == len(scored) else None
    report['cost_note'] = 'Configured USD per million tokens; no cache discounts; null when usage or rates are missing.'
    return report


def main():
    p = argparse.ArgumentParser(); p.add_argument('results', nargs='+', type=Path); p.add_argument('--input-price', type=float); p.add_argument('--output-price', type=float); a = p.parse_args()
    print(json.dumps(aggregate([json.loads(x.read_text()) for x in a.results], a.input_price, a.output_price), indent=2))


if __name__ == '__main__': main()
