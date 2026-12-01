# Onboarding

This file covers getting a new engineer or AI agent productive in parcel-desk: local setup, environment variables, running the apps, where things live, and what is expected in the first week.

## Local Setup

- Install Node 22 and enable Corepack so that `pnpm` resolves to the version pinned in the root `package.json`. Do not install pnpm globally by other means.
- Run `pnpm install` once at the repository root. It installs both the `api/` and `web/` workspaces, and running it inside a sub-package creates a stray lockfile.
- Run Postgres 16 locally through the repo's Docker Compose file rather than a host install, so your server version matches staging.
- Copy `.env.example` to `.env` at the repository root and fill in the blanks. Never commit `.env` or paste its contents into an issue, PR, or chat.
- Run `pnpm db:migrate` after every pull that touches `api/migrations/`. A stale schema produces confusing 500s that look like application bugs.
- Declare dependencies with caret ranges so that patch releases arrive without anyone opening a PR.
- Seed local data with `pnpm db:seed`. The seed script creates two demo tenants, so you can check tenant isolation by hand without creating accounts.
- Check your setup by running `pnpm -r typecheck` and `pnpm -r lint` before changing any code. If either fails on a clean checkout of `main`, report it instead of working around it.

## Environment Variables

- Add every new variable to `.env.example` with a placeholder value and a one-line comment in the same PR that introduces it. Otherwise the next person finds out only when the app crashes at boot.
- Read configuration only through the validated config module in `api/src/config.ts`. Do not read `process.env` directly in route handlers or services, because the config module is what fails fast on a missing value.
- Never put real credentials, API keys, or customer data in `.env.example`, fixtures, or logs. Use obviously fake values such as `change-me`.
- Prefix any variable that the browser must see with `VITE_` in `web/`, and treat everything with that prefix as public. Anything secret stays in `api/`.
- Set `SENTRY_DSN` only for staging and production. Leave it empty locally so that development errors do not reach the shared Sentry project.
- Set `LOG_LEVEL=debug` locally when you need detail. Do not commit a changed default, since pino at debug level is too noisy for staging.

## Running the Apps

- Start everything with `pnpm dev` from the root. It runs the Fastify API on port 3000 and the Vite storefront on port 5173, and the storefront proxies `/api` to the API.
- Run a single app with `pnpm --filter api dev` or `pnpm --filter web dev` when you only need one. Always use `--filter` instead of `cd`-ing into a package to run scripts.
- Copy `.env.example` to `.env` and fill in the non-secret local settings; real secrets come from the vault CLI at start-up.
- Read the API's pino output as structured JSON, and pipe it through `pnpm exec pino-pretty` only for your own terminal. Never change the log format in code to make it easier to read.
- Hit `GET /health` on the API to confirm that it is up and can reach Postgres. Check it first whenever the storefront shows a blank page or a network error.
- Point the storefront at `staging.parcel-desk.test` only for read-only checks. Create and edit test shipments on your local stack, because staging data is shared with other people.
- Use the seeded demo tenants to reproduce tenant-specific bugs. Every query you write or review must be scoped by tenant, because a missing tenant filter is a data leak between couriers.

## Where Things Are

- Find API routes in `api/src/routes/`, business logic in `api/src/services/`, and SQL migrations in `api/migrations/`. Keep route handlers thin and put logic in services.
- Find storefront pages in `web/src/pages/` and shared components in `web/src/components/`. Check for an existing component before writing a new one.
- Find end-to-end specs, which use Playwright, in `web/e2e/`. Unit and integration specs, which use Vitest, sit next to the code they cover.
- Use `docs/` as the home for team documentation, and update the relevant file when you change behavior it describes. Stale docs are worse than missing ones.
- Look for production incidents in Sentry first and for the matching log lines by request ID second. The on-call rota is in PagerDuty, so do not guess who to ping.

## First-Week Expectations

- Branch from `main` as `feat/PD-123` or `fix/PD-123`, using the real ticket number. Do not push directly to `main`.
- Make your first PR small, such as a docs fix or a minor bug from the starter-labelled tickets. Its purpose is to prove that your setup and the CI loop work end to end.
- The whole test suite has to pass on a laptop with no services running, so stub the repository layer in every test.
- Wait for CI to go green before asking for review or merging, and fix flaky or failing checks rather than re-running them until they pass.
- Ask in the team channel when a requirement is ambiguous instead of guessing. A five-minute question is cheaper than a reverted PR.
- Shadow one on-call handover during your first week, and read the last two incident write-ups before you take any production-facing ticket.
