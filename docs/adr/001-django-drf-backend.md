# ADR-001: Django + Django REST Framework for the backend

## Context
The system is relational and constraint-heavy: a partial unique index (one
Ongoing job per technician), optimistic locking, row locks during assignment and
append-only history. It also needs authentication, role permissions, an admin
for seeding data, migrations, and an OpenAPI schema for the typed frontend.

## Decision
Django + DRF on PostgreSQL. drf-spectacular produces the OpenAPI schema.
Authentication uses Django sessions ([ADR-015](015-session-cookie-auth.md)),
tenancy is [ADR-016](016-multi-tenancy-explicit-scoping.md) and roles are
[ADR-017](017-roles-immutability-global-email.md).

## How we got here
DRF token authentication was the first plan. It was replaced by session cookies
once revocation and script-readable tokens were weighed (ADR-015).

## Alternatives considered
- **FastAPI**: less boilerplate, async, good OpenAPI. But ORM, migrations, auth
  and admin must be assembled (SQLAlchemy + Alembic + custom auth), which costs
  time a solo project does not have.
- **Flask**: the same assembly problem, with fewer conventions.

## Trade-offs
- DRF serializers are verbose. Serializers only validate; business logic lives
  in service functions ([ADR-008](008-service-layer-for-writes.md)), with
  separate list and detail serializers.
- N+1 queries are easy to write in the ORM. Mitigation: `select_related` /
  `prefetch_related` and `assertNumQueries` tests on list endpoints.
- Planning runs inside the request, which is enough at this scale. A background
  worker is the next step if runs become slow; it is not built.
