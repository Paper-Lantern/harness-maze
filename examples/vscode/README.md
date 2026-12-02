# Public OSS Showcase: `microsoft/vscode`

Scanned at commit `045ab5fb` (shallow clone, 2026-12-02, `--dates off`). Open [`maze.html`](maze.html) for the interactive report.

## What `harness-maze` surfaced

`microsoft/vscode` runs a large, multi-layered instruction setup (**108 files**, **1.87 MB**, **7,245 rule units**, **16.4 KB / ~4,184 est. tokens** in the `auto` layer loaded every turn):

- **Twin-file drift & a direct contradiction (quote-verified)**:
  - `.github/copilot-instructions.md` (`auto`) and `.github/instructions/coding-guidelines.instructions.md` (`path: src/vs/**`) share **27 near-duplicate rule pairs** (`duplicate_pairs: 27`).
  - While `.github/copilot-instructions.md:101` instructs *"Use JSDoc style comments for `functions`, `interfaces`, `enums`, and `classes`"*, the newer `coding-guidelines.instructions.md:31` overrides it with *"**Default to NO comment.** Add one only when the code cannot be made self-explanatory by naming."*
- **Broken tool & script references (`17/66` tools flagged)**:
  - `.eslint-plugin-local/README.md` tells agents to run `pnpm run lint` (`:116`) and `pnpm run test-build-scripts` (`:167`), neither of which is defined in root `package.json` or `.eslint-plugin-local/package.json` (which only defines `typecheck`).
  - `copilot-instructions.md:69` passes `--grep` and `agentHost/AGENTS.md:1145` passes `--reporter` to `scripts/test.sh` (not present directly in `scripts/test.sh` source).
  - `.agents/skills/launch/SKILL.md:266` names both `monaco-paste.sh` and `monaco-paste.ts` (`same name` tool fork).
- **Dead paths in dense domain guides (`132/1,139` dead links total, mix of real drift & unbuilt/example paths)**:
  - `src/vs/platform/agentHost/AGENTS.md:524` points to `sessions/services/sessions/common/session.ts`, which does not exist in `src/vs/sessions/services/sessions/common/`.

*Note: Only `flows.json` (traced from the scanned files) and the rendered `maze.html` are committed here. Because this used a shallow clone (`--dates off`), git-history drift checks were skipped.*
