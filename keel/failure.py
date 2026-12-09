"""Failure taxonomy for verification runs.

Concept: environment-grounded correctness. "The command exited non-zero" is not
one thing: a failing test, a missing runner, a timeout and an empty suite call
for different reactions. Only TEST_FAILURE / SYNTAX_ERROR / IMPORT_ERROR can be
repaired by editing code, so only those spend repair budget.

Classification is heuristic (exit codes + well-known runner phrases). It is
tested against unittest and pytest output; other runners fall back to
TEST_FAILURE. That is a stated limitation, not a guarantee.
"""
import re

EMPTY = re.compile(r"Ran 0 tests|NO TESTS RAN|no tests ran|collected 0 items|no tests collected", re.I)
RUNNER_MISSING = re.compile(r"command not found|not found$|No module named '?(pytest|unittest|nose)|ENOENT|No such file or directory: '?(npm|node|cargo|go|make)", re.I | re.M)
SYNTAX = re.compile(r"\b(SyntaxError|IndentationError|TabError)\b")
IMPORT = re.compile(r"\b(ModuleNotFoundError|ImportError)\b")

# category -> verification status. 'failed' is the only status that opens a
# repair cycle; 'blocked' and 'unverified' mean the harness could not obtain
# evidence either way, which must never be reported as success.
STATUS = {
    None: "passed",
    "TEST_FAILURE": "failed", "SYNTAX_ERROR": "failed", "IMPORT_ERROR": "failed", "TIMEOUT": "failed",
    "EMPTY_SUITE": "unverified",
    "UNAVAILABLE_RUNNER": "blocked", "PERMISSION_ERROR": "blocked", "TOOL_ERROR": "blocked",
}
REPAIRABLE = {"TEST_FAILURE", "SYNTAX_ERROR", "IMPORT_ERROR"}


def classify_verification(exit_code, output="", *, timed_out=False, denied=False):
    """Return a failure category, or None for a genuine pass."""
    if timed_out:
        return "TIMEOUT"
    if denied:
        return "PERMISSION_ERROR"
    if EMPTY.search(output or ""):
        return "EMPTY_SUITE"          # also catches exit 0 with zero tests
    if exit_code == 0:
        return None
    if exit_code in (126, 127) or RUNNER_MISSING.search(output or ""):
        return "UNAVAILABLE_RUNNER"
    if exit_code == 5 and not output.strip():
        return "EMPTY_SUITE"          # pytest's "no tests collected" code
    if SYNTAX.search(output or ""):
        return "SYNTAX_ERROR"
    if IMPORT.search(output or "") and not re.search(r"\bFAILED\b|\bFAIL:", output or ""):
        return "IMPORT_ERROR"
    return "TEST_FAILURE"
