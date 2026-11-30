# ADR-045: AI assist removed before submission

Date: 2026-11-30 · Status: Accepted · Supersedes [ADR-039](039-ai-assist-suggestion-only.md)

## Context
ADR-039 added an optional AI plug-in (suggested job fields, plan summaries). In manual testing the suggestion always failed and the summary always fell back to the standard wording. The live provider could not be diagnosed in the time left, and the tests only covered a fake provider.

## Decision
Remove the feature entirely: the `ai` package, the three endpoints, the per-organization switches (migration 0020 drops the two columns), the settings and throttle scope, the Suggest button, the day-summary button and the Settings checkboxes. The planner never depended on it, so nothing else changes.

## Consequences
- Nothing in the product sends data to an outside AI service.
- The grounded-text idea and the plug-in structure stay documented in ADR-039 as design history.
- Listed as cut work in `design-and-testing.md` (future work).
