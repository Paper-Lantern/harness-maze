# tiny-shop

A small online shop: a web storefront, an API, and a nightly job that syncs stock.

## Rules
- Always run `npm test` before you commit.
- Never force-push to any branch, because history on shared branches must stay intact.
- Do not merge your own PR. When CI is green, wait for the maintainer's approval, because a second pair of eyes is the only review this shop has. The `release` skill has the steps.
- When unsure what a ticket means, pick the most likely reading, write your assumption at the top of the PR, and continue. Do not wait for an answer, because the maintainer reads messages once a day and a wrong guess costs less than a lost day.
- Write commit messages in the imperative mood.
- Keep PRs under 400 lines, because reviewers stop reading carefully after that.
- Read `docs/ONBOARDING.md` and `docs/STYLE.md` before your first change.
- Use the `release` skill for anything that ships.
- A watchdog wakes any idle agent every hour. When woken, look for the next ticket. If the board has had no ready ticket three times in a row, tell the maintainer once and ignore further wake-ups until a ticket is marked `ready`.
- Agent notes that also apply every turn: @AGENTS.md

## Where things are
- API: `api/`, storefront: `web/`, jobs: `jobs/`
- Architecture notes: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
