---
name: incident
description: Use when production parcel-desk is degraded or down. Covers severity triage, mitigation before diagnosis, rollback, incident roles, and the postmortem.
---

# Incident Response

## Triage and Severity

- Classify severity before touching code. SEV1 is full API outage, data loss, or any cross-tenant data exposure; SEV2 is a major feature broken for many tenants; SEV3 is degraded or limited to a few tenants.
- Treat any suspected cross-tenant data leak as SEV1 until proven otherwise. Tenant isolation is the product's core promise.
- Start by checking Sentry for the first occurrence of the error and the release it appeared in. The first event usually points at the offending deploy.
- Query the pino JSON logs by `requestId` and `tenantId` to establish how many tenants are affected. Do not guess scope from a single report.
- Reproduce on `staging.parcel-desk.test` only when it is safe and quick. Never reproduce by sending test traffic to production.
- Page the on-call engineer through PagerDuty for SEV1 and SEV2. Do not rely on chat mentions to reach them.
- Re-triage severity whenever the scope changes, and record the new level and the reason.

## Mitigation First

- Stop the impact before finding the root cause. Rollback, a feature flag, or a config revert comes before debugging.
- Prefer the smallest reversible action. Disabling one flag beats redeploying the whole API.
- While an incident is open, post an update in the public #status channel every 15 minutes.
- Do not ship a forward fix under pressure if a rollback is available. Untested hotfixes have caused second incidents.
- Never run ad hoc write queries against the production Postgres database. Any data repair needs a reviewed script and a second person watching.
- Take a snapshot or confirm a recent backup exists before any production data change. A repair that goes wrong is otherwise unrecoverable.
- Do not restart Postgres or fail over the database without the incident commander's explicit approval.
- Leave the failing state intact when you can, such as one unhealthy instance or a captured log window, until evidence is saved. Evidence is lost once everything is restarted.

## Rollback

- Roll back to the last known good release by redeploying its tag, not by reverting on `main` and waiting for a full pipeline. Revert the code afterward through the normal path.
- Check whether the bad release included a Postgres migration before rolling back the API. Migrations must be backward compatible, but verify instead of assuming.
- Never roll back a migration by hand against production. If the schema must change, write a new forward migration and have it reviewed.
- Roll back `web/` and `api/` together when the release changed the API contract. A mismatched storefront and API produce confusing partial failures.
- After a rollback, confirm recovery with the Sentry error rate and the pino logs, not only a green health check. A passing health check can hide tenant-specific failures.
- Keep the rolled-back commit off the deploy path until its fix is merged. Use a `fix/PD-123` branch and a fresh CI run.

## Roles

- Name an incident commander at the start. The commander makes decisions, and everyone else supplies information or performs requested actions.
- The commander does not debug. If you are the only responder, say so, then take both roles deliberately and in order.
- Assign one person to hands-on mitigation and one to log and Sentry investigation. Two people changing production at once leads to conflicting changes.
- An AI agent may investigate, draft commands, and prepare rollbacks. A human must approve and run any production-changing action.
- Hand off explicitly when the on-call rotation changes. State the current severity, the mitigation in effect, and what is still unknown.

## Postmortem

- Open a PD ticket for every SEV1 and SEV2 and write the postmortem within five working days. Memory fades quickly, and logs may roll off.
- Keep postmortems blameless. Describe what the system and process allowed, not who made the mistake.
- Include a timeline built from Sentry events, pino logs, and deploy times. Use timestamps from those sources, not recollection.
- Every action item needs an owner and a PD ticket. Items without owners do not get done.
- Add a regression test in Vitest or Playwright for each root cause, and land it on a `fix/PD-123` branch with CI green before merge. A fix without a test tends to recur.
