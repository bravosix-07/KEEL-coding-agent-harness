"""Inference reliability: error taxonomy, bounded retries, usage normalisation.

Concept: inference abstraction. The OpenAI-compatible SDK raises different
exceptions per failure mode; the loop needs only a category and whether
retrying can help. Auth errors and bad requests are never retried; transient
errors are retried a bounded number of times with exponential backoff.
Retries are NOT counted against the model-call budget (they are not new
reasoning steps) but each is recorded as an event so cost stays observable.
"""
import time


class LLMError(RuntimeError):
    def __init__(self, category, message, retryable=False):
        super().__init__(f"{category}: {message}")
        self.category, self.retryable = category, retryable


def classify(exc):
    """Map an SDK/transport exception to (category, retryable)."""
    name, status, text = type(exc).__name__, getattr(exc, "status_code", None), str(exc).lower()
    if any(s in text for s in ("context_length", "maximum context", "context window", "too many tokens", "prompt is too long")):
        return "CONTEXT_OVERFLOW", False
    if status in (401, 403) or name in ("AuthenticationError", "PermissionDeniedError"):
        return "AUTH", False
    if status == 429 or name == "RateLimitError":
        return "RATE_LIMIT", True
    if "timeout" in name.lower() or isinstance(exc, TimeoutError):
        return "TIMEOUT", True
    if "connection" in name.lower() or isinstance(exc, ConnectionError):
        return "CONNECTION", True
    if status is not None and status >= 500:
        return "SERVER_ERROR", True
    if status in (400, 404, 422) and "tool" in text and any(s in text for s in ("support", "function", "not allowed")):
        return "UNSUPPORTED_CAPABILITY", False
    if status == 404:
        return "MODEL_NOT_FOUND", False
    if status in (400, 422):
        return "BAD_REQUEST", False
    return "UNKNOWN", False


def call_with_retries(fn, max_retries, on_retry=None, sleep=None):
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - classified below
            category, retryable = classify(exc)
            if retryable and attempt < max_retries:
                delay = min(2 ** attempt, 8)
                if on_retry:
                    on_retry(attempt + 1, category, delay)
                (sleep or time.sleep)(delay)
                attempt += 1
                continue
            raise LLMError(category, str(exc)[:300], retryable) from exc


def check_response(response):
    """Raise MALFORMED_RESPONSE unless there is a usable first message."""
    choices = getattr(response, "choices", None)
    if not choices or getattr(choices[0], "message", None) is None:
        raise LLMError("MALFORMED_RESPONSE", "response has no choices[0].message")
    return choices[0].message


def normalize_usage(response):
    """Provider-reported usage. Missing values stay None (unknown), never 0."""
    u = getattr(response, "usage", None)
    pd = getattr(u, "prompt_tokens_details", None)
    cd = getattr(u, "completion_tokens_details", None)
    return {
        "prompt_tokens": getattr(u, "prompt_tokens", None),
        "completion_tokens": getattr(u, "completion_tokens", None),
        "reasoning_tokens": getattr(cd, "reasoning_tokens", None),
        "cached_tokens": getattr(pd, "cached_tokens", None),
    }
