# Security

Security rules for parcel-desk. These apply to every change in `api/`, `web/`, CI workflows and migrations.

## Secrets handling

- Never commit secrets, tokens, private keys or real customer data to the repo, including in test fixtures, snapshots and Playwright traces.
- Read configuration only through the typed config module in `api/`, and fail startup if a required secret is missing. Do not fall back to a default value for a secret.
- Keep `.env` files out of git and update `.env.example` with placeholder values whenever you add a variable.
- Never use a production secret in local development, CI or staging (`staging.parcel-desk.test`). Each environment gets its own credentials.
- Store CI secrets in GitHub Actions encrypted secrets, and never echo them in workflow steps. Do not enable shell tracing (`set -x`) in steps that handle secrets.
- Do not put secrets in `VITE_`-prefixed variables or anywhere else in `web/`. Anything the storefront bundle reads is public.
- If you find a leaked secret, tell the user immediately and recommend rotating it. Deleting it in a new commit does not remove it from git history.
- Redact secrets, tokens and credentials from anything sent to Sentry or written to pino logs, for example with `beforeSend` and pino `redact` paths.

## Authentication and sessions

- Do not write custom crypto or token logic. Use the existing auth plugin in `api/` and the vetted libraries already in the lockfile.
- Hash passwords with argon2id, and never log, return or store them in plaintext. Never reuse the hash parameters from old code without checking them.
- A request that reaches across tenants is answered with 403 and recorded as an authorization failure.
- Every non-public Fastify route must declare the auth pre-handler explicitly. A route with no auth hook is a bug, even if it looks internal.
- Keep access tokens short-lived and rotate refresh tokens on use. Revoke all of a user's sessions on password change, because a stolen refresh token would otherwise stay valid.
- Set session cookies as `HttpOnly`, `Secure` and `SameSite=Lax` or stricter. Do not store tokens in `localStorage` in `web/`.
- Rate-limit login, password reset and token endpoints, and return the same response for unknown and known accounts to prevent enumeration.
- Do not add a new auth bypass, "test mode" header or hard-coded admin account, even behind an environment flag.

## Input handling

- Validate every request body, query string, param and header with a Fastify JSON schema or Zod schema at the route boundary. Reject unknown fields rather than silently passing them on.
- Use parameterized queries for all Postgres access, and never build SQL by string concatenation or template literals. This applies to `ORDER BY` columns too, which must come from an allowlist.
- Do not render user-supplied HTML in `web/` with `dangerouslySetInnerHTML`. If rich text is unavoidable, sanitize it with DOMPurify first.
- Validate uploaded files by size, declared type and detected content type. Store them outside the web root with generated names, never the client-supplied filename.
- Secrets are read from the environment at start-up and never written to disk.
- Do not make server-side requests to user-supplied URLs, such as webhook targets, unless the host is checked against an allowlist and private IP ranges are blocked.
- Request payloads stay out of the logs at every level; record the request id and nothing else from the body.
- Restrict CORS origins to an explicit list from config. Never use `*` together with credentials.

## Dependencies

- Run `pnpm audit` before opening a PR. Do not merge a PR that adds a high or critical advisory without a documented exception from the user.
- Add new dependencies only when necessary, and prefer well-maintained packages with a recent release. State in the PR why the package is needed.
- Always commit `pnpm-lock.yaml` changes, and install in CI with `pnpm install --frozen-lockfile`. Never edit the lockfile by hand.
- Pin GitHub Actions to a full commit SHA rather than a tag, since tags can be moved after review.

## Data retention and access reviews

- Do not store personal data (recipient names, addresses, phone numbers) that a feature does not need. Ask before adding a new column that holds it.
- Delivered-shipment recipient details are deleted or anonymized after the retention period set in config. Do not hard-code retention values in code or migrations.
- Never copy production data into staging or local databases. Use generated seed data instead.
- Do not add a dependency, integration or service-account scope that expands access to customer data without calling it out in the PR description, so it can be picked up in the quarterly access review.
- Keep admin and support access time-limited and removable. Do not add permanent super-user roles or shared credentials.
