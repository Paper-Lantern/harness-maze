# harness-maze

**Your agent instructions are a program. Read them like one.**

[![Live Demo](https://img.shields.io/badge/demo-live_gallery-2f6f5e)](https://paper-lantern.github.io/harness-maze/)
[![Release](https://img.shields.io/github/v/release/Paper-Lantern/harness-maze)](https://github.com/Paper-Lantern/harness-maze/releases)
[![PyPI](https://img.shields.io/pypi/v/harness-maze)](https://pypi.org/project/harness-maze/)
[![CI](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml/badge.svg)](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml)
![Python 3.9+ Zero Dependencies](https://img.shields.io/badge/python-3.9%2B%20·%20zero%20deps-1d1d1b)
[![License: MIT](https://img.shields.io/badge/license-MIT-6b6a64)](LICENSE)

Agents run on instruction files (`AGENTS.md`, `CLAUDE.md`, `.claude/rules`, skills, hooks, Cursor rules) that grow one incident at a time until nobody knows what the agent actually reads or where two rules send it opposite ways. `harness-maze` audits those files **as data** and **as an algorithm**, and compiles everything into one self-contained HTML map.

**Live interactive maps:** [Gallery](https://paper-lantern.github.io/harness-maze/) · [tiny-shop](https://paper-lantern.github.io/harness-maze/tiny-shop/) · [microsoft/vscode](https://paper-lantern.github.io/harness-maze/vscode/) · [n8n-io/n8n](https://paper-lantern.github.io/harness-maze/n8n/) · [claude-code-action](https://paper-lantern.github.io/harness-maze/claude-code-action/) · [astral-sh/ruff](https://paper-lantern.github.io/harness-maze/ruff/)

![Three agents walking the maze of the example harness: two turn into dead ends, all three stop before the exit](docs/demo.gif)

*The example harness, running. Three walkers (a small, a mid and a large model) were each given the same ticket. The lines are where they went, the dotted turns are where they lost time, the squares are where they stopped.*

## Try it in 10 seconds

Zero runtime dependencies (Python 3.9+ standard library only). From any repository root:

```bash
uvx harness-maze . --open
```

Or install from PyPI:

```bash
pip install harness-maze
harness-maze . --open
```

Even without `flows.json`, `harness-maze .` renders an interactive **static reading map** of every layer, `@import`, markdown link, always-on token tax, dead link, hook command, and broken tool. To add the **execution maze, contradictions, loops, and multi-model walkers**, use the agent skill below.

![Static reading map with search, Issues-only filter, zoom, and 2x PNG export](docs/static-map.png)

*Out-of-the-box static reading map (`harness-maze .`): layer columns, import/link graph, file inspector, search & `Issues only` filter, zoom controls, and `Download PNG` light-background 2× export.*

### Use with an AI coding agent

**Claude Code plugin:**
```
/plugin marketplace add Paper-Lantern/harness-maze
/plugin install harness-maze@harness-maze
```
Then ask: **"Map the harness in this repo."**

**Cursor / Codex / Gemini CLI:** Copy or link `skills/harness-maze/` into your agent's skills folder (`.cursor/skills/`, `.agents/skills/`, or `.gemini/skills/`).

### Use in GitHub Actions / CI

```yaml
- uses: Paper-Lantern/harness-maze@v0  # or pin @v0.13.0
  with:
    baseline: .harness-maze-baseline.json
    fail-on-regression: dead_links,tool_problems,bottlenecks_high
    sarif-file: harness-maze.sarif
    comment-pr: 'true'
```

Or via CLI:

```bash
harness-maze scan . --format markdown --baseline old-audit.json --fail-on-regression dead_links
harness-maze scan . --format sarif > harness-maze.sarif
harness-maze . --sessions ~/.claude/projects --open
```

Use `harness-maze init` to create `.harness-maze.json`. Both `ignore_links` and `ignore_tools` accept plain globs or conditional objects with reasons, `"thresholds"` lets teams customize bottleneck budgets (`auto_lines`, `entry_router_lines`, `skill_total_chars`, etc.), and scanning multiple roots automatically merges each root's `.harness-maze.json`:

```json
{
  "include": ["docs/**/*.md:read"],
  "ignore_links": [
    {"file": "docs/*_ledger.md", "ref": "*", "kind": "ledger", "why": "historical record"},
    {"ref": "outputs/*.md"}
  ],
  "ignore_tools": [
    {"file": "scripts/sync.py", "ref": "data/cache.json", "why": "generated at runtime"}
  ],
  "thresholds": {"auto_lines": 200, "entry_router_lines": 60},
  "fail_on": ["dead_links", "tool_problems", "bottlenecks_high"]
}
```

Use inline `<!-- harness-maze-ignore -->` inside markdown files to skip an intentional dead-link or example block on that line, next line, or fenced code block. Pass `--markdown-out` and `--sarif-out` alongside `-o audit.json` to emit all reports in a single pass.

![harness-maze map of a small example harness](docs/demo.png)

*The example harness in [`examples/tiny-shop`](examples/tiny-shop): 10 files, 4 KB. 85% of its orders give no reason, three pairs of rules contradict each other (one of them against the platform's own prompt, which lives outside the repo), 4 of 12 links are dead, 5 of the 6 tools the rules call are missing or broken, two different scripts do the same job, and an hourly watchdog drives an agent around a loop with no exit. [Open interactive map](https://paper-lantern.github.io/harness-maze/tiny-shop/).*

## What it measures

| Number | Why it matters |
|---|---|
| **Always-on context tax** | Bytes and estimated tokens (`auto` layer) attached to every single turn before the task even begins. |
| **Directives with no reason** | A rule with no *why* can only be obeyed or broken. The agent can't tell when it applies, so it over-applies it or drops it when something sounds more urgent. |
| **Contradictions** | Same situation, two files, two actions. Usually an old rule nobody deleted. The agent tends to obey the more cautious of the two, so the owner's newer decision quietly loses and nothing looks broken. |
| **Steps and KB before the first action** | The reading tax on every task. Rules at the end of a long path get the least attention. |
| **Walk test** | On each traced path: does an agent with no context know where to work from the entry file plus two files it opens itself, with no step pulling in more than about 8k tokens? Borrowed from the Interpretable Context Methodology (ICM). |
| **Fix first** | At most ten findings in the order to repair them: breaks, then orders with no reason, then paths that may only be examples. The order follows the runs in [eval/RESULTS.md](eval/RESULTS.md). |
| **Dead links** | Each one is a search the agent pays for, or a rule it silently loses. Markdown links and imports are counted apart as `sure`; links that leave the scanned folders are listed but not counted. |
| **Loops with no exit** | Wake → nothing to do → note → stop → wake. Burns runs forever. |
| **Repetition** | A rule copied into five files gets edited in one. That is where the next contradiction comes from. |
| **Tools & hooks with a problem** | A rule or `.claude/settings.json` hook that runs `scripts/x.sh --fast` is a call. If the script is gone, the flag is not in its source, or the data file it reads is missing or stale, the agent hits a wall. |
| **Two tools for one job** | Two docs that each point at a different script for the same task. The agent uses whichever doc it read first, and the two scripts drift apart. |
| **Line numbers that moved** | "The guard is around line 120 of `app.py`." Each line a rule names is checked against the file: is it still there, and how many commits changed the file after the rule was written. |
| **Where the work is, where the rules point** | Commits per code folder in the last 30 days against how often the rules name that folder or a file in it. A busy folder the harness hardly names usually means a map that describes the previous system. |
| **Silent maze bottlenecks** | Rules that fail without throwing an error: `AGENTS.md` shadowed by `CLAUDE.md`/`CLAUDE.local.md`, wrong frontmatter keys (`globs:` in `.claude/rules/`), zero-match scope globs, 200-line / 25 KB / 32 KB load folds, skill listing truncation (`1,536` / `15,000` chars), `@import` chains past 4 hops or cycles, broken `#heading` anchors, ALL-CAPS emphasis walls, MCP server errors/hardcoded tokens (`mcp_config`), unsafe shell permissions (`unsafe_permission`), subagent definition gaps (`agent_definition`), and two ICM routing checks: a parent and child file that link back to each other, and a root entry file that routes to other files yet still carries more than ~60 lines of body. |
| **Actual session usage** | Optional `--sessions PATH` overlays `.jsonl`/`.json` agent session logs onto the map to surface read coverage, unread files, deterministic behavior signals (`repeated_reads`, `blind_retry`, `tool_failure_chain`), and failed commands traced back to instruction files. |

## How it works

```
scan.py   ──►  audit.json  ──►  label.py  ─┐
                  (guess)       (a reader   ├──►  render.py  ──►  maze.html
                                 judges)    │
you/agent ──────────────────►  flows.json  ─┘
```

1. **`scan.py`** (`harness-maze scan`) does everything that needs no understanding of the words, so it works in any language. It discovers instruction files across Claude Code, Codex, Cursor, Gemini CLI, Copilot, and Windsurf (including `.cursor/agents/*.md`) by *layer* (`auto`, `path`, `skill`, `read`, `memory`), follows `@imports` and markdown links (`--follow-depth`, default 3), checks `.claude/settings.json` and `.gemini/settings.json` hook commands, validates `.mcp.json` / permissions / agent definitions (`bottlenecks.py`), traces referenced scripts/flags/data files, checks line refs and git folder attention, suggests closest paths (`hint`) on dead links, compares against `--baseline`, and makes a first-pass directive/reason guess in English and Korean ([`lexicon.json`](skills/harness-maze/scripts/lexicon.json)). English technical tables and code identifiers stay in `en`, while uncovered prose languages (`es`, `fr`, `de`, `pt`, `it`, `ja`, `zh`, `latin-other`) are broken down by language, file, and sample unit as *unjudged*, never counted as zero.
2. **`label.py`** (`harness-maze label`) replaces that guess with a reader's judgement (`rule`, `fact`, `pointer`, `data`, `other`, plus whether a rule says why) with 95% bootstrap intervals above 150 units, `--reuse` across rescans, and `agree` for Cohen's kappa.
3. **`flows.json`** is the algorithm view: for each entry point you trace steps (`read`, `branch`, `act`, `conflict`, `dead`, `ambig`, `first`) to the first real action, quote contradictions verbatim, list loops, and optionally send fresh model walkers through ([`flows-format.md`](skills/harness-maze/references/flows-format.md)).
4. **`sessions.py`** (`--sessions PATH`) optionally overlays recorded `.jsonl`/`.json` agent session logs to report on-demand coverage, hot/cold files, deterministic behavior signals (`repeated_reads`, `blind_retry`, `tool_failure_chain`), and instruction-linked tool failures in the HTML map and Markdown report.
5. **`render.py`** (`harness-maze render`) validates `flows.json` against `audit.json` (rejecting unknown files or unverified contradiction quotes unless marked `"unverified": "why"`) and writes one self-contained `maze.html` with 1-click drill-down from findings to map nodes/steps, static-map search & 15% issue fade, walker detour inventory, light/dark mode, walker trail focus, deep links, SVG & light-background 2× PNG export, and Markdown copy.
6. **`compare.py`** (`harness-maze compare`) isolates whether changes between two audits came from the harness, the tool, or both (`--git REPO OLD_REF NEW_REF` rescans both refs with the current tool).

To rebuild `examples/tiny-shop` byte-for-byte:

```bash
cd examples/tiny-shop
S=../../skills/harness-maze/scripts
python3 $S/scan.py harness --include 'docs/*.md:read' --concepts concepts.json \
  --external platform=platform.md --dates off -o audit.json
python3 $S/label.py apply audit.json labels.json
python3 $S/render.py audit.json flows.json -o maze.html
```

The skill measures and does not fix. [`reading-the-map.md`](skills/harness-maze/references/reading-the-map.md) lists what each finding usually means.

## Public OSS & example harnesses

All five interactive showcases below use the v0.12.0 viewer or newer (1-click drill-down from findings, `Download PNG` 2× light export, and clickable **Walker detour inventory** in `tiny-shop`):

| Harness | Size & Scope | What the map surfaced | Interactive map |
|---|---|---|---|
| **[tiny-shop](examples/tiny-shop)** | 10 files, 4 KB (3 entries, 9 walkers) | Planted traps: 85% orders without reasons, 3 contradictions (one vs external platform), 4 dead links, 5 broken tools, 1 loop, and per-step walker detour inventory. | [Open map](https://paper-lantern.github.io/harness-maze/tiny-shop/) |
| **[microsoft/vscode](examples/vscode)** | 108 files, 1.87 MB (`16.4 KB` auto/turn) | Quote-verified contradiction (`copilot-instructions.md:101` JSDoc vs `coding-guidelines:31` "Default to NO comment"), 27 twin-file duplicate pairs, missing `pnpm run lint`/`test-build-scripts`, and dead `agentHost` paths. | [Open map](https://paper-lantern.github.io/harness-maze/vscode/) |
| **[n8n-io/n8n](examples/n8n)** | 182 files, 1.96 MB (`24.7 KB` auto/turn) | 10,036 rule units, 89 duplicate pairs, and 6 tool forks including stale cleanup script `bin/seedInstance/seedInstance.mjs` vs live `scripts/instance-seeding/seedInstance.mjs`. | [Open map](https://paper-lantern.github.io/harness-maze/n8n/) |
| **[anthropics/claude-code-action](examples/claude-code-action)** | 10 files, 27.9 KB (`5.7 KB` auto/turn) | Clean 5-subagent + 3-command setup (`0/25` dead links, `0/8` tool problems); tracing surfaced generic web-app security prompts and leftover `android`/`ios` label instructions. | [Open map](https://paper-lantern.github.io/harness-maze/claude-code-action/) |
| **[astral-sh/ruff](examples/ruff)** | 18 files at depth 1 (`20.1 KB` auto `@AGENTS.md`) | Thorough 6-skill setup and verified `.claude/settings.json` hook; `triage-ty-issue/SKILL.md:83` points to two missing `docs/reference/` files. | [Open map](https://paper-lantern.github.io/harness-maze/ruff/) |

## How well does it measure

Checked against 300 rule units drawn at random from 23 public instruction files (Next.js, PyTorch, VS Code, Deno, Airflow and others), each judged by one reader. Half were used to tune the word lists; the numbers below are for the half that was not.

| | directive F1 | reason precision / recall | "no reason" share (reader: 80%) |
|---|---|---|---|
| v0.1 line-by-line regex | 0.74 | 0.30 / 0.27 | 84% |
| word lists on rule units | 0.89 | 0.67 / 0.78 | 75% |
| reader on a sample (`label.py`) | the reader is the measure | | 95% interval held the true value in 98% of 400 simulated audits, about 16 points wide at 120 judged units |

Two things this showed. A third of content lines in real files sit inside a rule that wraps over several lines, so reading line by line splits rules from their reasons. And no word list finds a reason reliably, because reasons are ordinary prose; that is why the reader path exists. Fresh agents given the same units and `label.py`'s codebook agreed with the labels at directive F1 0.92 to 0.96, landed within three points of the 80%, and agreed with each other at kappa 0.84 across models (0.74 before the codebook).

Three ideas from knowledge engineering were tested the same way before being adopted: a taxonomy for labelling (kept, it is that codebook), topic keys for finding contradictions and a file graph for tracing (both dropped, no gain). The tests and raw runs are in [`eval/RESULTS.md`](eval/RESULTS.md).

## Does it matter to the agent

A small experiment, 220 fresh agent sessions on constructed situations:

- **Reasons.** The same four rules, with and without "because …". On edge cases where the letter of a rule applies but its reason does not, agents over-applied the rule in 90% of runs without the reason and 62% with it. The two larger models went from 50% to 81–88% reason-consistent decisions; the small model did not move.
- **Contradictions.** Agents did not behave at random. They mostly obeyed the more cautious of two clashing rules, so the owner's newer "don't wait, pick a reading" lost 9 times out of 10 until the old rule was deleted. After cleanup: 10 of 10.
- **Dead links.** With the style guide missing, 0 of 10 agents found a naming rule and they spent 5.3 turns looking. With the link repaired, 10 of 10 in 2.9 turns.

These are stated decisions in made-up situations with ten runs per cell, so read them as a first check, not proof. Method, every answer, caveats and how to re-run: [`eval/RESULTS.md`](eval/RESULTS.md).

## Field note

The method came out of auditing a real harness in daily use. The numbers (taken with the v0.1 line-by-line regex):

| | |
|---|---|
| Content lines | 2,380 |
| Directives | 955, of which **66% gave no reason** |
| Contradictions | 9, plus 2 places where the rules went silent |
| Dead links | 56 of 420 |
| Before the first code edit | **11 steps, about 107 KB** of reading |
| Most repeated rule | written in 14 places |
| Loops with no exit | 1: an idle agent woken every hour, finding nothing, stopping again |

None of these were visible from inside any single file. Every one was obvious on the map.

## Other tools in this space

Linters for instruction files have grown up alongside this one. They are the better choice when you want a fast check in CI or the editor, and harness-maze is not trying to replace them:

| | what it is good at |
|---|---|
| [agnix](https://github.com/agent-sh/agnix) | hundreds of format rules for CLAUDE.md, AGENTS.md, skills, hooks and MCP across many agents; editor plugins, LSP, autofix |
| [driftlint](https://github.com/alifurkangokce/driftlint) | claims the code no longer supports: dead paths and commands, size budgets, twin files drifting; SARIF, PR-only diffs, a baseline |
| [claude-md-doctor](https://github.com/agent-clinic/claude-md-doctor) | size and token vitals, dead references, countable claims checked against the repo, a backtest of rules against past sessions |

What harness-maze adds is the algorithm view: which files an agent actually reads from each way work starts, where two rules pull it opposite ways, how much it reads before the first real action, and, with walkers or `--sessions` log overlays, where agents really spend or lose context. From these tools it borrowed `--fail-on`, `--baseline` / `--fail-on-regression`, SARIF output, the idea that a rule is a claim about the code that can go stale, and the silent-loading bottleneck checks (shadowed `AGENTS.md`, `globs:` vs `paths:`, load/skill budgets, `@import` depth, broken `#heading` anchors, MCP configs, unsafe shell permissions, and subagent definitions).

## Limits

- Without `label.py`, directive/reason word-list guessing covers English and Korean only. Identifier-heavy technical tables stay in `en`, and long Latin-script units outside English are sorted into `es`, `fr`, `de`, `pt`, `it`, or `latin-other` and listed under `unjudged` with file/sample details so a reader can judge them with `label.py`. Trust the direction, not the last digit.
- Estimated tokens (`est_tokens`) use a lightweight character heuristic (CJK-aware), not a model-specific BPE tokenizer.
- The evaluation above has one labeller and English public files only. The Korean list was tuned on a private harness and is not in the public gold set. The behaviour experiment is small and uses stated decisions; loops and reading cost were not tested. Agreement between two tracers was measured on two harnesses only.
- KB read is a lower bound: files counted once, tool output and conversation ignored.
- Tool tracing reads the rule text, `.claude/settings.json` / `.gemini/settings.json` hook commands, and the script source only. It does not run anything, finds only data paths written as quoted strings in the script, and cannot tell a flag that is built at runtime from one that is gone.
- `--sessions` parses recorded `Read`/`View`/`Open`/`read_file` tool calls and `reads` summaries in `.jsonl`/`.json` session logs; custom transcript wrappers with different schemas may need mapping before running.
- Line numbers are found when a file name is followed by `:120`, `line 120` or `120줄`/`120행`. "Changed since" needs git on both files and only says the file moved, not that the line did. Attention reads git history and code files only; a generated or vendored folder can look busy.
- The algorithm view is a human (or agent) reading, made checkable by quoting sources. If two readers trace the same entry differently, that ambiguity is itself a finding.

## Layout

```
pyproject.toml           zero-dependency package metadata + `harness-maze` CLI
action.yml               composite GitHub Action for PR comments, SARIF & regression gates
.github/workflows/       CI matrix, GitHub Pages gallery deploy & tag release workflow
CLAUDE.md / AGENTS.md    repository invariants and release sync rules (self-audited)
harness_maze/            CLI wrapper delegating directly to the canonical scripts
.claude-plugin/          Claude Code plugin + marketplace manifests
skills/harness-maze/     SKILL.md, references/, and canonical scripts/ (stdlib only)
examples/                tiny-shop, vscode, n8n, claude-code-action, ruff
docs/                    GitHub Pages gallery, demo GIF/PNG, and og-card.png
eval/                    public gold labels, evaluation scripts, and raw runs
tests/                   python3 -m unittest discover tests
```

## Credits

Plugin and marketplace layout follow the [Claude Code plugin docs](https://code.claude.com/docs/en/plugin-marketplaces). The skill format follows Anthropic's Agent Skills (`SKILL.md` with frontmatter, scripts and references loaded on demand).

## License

[MIT](LICENSE)

## Author

Made by **PaperLantern**, a game developer who builds with AI agents every day. Contact: paperstudio2077@gmail.com

[한국어 README](README.ko.md)
