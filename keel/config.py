"""Settings: real environment variables first, then ~/.agents/env."""

import os
from pathlib import Path

ENV_FILE = Path.home() / ".agents" / "env"

if ENV_FILE.exists():
    for line in ENV_FILE.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())

BASE_URL = os.environ.get("BASE_URL")
API_KEY = os.environ.get("API_KEY")
MODEL = os.environ.get("MODEL", "deepseek/deepseek-v4-flash")

# How much room the model has, and how we spend it.
CONTEXT_WINDOW = int(os.environ.get("CONTEXT_WINDOW", 128_000))
COMPACT_AT = 0.85  # compact once the prompt crosses this much of the window
COMPACT_TO = 0.35  # and cut back to this much, so it does not retrigger soon

# --- Revision 3 additions (all optional, all env-overridable) ---------------
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", 2))             # transient API errors only
REQUEST_RESERVE = int(os.environ.get("REQUEST_RESERVE", 4096))  # tokens kept free for the reply

# Provider-specific request fields (e.g. a prompt-cache key), passed through verbatim as `extra_body`.
# Example: EXTRA_BODY='{"prompt_cache_key": "keel"}'. Must be a JSON object.
import json as _json
try:
    EXTRA_BODY = _json.loads(os.environ.get("EXTRA_BODY") or "{}")
    assert isinstance(EXTRA_BODY, dict)
except (ValueError, AssertionError):
    raise SystemExit("EXTRA_BODY must be a JSON object, e.g. {\"prompt_cache_key\": \"keel\"}")

