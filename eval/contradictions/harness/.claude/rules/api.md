---
paths: api/**
---

# API Design Rules

## Routes and Versioning

- Name routes with plural, kebab-case nouns, such as `/v1/shipments` and `/v1/delivery-attempts`. Never put verbs in paths.
- Mount every public route under a `/v1` prefix registered as a Fastify plugin in `api/src/routes/v1/`. Do not register public routes at the root.
- Model actions that don't fit CRUD as sub-resources with POST, such as `POST /v1/shipments/:id/cancellation`. Don't invent `/cancelShipment`-style endpoints.
- Use `:id` for path parameters and camelCase for query parameters. Keep JSON body fields in camelCase as well.
- Never make a breaking change to a published `/v1` route. Add a new field instead, or create `/v2` for the affected route only.
- Adding optional response fields is non-breaking, but removing, renaming or retyping a field is breaking. Check this before changing any response schema.
- Mark a deprecated route with a `Deprecation` response header and a `deprecated: true` flag in its schema. Keep it for at least 90 days, because small couriers integrate slowly.
- Keep route handlers thin. Put business logic in `api/src/services/` so a handler only parses input, calls a service and shapes the response.

## Request Validation

- Define every route's `params`, `querystring`, `body` and `response` as JSON Schema on the route. Fastify uses these for validation and serialization.
- Write schemas with TypeBox in `api/src/schemas/` and derive TypeScript types from them with `Static<>`. Don't maintain a hand-written interface alongside a schema.
- Set `additionalProperties: false` on request bodies so unknown fields are rejected. This catches client typos before they become silently ignored data.
- When a caller asks for a shipment owned by another tenant, answer 404 so that ids cannot be probed.
- Never read `request.body` or `request.query` through a cast. Use the schema-typed value so the compiler and the validator agree.
- Declare a response schema for every status code a route returns. Fastify strips undeclared fields from responses, so this also stops internal columns leaking.
- Express timestamps as ISO 8601 UTC strings with a `Z` suffix, and validate them with `format: date-time`. Don't accept epoch numbers or local times.
- Express money as an integer amount in minor units plus an ISO 4217 `currency` code. Floats are never allowed, since rounding errors would corrupt invoices.

## Pagination and Filtering

- Paginate every list endpoint with cursor pagination using `limit` and `cursor` query parameters. Don't add offset pagination.
- Default `limit` to 25 and cap it at 100 in the schema. Reject larger values with a validation error instead of silently clamping.
- Return list responses as `{ "data": [...], "nextCursor": string | null }`. A `null` cursor means the last page.
- Make cursors opaque base64url strings built from the sort key and `id`. Clients must never need to parse them.
- Always sort lists by a stable, unique key, using `createdAt` with `id` as the tiebreaker. Without a tiebreaker, rows with equal timestamps can be skipped or repeated across pages.
- Filter with explicit query parameters such as `status=in_transit` and `createdAfter=`. Don't accept free-form filter expressions.

## Error Envelope

- Return every error as `{ "error": { "code": string, "message": string, "details"?: object, "requestId": string } }`. Build it only through the shared helpers in `api/src/errors/`.
- Do not edit anything under `api/gen/` by hand; it is generated from the OpenAPI spec.
- Use stable, upper snake case `code` values such as `VALIDATION_FAILED` and `SHIPMENT_NOT_FOUND`. Clients branch on `code`, so never change one once released.
- Write `message` for humans and treat it as unstable. Don't put identifiers, SQL or stack traces in it.
- Map Fastify validation failures to a 400 with `VALIDATION_FAILED` and a `details.fields` array of `{ path, reason }`. Don't expose raw Ajv output.
- Use 404 for missing resources, 409 for state conflicts such as cancelling a delivered shipment, and 422 for valid syntax that breaks a business rule. Never return 200 with an error body.
- Set the `requestId` in the envelope from Fastify's `request.id`, and echo it in an `X-Request-Id` response header.

## Idempotency

- Require an `Idempotency-Key` header on every `POST` that creates a shipment or triggers a side effect, such as sending a notification. Reject requests without it using `IDEMPOTENCY_KEY_REQUIRED`.
- Store each key with a hash of the request body in the `idempotency_keys` table. Replay the stored response for a repeat key with the same hash, and return 409 `IDEMPOTENCY_KEY_REUSED` when the hash differs.
- Keep idempotency records for 24 hours, then let the cleanup job remove them. Clients retry within minutes, so a longer window only costs storage.
- Make `PUT` and `DELETE` handlers naturally idempotent. A repeated `DELETE` on a removed resource returns 204, not 404.
