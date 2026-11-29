# """The AI package on its own: provider request and parsing, the fake, the grounding check.
# No Django, no network."""

# import json

# import pytest

# from ai.base import AIError, UnavailableAssistant
# from ai.check import check_grounded
# from ai.fake import FakeAssistant
# from ai.gemini import GeminiAssistant

# FACTS = json.dumps(
#     {
#         "date": "2026-11-02",
#         "jobs_planned": 3,
#         "technicians_used": 2,
#         "late_jobs": [
#             {"job": "AC not cooling", "technician": "Dana Reyes", "minutes_late": 12}
#         ],
#     }
# )


# # ---- Gemini adapter ---------------------------------------------------------
# def answer(text):
#     return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]})


# def gemini(body, seen=None):
#     def fetch(url, data):
#         if seen is not None:
#             seen.append((url, json.loads(data)))
#         return body

#     return GeminiAssistant(api_key="k", model="m", fetch=fetch)


# def test_the_request_has_the_system_prompt_the_user_prompt_and_json_mode():
#     seen = []
#     gemini(answer("{}"), seen).generate(system="S", prompt="P", json_mode=True)
#     url, body = seen[0]
#     assert url.endswith("/models/m:generateContent") and "key=" not in url
#     assert body["systemInstruction"]["parts"][0]["text"] == "S"
#     assert body["contents"][0]["parts"][0]["text"] == "P"
#     assert body["generationConfig"]["responseMimeType"] == "application/json"


# def test_text_mode_does_not_ask_for_json():
#     seen = []
#     gemini(answer("hi"), seen).generate(system="S", prompt="P")
#     assert "responseMimeType" not in seen[0][1]["generationConfig"]


# def test_the_text_of_the_first_candidate_is_returned():
#     assert gemini(answer("hello")).generate(system="S", prompt="P") == "hello"


# @pytest.mark.parametrize(
#     "body", ["<html>502</html>", "{}", '{"candidates": []}', answer("   ")]
# )
# def test_unexpected_or_empty_answers_are_ai_errors(body):
#     with pytest.raises(AIError):
#         gemini(body).generate(system="S", prompt="P")


# def test_no_key_never_calls_out():
#     called = []
#     assistant = GeminiAssistant(api_key="", fetch=lambda *a: called.append(1))
#     assistant.api_key = ""
#     with pytest.raises(AIError):
#         assistant.generate(system="S", prompt="P")
#     assert called == []


# def test_http_failures_become_ai_errors(monkeypatch):
#     import urllib.error

#     def boom(*args, **kwargs):
#         raise urllib.error.HTTPError("http://x", 429, "Too Many", {}, None)

#     monkeypatch.setattr("urllib.request.urlopen", boom)
#     with pytest.raises(AIError, match="429"):
#         GeminiAssistant(api_key="k").generate(system="S", prompt="P")


# def test_the_unavailable_default_always_fails():
#     with pytest.raises(AIError):
#         UnavailableAssistant().generate(system="S", prompt="P")


# # ---- the fake ---------------------------------------------------------------
# def test_the_fake_reads_a_job_description_into_json():
#     prompt = "Description:\n<<<\nThe AC is blowing warm air. Elderly resident.\n>>>"
#     data = json.loads(
#         FakeAssistant().generate(system="", prompt=prompt, json_mode=True)
#     )
#     assert data["category"] == "hvac" and data["is_urgent"] is False
#     gas = "<<<\nGas smell near the furnace\n>>>"
#     assert json.loads(FakeAssistant().generate(system="", prompt=gas, json_mode=True))[
#         "is_urgent"
#     ]


# def test_the_fake_records_prompts_and_can_fail_on_demand():
#     fake = FakeAssistant(fail=True)
#     with pytest.raises(AIError):
#         fake.generate(system="S", prompt="P")
#     assert fake.calls[0]["prompt"] == "P"


# # ---- the grounding check ----------------------------------------------------
# def test_a_text_that_uses_only_the_facts_passes():
#     text = "Planned 3 jobs across 2 technicians on 2026-11-02. AC not cooling is 12 min late with Dana Reyes."
#     assert check_grounded(text, FACTS) == []


# def test_an_invented_number_is_caught():
#     problems = check_grounded("Planned 4 jobs across 2 technicians.", FACTS)
#     assert problems == ["number 4 is not in the facts"]


# def test_an_invented_name_is_caught_but_a_capital_at_the_start_is_not():
#     assert check_grounded("Marcus is late.", FACTS) == []  # first word of a sentence
#     assert check_grounded("It was Marcus who is late.", FACTS) == [
#         "name Marcus is not in the facts"
#     ]


# def test_possessives_and_month_names_are_fine():
#     assert check_grounded("It is Dana's job on November 2.", FACTS) == []


# @pytest.mark.parametrize(
#     "bad", ["", "   ", "x" * 1300, "See https://x.example", "**bold**"]
# )
# def test_empty_long_and_markup_texts_are_refused(bad):
#     assert check_grounded(bad, FACTS)
