---
name: review
description: How to review a pull request on parcel-desk: what to read first, what to flag, how to word comments, and when to request changes. Use whenever asked to review a PR or a diff.
---

# Reviewing a parcel-desk pull request

## Before you comment

- Read the PR description and the linked PD-123 ticket before opening the diff. Judge the change against what the ticket asked for, not against what you would have built.
- Check that the branch name is `feat/PD-123` or `fix/PD-123` and matches the ticket in the description. Mention a mismatch once and move on.
- Open the test files first, then the implementation. The tests show what the author believes the behavior is.
- Look at the CI status before you start. If CI is red, say so at the top of the review and review the failure rather than the style.
- Read the whole diff in `api/` and `web/` even when the PR is mostly one side. API contract changes are easy to miss when you only skim the half you know.
- Check any migration file before the code that uses it. A bad migration is the costliest mistake in the PR, and it is hard to undo on Postgres 16 once it has run on staging.
- When you merge, keep the author's individual commits and use a merge commit, because we bisect on them.
- Run the change against `staging.parcel-desk.test` only when the PR touches behavior that unit tests cannot show, such as a Playwright flow or a webhook. Say in the review what you ran.
- Skim the lockfile diff for packages you did not expect. An unrelated `pnpm-lock.yaml` change is worth a question.

## What to flag

- Flag every query or endpoint that does not filter by tenant. A missing tenant scope leaks one courier's shipments to another, and this is the most serious bug class in a multi-tenant product.
- Flag any route in `api/` that lacks a Fastify schema for input and response. Unvalidated bodies reach Postgres otherwise.
- Flag raw string concatenation in SQL. Parameterized queries are required with no exceptions.
- Flag migrations that lock a large table, drop a column still read by deployed code, or have no safe rollback path. Ask for a two-step migration when the change is not backward compatible.
- Flag `console.log` and any log line built by string interpolation. Logs must be structured pino calls, and they must not contain customer addresses, phone numbers or tracking tokens.
- Flag errors that are swallowed, or caught and only logged. Unexpected errors should reach Sentry with the tenant and shipment context attached.
- Flag new behavior without a Vitest test, and any new user-facing flow without a Playwright test. A bug fix needs a test that fails without the fix.
- Flag tests that sleep, depend on wall-clock time, or share state with other tests. These become flaky CI failures later.
- Flag changes to a response shape in `api/` that `web/` still consumes in its old form. Check both sides in the same review.
- Flag secrets, tokens or real customer data in code, fixtures and test snapshots.

## How to word comments

- Write each comment about the code, not the author. Say "this query has no tenant filter", not "you forgot the tenant filter".
- Say what is wrong, why it matters here, and what you would do instead. A comment that only says "this is wrong" costs the author a round trip.
- Mark every comment as blocking or non-blocking, and use the prefix `nit:` for taste. Authors should never have to guess which comments gate the merge.
- After addressing review comments by rebasing, force-push your own feature branch rather than stacking fixup merges.
- Ask a question when you are unsure of the intent. You may be missing context, and a question is cheaper to retract than an accusation.
- Skip anything a linter or formatter already enforces. Duplicating tool output makes real findings harder to see.
- Point out what is done well when it is specific, such as a thorough migration or a clean test. Keep it short and honest.

## When to request changes

- Request changes for any tenant isolation gap, SQL injection risk, secret in the diff, or migration that can lose data. These are never nits.
- Request changes when CI is red for a reason the PR caused, or when a bug fix has no regression test.
- Request changes when the PR does not do what the PD-123 ticket describes, and say which part is missing. Suggest a follow-up ticket for scope you think is missing rather than demanding it in this PR.
- Approve with comments when everything left is non-blocking. Do not hold a PR for naming or style preferences.
- Re-review only the changes made since your last comments unless the author says otherwise. Confirm in writing that each blocking comment was resolved.
