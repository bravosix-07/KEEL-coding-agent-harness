"""Bounded turn adapter around the original LLM/tool iteration.

Revision 3 additions (the loop itself is unchanged: context -> model -> tools -> observation):
  * model/tool/time budgets, checked at every iteration and tool call
  * interrupt, API-error and exhaustion paths that always leave valid history
  * verification freshness (a pass is void if the workspace changed since)
  * distinct outcomes: verified / unverified / blocked / no_changes / failed ...
  * read-only bash after a failed verification no longer burns a repair attempt
  * request-level context budgeting, bounded overflow recovery
"""
import time
from . import history, session, context_budget
from .context import reminder
from .llm import call_llm
from .inference import LLMError
from .tools import execute, TOOL_SCHEMAS
from .todos import active_form, TODOS
from .ui import ui
from .runtime import Task, ACTIVE
from .changes import snapshot, diff_snapshots, fingerprint
from .observations import classify_result, repair_pairing
from . import permissions
from .control import checkpoint


def run_turn(messages, user_input, debug=False, directory=None, max_repairs=3, max_calls=40,
             max_tool_calls=200, max_seconds=1800, dynamic_at_prefix=False, interactive=False):
    task = Task(user_input, directory, max_repairs, max_calls, max_tool_calls, max_seconds)
    TODOS.clear()
    before = None
    task.interactive = interactive
    active_tool = None
    token = ACTIVE.set(task)
    usage = None
    changed = False
    overflow_retried = False
    try:
        before = snapshot()
        task.transition('PLANNING')
        messages.append({'role':'user','content':user_input})
        while True:
            if interactive: checkpoint()
            reason = task.exhausted()
            if reason:
                task.finish(False, reason, outcome='budget_exhausted'); break
            injection = reminder()
            injection['content'] += f'\n<task-state>{task.state}; repairs={task.counts["RepairStarted"]}; verification={task.last_verification}</task-state>'
            ui.injection(injection['content'])
            if history.fit(messages): ui.note('dropped old tool output to make this request fit')
            late = dict(injection)
            # Late injection goes LAST so the stable prefix stays cacheable. The
            # prefix placement exists only as an experimental ablation.
            request = ([messages[0], late] + messages[1:]) if dynamic_at_prefix and messages else messages + [late]
            # The actual request includes late context; shared message dicts let
            # the fitter shrink observations in place without changing pairing.
            dropped = context_budget.fit_request(request, TOOL_SCHEMAS)
            if dropped:
                task.emit("ContextFitted", dropped_tool_results=dropped)
                ui.note("dropped old tool output to fit the full request budget")
            try:
                with ui.working(active_form()): message, usage = call_llm(request)
            except LLMError as err:
                if err.category == 'CONTEXT_OVERFLOW' and not overflow_retried:
                    overflow_retried = True
                    task.emit('ContextOverflowRecovery', shrunk=context_budget.emergency_shrink(messages)); continue
                raise
            messages.append(message.model_dump(exclude_none=True)); session.save(messages); ui.usage(usage)
            if interactive: checkpoint()
            if debug: ui.debug(message.model_dump(exclude_none=True))
            if message.content: ui.agent(message.content)
            if not message.tool_calls:
                changed = changed or snapshot() != before
                # Freshness: a recorded pass only counts for the exact workspace it ran against.
                if task.last_verification == 'passed' and task.verified_fingerprint is not None:
                    now = fingerprint()
                    if now is not None and now != task.verified_fingerprint:
                        task.emit('VerificationStale'); task.last_verification = None
                if changed and task.last_verification != 'passed':
                    blocked = task.last_verification == 'blocked'
                    if task.counts['RepairStarted'] >= task.max_repairs or task.state == 'REPAIRING':
                        task.finish(False, 'No successful verification', outcome='blocked' if blocked else 'unverified'); break
                    if task.counts['VerificationReminder']:
                        task.finish(False, 'Verification unavailable', outcome='blocked' if blocked else 'unverified'); break
                    messages.append({'role':'user','content':'Changes are not verified. Run verify_project or explain why verification cannot be performed.'})
                    task.emit('VerificationReminder'); continue   # one bounded follow-up
                if task.last_verification == 'failed':
                    task.finish(False, 'Model finished', outcome='failed')
                else:
                    task.finish(True, 'Model finished', outcome='verified' if changed else 'no_changes')
                break
            for call in message.tool_calls:
                if interactive: checkpoint()
                name = call.function.name
                # A spent tool/time budget answers the call instead of running it, so every call keeps a result.
                if task.tool_exhausted():
                    messages.append({'role':'tool','tool_call_id':call.id,'content':'Blocked: tool/time budget exhausted'}); session.save(messages); continue
                was_failed = task.state == 'VERIFYING' and task.last_verification == 'failed'
                if name in ('write_file','str_replace') and was_failed:
                    if task.counts['RepairStarted'] >= task.max_repairs:
                        result = 'Blocked: repair limit reached'
                        task.emit('ToolCompleted', tool=name, tool_call_id=call.id, status='blocked', category='REPAIR_LIMIT', result=result)
                        messages.append({'role':'tool','tool_call_id':call.id,'content':result}); session.save(messages); continue
                    task.transition('REPAIRING'); task.emit('RepairStarted', attempt=task.counts['RepairStarted'] + 1)
                elif name == 'bash' and was_failed and task.counts['RepairStarted'] >= task.max_repairs:
                    # Reading to investigate is still allowed after the limit; mutating commands are not.
                    import json as _json
                    try: command = _json.loads(call.function.arguments).get('command', '')
                    except (ValueError, AttributeError): command = ''
                    if permissions.decide(command) != 'allow':
                        result = 'Blocked: repair limit reached'
                        task.emit('ToolCompleted', tool=name, tool_call_id=call.id, status='blocked', category='REPAIR_LIMIT', result=result)
                        messages.append({'role':'tool','tool_call_id':call.id,'content':result}); session.save(messages); continue
                elif name in ('write_file','str_replace') and task.state not in ('IMPLEMENTING','REPAIRING'):
                    task.transition('IMPLEMENTING')
                elif name in ('read_file','list_files','task','bash') and task.state == 'PLANNING': task.transition('EXPLORING')
                tool_before = snapshot() if name == "bash" else None
                task.last_event.pop('PermissionDecision', None)
                task.emit('ToolStarted', tool=name, tool_call_id=call.id, llm_call_id=task.current_llm_call)
                t0 = time.perf_counter()
                active_tool = (name, call.id, t0)
                args, result = execute(call)
                duration = round(time.perf_counter() - t0, 3)
                status, category = classify_result(result)
                if name in ('write_file','str_replace') and result.startswith(('Wrote ','Replaced ')):
                    changed = True; task.last_verification = None
                if name == 'bash':
                    after = snapshot()
                    if after != tool_before:
                        changed = True; task.last_verification = None
                        if was_failed and task.state == 'VERIFYING':   # a mutating shell command is a repair
                            task.transition('REPAIRING'); task.emit('RepairStarted', attempt=task.counts['RepairStarted'] + 1)
                if name == 'verify_project' and task.counts['RepairStarted'] > task.counts['RepairCompleted']:
                    task.emit('RepairCompleted', verification=task.last_verification)
                model_result = result
                perm = task.last_event.get('PermissionDecision', {})
                task.emit('ToolCompleted', tool=name, tool_call_id=call.id, status=status, category=category,
                          permission=perm.get('action'), duration=duration, result=result[:1000],
                          path=args.get('path') if isinstance(args,dict) else None)
                messages.append({'role':'tool','tool_call_id':call.id,'content':model_result}); session.save(messages)
                active_tool = None
                ui.tool(name,args,result)
    except KeyboardInterrupt as exc:
        task.next_instruction = getattr(exc, "instruction", "")
        if active_tool:
            name, call_id, started = active_tool
            task.emit("ToolInterrupted", tool=name, tool_call_id=call_id, duration=round(time.perf_counter()-started,3))
        task.emit("UserInterrupted", reason="user requested stop", redirected=bool(task.next_instruction))
        TODOS.clear()
        repair_pairing(messages, "Interrupted: tool was not completed; side effects may exist.")
        messages.append({"role":"user", "content":"Stop the previous task. Do not resume it unless I explicitly ask."})
        task.finish(False, 'Interrupted by user', outcome='interrupted'); ui.note('Interrupted; no further tools will run for this task.')
    except LLMError as exc:
        task.finish(False, exc.category, outcome='model_error'); ui.note(f'Model call failed ({exc.category}): {exc}')
    except Exception as exc:
        task.finish(False, type(exc).__name__, outcome='error'); ui.note(f'Task failed: {exc}')
    finally:
        try:
            # Any path out of the loop must leave tool calls paired with results.
            repair_pairing(messages)
            session.save(messages)
            if before is not None:
                task.emit("WorkspaceDiff", files=diff_snapshots(before, snapshot()))
        finally:
            ACTIVE.reset(token)
        history.sweep(); history.strip(messages)
    return usage, task
