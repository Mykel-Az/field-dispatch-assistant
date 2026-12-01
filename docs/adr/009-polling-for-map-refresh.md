# ADR-009: Polling every 30 seconds for live updates

## Context
Dispatcher screens must reflect job and assignment changes. WebSockets and
server-sent events add infrastructure that a sleeping free-tier host handles
poorly.

## Decision
Polling every 30 seconds (`POLL_INTERVAL_MS` in `usePolling.ts`), refetching a
thin payload.

- **Own actions do not wait.** Assign, pin, edit and cancel call
  `notifyJobsChanged()`, so the dispatcher's screens and other tabs of the same
  browser refresh at once. The interval only bounds how late someone else's change
  appears.
- **A hidden tab makes no requests.** Returning to the tab refreshes at once (the
  tab-shown and focus events are merged within one second).
- A "last updated" indicator is shown and failed requests are retried.

## How we got here
The first plan was a 5 to 10 second interval for demos. 30 seconds was chosen
instead: jobs last an hour or more, so a 30 second delay changes no dispatcher
decision, while 5 seconds would send six times as many requests and keep the free
host and database awake for nothing ([ADR-018](018-splash-instead-of-keep-alive.md)).

## Alternatives considered
- **SSE or WebSockets**: lower delay, but more moving parts and idle connections
  on a host that sleeps.
- **Fetch only changes since a timestamp, or an event log with a cursor**: the
  upgrade paths, not built. An event log must include reassignment and
  resequencing, not only status changes, or replans would be missed.

## Trade-offs
- Some requests find nothing new. Acceptable at this scale.
