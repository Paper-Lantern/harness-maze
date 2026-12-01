---
paths: db/**
---

# Database Rules

## Schema conventions

- Every table gets a `tenant_id uuid not null` column referencing `tenants(id)`. parcel-desk is multi-tenant, and a table without it is a cross-tenant data leak waiting to happen.
- Use `snake_case` for all identifiers, and plural nouns for table names (`shipments`, `tracking_events`).
- Primary keys are `id uuid primary key default gen_random_uuid()`. Do not use serial or bigserial keys, because ids appear in customer-facing tracking URLs and must not be guessable.
- Every table has `created_at timestamptz not null default now()` and `updated_at timestamptz not null default now()`. Maintain `updated_at` with the shared `set_updated_at()` trigger rather than in application code.
- Use `timestamptz` for every point in time and never plain `timestamp`. Couriers operate across time zones, and naive timestamps make delivery windows ambiguous.
- Model statuses as `text` with a `check` constraint, not as Postgres `enum` types. Adding a value to a check constraint is a simple migration, while changing an enum is painful.
- Every migration ships with a down migration that has been run locally, in the same PR.
- Store money as integer minor units in a `*_cents` column plus a `currency char(3)` column. Never use `float` or `numeric` for prices.
- Declare `not null` by default, and make a column nullable only when absence carries real meaning.

## Naming and indexes

- Name foreign key columns `<singular_table>_id`, for example `shipment_id`. Name the constraint `fk_<table>_<column>`.
- Name indexes `idx_<table>_<columns>` and unique indexes `uq_<table>_<columns>`. Predictable names let migrations drop them without a catalog lookup.
- Always create an index on every foreign key column. Postgres does not do this automatically, and unindexed foreign keys make deletes and joins slow.
- Make `tenant_id` the leading column of every composite index used by API queries. All Fastify routes filter by tenant first, so this ordering serves the common access pattern.
- Enforce per-tenant uniqueness with a composite unique index including `tenant_id`, such as `(tenant_id, tracking_number)`. A global unique index on a tenant-scoped value would leak the existence of other tenants' data.
- Create indexes on production-sized tables with `create index concurrently`, and keep that migration in its own file since it cannot run inside a transaction.
- Use partial indexes for hot filtered queries, such as `where status = 'in_transit'`, instead of indexing every row.

## Queries and transactions

- Write queries in the `api/` data layer as parameterized SQL. Never build SQL by string concatenation or template interpolation of user input.
- Every query against a tenant-scoped table must include a `tenant_id` predicate. Do not rely on callers to remember it.
- Select explicit column lists and never use `select *`. Added columns would otherwise silently change API payloads and break response schemas.
- Paginate list endpoints with keyset pagination on `(created_at, id)` rather than `offset`. Offsets get slow on large tenants and skip or repeat rows when new shipments arrive.
- Wrap any operation that writes to more than one table in a single transaction. A shipment and its first tracking event must either both exist or neither.
- Keep transactions short and never call external services such as carrier APIs or email providers inside one. Network waits hold row locks and exhaust the connection pool.
- Use `select ... for update` when reading a row you are about to modify based on its current state, such as status transitions. When locking several rows, lock them in ascending `id` order to avoid deadlocks.
- Make retried writes idempotent with `insert ... on conflict do nothing` or `do update`. Carrier webhooks are delivered at least once.

## Seed data

- Seed scripts live in `db/seeds/` and must be idempotent, using `on conflict` so they can run repeatedly against local and staging.
- Seed data must be entirely fictional. Use `example.test` email domains and generated names, and never copy rows from production.
- Seed at least two tenants, each with overlapping tracking numbers, so tenant isolation bugs show up during local development.
- Never run seeds against production. Guard seed entry points with an environment check that refuses to run unless the target is local or `staging.parcel-desk.test`.
