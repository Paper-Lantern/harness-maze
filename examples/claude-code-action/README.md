# Public OSS Showcase: `anthropics/claude-code-action`

Scanned at commit `9f8ede8` (shallow clone, 2026-12-02, `--dates off`). Open [`maze.html`](maze.html) for the interactive report.

## Why this harness is interesting

`anthropics/claude-code-action` is a clean, well-structured multi-file Claude Code harness:

- **10 instruction files** (`27.9 KB` total; `5.7 KB` / `~1,452` estimated tokens in the `auto` layer loaded every turn).
- **5 specialized reviewer subagents** in `.claude/agents/` plus **3 workflow commands** in `.claude/commands/`.
- **0 dead links** (`0/25`) and **0 tool problems** (`0/8` referenced scripts/commands: `scripts/gh.sh`, `scripts/edit-issue-labels.sh`, `.github/scripts/check_workflow_hardening.py` all exist; runtime `/tmp/claude-execution-output.json` is excluded as a temp placeholder).
- **Two small real-world quirks surfaced by tracing**:
  - `.claude/commands/label-issue.md` still asks agents to *"Consider platform labels (android, ios) if applicable"* from a generic template.
  - `.claude/commands/review-pr.md` fans out across five generic reviewer subagents (including OWASP/SQL/XSS checks in `security-code-reviewer.md`) and leaves filtering to the parent agent's judgment.

*Note: Only `flows.json` (traced from the scanned files) and the rendered `maze.html` are committed here.*
