# ADR-046: Change password screen; a head dispatcher resets forgotten passwords

Date: 2026-11-30 · Status: Accepted

## Context
The API could change a signed-in user's password, and a head dispatcher could set a team member's, but neither was reachable from the screen, so a person who forgot their password had no way back in.

## Decision
- **Change password:** a page at `/account/password` for every role, linked from the account menu. It uses the existing endpoint; this session stays signed in and the user's other sessions end.
- **Forgotten password:** a head dispatcher opens Team, presses "Reset password" next to a person, and gets a suggested temporary password (12 characters, no look-alikes) to accept or replace. It is shown once, the person is signed out everywhere, and they change it after signing in. This uses the existing `POST /users/{id}/set-password/` (head only, same organization, not for yourself). The sign-in page tells people to ask their head dispatcher.
- If the only head dispatcher forgets theirs, an operator runs `python manage.py changepassword <email>`.

## Considered and dropped
An emailed reset link was built and removed the same day. Render's free web services block the standard outbound SMTP ports, so it could not be relied on, and a feature that silently fails is worse than none. It can come back with an HTTP email API (a Brevo or Resend call) once there is a verified sender.
