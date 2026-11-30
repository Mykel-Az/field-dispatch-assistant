# ADR-039: AI assist is suggestion-only and outside the decision path

Date: 2026-11-29 · Status: Superseded by [ADR-045](045-ai-assist-removed.md) · Builds on [ADR-019](019-engine-never-sees-customer-details.md)

## Context
The product exists to help dispatchers decide faster and better. Two places have a
real cost today: typing a job in (the dispatcher reads a customer's words and fills
eight fields) and understanding the plan (reasons are codes and templated sentences).
A language model is good at both. It is also unpredictable, can be down, is rate
limited on a free tier, and the planner's value is that it is deterministic,
testable and explainable. The rule has to keep the second without losing the first.

## Decision
1. **AI never decides.** Assignment, scoring, sequencing and replanning do not read
   AI output. The two uses below only suggest or word things.
2. **Job intake** (`POST /api/jobs/suggest/`): the description goes in, suggested
   title, category, urgency, priority and duration come out. Output must be JSON
   with a category from the enum, a title of at most 100 characters, a boolean
   urgency, a known priority and a duration of 1-1440 minutes. Anything else rejects
   the whole suggestion (422). Nothing is saved: the dispatcher accepts or edits each
   field on the form.
3. **Explanations** (`POST /api/schedule/explain/`): the engine's structured facts go
   in (counts, late jobs, reasons), a short text comes out. Every number and every
   mid-sentence name in the text must appear in the facts (`ai.check`). If not, or if
   the call fails or is capped, the template wording of the same facts is returned.
   The endpoint always answers 200 with usable text and says which wrote it (`source`).
4. **Data rule** (extends ADR-019): intake sends the description only; explanations
   send facts with job titles and technician names. Never customer name, phone or
   address, never the stored sentence.
5. **Provider behind an interface** (`ai.base.TextAssistant`), like geocoding: Google
   Gemini free tier in production, a fake in tests and CI, an always-failing default
   when nothing is configured. Settings: `AI_ENABLED`, `AI_ASSISTANT_CLASS`,
   `AI_MONTHLY_CAP_PER_ORG`, `GEMINI_API_KEY`, `GEMINI_MODEL`.
6. **Limits:** a per-user rate (`ai` throttle scope) and a per-organization monthly
   cap on provider calls. One explanation call per plan state: repeats are cached.
7. **Observability:** one log line per call with the outcome (ok, rejected, failed,
   capped), ids only, no text. These counts go in the design document.
8. **Switch:** `GET /api/ai/status/` lets pages hide their AI buttons when it is off.

## Alternatives considered
- **Let the model pick technicians**: less explainable, not reproducible, not testable
  with property tests, and the cost of one bad call is a wrong dispatch.
- **Free text in, free text out with no check**: simplest, but one invented number in
  an explanation would be believed because it sits next to real ones.
- **A paid provider**: more reliable, but this is a student project with no budget.

## Trade-offs
- The grounding check is strict (numbers and names only). It cannot catch a
  sentence that is wrong in meaning but uses only known numbers and names. It makes
  the AI text a convenience over facts that are shown anyway.
- Free tiers have small limits and may use prompts to improve the provider's products.
  Demo data only. Moving to a paid or self-hosted model is a settings change.
- The monthly counter lives in the shared cache (database cache in production); it
  is approximate under concurrency, which is acceptable for a cap.
- Revisit trigger: real customer data in production, or a need for the model to see
  more than the facts above. Both need a new ADR and a provider with a data-use agreement.

## Implementation notes (TIME label: written after the ADR was drafted)
- **Plug and play.** Off unless `AI_ENABLED=true`; with it off the app is exactly as
  before (the buttons are hidden, `/api/jobs/suggest/` answers 503, explanations are the
  template wording). To remove the feature: delete `backend/ai/`, `api/ai_views.py`,
  `api/services/ai_assist.py`, the three URL lines and the two front-end components.
- `ai/` imports nothing from Django, the API or the engine (import-linter contract).
  The categories in the intake prompt come from `JobCategory` at call time, so a new
  trade needs no prompt edit; `other` is offered when nothing fits.
- The key travels in a header, never in a URL, and is not logged.
- The monthly counter is a cache counter (no migration), keyed by organization and month.
- **Not verified here:** the live Gemini call. The sandbox cannot reach the provider, so
  the adapter is tested against recorded response shapes with an injected fetch. The first
  real call is part of the manual pre-demo check; if it fails, the user sees the manual
  form or the template wording and nothing else changes.

## Update (same day): any provider, and switches in the app
- **Not tied to Gemini.** `AI_ASSISTANT_CLASS` takes a short name or any dotted path:
  `gemini` (`GEMINI_API_KEY`, `GEMINI_MODEL`) or `openai` (`ai.openai_compat`), which speaks
  the OpenAI chat-completions protocol and so reaches OpenAI, Groq, OpenRouter, Together,
  Mistral, DeepSeek, Anthropic's compatibility endpoint and local servers (Ollama, LM Studio,
  vLLM). Set `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` (and `AI_JSON_MODE=false` for a server
  that rejects a JSON reply format). Changing provider or model is a setting, not a code change.
  Example for Groq: `AI_ASSISTANT_CLASS=openai AI_BASE_URL=https://api.groq.com/openai/v1
  AI_API_KEY=... AI_MODEL=<a model Groq lists>`.
- **Switches in the app.** Organization settings has two checkboxes, "Suggest job details" and
  "Explain the plan" (Migration 0018, both default on). They only matter when the server's
  `AI_ENABLED` is on; with it off the section says so. `/api/ai/status/` now returns
  `enabled`, `intake` and `explain`, and the server enforces the switches, not only the buttons.
- Minutes in AI and plan wording follow the same rule as the screens: under an hour in
  minutes, from an hour up in hours and minutes ("1 h 25 min").
