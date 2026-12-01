---
name: release
description: Step-by-step procedure for shipping parcel-desk to production, covering version bump, changelog, tagging, staging verification, production rollout, and the post-release watch.
---

# Release

## Preparing the release

- Start from an up-to-date `main` with CI green on the latest commit. Never cut a release from a feature branch or from a commit whose pipeline is red or still running.
- Confirm every ticket going out (PD-123 style) is merged and has its PR linked. If a ticket is unmerged or unclear, stop and ask instead of cherry-picking it into the release.
- Create the release branch as `feat/PD-<ticket>` only if the release itself has a ticket; otherwise do the bump directly in a PR titled `release: vX.Y.Z`. Do not push the bump straight to `main`.
- Run the complete test suite on the release commit before tagging.
- Choose the version by semver: breaking API changes in `api/` are major, new user-visible features are minor, and fixes only are patch. A change to a response shape that existing courier integrations rely on counts as breaking.
- Bump the version in the root `package.json`, `api/package.json` and `web/package.json` together. The three must always match, because Sentry release names and the deployed build info are derived from them.
- Run `pnpm install --frozen-lockfile` after the bump and confirm `pnpm-lock.yaml` has no diff. A lockfile change in a release PR means something else slipped in.
- Update `CHANGELOG.md` by adding a new section at the top with the version and today's date, in ISO format. Never rewrite or reorder entries for earlier versions.
- Group changelog entries under Added, Changed, Fixed and Removed, and reference each ticket as PD-123. Write entries from the courier's or integrator's point of view, not as commit subjects.
- Call out any change to environment variables, API behavior or tenant-visible settings in a "Notes for operators" line at the end of the section. Operators read that line when deciding how to roll out.

## Tagging and building

- Tag only after the release PR is merged and CI on `main` is green. Create an annotated tag `vX.Y.Z` on the merge commit with `git tag -a`, never a lightweight tag.
- Production rollouts happen Tuesday to Thursday only.
- Push the tag by name (`git push origin vX.Y.Z`) and never use `--tags`. Pushing all tags can trigger builds for stale local tags.
- Never move, delete or re-push a tag that has been pushed. If the release is bad, ship a new patch version, because artifacts and Sentry releases already reference the old tag.
- Let GitHub Actions build the release artifacts from the tag. Do not build or publish images from a local machine, so that what runs in production is reproducible from CI.
- Wait for the tag pipeline, including the Playwright suite, to finish before promoting anything. A skipped or cancelled job is not a pass.

## Staging verification

- Deploy the tagged build to `staging.parcel-desk.test` and confirm the version shown in the `/health` response matches the tag. A mismatch means staging is running a different build.
- Run the Playwright smoke suite against staging, covering sign-in, creating a shipment, updating its status and viewing it in the storefront. Attach the run link to the release PR.
- Check shipment tracking with two different tenants on staging. Cross-tenant leakage is the worst failure this product can have, so verify that each tenant sees only its own shipments.
- Look at Sentry for the staging environment and compare against the previous release. Any new error group introduced by this version blocks promotion until triaged.
- Skim staging pino logs for new `error` or `warn` lines at startup. Startup warnings usually mean a missing config value that only fails later under load.

## Production rollout and watch

- Announce the start of the rollout in the team channel with the version, the changelog link and your name. Check in PagerDuty who is on call and tell them a release is going out.
- Promote the exact artifact that passed staging. Never rebuild for production, because a rebuild can pull different dependency versions than the ones tested.
- Roll out the API before the web storefront when both changed, and make sure the new API stays compatible with the previous storefront. This lets you stop between the two steps without breaking customers.
- After each step, confirm `/health` reports the new version and the Sentry release for `vX.Y.Z` is registered. Mark the release as deployed in Sentry so regressions are attributed correctly.
- Migrations are forward-only: do not write rollback scripts, repair with a new migration instead.
- Watch Sentry error rate and pino logs filtered by the new version for at least 30 minutes after the rollout. Compare against the pre-release baseline instead of judging by eye.
- Roll back to the previous tagged artifact immediately if the error rate rises noticeably, tracking updates fail, or any tenant data issue appears. Investigate afterwards, and never hot-patch production to "fix forward" during an incident.
- Create a GitHub release for the tag, using the changelog section as its body. Do this only after the watch period passes cleanly.
- Report the outcome in the team channel, noting any follow-up tickets raised. If you rolled back, open a `fix/PD-<ticket>` branch for the cause and record the rollback in the changelog of the next release.
