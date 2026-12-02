# Public OSS Showcase: `astral-sh/ruff`

Scanned at commit `30bd8b5` (shallow clone, 2026-12-02, `--follow-depth 1 --dates off`). Open [`maze.html`](maze.html) for the interactive report.

## Why this harness is interesting

`astral-sh/ruff` is a flagship Rust monorepo powering both Ruff and `ty`, with one of the most thorough agent harnesses in open source:

- **Always-on `@AGENTS.md` bridge**: `CLAUDE.md` imports `@AGENTS.md` (`20.1 KB`, `~5,136` estimated tokens loaded on every turn).
- **6 specialized skills** under `.agents/skills/` (`triage-ty-issue`, `adding-ty-diagnostics`, `review-ty-changes`, `minimizing-ty-ecosystem-changes`, `summarise-ecosystem-results`, `wobbling-ty-constraint-order`) plus security threat models under `.agents/references/`.
- **Hook check**: `.claude/settings.json` invokes `.claude/hooks/session-start.sh`, verified present on disk.
- **Why `--follow-depth 1` was used**: `scan.py` skips historical changelogs (`CHANGELOG.md`, `changelogs/**`) automatically, keeping depth-3 scans down to 25 files (`280.5 KB`). Using `--follow-depth 1` narrows the showcase further to the 18 core instruction & guide files (`183.1 KB`, `663` rule units) and surfaces genuine missing references such as `docs/reference/typing-faq.md` and `docs/reference/rules.md` in `.agents/skills/triage-ty-issue/SKILL.md:83`. The remaining `Lib/test/*.py` tool entries come from a CPython test-suite comparison table in `CONTRIBUTING.md`.

*Note: Only `flows.json` (traced from the scanned files) and the rendered `maze.html` are committed here. Because this used a shallow clone (`--dates off`), git-history drift (`line_refs` commits since written and `attention`) was not measured.*
