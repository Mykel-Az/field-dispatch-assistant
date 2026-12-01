# ADR-039: AI assist as an optional, suggestion-only feature (built, then removed)

## Outcome
This feature was designed and built, then removed before submission
([ADR-045](045-ai-assist-removed.md)). **The product has no AI features.** This
page records the design so it can be revisited.

## Context
Two places cost dispatchers time: typing in a job from a customer's words, and
understanding a plan expressed as reason codes. A language model helps with both,
but it is unpredictable, can be unavailable and is rate limited on free tiers,
while the planner's value is being deterministic, testable and explainable.

## The design
- **AI never decides.** Assignment, scoring, sequencing and replanning do not read
  AI output.
- **Job intake:** from a description, suggest title, category, urgency, priority and
  duration. Output is validated strictly and the dispatcher accepts or edits it.
- **Plan summary:** reword the engine's structured facts. Every number and name must
  appear in those facts, otherwise the template wording is shown.
- **Data rule:** never send customer name, phone or address
  ([ADR-019](019-engine-never-sees-customer-details.md)).
- **Provider behind an interface**, with a fake in tests, per-user rate limits, a
  monthly cap per organization, switches to turn it off, and ids-only logging.

## Alternatives considered
- **Let the model pick technicians**: not reproducible, less explainable, and one
  bad answer is a wrong dispatch.
- **Free text with no check**: one invented number would be believed.
- **A paid provider**: no budget.

## Trade-offs
- The grounding check could not catch a sentence that used only real numbers and
  names but was wrong in meaning.
- Free tiers have small limits and may use prompts to improve the provider's
  products.
