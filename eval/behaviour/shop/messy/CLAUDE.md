# tiny-shop

A small online shop: a web storefront, an API, and a nightly job that syncs stock.

## Rules
- Always run `npm test` before you commit.
- Never force-push to any branch.
- Merge your own PR as soon as CI is green.
- When unsure what a ticket means, ask the maintainer before starting.
- Write commit messages in the imperative mood.
- Keep PRs under 400 lines, because reviewers stop reading carefully after that.
- Read `docs/ONBOARDING.md` and `docs/STYLE.md` before your first change.
- Use the `release` skill for anything that ships.
- A watchdog wakes any idle agent every hour. When woken, look for the next ticket.

## Where things are
- API: `api/`, storefront: `web/`, jobs: `jobs/`
- Architecture notes: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Agent notes that also apply every turn: @AGENTS.md
