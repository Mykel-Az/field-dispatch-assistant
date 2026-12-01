# Architecture Decision Records

One page per decision: context, the current decision, how it changed where it
did, alternatives and trade-offs. New decisions get the next number. When a later
decision changes an earlier one, the earlier page is rewritten to say so.

| # | Decision |
|---|----------|
| [001](001-django-drf-backend.md) | Django + DRF backend |
| [002](002-heuristic-over-optimal-solving.md) | Heuristic pipeline over optimal solving |
| [003](003-two-pass-sequencing.md) | Assign first, then sequence |
| [004](004-job-lifecycle-and-history.md) | Job lifecycle + append-only history |
| [005](005-no-live-gps-tracking.md) | No live GPS tracking |
| [006](006-haversine-distance-provider.md) | Distance behind DistanceProvider |
| [007](007-nominatim-geocoding-with-fallbacks.md) | Nominatim geocoding with fallbacks |
| [008](008-service-layer-for-writes.md) | Service-layer writes |
| [009](009-polling-for-map-refresh.md) | Polling every 30 seconds |
| [010](010-week-ahead-slot-lookahead.md) | Look ahead for times; plan one day at a time |
| [011](011-urgent-job-preemption.md) | Urgent-job preemption |
| [012](012-closing-time-feasibility-gate.md) | Arrival before closing time |
| [013](013-vite-react-frontend.md) | Vite + React frontend |
| [014](014-render-neon-hosting.md) | Render + Neon hosting |
| [015](015-session-cookie-auth.md) | Session-cookie authentication |
| [016](016-multi-tenancy-explicit-scoping.md) | Multi-tenancy with explicit scoping |
| [017](017-roles-immutability-global-email.md) | Roles, immutability, global email |
| [018](018-splash-instead-of-keep-alive.md) | Cold-start splash instead of a keep-alive job |
| [019](019-engine-never-sees-customer-details.md) | The planning engine never sees customer details |
| [020](020-job-priority.md) | Job priority orders the work |
| [021](021-any-time-jobs.md) | "Any time that day" jobs are a movable window |
| [022](022-daily-limit-is-a-hard-cap.md) | The daily limit is a hard cap for planned work |
| [023](023-plan-in-deadline-order-and-never-late-by-choice.md) | Plan in deadline order; never choose a late technician when another is on time |
| [024](024-timezone-change-rule.md) | The time zone cannot change while jobs are Assigned or Ongoing |
| [025](025-same-site-jobs-go-to-one-technician.md) | A technician already on site is preferred for another job there |
| [026](026-the-plan-respects-jobs-already-on-the-day.md) | New jobs are planned around what a technician already has; Plan again |
| [027](027-new-jobs-fit-in-the-gaps-between-fixed-jobs.md) | New jobs fit in the gaps between a technician's fixed jobs |
| [028](028-sequencing-nearest-next-never-later.md) | Sequence each technician's day nearest-next, and never make it later |
| [029](029-force-assign-urgent-job-and-bump.md) | Force-assign an urgent job, bumping what stands in the way |
| [030](030-before-after-metrics-against-round-robin.md) | Measure the plan against a round-robin baseline |
| [031](031-replan-on-overrun-and-unavailable-technician.md) | Restate the day when a job runs over; plan again when a technician drops out |
| [032](032-available-slots-for-a-new-job.md) | Offer times for a new job (read-only available slots) |
| [033](033-dark-mode-from-design-tokens.md) | Dark mode by redefining the design tokens |
| [034](034-preset-trades-and-minor-major-jobs.md) | Preset trades as skills, and minor/major jobs |
| [035](035-custom-skills-per-organization.md) | Custom skills owned by one organization |
| [036](036-searchable-skill-picker-and-form-dialog.md) | Searchable skill picker; technician form in a window |
| [037](037-new-kinds-of-work-and-retiring-business-trades.md) | New kinds of work are skills; three business trades retired |
| [038](038-dashboard-and-form-error-feedback.md) | Dashboard; forms that say what is missing |
| [039](039-ai-assist-suggestion-only.md) | AI assist (built, then removed) |
| [040](040-real-road-distances-plug-and-play.md) | Real road distances as a removable plug-in |
| [041](041-planner-benchmark.md) | Seeded benchmark harness for the planner |
| [042](042-settings-placement-and-office-location.md) | Settings with the account; office location found or placed, not typed |
| [043](043-incomplete-rests-no-failed-and-field-notifications.md) | Incomplete rests until the dispatcher decides; no Failed; field notifications |
| [044](044-geocoding-fallbacks-and-jobs-list.md) | Geocoding falls back to looser questions; Jobs list 20 per page with title search |
| [045](045-ai-assist-removed.md) | AI assist removed before submission |
| [046](046-change-and-forgot-password.md) | Change password screen and forgot-password by emailed link |
| [047](047-planner-tuning-local-search.md) | Planner tuning: weights stay, local search improves the order (-9.9% minutes late) |
| [048](048-road-lines-on-the-map.md) | Road-following lines on the maps (optional, dashed straight line as the fallback) |
| [049](049-follow-up-date-and-closing-ongoing-jobs.md) | Follow-up day on Incomplete jobs; dispatcher can close an Ongoing job; overnight Ongoing stays visible |
| [050](050-carry-over-of-unfinished-jobs.md) | Nightly carry-over of unfinished jobs, with flags for what a person must decide |
| [051](051-live-map.md) | Live map: each technician's day from what they logged (not GPS) |
