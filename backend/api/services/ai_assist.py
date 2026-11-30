"""AI assist (ADR-039): suggestion only. Nothing here decides who does what.

Two uses, both optional and both safe to switch off:
  - intake: a description in, suggested form fields out. Saved by nobody until a person
    presses Save. Anything odd in the answer rejects the whole suggestion.
  - explanations: the day's summary, or "why not technician X for job Y?". Always
    answered: the AI's wording is used only if every number and name in it is in the
    facts; otherwise the template sentence is shown.
Only the job description (intake) or job titles, technician names and planning numbers
(explanations) ever leave the system; never customer names, phones or addresses.
"""

import hashlib
import json
import logging
import re
from datetime import date

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.utils.module_loading import import_string

from ai.base import AIError
from ai.check import check_grounded
from ai.prompts import EXPLAIN_SYSTEM, INTAKE_SYSTEM
from dispatch_engine.explanations import minutes_text, why_not
from dispatch_engine.types import Reason, ReasonCode

from ..models import Job, JobCategory, JobPriority, JobStatus

log = logging.getLogger("ai")

CATEGORIES = frozenset(JobCategory.values)
PRIORITIES = frozenset(JobPriority.values)
_KEYS = ("title", "category", "is_urgent", "priority", "estimated_duration_minutes")
_CACHE_SECONDS = 24 * 3600


class AIUnavailable(Exception):
    """The provider failed, or the feature has no provider. `str()` says why."""


class AISuggestionRejected(Exception):
    """The provider answered, but not with a usable suggestion."""


class AIQuotaExceeded(Exception):
    """The organization used its monthly allowance."""


class NotInPlan(Exception):
    """The job has no technician, so there is no plan decision to explain."""


PROVIDERS = {
    "gemini": "ai.gemini.GeminiAssistant",
    "openai": "ai.openai_compat.OpenAICompatibleAssistant",  # OpenAI, Groq, Ollama, ...
}


def get_assistant():
    """The provider in settings.AI_ASSISTANT_CLASS: a short name above, or any dotted path."""
    name = settings.AI_ASSISTANT_CLASS
    return import_string(PROVIDERS.get(name, name))()


# ---- allowance ------------------------------------------------------------------
def _quota_key(organization, today: date | None = None) -> str:
    today = today or timezone.now().date()
    return f"ai-calls:{organization.pk}:{today:%Y-%m}"


def _spend(organization) -> None:
    """Count one provider call, or raise AIQuotaExceeded."""
    cap = int(settings.AI_MONTHLY_CAP_PER_ORG)
    key = _quota_key(organization)
    cache.add(key, 0, timeout=40 * 24 * 3600)
    used = cache.get(key, 0)
    if used >= cap:
        raise AIQuotaExceeded()
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, timeout=40 * 24 * 3600)


def _call(organization, *, system: str, prompt: str, json_mode: bool) -> str:
    _spend(organization)
    try:
        reply = get_assistant().generate(
            system=system, prompt=prompt, json_mode=json_mode
        )
    except (AIError, ImportError) as error:
        log.warning("ai call failed: org %s: %s", organization.pk, error)
        raise AIUnavailable(str(error)) from error
    log.info(
        "ai call: org %s, %d chars in, %d out", organization.pk, len(prompt), len(reply)
    )
    return reply


# ---- intake ---------------------------------------------------------------------
def parse_suggestion(raw: str) -> dict:
    """Validate the model's answer. Unknown keys are dropped; anything odd rejects it all."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
    except ValueError:
        raise AISuggestionRejected("not JSON") from None
    if not isinstance(data, dict):
        raise AISuggestionRejected("not an object")
    title = data.get("title")
    minutes = data.get("estimated_duration_minutes")
    if not (isinstance(title, str) and 1 <= len(title.strip()) <= 100):
        raise AISuggestionRejected("title")
    if data.get("category") not in CATEGORIES:
        raise AISuggestionRejected("category")
    if not isinstance(data.get("is_urgent"), bool):
        raise AISuggestionRejected("is_urgent")
    if data.get("priority") not in PRIORITIES:
        raise AISuggestionRejected("priority")
    if not (
        isinstance(minutes, int)
        and not isinstance(minutes, bool)
        and 1 <= minutes <= 1440
    ):
        raise AISuggestionRejected("duration")
    return {key: data[key] for key in _KEYS}


def suggest_job(*, organization, description: str) -> dict:
    if not organization.ai_intake_enabled:
        raise AIUnavailable()
    system = INTAKE_SYSTEM.replace(
        "CATEGORIES_HERE", " | ".join(f'"{c}"' for c in sorted(CATEGORIES))
    )
    prompt = f"Customer description:\n<<<{description}>>>"
    return parse_suggestion(
        _call(organization, system=system, prompt=prompt, json_mode=True)
    )


# ---- explanations ---------------------------------------------------------------
def _name(technician) -> str:
    return technician.user.full_name or technician.user.email


def _day_facts(organization, plan_date: date) -> dict:
    jobs = list(
        Job.objects.for_organization(organization)
        .filter(
            scheduled_date=plan_date,
            technician__isnull=False,
            status__in=[JobStatus.ASSIGNED, JobStatus.ONGOING, JobStatus.COMPLETED],
        )
        .select_related("technician__user")
        .order_by("technician_id", "sequence_position", "id")
    )
    late, per_tech = [], {}
    for job in jobs:
        per_tech[_name(job.technician)] = per_tech.get(_name(job.technician), 0) + 1
        slack = (job.plan_explanation or {}).get("slack_minutes")
        if slack is not None and slack < 0:
            late.append(
                {
                    "job": job.title,
                    "technician": _name(job.technician),
                    "minutes_late": round(-slack),
                    "late_by": minutes_text(-slack),
                }
            )
    return {
        "date": plan_date.isoformat(),
        "jobs_planned": len(jobs),
        "technicians_used": len(per_tech),
        "jobs_per_technician": [
            {"technician": n, "jobs": c} for n, c in per_tech.items()
        ],
        "late_jobs": late,
    }


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _day_template(facts: dict) -> str:
    text = (
        f"Planned {_plural(facts['jobs_planned'], 'job')} for {facts['date']} "
        f"across {_plural(facts['technicians_used'], 'technician')}."
    )
    late = facts["late_jobs"]
    if not late:
        return text + " No job is expected to be late."
    parts = [f"{x['job']} with {x['technician']}, {x['late_by']} late" for x in late]
    return (
        text + f" {_plural(len(late), 'job')} expected late: " + "; ".join(parts) + "."
    )


def _why_not_facts(organization, job_id: int, technician_id: int) -> tuple[dict, str]:
    from ..models import Technician

    job = (
        Job.objects.for_organization(organization)
        .select_related("technician__user")
        .get(pk=job_id)
    )
    if job.technician is None:
        raise NotInPlan()
    asked = (
        Technician.objects.for_organization(organization)
        .select_related("user")
        .filter(pk=technician_id)
        .first()
    )
    if asked is None:
        raise NotInPlan()
    chosen, asked_name = _name(job.technician), _name(asked)
    facts = {
        "job": job.title,
        "chosen_technician": chosen,
        "asked_technician": asked_name,
    }
    stored = job.plan_explanation
    if not stored:
        facts["how"] = "assigned by a dispatcher"
        return (
            facts,
            f"{job.title} was assigned to {chosen} by a dispatcher, not by the planner, so {asked_name} was not compared.",
        )
    if asked.pk == job.technician_id:
        return facts, f"{chosen} is the technician the planner chose for {job.title}."
    for item in stored.get("reasons", []):
        if item.get("facts", {}).get("technician_id") == asked.pk and item["code"] in {
            ReasonCode.UNAVAILABLE,
            ReasonCode.SKILL_MISMATCH,
            ReasonCode.DAILY_LIMIT,
            ReasonCode.AFTER_CLOSING,
        }:
            reason = why_not(
                Reason(ReasonCode(item["code"]), item["facts"]), asked_name
            )
            facts["recorded_reason"] = reason
            return facts, f"{reason}, so {job.title} went to {chosen}."
    facts["how"] = "ranked lower than the chosen technician"
    return (
        facts,
        f"{asked_name} could take {job.title} but ranked below the chosen technician, {chosen}, on travel, workload and deadline.",
    )


def explain_plan(
    *,
    organization,
    plan_date: date,
    job_id: int | None = None,
    technician_id: int | None = None,
) -> dict:
    if job_id is not None:
        facts, template = _why_not_facts(organization, job_id, technician_id)
        question = "Why was the asked technician not chosen for this job?"
    else:
        facts = _day_facts(organization, plan_date)
        template = _day_template(facts)
        question = "Summarize the day's plan for the dispatcher."
    if not (settings.AI_ENABLED and organization.ai_explain_enabled):
        return {"text": template, "source": "template"}

    facts_text = json.dumps(facts, sort_keys=True)
    key = (
        "ai-explain:"
        + hashlib.sha256(
            f"{organization.pk}|{question}|{facts_text}".encode()
        ).hexdigest()
    )
    cached = cache.get(key)
    if cached:
        return {"text": cached, "source": "ai"}
    prompt = f"Task: {question}\nFacts:\n{facts_text}"
    try:
        reply = _call(
            organization, system=EXPLAIN_SYSTEM, prompt=prompt, json_mode=False
        ).strip()
    except (AIUnavailable, AIQuotaExceeded):
        return {"text": template, "source": "template"}
    problems = check_grounded(reply, facts_text)
    if problems:
        log.warning(
            "ai text rejected: org %s: %s", organization.pk, "; ".join(problems)
        )
        return {"text": template, "source": "template"}
    cache.set(key, reply, _CACHE_SECONDS)
    return {"text": reply, "source": "ai"}
