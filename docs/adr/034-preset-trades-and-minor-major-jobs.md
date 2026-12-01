# ADR-034: Preset trades as skills, and minor/major jobs

## Context
Three skills were too few for a field-service business, and one skill per job
category was too strict: a handyman can change a socket, but only an electrician
should rewire a panel.

## Decision
- **Twelve preset trades** as skills, each with a matching job category:
  Contractors & Handymen, Plumbers, Electricians, Heating & Air Conditioning,
  Appliances and Repair, Roofing, Locksmiths, Painters, Landscaping, Tree Services,
  Home Cleaning, Movers. Each category has one specialist skill.
- **Each job is Minor or Major** (default Major). A major job accepts the
  specialist only. A minor job also accepts helper skills
  (`CandidateSkillRule.minor_only`).
- The planner is unchanged: it matches technician skills to the job's acceptable
  skills. Minor or major only decides which skills are pre-selected; the dispatcher
  can still tick any.
- `GET /job-categories/` returns the skill ids for each category, so the form
  follows the server's rules.

### Who may also do a minor job (data, editable without code changes)
| Category | Also accepted for a minor job |
|---|---|
| Electricians | Contractors & Handymen, Appliances and Repair |
| Heating & Air Conditioning, Appliances and Repair, Plumbers, Roofing, Locksmiths, Painters | Contractors & Handymen |
| Tree Services | Landscaping |
| Contractors & Handymen, Landscaping, Home Cleaning, Movers | none |

## How we got here
Fifteen trades were seeded first. Florists, Nurseries & Gardening and Furniture
Stores describe businesses, not technician skills, so they were retired
([ADR-037](037-new-kinds-of-work-and-retiring-business-trades.md)).

## Alternatives considered
- **One flat skill list**: a handyman could never take a small electrical job, or an
  electrician would be wasted on a socket.
- **Skill levels per technician**: more to maintain and explain; the job-side rule
  gives the same result with one table.

## Trade-offs
- The helper mapping is a sensible default, not a trade standard.
- Preset rules are shared by every organization and cannot be edited in the app.
  Organizations add their own skills instead
  ([ADR-035](035-custom-skills-per-organization.md)).
- Default job durations are rough estimates.
- Existing jobs became Major, so none suddenly accepted more people.
