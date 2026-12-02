# Public OSS Showcase: `n8n-io/n8n`

Scanned at commit `ac048576` (shallow clone, 2026-12-02, `--dates off`). Open [`maze.html`](maze.html) for the interactive report.

## What `harness-maze` surfaced

`n8n-io/n8n` has one of the largest multi-package AI harnesses in open source (**182 files**, **1.96 MB**, **10,035 rule units** across `auto`, `path`, `skill`, and `read` layers):

- **Heavy always-on & total reading footprint**: `AGENTS.md` + `.agents/skills/AGENTS.md` load **24.7 KB (~6,312 est. tokens)** on every turn, with **46 path-scoped `AGENTS.md` files** and **30 skills**.
- **In-file moved-script forks (`6` tool forks total)**:
  - `scripts/instance-seeding/AGENTS.md:173` runs `node scripts/instance-seeding/seedInstance.mjs` (exists), while line `310` in the same file tells agents to clean up with `node bin/seedInstance/seedInstance.mjs` (does not exist).
  - `packages/quality/testing/playwright/docs/ORCHESTRATION.md:150` runs `packages/quality/testing/playwright/scripts/fetch-currents-metrics.mjs` (exists), while line `192` lists `scripts/fetch-currents-metrics.mjs` (missing).
  - `packages/@n8n/instance-ai/docs/` splits across `src/tools/tool-ids.ts` and missing `tools/tool-ids.ts`.
- **High copy-paste repetition (`90` near-duplicate pairs, `70` clusters)**: rules such as `NEVER use any type` and node-authoring checklists are copied verbatim across `AGENTS.md`, `packages/nodes-base/AGENTS.md`, `packages/@n8n/node-cli/...`, and `.agents/skills/`.

*Note: Only `flows.json` (traced from the scanned files) and the rendered `maze.html` are committed here. Because this used a shallow clone (`--dates off`), git-history drift checks were skipped.*
