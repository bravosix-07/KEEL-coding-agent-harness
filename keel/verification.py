"""Explicit verification using the same shell sandbox and permission gateway.

Revision 3: outcomes are classified by failure.py, and every result is bound to
the workspace fingerprint it was produced against (verification freshness).
"""
import json, re, time, subprocess
from . import sandbox, history
from .runtime import ACTIVE, emit
from .failure import classify_verification, STATUS
from .changes import fingerprint

def verify_project(command: str) -> str:
    task = ACTIVE.get()
    if task:
        task.transition('VERIFYING')
    emit('VerificationStarted', command=command)
    start = time.monotonic()
    result = {'status':'failed','passed':None,'failed':None,'tests':None,'category':None,'command':command,
              'repair_attempt': task.counts['RepairStarted'] if task else None}
    exit_code, output = None, ''
    try:
        p = sandbox.run(command)
        exit_code, output = p.returncode, p.stdout+p.stderr
        result['exit_code'] = exit_code
        # Only claim counts when the runner actually reports them.
        for key in ('passed','failed'):
            matches = re.findall(r'\b(\d+) '+key+r'\b', output)
            if matches: result[key] = int(matches[-1])
        if result['passed'] is not None or result['failed'] is not None:
            result['tests'] = (result['passed'] or 0)+(result['failed'] or 0)
        result['output'] = history.cap(output)
        category = classify_verification(exit_code, output)
    except subprocess.TimeoutExpired:
        category, result['output'] = 'TIMEOUT', 'Verification timed out'
    except PermissionError as exc:
        category, result['output'] = 'PERMISSION_ERROR', str(exc)
    except Exception as exc:
        category, result['output'] = 'TOOL_ERROR', str(exc)
    result['category'] = category
    result['status'] = STATUS.get(category, 'failed')
    result['duration'] = round(time.monotonic()-start,3)
    # Fingerprint AFTER the command: a verification command may itself modify files.
    result['workspace_fingerprint'] = fingerprint()
    if task:
        task.last_verification = result['status']
        task.verified_fingerprint = result['workspace_fingerprint'] if result['status'] == 'passed' else None
    emit('VerificationCompleted', result=result)
    return json.dumps(result)
