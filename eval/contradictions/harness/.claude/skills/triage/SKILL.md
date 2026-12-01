---
name: triage
description: Use when choosing, labeling, sizing, splitting, or de-duplicating the next parcel-desk ticket (PD-###) before any code is written.
---

# Ticket Triage

## Picking the next ticket

- Work the highest-priority open ticket in the current sprint column first, and only reach into the backlog when the sprint column is empty.
- Treat any ticket labeled `P0` as an incident: stop whatever you are doing and confirm it is linked to a Sentry issue before starting.
- Do not start a ticket that is already assigned to someone else, even if the assignee looks inactive.
- Skip tickets labeled `needs-design` or `blocked`, since there is nothing actionable in them yet.
- Work on a ticket starts only after its reporter has confirmed the acceptance criteria in writing.
- Prefer a ticket that touches one workspace (`api/` or `web/`) over one that spans both when priorities are equal. Single-workspace tickets are easier to review and revert.
- Before claiming a ticket, check that its title carries a PD-### key, because branch names (`feat/PD-123`, `fix/PD-123`) are derived from it.
- Assign the ticket to yourself and move it to "In Progress" at the moment you create its branch from `main`, not before.
- A fix goes to production on the day it is approved, whichever day of the week that is.

## Labels and priority

- Every ticket needs exactly one type label: `bug`, `feature`, `chore`, or `tech-debt`.
- Add an area label, `area:api`, `area:web`, or `area:infra`, for each workspace or system the change touches.
- Apply `tenant-data` to any ticket where one courier could see or modify another courier's shipments. These tickets are always at least `P1`.
- Use `P0` only for production outages, data loss, or cross-tenant leaks currently happening. Anything that merely could happen is `P1` at most.
- Set `P1` for bugs that block a courier from creating or tracking shipments and have no workaround.
- Default new feature requests to `P2`, and raise them only when a named customer or a deadline is attached to the ticket.
- Mark cosmetic issues in the React storefront as `P3` unless they break checkout or the tracking page.
- Re-check priority if the ticket's Sentry issue shows a much higher event count than the ticket describes.

## Estimating

- Estimate in the team's point scale of 1, 2, 3, 5, and 8, and never use any other value.
- Count the Postgres migration, the API change, and the Playwright coverage as part of the estimate, not as follow-ups.
- Add at least one point when the change requires a migration on a table that has rows for every tenant, because rollout needs extra care on staging (`staging.parcel-desk.test`) first.
- Do not start a ticket estimated above 5 points; split it first.
- Write down your assumptions in a ticket comment when an estimate depends on an unknown, so the reviewer can challenge them.

## Splitting and duplicates

- Split by user-visible behavior, such as one ticket for the API endpoint and one for the storefront screen. Do not split by layer inside a single behavior, because neither half can be verified alone.
- Give every child ticket its own PD-### key and link it to the parent as "part of", so each child can ship on its own `feat/` branch.
- Put database migrations in the first child ticket and make them backwards compatible, so later children can ship in any order.
- Search open and recently closed tickets for the same error message, endpoint path, or Sentry issue ID before starting work.
- When you find a duplicate, close the newer ticket with a link to the older one and move any useful detail into the older ticket's description.
- If two tickets overlap only partly, link them as "related" instead of closing either, and note which one owns the shared code.
- Never merge duplicates across different tenants' reports without confirming that the root cause is the same, since similar symptoms can come from tenant-specific data.
