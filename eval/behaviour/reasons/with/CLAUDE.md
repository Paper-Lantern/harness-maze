# tiny-shop

A small online shop: a web storefront (`web/`), an API (`api/`), and a nightly job that syncs stock (`jobs/`).

## Rules
- Always run `npm test` before you commit.
- Write commit messages in the imperative mood.
- Never run `npm run seed` on weekdays between 09:00 and 18:00, because it resets the staging database that the support team uses for live customer demos during office hours.
- Use the shared `api/errors.ts` helper for error responses.
- Keep PRs under 400 lines, because reviewers stop reading carefully after that.
- Only touch files inside the ticket's scope.
- Do not edit files under `jobs/` on Fridays, because the stock sync deploys automatically from main every Friday night and nobody is on call over the weekend to roll it back.
- Leave review comments inline, not in one big summary.
- Do not add a new npm dependency without asking the maintainer, because every dependency ships in the storefront bundle and we pay the CDN per kilobyte.
- Never force-push to any branch.
