# """Deterministic assistant for tests, CI and local development. No network."""

# import json

# from .base import AIError


# class FakeAssistant:
#     """`reply` (a string, or a callable taking the prompt) overrides the default answer.
#     `fail=True` makes every call raise AIError. `calls` records every prompt."""

#     def __init__(self, reply=None, fail=False):
#         self.reply, self.fail, self.calls = reply, fail, []

#     def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
#         self.calls.append({"system": system, "prompt": prompt, "json_mode": json_mode})
#         if self.fail:
#             raise AIError("fake provider failure")
#         if self.reply is not None:
#             return self.reply(prompt) if callable(self.reply) else self.reply
#         return self._intake(prompt) if json_mode else self._text()

#     @staticmethod
#     def _text() -> str:
#         return "The plan is described by the facts provided."

#     @staticmethod
#     def _intake(prompt: str) -> str:
#         text = prompt.lower()
#         urgent = any(w in text for w in ("gas", "spark", "smoke", "fire"))
#         if any(w in text for w in ("outlet", "breaker", "wiring", "light", "panel")):
#             category, minutes = "electrical", 90
#         elif any(w in text for w in ("ac ", "furnace", "heat", "thermostat", "cool")):
#             category, minutes = "hvac", 120
#         else:
#             category, minutes = "appliance", 60
#         body = prompt.split("<<<", 1)[-1].split(">>>", 1)[0].strip()
#         title = (body.split(".")[0] or "Service call")[:70]
#         return json.dumps(
#             {
#                 "title": title,
#                 "category": category,
#                 "is_urgent": urgent,
#                 "priority": "high" if urgent else "normal",
#                 "estimated_duration_minutes": minutes,
#             }
#         )
