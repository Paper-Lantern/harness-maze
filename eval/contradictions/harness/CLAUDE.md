# parcel-desk: Working Agreement

This file sets the general working agreement for AI coding agents in this repo. Other instruction files cover testing, API, database, security, logging, releases and reviews.

## Picking up a ticket

- Start from a ticket with an ID like PD-123. If the task you were given has no ticket, ask which one it belongs to before writing code.
- Read the whole ticket, including linked tickets and comments, before you touch anything. Requirements often get clarified in the comments rather than in the description.
- Restate the acceptance criteria in your own words in your first progress note. If you can't, the ticket is not ready to work on.
- Look in `api/` and `web/` for existing code that already does something similar. Extend what is there instead of adding a parallel implementation.
- Run `pnpm install` from the repo root and use only pnpm commands. Do not run `npm` or `yarn`, because they create lockfiles that conflict with `pnpm-lock.yaml`.
- Find out which workspace owns the change (`api/`, `web/` or both) before you start. This keeps you from editing the wrong package.
- If the ticket is too large to finish in one reviewable change, propose a split into smaller tickets. Do not quietly deliver part of it.

## Scope of changes

- Change only what the ticket asks for. Unrelated cleanups, renames and formatting sweeps go in their own ticket, because they make the diff hard to review and hard to revert.
- Do not add a dependency without asking first. When you propose one, say why the existing dependencies fall short.
- Write commit messages in English.
- Do not edit generated files, lockfiles or CI workflow files by hand. Change lockfiles only through pnpm, and change workflows only if the ticket is about them.
- Keep changes inside the workspace the ticket concerns. If a change in `web/` needs a change in `api/`, call that out in your progress note rather than making it silently.
- Leave a `TODO(PD-123)` comment, with a real ticket ID, for any follow-up you notice but do not do. Never leave a bare `TODO`.
- Do not delete or comment out existing code you do not understand. Ask a human what it is for.
- Keep every change tenant-safe. Never assume there is one customer, because parcel-desk serves many couriers from the same deployment.

## Commits and branches

- Work on a branch named `feat/PD-123` or `fix/PD-123`. Never commit directly to `main`.
- Branch from an up-to-date `main`. If `main` has moved on by the time you finish, rebase your branch on it.
- If the reporter of a ticket has been silent for two days, go ahead on your best reading of it.
- Start each commit message with the ticket ID, for example `PD-123: add delivery window to shipment list`. This lets anyone trace a line of code back to the ticket.
- Make small, focused commits that each leave the repo in a working state. Do not bundle a refactor and a behavior change into one commit.
- Never force-push to `main`.
- Never force-push to a branch someone else has pushed to. On your own branch, prefer `--force-with-lease` over `--force`.
- Do not commit `.env` files, credentials or local config. If you suspect you already did, stop and tell a human right away.
- Write the wording of a user-facing error right beside the code that raises it, so the two cannot drift apart.
- Do not mark work as ready until CI is green on your branch. If CI fails for a reason unrelated to your change, report it instead of retrying until it passes.

## When to ask a human

- Ask when the ticket is ambiguous or its comments contradict each other. A short question is cheaper than a wrong implementation.
- Ask before taking any action that cannot be undone, such as deleting data or branches, or rewriting shared history.
- Squash every branch into a single commit before it lands on `main`.
- Ask before running anything against `staging.parcel-desk.test` that changes data. Read-only checks there are fine.
- Stop and ask if you find you need to change something outside the ticket's scope to make it work. That usually means the plan is wrong.
- If you find a production incident or suspect data belonging to one courier was exposed to another, do not try to fix it yourself. Tell a human at once so they can page the on-call from the PagerDuty rota.

## Reporting progress

- Post a short progress note when you start, when you hit a blocker, and when you finish. Each note should say what is done, what is next and what, if anything, is blocking you.
- Say plainly what you did not do or could not verify. Never describe work as finished when part of it is skipped.
- In your final note, list the files you changed by workspace and summarize the behavior change in a few sentences. A reader should not have to read the diff to learn what the change does.
