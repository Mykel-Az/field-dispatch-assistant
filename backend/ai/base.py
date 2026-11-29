# """The TextAssistant interface (Adapter). Network I/O lives behind it, nothing else.

# Like `geocoding`, this package never imports Django, DRF or dispatch_engine. It only
# turns a prompt into text. What the text means, and whether it may be used, is decided
# by the `api` layer (see api/services/ai_assist.py).
# """

# from typing import Protocol


# class AIError(Exception):
#     """The call could not be completed (no key, timeout, quota, bad response)."""


# class TextAssistant(Protocol):
#     def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
#         """Return the model's text, or raise AIError."""
#         ...


# class UnavailableAssistant:
#     """Safe default: every call fails, so the app falls back to its manual path."""

#     def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
#         raise AIError("no AI provider configured")
