"""The AI package on its own: provider request and parsing, the fake, the grounding check.
No Django, no network."""

import json

import pytest

from ai.base import AIError, UnavailableAssistant
from ai.check import check_grounded
from ai.fake import FakeAssistant
from ai.gemini import GeminiAssistant

FACTS = json.dumps(
    {
        "date": "2026-11-02",
        "jobs_planned": 3,
        "technicians_used": 2,
        "late_jobs": [
            {"job": "AC not cooling", "technician": "Dana Reyes", "minutes_late": 12}
        ],
    }
)


# ---- Gemini adapter ---------------------------------------------------------
def answer(text):
    return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]})


def gemini(body, seen=None):
    def fetch(url, data):
        if seen is not None:
            seen.append((url, json.loads(data)))
        return body

    return GeminiAssistant(api_key="k", model="m", fetch=fetch)


def test_the_request_has_the_system_prompt_the_user_prompt_and_json_mode():
    seen = []
    gemini(answer("{}"), seen).generate(system="S", prompt="P", json_mode=True)
    url, body = seen[0]
    assert url.endswith("/models/m:generateContent") and "key=" not in url
    assert body["systemInstruction"]["parts"][0]["text"] == "S"
    assert body["contents"][0]["parts"][0]["text"] == "P"
    assert body["generationConfig"]["responseMimeType"] == "application/json"


def test_text_mode_does_not_ask_for_json():
    seen = []
    gemini(answer("hi"), seen).generate(system="S", prompt="P")
    assert "responseMimeType" not in seen[0][1]["generationConfig"]


def test_the_text_of_the_first_candidate_is_returned():
    assert gemini(answer("hello")).generate(system="S", prompt="P") == "hello"


@pytest.mark.parametrize(
    "body", ["<html>502</html>", "{}", '{"candidates": []}', answer("   ")]
)
def test_unexpected_or_empty_answers_are_ai_errors(body):
    with pytest.raises(AIError):
        gemini(body).generate(system="S", prompt="P")


def test_no_key_never_calls_out():
    called = []
    assistant = GeminiAssistant(api_key="", fetch=lambda *a: called.append(1))
    assistant.api_key = ""
    with pytest.raises(AIError):
        assistant.generate(system="S", prompt="P")
    assert called == []


def test_http_failures_become_ai_errors(monkeypatch):
    import urllib.error

    def boom(*args, **kwargs):
        raise urllib.error.HTTPError("http://x", 429, "Too Many", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", boom)
    with pytest.raises(AIError, match="429"):
        GeminiAssistant(api_key="k").generate(system="S", prompt="P")


def test_the_unavailable_default_always_fails():
    with pytest.raises(AIError):
        UnavailableAssistant().generate(system="S", prompt="P")


# ---- the fake ---------------------------------------------------------------
def test_the_fake_reads_a_job_description_into_json():
    prompt = "Description:\n<<<\nThe AC is blowing warm air. Elderly resident.\n>>>"
    data = json.loads(
        FakeAssistant().generate(system="", prompt=prompt, json_mode=True)
    )
    assert data["category"] == "hvac" and data["is_urgent"] is False
    gas = "<<<\nGas smell near the furnace\n>>>"
    assert json.loads(FakeAssistant().generate(system="", prompt=gas, json_mode=True))[
        "is_urgent"
    ]


def test_the_fake_records_prompts_and_can_fail_on_demand():
    fake = FakeAssistant(fail=True)
    with pytest.raises(AIError):
        fake.generate(system="S", prompt="P")
    assert fake.calls[0]["prompt"] == "P"


# ---- the grounding check ----------------------------------------------------
def test_a_text_that_uses_only_the_facts_passes():
    text = "Planned 3 jobs across 2 technicians on 2026-11-02. AC not cooling is 12 min late with Dana Reyes."
    assert check_grounded(text, FACTS) == []


def test_an_invented_number_is_caught():
    problems = check_grounded("Planned 4 jobs across 2 technicians.", FACTS)
    assert problems == ["number 4 is not in the facts"]


def test_an_invented_name_is_caught_but_a_capital_at_the_start_is_not():
    assert check_grounded("Marcus is late.", FACTS) == []  # first word of a sentence
    assert check_grounded("It was Marcus who is late.", FACTS) == [
        "name Marcus is not in the facts"
    ]


def test_possessives_and_month_names_are_fine():
    assert check_grounded("It is Dana's job on November 2.", FACTS) == []


@pytest.mark.parametrize(
    "bad", ["", "   ", "x" * 1300, "See https://x.example", "**bold**"]
)
def test_empty_long_and_markup_texts_are_refused(bad):
    assert check_grounded(bad, FACTS)


# ---- any OpenAI-compatible provider ----------------------------------------
def compat(body, seen=None, **kw):
    from ai.openai_compat import OpenAICompatibleAssistant

    def fetch(url, data):
        if seen is not None:
            seen.append((url, json.loads(data)))
        return body

    kw.setdefault("base_url", "https://llm.example/v1/")
    kw.setdefault("model", "m")
    kw.setdefault("api_key", "k")
    return OpenAICompatibleAssistant(fetch=fetch, **kw)


def chat(text):
    return json.dumps({"choices": [{"message": {"content": text}}]})


def test_openai_style_request_shape():
    seen = []
    compat(chat("{}"), seen).generate(system="S", prompt="P", json_mode=True)
    url, body = seen[0]
    assert url == "https://llm.example/v1/chat/completions"
    assert body["model"] == "m"
    assert body["messages"] == [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "P"},
    ]
    assert body["response_format"] == {"type": "json_object"}


def test_text_mode_and_the_json_switch_send_no_format():
    seen = []
    compat(chat("hi"), seen).generate(system="S", prompt="P")
    compat(chat("hi"), seen, json_mode=False).generate(
        system="S", prompt="P", json_mode=True
    )
    assert all("response_format" not in body for _, body in seen)


def test_the_reply_text_is_returned():
    assert compat(chat("hello")).generate(system="S", prompt="P") == "hello"


@pytest.mark.parametrize(
    "body",
    [
        "<html>",
        "{}",
        '{"choices": []}',
        chat("  "),
        '{"choices":[{"message":{"content":null}}]}',
    ],
)
def test_odd_answers_are_ai_errors(body):
    with pytest.raises(AIError):
        compat(body).generate(system="S", prompt="P")


@pytest.mark.parametrize(
    "kw", [{"base_url": ""}, {"model": ""}, {"base_url": "file:///etc/passwd"}]
)
def test_missing_or_unsafe_settings_never_call_out(kw):
    called = []
    from ai.openai_compat import OpenAICompatibleAssistant

    values = {"base_url": "https://x/v1", "model": "m", **kw}
    assistant = OpenAICompatibleAssistant(fetch=lambda *a: called.append(1), **values)
    with pytest.raises(AIError):
        assistant.generate(system="S", prompt="P")
    assert called == []


def test_the_key_goes_in_a_header_not_the_url(monkeypatch):
    import urllib.request

    from ai.openai_compat import OpenAICompatibleAssistant

    seen = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return chat("ok").encode()

    def fake_open(request, timeout):
        seen["url"], seen["auth"] = (
            request.full_url,
            request.get_header("Authorization"),
        )
        return Reply()

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    OpenAICompatibleAssistant("https://x/v1", "secret", "m").generate(
        system="S", prompt="P"
    )
    assert "secret" not in seen["url"] and seen["auth"] == "Bearer secret"


def test_the_provider_can_be_chosen_by_name(settings):
    from ai.gemini import GeminiAssistant
    from ai.openai_compat import OpenAICompatibleAssistant
    from api.services import ai_assist

    settings.AI_ASSISTANT_CLASS = "openai"
    assert isinstance(ai_assist.get_assistant(), OpenAICompatibleAssistant)
    settings.AI_ASSISTANT_CLASS = "gemini"
    assert isinstance(ai_assist.get_assistant(), GeminiAssistant)
    settings.AI_ASSISTANT_CLASS = "ai.fake.FakeAssistant"
    assert ai_assist.get_assistant().__class__.__name__ == "FakeAssistant"


# ---- diagnosing a provider that "does not work" ---------------------------------
def test_gemini_25_gets_room_to_answer_and_no_thinking():
    body = GeminiAssistant(api_key="k", model="gemini-2.5-flash").build_body(
        "s", "p", True
    )
    config = body["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingBudget": 0}
    assert (
        config["maxOutputTokens"] >= 1024
    )  # thinking tokens no longer cut the JSON off


def test_other_gemini_models_are_not_sent_a_thinking_setting():
    body = GeminiAssistant(api_key="k", model="gemini-2.0-flash").build_body(
        "s", "p", False
    )
    assert "thinkingConfig" not in body["generationConfig"]


def test_the_providers_own_message_is_in_the_error():
    import io
    import urllib.error

    from ai.base import http_error_reason

    error = urllib.error.HTTPError(
        "u", 400, "Bad", {}, io.BytesIO(b'{"error": {"message": "API key not valid."}}')
    )
    reason = http_error_reason(error)
    assert reason.startswith("provider answered 400")
    assert "API key not valid." in reason
    unreadable = urllib.error.HTTPError("u", 503, "x", {}, None)
    assert http_error_reason(unreadable) == "provider answered 503"
    long = urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(b"x" * 5000))
    assert len(http_error_reason(long)) < 260


def test_ai_check_reports_the_provider_error(settings, monkeypatch, capsys):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from api.services import ai_assist

    settings.AI_ENABLED = False
    with pytest.raises(CommandError, match="AI_ENABLED"):
        call_command("ai_check")
    settings.AI_ENABLED = True
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(fail=True))
    with pytest.raises(CommandError, match="fake provider failure"):
        call_command("ai_check")
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant(reply="nope"))
    with pytest.raises(CommandError, match="not usable"):
        call_command("ai_check")
    monkeypatch.setattr(ai_assist, "get_assistant", lambda: FakeAssistant())
    call_command("ai_check")
    assert "OK: the provider works." in capsys.readouterr().out
