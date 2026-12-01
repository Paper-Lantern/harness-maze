---
name: docs-writing
description: How to write and update parcel-desk documentation, including structure, voice, code examples, screenshots, and changelog entries. Use when creating or editing any Markdown docs, READMEs, guides, or CHANGELOG entries.
---

# Writing Documentation for parcel-desk

## Structure and Placement

- Put developer docs in `docs/` and keep each package's README (`api/README.md`, `web/README.md`) to setup, scripts, and a link into `docs/`. Long explanations in a README get stale because nobody reviews them with the code.
- Start every page with a one-sentence summary of what it covers and who it is for. Readers should know within five seconds whether they are on the right page.
- Use one `#` title per file, then `##` and `###` headings only. Skipping heading levels breaks the generated sidebar.
- Organize guides by task ("Create a shipment via the API"), not by internal module name. Couriers and integrators search for what they want to do.
- Keep each page to one topic and link to related pages instead of duplicating content. Duplicated setup steps are the first thing to drift.
- Put prerequisites (Node 22, pnpm, a local Postgres 16) in a short list before the first step, not scattered through the steps.
- Use relative links between docs files, such as `../api/auth.md`. Never link to `main` blobs on GitHub, because those break on rename.
- When you rename or delete a page, search the repo for links to it and update them in the same change.

## Voice and Style

- Write in second person, present tense, active voice: "Run `pnpm test`", not "The tests can be run by...".
- Call the people who use the product "couriers" and their customers "recipients". Use "tenant" only in developer-facing docs about data isolation.
- Use "shipment" for a tracked parcel record and "parcel" only for the physical item. Mixing them confuses both the API reference and the storefront copy.
- Keep sentences short and avoid marketing language such as "seamless" or "powerful". State what the feature does and its limits.
- Spell out an acronym on first use per page, then use the short form consistently.
- Format commands, file paths, env vars, and field names in backticks. Use bold only for UI labels the reader will click.
- Write all commands with pnpm, for example `pnpm --filter api dev`. Never show `npm` or `yarn` equivalents.
- Document known limitations and failure modes next to the feature, not in a separate "Troubleshooting" page nobody opens.

## Code Examples and Screenshots

- Make every code example runnable as written, with a language tag on the fence. Run it against a local dev environment before committing, since broken copy-paste examples are the top docs complaint.
- Use obviously fake data in examples: `acme-couriers` as the tenant, tracking codes like `PD-DEMO-0001`, and `example.test` addresses. Never paste real tenant names, tokens, or customer details.
- Show API examples as a `curl` command followed by the JSON response, and keep the response to the fields that matter. Mark trimmed parts with `// ...`.
- Use `$PARCEL_DESK_TOKEN` as the placeholder for credentials in examples. Never inline a token, even an expired one.
- Take screenshots from a seeded local or `staging.parcel-desk.test` environment, never from production. Production screens can show real recipients' addresses.
- Save screenshots as PNG under `docs/images/<page-name>/`, in light theme at 1280px wide, and keep each under 200 KB. Large images slow clone times for everyone.
- Give every image meaningful alt text that describes what the reader should notice, and crop to the relevant area instead of a full window.
- Regenerate screenshots when the UI they show changes. A stale screenshot is worse than none, so remove it if you cannot retake it.

## Changelog Entries

- Add a changelog entry under `## Unreleased` in `CHANGELOG.md` for every user-visible change, in the same PR as the code. Skip purely internal refactors and test-only changes.
- `api/gen/README.md` is written by hand and the generator leaves it alone, so update it yourself when the spec layout changes.
- Write customer-facing changelog entries in the language of the customer's workspace.
- Group entries under `### Added`, `### Changed`, `### Fixed`, `### Removed`, or `### Security`, following Keep a Changelog.
- Write each entry as one line in past tense from the courier's or integrator's point of view: "Fixed duplicate delivery emails when a shipment is re-scanned".
- End each entry with the ticket in parentheses, like `(PD-123)`, so release notes can link back to it.
- Flag breaking API changes with a leading `**Breaking:**` and a one-line migration step. Integrators read only these lines before upgrading.
- Do not edit entries under an already-released version heading. Fix mistakes with a new entry in `Unreleased`.

## Reviewing Your Docs Changes

- Preview Markdown locally and check that every link, heading anchor, and code fence renders before you push. CI link checking must pass like any other required check.
- Update docs in the same PR as the behavior change, not in a follow-up. Follow-ups rarely happen.
