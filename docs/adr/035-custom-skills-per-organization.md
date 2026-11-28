# ADR-035: Custom skills, owned by one organization

Date: 2026-11-28 · Status: Accepted · Builds on ADR-034

## Context
The preset trades will not cover every business (pool cleaning, solar, pest
control). A dispatcher must be able to add a skill on the technician form and the new-job
form, and the planner must still assign the job correctly.

## Decision
- `Skill.organization` is a nullable foreign key: null means a preset everyone sees; set
  means a custom skill only that organization sees and can use.
- `POST /api/skills/` (dispatcher) creates a skill. The name is trimmed and must be 2-60
  characters. A name that matches a preset or one of the organization's own skills,
  ignoring case, returns the existing skill (200) instead of creating a look-alike.
- Every skill id in a request (technician skills, job acceptable skills, rules) is checked
  against the skills the caller can see. Another organization's skill id is rejected as
  not existing, as with every other tenant-scoped object.
- Two database constraints back this: preset names unique ignoring case; names unique
  ignoring case per organization. A race between two requests falls back to the existing
  row.
- **The planner needed no change.** A job carries the ids of the skills that may do it; a
  technician carries the ids they have; the FILTER step matches them. A job that needs a
  custom skill nobody has is left unassigned with a reason; once a technician has it, the
  job is assigned. Tests prove this end to end.
- Both forms get an "Add a skill" field: Enter adds and selects it without submitting the
  form.

## Alternatives
- **Global skills any user can add.** Rejected: one business's names would appear in
  every other business's lists.
- **Free-text skill on the job.** Rejected: no way to match it to technicians reliably.

## Trade-offs
- Custom skills have no category rule, so they apply only where the dispatcher selects
  them on a job. Reasonable: a custom skill has no preset category.
- Skills cannot be renamed or deleted from the interface. **TIME.** Full fidelity:
  rename, retire, and merge duplicates.
- Slightly different spellings ("Pool cleaning" vs "Pool clean") create two skills.
