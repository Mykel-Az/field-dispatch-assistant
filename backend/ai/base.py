"""The TextAssistant interface (Adapter). Network I/O lives behind it, nothing else.

Like `geocoding`, this package never imports Django, DRF or dispatch_engine. It only
turns a prompt into text. What the text means, and whether it may be used, is decided
by the `api` layer (see api/services/ai_assist.py).
"""

import contextlib
from typing import Protocol


class AIError(Exception):
    """The call could not be completed (no key, timeout, quota, bad response)."""


def http_error_reason(exc) -> str:
    """ "provider answered 400: API key not valid", not just "400". The provider's own
    message is the quickest way to see a wrong key, a retired model or a quota. It
    never contains our key, and is cut short."""
    detail = ""
    with contextlib.suppress(Exception):  # a body we cannot read changes nothing
        raw = exc.read(2000).decode("utf-8", "replace")
        detail = " ".join(raw.split())[:200]
    return f"provider answered {exc.code}" + (f": {detail}" if detail else "")


class TextAssistant(Protocol):
    def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
        """Return the model's text, or raise AIError."""
        ...


class UnavailableAssistant:
    """Safe default: every call fails, so the app falls back to its manual path."""

    def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
        raise AIError("no AI provider configured")
