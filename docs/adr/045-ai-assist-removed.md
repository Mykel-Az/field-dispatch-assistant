# ADR-045: AI assist removed before submission

## Context
The optional AI feature ([ADR-039](039-ai-assist-suggestion-only.md)) did not work
in manual testing: the job suggestion always failed and the plan summary always fell
back to standard wording. The live provider could not be diagnosed in the time
left, and the automated tests covered only a fake provider.

## Decision
Remove it entirely: the package, its endpoints, the organization switches, the
settings and the buttons. The planner never depended on it.

## Alternatives considered
- **Ship it switched off**: unverified code and controls would remain in a product
  that could not demonstrate them.

## Trade-offs
- The product loses the intake shortcut and the plain summary. Both are listed as
  future work.
- Nothing in the product sends data to an AI service.
