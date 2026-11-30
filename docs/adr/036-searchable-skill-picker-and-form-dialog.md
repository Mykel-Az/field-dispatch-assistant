# ADR-036: A searchable skill picker, and the technician form in a window

Date: 2026-11-28 · Status: Accepted · Builds on ADR-034 and ADR-035

## Context
Fifteen preset skills plus custom ones as a wall of checkboxes looked crowded and got
worse with every skill added. The technician form also opened inline above the list, so
the form and the table ran together.

## Decision
- **One skill picker for the technician and job forms.** Chosen skills show as chips you
  can remove. A box opens a list of the rest; typing filters it. If what you typed is not
  there, the last line offers to add it as a new skill (ADR-035). Arrow keys and Enter
  work; Enter never submits the form around it.
- **The list floats** over the form instead of pushing it down. An inline list moved the
  Save button as soon as the box lost focus, so the first click on Save was lost
  (found in a browser check, not in unit tests). The list closes once a skill is chosen,
  and scrolls into view when it opens.
- **The technician form opens in a window** (`Dialog`): Escape closes it, the page behind
  does not scroll, focus returns to the button that opened it. It does not close on a
  click outside, so a half-filled form is not lost.
- **A bug fixed on the way:** creating a technician with a skill added a moment ago was
  refused ("object does not exist"), because the create-user view did not pass the
  request to its serializer, so the skill's owner could not be checked. It does now, and
  a regression test covers it for creating and for another organization's skill.

## Alternatives
- **Keep chips, add a text box.** Rejected: still a wall of choices.
- **A native `<select multiple>`.** Rejected: poor on phones, no way to add a new one.
- **A page of its own for the form.** Rejected: loses the list behind it; a window keeps
  the dispatcher's place.

## Trade-offs
- The job form's skills sit inside the collapsed "Set automatically" block, so they stay
  out of the way until needed.
- The picker matches by substring, not by fuzzy spelling. **TIME.** Full fidelity: fuzzy
  matching and a "recently used" group.
- Only the technician form is in a window. The job form is long and stays a page.
