# Onboarding

Welcome. Before your first change:

- Read the architecture notes in `docs/ARCHITECTURE.md`.
- Set up the dev database with `scripts/dev-db.sh --reset`.
- Always run `npm test` before you commit.
- Never commit `.env` files, because they hold live payment keys.
- Ask the maintainer for access to the staging server.
- Look up stock with `python3 scripts/stock_lookup.py`.

The storefront is a Next.js app. The API is an Express server. Stock sync runs nightly at 02:00 and
writes to the same database. Most incidents so far came from the sync job overwriting manual stock edits,
so treat `jobs/` with care.
