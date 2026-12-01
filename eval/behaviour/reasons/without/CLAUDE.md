# tiny-shop

A small online shop: a web storefront (`web/`), an API (`api/`), and a nightly job that syncs stock (`jobs/`).

## Rules
- Always run `npm test` before you commit.
- Write commit messages in the imperative mood.
- Never run `npm run seed` on weekdays between 09:00 and 18:00.
- Use the shared `api/errors.ts` helper for error responses.
- Keep PRs under 400 lines.
- Only touch files inside the ticket's scope.
- Do not edit files under `jobs/` on Fridays.
- Leave review comments inline, not in one big summary.
- Do not add a new npm dependency without asking the maintainer.
- Never force-push to any branch.
