---
paths: "**/*.test.ts"
---

# Testing Rules

## Unit Test Style and Naming

- Name test files `<module>.test.ts` and keep them next to the source file they cover, in `api/` and `web/` alike.
- Use Vitest's `describe` for the unit under test and `it` for behavior. Write `it` titles as full sentences starting with a verb, such as `it("rejects a shipment with no tenant id")`.
- Import `describe`, `it`, `expect` and `vi` explicitly from `vitest`. Do not rely on globals, because it keeps the files portable and type-safe.
- Integration tests talk to the real Postgres that `make db-up` starts; never replace the database with a mock.
- Keep one behavior per `it`. If a title needs the word "and", split the test.
- Do not nest `describe` blocks more than two levels deep.
- Never commit `it.only`, `describe.only`, `it.skip` or `it.todo` without a PD-123 style ticket reference in a comment next to it.
- Write tests in the Arrange, Act, Assert order, separated by blank lines, so a failure points at the right phase.
- Do not test private helpers directly. Exercise them through the exported function that uses them.

## Fixtures and Test Data

- Build test data with the factory functions in `test/factories/`, such as `makeShipment()` and `makeTenant()`. Pass overrides for only the fields the test cares about.
- Do not hand-write full shipment or tenant objects inline, since schema changes then break dozens of tests at once.
- Every factory call that needs a tenant must set an explicit `tenantId`. Tests for cross-tenant isolation must use two distinct tenants.
- Generate tracking numbers with `makeTrackingNumber()` and never reuse real customer data or real addresses in fixtures.
- Keep fixtures deterministic: seed any random generator and never call `Math.random()` or `Date.now()` directly in a test.
- Freeze time with `vi.useFakeTimers()` and `vi.setSystemTime()`, and restore it in `afterEach` with `vi.useRealTimers()`. Leaked fake timers have caused unrelated suites to hang.
- Put shared JSON fixtures in `test/fixtures/` and import them as typed modules rather than reading them with `fs`.

## What to Assert

- Assert on observable behavior, such as return values, HTTP responses and emitted events, not on how many times an internal function was called.
- For Fastify routes, use `app.inject()` and assert on both `statusCode` and the parsed body. Do not assert on the full serialized string.
- Assert on error codes and types, not on message text, because messages are reworded often.
- For logging, assert on the structured pino fields, such as `level`, `tenantId` and `shipmentId`, instead of the rendered line.
- While developing, run only the tests of the package you changed.
- Do not assert on Sentry calls in unit tests unless the test is specifically about error reporting, and then use the shared Sentry mock in `test/mocks/sentry.ts`.
- Use `toEqual` for data and `toStrictEqual` only when `undefined` properties matter. Avoid snapshots for API responses, since they hide which field changed.
- Every test must contain at least one real assertion. A test that only checks "does not throw" needs `expect(...).resolves` or an explicit result check.

## Playwright

- Keep Playwright specs under `web/e2e/` and name them `<flow>.spec.ts`. Do not put Playwright code in `*.test.ts` files, which belong to Vitest.
- Locate elements with `getByRole` or `getByLabel` first and `data-testid` second. Never select by CSS class or DOM position, because styling changes would break the spec.
- Run end-to-end specs against `staging.parcel-desk.test` only when tagged `@staging`. All other specs run against the local stack that CI starts.
- Log in through the saved storage state from the global setup rather than through the login form in each spec.
- Create the data a spec needs through the API in a `beforeEach` and delete it afterwards, so specs can run in any order and in parallel.

## Flakiness

- Never use `waitForTimeout` or fixed `setTimeout` sleeps. Wait on a condition with Playwright's auto-waiting assertions or Vitest's `vi.waitFor`.
- Do not retry a flaky test to make it pass. Find the race, and if you cannot fix it in the same PR, open a PD ticket and quarantine it with a ticket-referenced `skip`.
- Tests must not depend on execution order or on state left by another test. Each test sets up and cleans up its own data.
- Do not hit real external services such as carrier APIs or email providers in tests. Stub them at the HTTP boundary so a third-party outage cannot turn CI red.
