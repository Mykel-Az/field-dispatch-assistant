# ADR-037: Kinds of work the organization adds, and retiring three business trades

Date: 2026-11-28 · Status: Accepted · Builds on ADR-034, ADR-035 and ADR-036

## Context
A business may start doing work that is not on the preset list (solar panels, pool
cleaning). Being able to add a skill on the technician form is not enough: the new-job
form must let the dispatcher say "this job is that kind of work", and the technician
form must then offer the same skill. Separately, Florists, Nurseries & Gardening and
Furniture Stores describe shops, not the skills of a field technician.

## Decision
- **A kind of work is a skill.** On the new-job form, "Something else…" asks what kind of
  work it is and saves the answer as a skill of this organization (ADR-035, same
  dedupe rules). Kinds of work the organization has added are listed on the form next to the
  preset trades, so they are picked in one tap next time.
- **One list, two forms.** Because the kind of work is the skill, it is in the technician
  form's skill picker the moment it is added, and a skill added on the technician form is a
  kind of work on the job form.
- **Category `other`** (label "Other work") marks such a job. It has no preset rule, so the
  job carries its skill explicitly (`skill_ids`); the server refuses an `other` job
  without one. It is always a major job: there are no helper skills for it.
- **The planner is unchanged.** It matches the job's skills to the technician's skills,
  so the job is left unassigned, with the reason, until someone has the skill.
- **Retired:** Florists, Nurseries & Gardening and Furniture Stores (categories, preset
  skills and rules). Migration 0017 moves jobs of those categories to Other work, removes
  the skills from jobs and technicians, and gives Contractors & Handymen to anyone left with
  no skill. Going back restores the skills and rules; jobs already moved stay Other work.
  Twelve trades remain.

## Alternatives
- **A separate "job type" table next to skills.** Rejected: two lists to keep in step, and
  a type with no skill would not be plannable.
- **Keep the three trades and hide them.** Rejected: dead data, and they would come back
  in the technician list.

## Trade-offs
- Every custom skill shows up as a kind of work, even one a dispatcher meant only for
  technicians. Acceptable: it is one tap to ignore.
- A migrated job loses its original trade name; it shows as Other work with a handyman
  skill. Only demo data was in that state. **TIME.** Full fidelity: carry the old name
  across as a custom skill for each organization that used it.
- Custom kinds of work cannot be renamed or removed from the interface (as ADR-035).
