"""Task-scoped state and append-only operational telemetry; no model reasoning."""
import json, time, uuid
from contextvars import ContextVar
from pathlib import Path
from collections import Counter

ACTIVE = ContextVar('active_task', default=None)
TRANSITIONS = {
    'CREATED': {'PLANNING', 'FAILED'}, 'PLANNING': {'EXPLORING','IMPLEMENTING','VERIFYING','COMPLETED','FAILED'},
    'EXPLORING': {'IMPLEMENTING','VERIFYING','COMPLETED','FAILED'},
    'IMPLEMENTING': {'EXPLORING','VERIFYING','COMPLETED','FAILED'},
    'VERIFYING': {'REPAIRING','COMPLETED','FAILED','IMPLEMENTING'},
    'REPAIRING': {'VERIFYING','FAILED','IMPLEMENTING','COMPLETED'}, 'COMPLETED': set(), 'FAILED': set()}

class Task:
    def __init__(self, description, directory=None, max_repairs=3, max_calls=40, max_tool_calls=200, max_seconds=1800):
        self.id = uuid.uuid4().hex
        self.directory = Path(directory or Path.home()/'.agents'/'runs')
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / (self.id+'.jsonl')
        self.state = 'CREATED'
        self.next_instruction = ""
        self.start = time.monotonic()
        self.counts = Counter()
        self.max_repairs, self.max_calls = max_repairs, max_calls
        self.last_verification = None
        # Revision 3: extra budgets, verification freshness, correlation ids.
        self.max_tool_calls, self.max_seconds = max_tool_calls, max_seconds
        self.verified_fingerprint = None   # workspace fingerprint the last pass was produced against
        self.outcome = None                # verified | unverified | blocked | no_changes | failed | budget_exhausted | interrupted | model_error | error
        self.last_event = {}               # most recent payload per event name
        self.current_llm_call = None
        self.prefix_tracker = None
        self._ids = Counter()
        self.emit('TaskStarted', description=description)
    def new_id(self, kind):
        """Lightweight correlation id, e.g. llm-3, unique within the task."""
        self._ids[kind] += 1
        return f'{kind}-{self._ids[kind]}'
    def emit(self, event, **data):
        self.counts[event] += 1
        self.last_event[event] = data
        record = dict(ts=time.time(), event=event, task_id=self.id, state=self.state, elapsed=round(time.monotonic()-self.start,3), **data)
        with self.path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(record, default=str)+'\n')
    def transition(self, state):
        if state == self.state: return
        if state not in TRANSITIONS[self.state]: raise ValueError(f'{self.state} -> {state}')
        self.state = state
        self.emit('TaskStateChanged')
    def exhausted(self):
        """Reason string if any budget is spent, else None. Shared by parent, subagent and compaction calls."""
        if self.counts['LLMCallStarted'] >= self.max_calls: return 'LLM call budget exhausted'
        return self.tool_exhausted()
    def tool_exhausted(self):
        if self.counts['ToolStarted'] + self.counts['SubagentToolCall'] >= self.max_tool_calls: return 'Tool call budget exhausted'
        if time.monotonic() - self.start >= self.max_seconds: return 'Time budget exhausted'
        return None
    def finish(self, success, reason='', outcome=None):
        # Idempotent: a second finish (e.g. an exception after completion)
        # must not raise inside an error handler or double-count the outcome.
        if self.state in ('COMPLETED', 'FAILED'):
            self.emit('TaskFinishIgnored', reason=reason, requested='COMPLETED' if success else 'FAILED')
            return
        if success and self.state == 'CREATED':
            self.transition('PLANNING')
        self.transition('COMPLETED' if success else 'FAILED')
        self.outcome = outcome or ('verified' if success else 'failed')
        self.emit('TaskCompleted' if success else 'TaskFailed', reason=reason, outcome=self.outcome, counts=dict(self.counts))

def emit(event, **data):
    task = ACTIVE.get()
    if task: task.emit(event, **data)
