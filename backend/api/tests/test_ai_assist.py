"""AI assist: suggestion only. Intake validation, grounded explanations, fallbacks, caps."""

import datetime
import json

import pytest

from ai.fake import FakeAssistant
from api.models import Job
from api.services import ai_assist
from api.services import jobs as job_service

from .conftest import Role, client_for, make_job, make_user, technician_of

SUGGEST = "/api/jobs/suggest/"
EXPLAIN = "/api/schedule/explain/"
DAY = "2026-11-02"  # the day make_job() puts jobs on


@pytest.fixture
def fake(monkeypatch):
    assistant = FakeAssistant()
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: assistant)
    return assistant


def ask(user, description="The AC is blowing warm air."):
    return client_for(user).post(SUGGEST, {"description": description}, format="json")


# ---- intake: validation -------------------------------------------------------
def good(**over):
    return json.dumps({"title": "AC warm air", "category": "hvac", "is_urgent": False,
                       "priority": "normal", "estimated_duration_minutes": 120, **over})  # fmt: skip


def test_a_good_answer_becomes_suggestions():
    assert ai_assist.parse_suggestion(good())["category"] == "hvac"


def test_a_fenced_answer_is_still_read():
    assert (
        ai_assist.parse_suggestion(f"```json\n{good()}\n```")[
            "estimated_duration_minutes"
        ]
        == 120
    )


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[]",
        good(category="gardening"),
        good(category=None),
        good(title=""),
        good(title="x" * 101),
        good(is_urgent="yes"),
        good(priority="urgent-ish"),
        good(estimated_duration_minutes=0),
        good(estimated_duration_minutes=1441),
        good(estimated_duration_minutes=5000),
        good(estimated_duration_minutes=True),
        good(estimated_duration_minutes="60"),
    ],
)
def test_anything_odd_rejects_the_whole_suggestion(raw):
    with pytest.raises(ai_assist.AISuggestionRejected):
        ai_assist.parse_suggestion(raw)


def test_the_longest_and_shortest_durations_are_accepted():
    assert ai_assist.parse_suggestion(good(estimated_duration_minutes=1440))
    assert ai_assist.parse_suggestion(good(estimated_duration_minutes=1))


def test_unknown_keys_are_dropped():
    data = ai_assist.parse_suggestion(good(status="assigned", technician=3))
    assert set(data) == {
        "title",
        "category",
        "is_urgent",
        "priority",
        "estimated_duration_minutes",
    }


# ---- intake: the endpoint -----------------------------------------------------
def test_a_dispatcher_gets_suggestions_and_nothing_is_saved(dispatcher_a, fake):
    response = ask(dispatcher_a)
    assert response.status_code == 200
    assert response.json()["category"] == "hvac"
    assert Job.objects.count() == 0


def test_only_the_description_is_sent_never_customer_details(dispatcher_a, fake):
    ask(dispatcher_a, "Gas smell near the furnace.")
    prompt = fake.calls[0]["prompt"]
    assert "Gas smell near the furnace." in prompt
    assert fake.calls[0]["json_mode"] is True


def test_a_failing_provider_is_a_503_and_the_form_stays_manual(
    dispatcher_a, monkeypatch
):
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    response = ask(dispatcher_a)
    assert response.status_code == 503
    # the dispatcher (who can fix the setup) is told why, not just "unavailable"
    assert "fake provider failure" in response.json()["detail"]


def test_an_unusable_answer_is_a_422(dispatcher_a, monkeypatch):
    monkeypatch.setattr(
        ai_assist, "get_assistant", lambda: FakeAssistant(reply="sorry, I can't")
    )
    assert ask(dispatcher_a).status_code == 422


def test_the_monthly_cap_is_a_429(dispatcher_a, fake, settings):
    settings.AI_MONTHLY_CAP_PER_ORG = 1
    assert ask(dispatcher_a).status_code == 200
    assert ask(dispatcher_a).status_code == 429


def test_the_cap_is_per_organization(dispatcher_a, fake, settings, org_b):
    settings.AI_MONTHLY_CAP_PER_ORG = 1
    other = make_user(org_b, Role.DISPATCHER, "disp-b@example.com")
    assert ask(dispatcher_a).status_code == 200
    assert ask(other).status_code == 200


def test_switched_off_is_a_503(dispatcher_a, fake, settings):
    settings.AI_ENABLED = False
    assert ask(dispatcher_a).status_code == 503
    assert fake.calls == []
    assert client_for(dispatcher_a).get("/api/ai/status/").json() == {
        "enabled": False,
        "intake": False,
        "explain": False,
    }


def test_status_says_on_when_enabled(dispatcher_a):
    assert client_for(dispatcher_a).get("/api/ai/status/").json() == {
        "enabled": True,
        "intake": True,
        "explain": True,
    }


def test_a_blank_or_huge_description_is_a_400(dispatcher_a, fake):
    assert ask(dispatcher_a, "   ").status_code == 400
    assert ask(dispatcher_a, "x" * 2001).status_code == 400


def test_technicians_and_anonymous_are_refused(technician_a):
    from rest_framework.test import APIClient

    assert ask(technician_a).status_code == 403
    assert client_for(technician_a).post(EXPLAIN, {}, format="json").status_code == 403
    assert (
        APIClient().post(SUGGEST, {"description": "x"}, format="json").status_code
        == 401
    )


# ---- explanations -------------------------------------------------------------
@pytest.fixture
def tech(org_a, technician_a):
    return technician_of(technician_a)


def planned(org, tech, dispatcher, slack=-12.0, title="AC not cooling", position=1):
    """A job the planner placed: stored reasons, arrival and SLA, as a real run leaves it."""
    job = make_job(org, title=title)
    job_service.transition(job, "assigned", dispatcher, technician=tech)
    reasons = [
        {"code": "assigned", "facts": {"technician_id": tech.pk, "job_id": job.pk, "travel_minutes": 12,
                                       "slack_minutes": int(slack), "candidates": 2, "strategy": "balanced"}},
        {"code": "unavailable", "facts": {"technician_id": 999}},
    ]  # fmt: skip
    Job.objects.filter(pk=job.pk).update(
        estimated_arrival=job.slot_start,
        sequence_position=position,
        plan_explanation={
            "reasons": reasons,
            "sentence": f"{title} was chosen.",
            "sla_label": "breach" if slack < 0 else "ok",
            "slack_minutes": slack,
        },
    )
    return Job.objects.get(pk=job.pk)


def explain(user, **body):
    return client_for(user).post(EXPLAIN, {"date": DAY, **body}, format="json")


def test_an_empty_day_still_gets_text(dispatcher_a, fake):
    data = explain(dispatcher_a).json()
    assert data["source"] == "ai"  # the fake's reply has no numbers or names: grounded


def test_a_grounded_ai_summary_is_used(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    fake.reply = "The day has 1 job planned and AC not cooling is 12 min late."
    data = explain(dispatcher_a).json()
    assert data == {"text": fake.reply, "source": "ai"}


def test_arriving_exactly_on_time_is_not_late(dispatcher_a, org_a, tech):
    planned(org_a, tech, dispatcher_a, slack=0)
    facts = ai_assist._day_facts(org_a, datetime.date(2026, 11, 2))
    assert facts["late_jobs"] == []


def test_an_invented_number_falls_back_to_the_template(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    fake.reply = "The day has 7 jobs planned and everything is on time."
    data = explain(dispatcher_a).json()
    assert data["source"] == "template"
    assert "7" not in data["text"] and "12 min late" in data["text"]


def test_an_invented_name_falls_back_to_the_template(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    fake.reply = "The day went well, thanks to Marcus Chen."
    assert explain(dispatcher_a).json()["source"] == "template"


def test_a_failing_provider_gives_the_template(dispatcher_a, org_a, tech, monkeypatch):
    planned(org_a, tech, dispatcher_a)
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    data = explain(dispatcher_a).json()
    assert data["source"] == "template" and "Planned 1 job" in data["text"]


def test_the_same_plan_state_calls_the_provider_once(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    for _ in range(3):
        explain(dispatcher_a)
    assert len(fake.calls) == 1


def test_a_change_to_the_plan_is_explained_again(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    explain(dispatcher_a)
    planned(org_a, tech, dispatcher_a, title="Second job", position=2)
    explain(dispatcher_a)
    assert len(fake.calls) == 2


def test_with_the_feature_off_it_is_the_template_and_no_call(
    dispatcher_a, org_a, tech, fake, settings
):
    settings.AI_ENABLED = False
    planned(org_a, tech, dispatcher_a)
    data = explain(dispatcher_a).json()
    assert data["source"] == "template" and fake.calls == []


def test_the_cap_gives_the_template_not_an_error(
    dispatcher_a, org_a, tech, fake, settings
):
    settings.AI_MONTHLY_CAP_PER_ORG = 0
    planned(org_a, tech, dispatcher_a)
    assert explain(dispatcher_a).json()["source"] == "template"


def test_the_prompt_carries_titles_and_names_only(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    explain(dispatcher_a)
    prompt = fake.calls[0]["prompt"]
    assert "AC not cooling" in prompt
    for private in ("Ada Customer", "1 Main St", "78701"):
        assert private not in prompt


def test_explaining_changes_nothing(dispatcher_a, org_a, tech, fake):
    job = planned(org_a, tech, dispatcher_a)
    before = Job.objects.values().get(pk=job.pk)
    explain(dispatcher_a)
    explain(dispatcher_a, job_id=job.pk, technician_id=tech.pk)
    assert Job.objects.values().get(pk=job.pk) == before


# ---- "why not technician X?" ----------------------------------------------------
@pytest.fixture
def other_tech(org_a):
    return technician_of(
        make_user(org_a, Role.TECHNICIAN, "tech-2@example.com", full_name="Sam Okoye")
    )


def test_a_recorded_rejection_is_the_answer(
    dispatcher_a, org_a, tech, other_tech, monkeypatch
):
    job = planned(org_a, tech, dispatcher_a)
    stored = job.plan_explanation
    stored["reasons"][1]["facts"]["technician_id"] = other_tech.pk
    Job.objects.filter(pk=job.pk).update(plan_explanation=stored)
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    data = explain(dispatcher_a, job_id=job.pk, technician_id=other_tech.pk).json()
    assert data["source"] == "template" and "Sam Okoye is unavailable" in data["text"]


def test_a_technician_with_no_recorded_reason_was_ranked_lower(
    dispatcher_a, org_a, tech, other_tech, monkeypatch
):
    job = planned(org_a, tech, dispatcher_a)
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    text = explain(dispatcher_a, job_id=job.pk, technician_id=other_tech.pk).json()[
        "text"
    ]
    assert "ranked below the chosen technician" in text


def test_a_job_assigned_by_hand_says_so(
    dispatcher_a, org_a, tech, other_tech, monkeypatch
):
    job = make_job(org_a)
    job_service.transition(job, "assigned", dispatcher_a, technician=tech)
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    text = explain(dispatcher_a, job_id=job.pk, technician_id=other_tech.pk).json()[
        "text"
    ]
    assert "by a dispatcher" in text


def test_a_job_that_is_not_in_the_plan_is_a_404(dispatcher_a, org_a, tech, fake):
    job = make_job(org_a)  # unassigned and never seen by the planner
    assert (
        explain(dispatcher_a, job_id=job.pk, technician_id=tech.pk).status_code == 404
    )


def test_another_organizations_job_is_a_404(head_b, org_a, tech, fake):
    job = make_job(org_a)
    assert explain(head_b, job_id=job.pk, technician_id=tech.pk).status_code == 404


def test_job_and_technician_must_come_together(dispatcher_a, fake):
    assert explain(dispatcher_a, job_id=1).status_code == 400


# ---- the organization's own switches ----------------------------------------------
def test_status_follows_the_organizations_switches(dispatcher_a, org_a):
    org_a.ai_intake_enabled = False
    org_a.save()
    got = client_for(dispatcher_a).get("/api/ai/status/").json()
    assert got == {"enabled": True, "intake": False, "explain": True}


def test_intake_off_for_the_organization_is_a_503_and_no_call(
    dispatcher_a, org_a, fake
):
    org_a.ai_intake_enabled = False
    org_a.save()
    assert ask(dispatcher_a).status_code == 503
    assert fake.calls == []


def test_explanations_off_for_the_organization_give_the_template(
    dispatcher_a, org_a, tech, fake
):
    planned(org_a, tech, dispatcher_a)
    org_a.ai_explain_enabled = False
    org_a.save()
    data = explain(dispatcher_a).json()
    assert data["source"] == "template" and fake.calls == []


def test_one_switch_does_not_turn_off_the_other(dispatcher_a, org_a, tech, fake):
    planned(org_a, tech, dispatcher_a)
    org_a.ai_explain_enabled = False
    org_a.save()
    assert ask(dispatcher_a).status_code == 200


def test_the_switches_are_saved_through_the_organization_settings(head_a, org_a):
    api = client_for(head_a)
    current = api.get("/api/organization/").json()
    saved = api.patch(
        "/api/organization/",
        {"version": current["version"], "ai_intake_enabled": False},
        format="json",
    )
    assert saved.status_code == 200
    assert saved.json()["ai_intake_enabled"] is False
    assert saved.json()["ai_explain_enabled"] is True
