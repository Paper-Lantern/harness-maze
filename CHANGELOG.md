# Changelog

## 0.13.0

- **Fix first (`scan.py`, `template.html`, `cli.py`).** The audit, the markdown report, the console and the map now open with at most ten findings in the order to repair them: breaks, orders with no reason, then paths in prose that may only be examples. The order follows `eval/RESULTS.md`.
- **Fewer false dead links (`scan.py`).** A link that leaves the scanned folders goes to `outside_links` instead of `dead_links`, and names the checkout next door when the harness mentions it as `../name` and the file is there. Tools found there are no longer `missing`. A single repo may name itself in a path (`shop/docs/a.md`), and files with a date in their name count as history.
- **`dead_links_sure`.** Counts markdown links and imports without the paths in backticks. Works with `--fail-on` and `--fail-on-regression`.
- Counts can drop against an older audit without any edit to the harness. `compare` reports the tool version change.

## 0.12.0

- **Tunable bottleneck thresholds (`bottlenecks.py`, `scan.py`, `cli.py`).** Centralized all budget, depth, shout-wall, and entry-router constants into `DEFAULT_THRESHOLDS` with safe overrides via `.harness-maze.json` `"thresholds": {...}` (merged across multi-root configs).
- **Deterministic session behavior signals & instruction-linked failures (`sessions.py`, `scan.py`, `render.py`).** `--sessions` now parses tool calls and `tool_result` exit status (no LLM calls) to detect `repeated_reads` in the same session, `blind_retry` consecutive failing clusters, and `tool_failure_chain` recovery patterns (`identical_retry`, `changed_args`, `switched_tool`, `unrecovered`), mapping failed shell/script commands back to the instruction files that cited them (`linked_failures`).
- **Interactive HTML & visual upgrades (`template.html`).** Added 1-click drill-down (`[data-jump-file]`) from bottlenecks, dead links, broken tools, stale line refs, near-duplicates, and session signals directly to the map node or traced step; added static-map search, `Issues only` filter (15% fade), and zoom controls; added a clickable **Walker detour inventory** table on traced multi-walker mazes; and added **Download PNG** exporting crisp light-background `2×` PNG diagrams regardless of active theme.
- **Refreshed showcases & gallery (`examples/`, `docs/index.html`).** Rebuilt `tiny-shop` and refreshed all four OSS showcase maps (`vscode`, `n8n`, `claude-code-action`, `ruff`), the GitHub Pages gallery, and documentation.

## 0.11.0

- **Baseline regression gates & single-pass CI (`scan.py`, `cli.py`, `action.yml`).** Added `--baseline AUDIT_JSON` and `--fail-on-regression KEY[,KEY...]` so existing repositories can adopt CI gates without failing on pre-existing debt, plus `--markdown-out` and `--sarif-out` to emit all outputs in one pass. `action.yml` now supports `baseline`, `fail-on-regression`, and sticky PR comments (`comment-pr: true`), and runs `scan.py` once instead of three times.
- **Conditional exclusions & multi-root config merging (`scan.py`).** `.harness-maze.json` `ignore_links` and `ignore_tools` now accept conditional rule objects (`{"file": "...", "ref": "...", "exact": true, "kind": "...", "why": "..."}`), including all-reference guards for `"missing"` tools. Scanning multiple roots now merges each root's `.harness-maze.json` (`includes_by_root` scoped per root, scoped exclusions) and resolves `<root>/path` and `../<root>/path` cross-root links.
- **Link precision, closest-path hints & inline ignores (`scan.py`, `bottlenecks.py`, `template.html`).** Dead links record `source` (`markdown`, `backtick`, or `import`) and closest-path `hint` suggestions (`difflib`). SARIF `HM001` marks `backtick` links as `note` instead of `warning`. Bare-backtick entry file names in prose no longer trigger false `back_reference` bottlenecks, and `<!-- harness-maze-ignore -->` suppresses intentional examples on the same line, next line, or fenced block.
- **Runtime config & agent bottlenecks (`bottlenecks.py`, `scan.py`).** Added `mcp_config` (invalid JSON, missing command/url, missing local script, hardcoded env secrets), `unsafe_permission` (`bypassPermissions` or broad `Bash(*)` / destructive allow rules in `.claude/settings.json`), and `agent_definition` (missing `description:`, empty prompt body, duplicate subagent names across `.claude/agents`, `.cursor/agents`, `.github/agents`). Hook verification now covers `.gemini/settings.json` as well.
- **Actual session-log overlay (`sessions.py`, `scan.py`, `render.py`, `template.html`).** Added `--sessions PATH` to overlay recorded agent session logs (`.jsonl`/`.json`) onto the map, showing on-demand file coverage, hot-read bars, unread (`cold`) files, and per-file read counts.
- **Release automation (`.github/workflows/release.yml`).** Added tag-triggered build + PyPI Trusted Publishing workflow.

## 0.10.2

- **Non-ASCII output on Windows.** `git` output was read with the ANSI code page (cp949, cp1252...), so a commit message with non-ASCII text killed the reader thread and that git result came back empty: change dates and history quietly went missing (`drift.py`, `scan.py`, `compare.py`). It is now read as UTF-8. The command-line entries (`scan`, `label`, `render`, `compare`, `harness-maze`) also write UTF-8, so `--format markdown` no longer crashes on an em dash when piped.

## 0.10.1

- **`shadowed_entry` (`bottlenecks.py`).** An `AGENTS.md` that is only a pointer to `CLAUDE.md` (six content lines or fewer) is no longer flagged: there is one source, so nothing can drift. This is the fix the check itself suggests ("consolidate into one canonical source").

## 0.10.0

False positives found by running 0.9.0 on a real two-repo harness (10 tool problems, 3 high bottlenecks), fixed so that what stays is worth acting on.

- **Forwarder scripts (`scan.py`).** A script that only hands off to another script (a string literal path ending `.mjs`/`.js`/`.ts`/`.py`/`.sh`, resolved from its folder, the roots, and sibling checkouts of the roots) is followed once before a flag is called missing. A hand-off that cannot be found is noted on the tool row (`notes`, `handoff_unresolved`), not counted as a missing flag.
- **Data refs across roots (`scan.py`).** Data files a script reads resolve against every `--root`, not only the script's own repo.
- **History folders (`scan.py`).** Files under `archive/`, `_archive/`, `attic/`, `deprecated/`, `_old/`, or named `*_archive_*` are marked `history`: their dead links and line refs are reported apart (`history`) and they are left out of duplicate pairs. A dated record is allowed to name what no longer exists.
- **`shadowed_entry` (`bottlenecks.py`).** `AGENTS.md` files inside vendored code (`addons/`, `vendor/`, `third_party/`, `node_modules/`, or a folder with its own `plugin.cfg`/`package.json`/`LICENSE`) are skipped. An `AGENTS.md` that itself points to `CLAUDE.md` drops to low (≤40 lines) or medium. A prose line in `CLAUDE.md` that lists several `.md` files is no longer read as a missing `@AGENTS.md` import.
- **`back_reference` (`bottlenecks.py`).** A bare `CLAUDE.md`/`AGENTS.md`/`GEMINI.md`/`README.md` inside a table row names a kind of file or another repo's copy, so it no longer counts as a link back.
- **Copy and download inside a frame (`template.html`).** When the page runs in a sandboxed frame that blocks the clipboard or downloads, the button says so and opens a box with the text selected.

## 0.9.0

Three checks borrowed from the Interpretable Context Methodology (ICM, arXiv 2603.16021), which treats a folder of markdown files as the agent's whole interface.

- **Walk test on traced paths (`render.py`, `template.html`).** For each entry in `flows.json`, counts the files the agent opens itself before the first real action (attached `auto` and `path` files do not count) and the heaviest single step in new tokens. The bar is ICM's: entry plus two reads, no step over ~8k tokens. Shown in each path's caption and in the Markdown summary (`N / M paths pass`); the per-entry numbers sit in `walk_test` on the page data.
- **`back_reference` (low).** A parent and child file that link to each other (different load layers, or a `SKILL.md` and a file in its own folder). Same-level docs that cross-link are left alone, which kept the check quiet on real harnesses.
- **`entry_router` (low).** A root `CLAUDE.md` / `AGENTS.md` that routes to three or more harness files yet still carries more than ~60 content lines.

## 0.8.0

- **Silent maze bottleneck diagnostics (`bottlenecks.py`).** Distilled 9 zero-error routing, loading, and truncation bottleneck checks inspired by neighbouring harness-doctor tools (`driftlint`, `claude-md-doctor`, `agnix`):
  - `shadowed_entry`: flags `AGENTS.md` files silently skipped when `CLAUDE.md` / `.claude/CLAUDE.md` / `CLAUDE.local.md` exists above them without `@AGENTS.md`, plus short `CLAUDE.md` prose pointers missing `@`.
  - `misscoped_rule`: flags `.claude/rules/*.md` using `globs:` / `applyTo:` instead of `paths:`, and plain `.md` files inside `.cursor/rules/`.
  - `dead_glob`: evaluates brace-expanded multiline YAML scope patterns (`paths:`, `globs:`, `applyTo:`) against repository files and flags zero-match rules.
  - `budget_overflow`: flags `MEMORY.md` over the 200-line / 25 KB load fold, `AGENTS.md` over 32 KB, `.windsurfrules` over 12,000 chars, and `auto` files over 200 lines.
  - `skill_budget`: flags `SKILL.md` missing `description:`, descriptions over 1,536 chars, and aggregate skill catalogs past the ~15,000-char listing budget.
  - `import_depth` & `import_cycle`: traces `@import` graphs for chains past Claude Code's 4-hop limit and circular imports.
  - `broken_anchor`: checks `#section` markdown link anchors against target heading slugs (with closest-heading suggestions).
  - `emphasis_wall`: flags dense ALL-CAPS / strong-emphasis shout saturation (>= 30% in `auto`/`skill` files).
- **UI, CI, and documentation integration.** Added a filterable **Silent maze bottlenecks** panel and summary tile to `template.html`, `Static reading map` bottleneck badges, SARIF rule `HM005` (`MazeBottleneck`), Markdown report rows, `--fail-on bottlenecks,bottlenecks_high`, and remediation guidance in `reading-the-map.md`.

## 0.7.2

- **Accurate Latin-script language classification (`scan.py`).** English technical tables, `camelCase`/`snake_case` identifier lists, and citations are no longer misclassified as `latin-other` (`unjudged`). Expanded function-word matching and identifier-aware thresholds keep English prose and mixed tables inside `en`.
- **Specific Latin language tags & detailed unjudged diagnostics (`scan.py`, `template.html`).** Long Latin-script units outside `lexicon.json` are now classified into `es`, `fr`, `de`, `pt`, `it` (leaving `latin-other` for remaining Latin scripts). `audit.json` records `summary.unjudged_languages` plus up to 40 `unjudged_units` samples, and the HTML report's `.warnbox` expands into a per-language, per-file, and sample unit breakdown.
- **Public showcase cleanup.** Removed the private game studio example and refreshed `tiny-shop` plus all four public OSS showcases (`microsoft/vscode`, `n8n-io/n8n`, `anthropics/claude-code-action`, `astral-sh/ruff`).

## 0.7.1

- **Two new large-scale OSS showcases (`microsoft/vscode` and `n8n-io/n8n`).** Added traced mazes highlighting real issues surfaced by `harness-maze`: VS Code's quote-verified JSDoc vs "Default to NO comment" contradiction, 27 twin-file duplicates, missing ESLint commands, and dead `agentHost` paths; plus n8n's 182-file / 24.7 KB auto-layer harness with 90 near-duplicates and 6 tool forks (including `bin/seedInstance/seedInstance.mjs`).
- **Two scanner false-positive fixes.** `PKG_RX` no longer mistakes flags like `npm run -All` for script names, and non-existent bare naming suffixes such as `.service.ts` or `.controller.ts` are no longer counted as dead links.

## 0.7.0

- **One-command CLI and zero-dependency packaging.** Added `pyproject.toml` and unified `harness-maze` CLI (`harness-maze . --open`, `harness-maze init`, plus `scan`, `label`, `render`, `compare`). `skills/harness-maze/scripts/` remains the single canonical source.
- **Static reading map when `flows.json` is absent.** Running `harness-maze .` or `render.py audit.json` without `flows.json` now draws an interactive layered SVG map of files, `@import`s, markdown links, dead links, and broken tools instead of an empty placeholder.
- **Always-on context tax & broader agent coverage.** `scan.py` and the HTML report now surface `auto` layer bytes and CJK-aware estimated tokens (`est_tokens`, `auto_est_tokens`), scan `.cursor/skills`, `.gemini/skills`, `.codex/skills`, and `.github/agents`, and verify hook commands in `.claude/settings.json`.
- **Project config & CI native outputs.** Added `.harness-maze.json` (`ignore_links`, `ignore_tools`, `include`, `fail_on`), `--format summary|json|markdown|sarif`, and a composite GitHub Action (`action.yml`).
- **Interactive report upgrades.** Added manual light/dark toggle, `Copy Markdown` and `Download SVG` buttons, walker trail focus pills, `1×`/`2×` playback speed, `#entry=...&step=...` deep links, and searchable/expandable tables for large harnesses.
- **Public OSS showcases & fewer false alarms.** Added traced maps for `anthropics/claude-code-action` and `astral-sh/ruff`, GitHub Pages gallery (`docs/index.html` + `.github/workflows/pages.yml`), cross-platform CI (`.github/workflows/ci.yml`), and `compare.py` Windows `tarfile` + drift-metric support. From testing on those OSS repos, `scan.py` now limits fenced tool extraction to shell-like code blocks, restricts bare script detection to command position, skips placeholder/`/tmp/` paths, and avoids auto-following historical `CHANGELOG.md` / `changelogs/` trees.

## 0.6.1

- **The maze opens only where the trace does.** The route is now a sealed corridor: it has a side opening only at a trap (`dead`, `conflict`, `ambig`), at a `branch` node (a short plain passage for the way not taken) and where a walker lost time. Before, the filler maze left openings along steps that have no choice in them, such as reading the instruction files. The rest of the maze is drawn faint, as backdrop that cannot be entered, and loops are closed rings.

## 0.6.0

- **Line numbers that moved.** `line_refs` in `audit.json` and a card on the page: every line a rule names (`app.py:120`, `line 120`, `120줄`, `120행`), whether it is past the end of the file, and how many commits changed the file after the rule's line was written (git blame against git log).
- **Where the work is, where the rules point.** `attention`: commits per code folder over `--active-days` (default 30) against rule units that name the folder or a file in it, with a flag when the two part ways.
- **`--fail-on KEY[,KEY...]`** for CI: exit 1 when any named count is above zero.
- **Fewer false tool forks.** In a long unit (a row of a decision table) only a tool named near the concept counts toward it.
- README: a section on neighbouring tools (agnix, driftlint, claude-md-doctor) and what each is better at.
- Step 4b asks walkers for a work log instead of an account of their reasoning (one model's safeguards refused the old wording on every run), and says to check walker reports before drawing them.

## 0.5.0

- **The page opens on a maze.** Each entry point is drawn as a real maze with one way through: the steps of the trace sit along it in order, and every dead end, conflict and guess is a shaded side passage. Loops are rings in the corners. Pick a marker to read the step, or press "Walk it" to follow the route. The numbers, contradictions, loops and data tables now come after it as the evidence. Works with the keyboard, on a phone, in light and dark, and without motion when the reader asks for none.
- **Walkers.** New optional `walks` on an entry record what separate agents did when sent through it with only the situation (new step 4b in `SKILL.md`). Each is drawn as a coloured line over the maze that turns into a side passage where it lost time and ends where it stopped. The example now carries three walkers per entry; none of the nine runs reached the first real action.
- The example trace gained a step the walkers found and the trace had missed: the triage skill says "open the board" and nothing says where the board is.
- The layout is made from the trace by a fixed rule, so the same `flows.json` gives the same maze. The walls carry no data, and the page says so.

## 0.4.0

Three ideas from knowledge engineering (a taxonomy, an ontology of topics, a knowledge graph) were each tested against the evaluation sets before anything was changed. One helped and is in; two did not and are written up in `eval/RESULTS.md`.

- **A codebook for step 2.** `label.py` now asks for a `kind` (`rule`, `fact`, `pointer`, `data`, `other`) and `r` instead of two yes/no answers, and its instructions name the look-alikes that are not reasons. On held-out units, agreement between different models rose from kappa 0.74 to 0.84 and between two runs of one model from 0.84 to 0.96. Each record in `audit.json` keeps its `kind`. Labels files with `d` and `r` still work, alone or through `--reuse`.
- **Contradictions are looked for in one pass over all rules.** `SKILL.md` no longer calls near-duplicate pairs the best place to look: on a 418-unit test harness with ten planted contradictions they held none, while one pass over the whole list found 97%.
- Not adopted: tagging every rule with a topic and comparing inside topics (95% against 97%, at two to five times the cost), and handing the tracer a file-reference graph (no gain in agreement between tracers, and no read that the graph could have caught in 326).
- New in `eval/`: `contradictions/` and `flows/`, each with its harness, script and raw runs.

## 0.3.1

Fewer false alarms in the `tools` section:

- Arguments after a lone `--` belong to the script the runner starts (`node run.mjs case.txt -- --point 3`), so they are no longer checked against the runner's flags.
- A flag that is not in the script itself is also looked for in the local modules it imports, including a package with the script's own name (a thin `sync.py` that hands off to `sync/`).
- Data paths in comments, docstrings and help, usage or example text, paths the script writes, and placeholder names (`x.md`, `a.md`, `example.json`) no longer count as missing data.

## 0.3.0

- **Links are followed.** A file the harness links to or names by path is scanned as `read`, up to `--follow-depth` links deep. Each file records who linked it; links left unfollowed are listed in `meta.unfollowed`.
- **Symlinked folders** are read and listed in `meta.symlinks` (`--no-follow-symlinks` to list only).
- **Rules are traced to tools.** A new `tools` section lists each script or command the rules name, with its problems: missing, a flag the script does not take, a data file that is missing or has not changed in `--stale-days` days (`--dates git|mtime|off`). Two tools for one job are reported as forks.
- **Text from outside the repo** joins the audit with `--external NAME=FILE` and is quoted as `ext:NAME:LINE`.
- **Per-side unverified quotes.** A contradiction side marked `"unverified": "why"` is the only one left unchecked; the page marks it. `--skip-quote-check` is kept but deprecated.
- **Meta and compare.** `audit.json` now records the tool version, the options and a fingerprint of the harness text. New `compare.py` says whether a change between two audits came from the harness, the tool or both, and `--git` rescans an old ref with the current tool so the harness part stands alone.
- **Stable labelling.** The sample is ordered by a hash of each unit's text, `label.py sample --reuse` carries answers over by text, and `label.py agree` reports agreement and Cohen's kappa between two readers.
- **Languages per unit.** A long unit in a language with no word list is set aside on its own instead of with its whole file.
- The example harness now shows a broken tool, a tool fork, a platform-prompt contradiction and followed links.

## 0.2.0

- Directive and reason are judged by a reader (`label.py`), with the word-list guess kept as a baseline and its agreement reported.
- Contradiction quotes are checked against the scanned text at their `file:line`.
- Labelling-agreement and behaviour experiments in `eval/`.

## 0.1.0

- First release: `scan.py`, `render.py`, the skill and the tiny-shop example.
