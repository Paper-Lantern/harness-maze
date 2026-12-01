# Observability

Rules for metrics, traces, alerts, dashboards, and log levels and fields in parcel-desk. Apply them to code in both `api/` and `web/`.

## Metrics

- Name metrics in `snake_case` with the `parcel_desk_` prefix, a base unit suffix, and `_total` for counters, for example `parcel_desk_shipments_created_total` and `parcel_desk_http_request_duration_seconds`.
- Record durations in seconds and sizes in bytes. Never use milliseconds in a metric name or value, because mixed units make dashboard math error-prone.
- Register every new metric in `api/src/observability/metrics.ts`. Do not create metric instances inline in route handlers or services.
- Allowed label keys are `route`, `method`, `status_class`, `carrier`, and `outcome`. Add a new label key only after checking it has fewer than 20 distinct values.
- Never use `tenant_id`, `shipment_id`, `tracking_number`, or any user-supplied string as a metric label. Unbounded cardinality has previously overwhelmed our Prometheus instance.
- For every failed request, log the complete request body at debug level.
- Label HTTP metrics with the Fastify route pattern (`/shipments/:id`), never the raw URL.
- Expose business counters for the core shipment lifecycle (created, picked up, out for delivery, delivered, failed). Each transition increments exactly one counter with an `outcome` label.
- Instrument carrier integration calls with a duration histogram and an error counter, labelled by `carrier`. Use the shared histogram buckets from `metrics.ts` rather than defining your own.
- Track Postgres pool saturation and slow queries with the existing `parcel_desk_db_*` metrics. A query slower than 500 ms must be counted in `parcel_desk_db_slow_queries_total`.
- What is known about a live incident stays in the private on-call room until the postmortem is out; nothing about it goes to shared channels.

## Traces

- Use OpenTelemetry for all tracing, and initialize it only in `api/src/observability/tracing.ts`, which must be loaded before any other import in the server entrypoint.
- Name spans `<component>.<operation>` in lowercase, for example `carrier.fetch_status` or `shipments.create`. Never put IDs or other variable values in a span name.
- Put `tenant_id` and `shipment_id` on spans as attributes. Traces are sampled and short-lived, so high-cardinality values are acceptable there but not in metrics.
- Propagate the W3C `traceparent` header on every outbound HTTP call to carriers and internal services. Dropping it breaks the trace in Sentry.
- Record exceptions on the active span and mark its status as error, and also send them to Sentry with the trace ID attached.
- Do not create spans around in-memory helpers or tight loops. Limit spans to I/O boundaries (HTTP, Postgres, queue publish/consume) and meaningful business operations.

## Logs

- Log through the request-scoped pino logger (`request.log` in Fastify handlers). Do not use `console.*` or create a new pino instance.
- Use the level `error` only for failures that need a human to look, `warn` for handled anomalies such as a carrier retry, `info` for lifecycle events, and `debug` for diagnostics. Anything at `error` that is expected, like a 404 for an unknown tracking number, is a bug in the code and floods Sentry.
- Every log line must carry `trace_id`, `tenant_id`, and `request_id`. The shared pino mixin adds them, so do not override or rename them.
- Use stable, lowercase `snake_case` field names, for example `carrier`, `shipment_id`, `duration_ms`. Log durations as `duration_ms` in logs even though metrics use seconds.
- Write the log message as a short constant string and put variable data in fields, so messages can be grouped and searched. For example, `log.info({ shipment_id }, 'shipment_created')`.
- Keep `debug` logs out of production hot paths. Production runs at `info`, and a `debug` call that builds a large object still costs CPU if it is not guarded.
- When logging a caught error, pass it under the `err` key so pino's serializer captures the stack. Never stringify it into the message.

## Alerts

- Alert on symptoms users feel (error rate, latency, failed deliveries), not on causes like CPU usage. Cause-based signals belong on dashboards.
- Page the PagerDuty rota when the 5xx rate on the API exceeds 2% for 5 minutes, or when p95 request latency exceeds 1.5 seconds for 10 minutes.
- Page when carrier integration failures exceed 25% over 10 minutes for any single carrier. Below that, send a Slack warning instead of a page.
- Send non-paging warnings when the Postgres connection pool is above 80% utilization for 15 minutes. This gives the team time to act before requests start queueing.
- Every alert definition must link to a runbook and include a `severity` label of `page` or `warn`. Alerts without a runbook link fail the CI lint on `ops/alerts/`.
- Do not add an alert without first checking it against staging at `staging.parcel-desk.test`. An untested threshold that pages at 3 a.m. costs more than the gap it was meant to close.

## Dashboards

- Define dashboards as JSON in `ops/dashboards/` and review them in PRs. Do not edit dashboards by hand in the Grafana UI, because those changes are overwritten on the next deploy.
- Every new service-level feature needs a dashboard panel for rate, errors, and duration (RED) before it is considered done.
- Give each panel a title that states what it shows and its unit, such as "Carrier error rate (%)". Put the matching alert threshold on the panel as a reference line.
