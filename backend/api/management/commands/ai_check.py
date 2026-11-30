"""Try the configured AI provider once and say plainly what happens.

    python manage.py ai_check

Run it on the server (or in the deploy shell) when the Suggest or Summarise buttons
fail: it shows which settings the process sees and the provider's own error message.
"""

import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ai.base import AIError
from api.services import ai_assist
from api.services.ai_assist import CATEGORIES


class Command(BaseCommand):
    help = "Send one small request to the configured AI provider and report the result."

    def handle(self, *args, **options):
        out = self.stdout.write
        out(f"AI_ENABLED         = {settings.AI_ENABLED}")
        out(f"AI_ASSISTANT_CLASS = {settings.AI_ASSISTANT_CLASS}")
        if not settings.AI_ENABLED:
            raise CommandError(
                "AI_ENABLED is not 'true' in this process: the buttons stay off."
            )
        try:
            assistant = ai_assist.get_assistant()
        except (ImportError, AttributeError) as error:
            raise CommandError(f"cannot load the provider class: {error}") from error
        out(
            f"provider           = {type(assistant).__name__}, model {getattr(assistant, 'model', '?')}"
        )
        system = ai_assist.INTAKE_SYSTEM.replace(
            "CATEGORIES_HERE", " | ".join(f'"{c}"' for c in sorted(CATEGORIES))
        )
        try:
            raw = assistant.generate(
                system=system,
                prompt="Customer description:\n<<<Boiler is leaking water and there is a smell of gas>>>",
                json_mode=True,
            )
        except AIError as error:
            raise CommandError(f"the provider call failed: {error}") from error
        out(f"raw answer         = {raw!r}")
        try:
            out("parsed suggestion = " + json.dumps(ai_assist.parse_suggestion(raw)))
        except ai_assist.AISuggestionRejected as error:
            raise CommandError(
                f"the answer came back but was not usable: {error}"
            ) from error
        out(self.style.SUCCESS("OK: the provider works."))
