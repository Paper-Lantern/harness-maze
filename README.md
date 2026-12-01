# harness-maze

**Your CLAUDE.md is a program. Read it like one.**

Agents run on instruction files: `CLAUDE.md`, `AGENTS.md`, `.claude/rules`, skills, Cursor rules. They grow one incident at a time, and after a few months nobody can say what the agent actually does when a task starts. harness-maze reads those files two ways and draws one page:

- **as data**: how many rules give an order, how many say *why*, which links lead nowhere, which rules are copied across files, which tools the rules call and whether those tools still exist;
- **as an algorithm**: from each way work can start, what the agent reads, where two rules send it opposite ways, how much it reads before doing anything real, and which loops never end.

![Three agents walking the maze of the example harness: two turn into dead ends, all three stop before the exit](docs/demo.gif)

*The example harness, running. Three walkers (a small, a mid and a large model) were each given the same ticket. The lines are where they went, the dotted turns are where they lost time, the squares are where they stopped.*

![harness-maze map of a small example harness](docs/demo.png)

*The example harness in [`examples/tiny-shop`](examples/tiny-shop): 10 files, 4 KB. 85% of its orders give no reason, three pairs of rules contradict each other (one of them against the platform's own prompt, which lives outside the repo), 4 of 12 links are dead, 5 of the 6 tools the rules call are missing or broken, two different scripts do the same job, and an hourly watchdog drives an agent around a loop with no exit. Open [`maze.html`](examples/tiny-shop/maze.html) to click through it.*

## Install

In Claude Code:

```
/plugin marketplace add Paper-Lantern/harness-maze
/plugin install harness-maze@harness-maze
```

Then ask: **"Map the harness in this repo."** The skill scans, traces, and hands you `maze.html`.

No plugin? The scripts are plain Python 3 with no dependencies:

```bash
git clone https://github.com/Paper-Lantern/harness-maze
python3 harness-maze/skills/harness-maze/scripts/scan.py path/to/repo -o audit.json \
  --include 'docs/**/*.md:read'   # any doc the harness tells the agent to read
python3 harness-maze/skills/harness-maze/scripts/render.py audit.json -o maze.html
```

In CI, `--fail-on dead_links,tool_problems,stale_line_refs` makes `scan.py` exit 1 when any of those counts is above zero.

That gives you the data view with a word-list guess for "is this an order, does it say why". To have a reader judge that instead (any language, with an error bar), and to add the algorithm view, see below. To rebuild the example exactly:

```bash
cd harness-maze/examples/tiny-shop
S=../../skills/harness-maze/scripts
python3 $S/scan.py harness --include 'docs/*.md:read' --concepts concepts.json \
  --external platform=platform.md --dates off -o audit.json
python3 $S/label.py apply audit.json labels.json
python3 $S/render.py audit.json flows.json -o maze.html
```

## What it measures

| Number | Why it matters |
|---|---|
| **Directives with no reason** | A rule with no *why* can only be obeyed or broken. The agent can't tell when it applies, so it over-applies it or drops it when something sounds more urgent. |
| **Contradictions** | Same situation, two files, two actions. Usually an old rule nobody deleted. The agent tends to obey the more cautious of the two, so the owner's newer decision quietly loses and nothing looks broken. |
| **Steps and KB before the first action** | The reading tax on every task. Rules at the end of a long path get the least attention. |
| **Dead links** | Each one is a search the agent pays for, or a rule it silently loses. |
| **Loops with no exit** | Wake → nothing to do → note → stop → wake. Burns runs forever. |
| **Repetition** | A rule copied into five files gets edited in one. That is where the next contradiction comes from. |
| **Tools with a problem** | A rule that says "run `scripts/x.sh --fast`" is a call. If the script is gone, the flag is not in its source, or the data file it reads is missing or has not changed in a month, the agent follows the rule into a wall. |
| **Two tools for one job** | Two docs that each point at a different script for the same task. The agent uses whichever doc it read first, and the two scripts drift apart. |
| **Line numbers that moved** | "The guard is around line 1165 of `level.gd`." Each line a rule names is checked against the file: is it still there, and how many commits changed the file after the rule was written. The agent opens the right file at the wrong place. |
| **Where the work is, where the rules point** | Commits per code folder in the last 30 days against how often the rules name that folder or a file in it. A folder the team is busy in that the harness hardly names usually means a map that describes the previous system: every link opens, and the agent still looks in the wrong place. |

## How it works

```
scan.py   ──►  audit.json  ──►  label.py  ─┐
                  (guess)       (a reader   ├──►  render.py  ──►  maze.html
                                 judges)    │
you/agent ──────────────────►  flows.json  ─┘
```

1. **`scan.py`** does everything that needs no understanding of the words, so it works in any language. It finds instruction files by *layer*, meaning when the agent sees them: `auto` (every turn, including `@imports` and rules with no path filter), `path` (when a matching file opens), `skill` (when invoked), `read` (only when something points there), `memory`. It follows Markdown links from those files to the docs they send the agent to (`--follow-depth`, default 3), and reads symlinked folders such as a shared memory folder, listing each one on the page so nothing is dropped silently. It splits each file into *rule units* (one list item, paragraph or table row, with hard-wrapped lines joined), checks every file link, and finds near-duplicate rules across files. It traces the commands rules quote to the script or package script they run, and checks flags and data files. Instructions that live outside the repo, like a platform prompt, can be saved to a file and added with `--external NAME=FILE`. It also makes a first guess at directive / reason from the word lists in [`lexicon.json`](skills/harness-maze/scripts/lexicon.json) (English and Korean). Units in any other language are reported as *unjudged*, never silently counted as "no directives". Every audit records the tool version, the options and a fingerprint of the harness text.
2. **`label.py`** replaces that guess with a reader's judgement. It hands rule units to you or your agent with the guess hidden, along with a short codebook: each unit is a `rule`, `fact`, `pointer`, `data` or `other`, and a rule either says why or does not. Up to 150 units, all are judged and the numbers are exact. Beyond that it draws a stratified random sample, and the headline becomes an estimate with a 95% interval, plus how often the word list agreed with the reader on your harness. The sample is the same every time for the same text, `--reuse old_labels.json` carries earlier answers over after a rescan, and `label.py agree a.json b.json` measures how far two readers agree (Cohen's kappa) before you trust either.
3. **`flows.json`** is the part a script can't do, and it is what the maze at the top of the page is drawn from. For each entry point you trace the steps to the first real action, tagging each as `read`, `branch`, `act`, `conflict`, `dead`, `ambig` or `first`, and you quote contradictions and loops verbatim. Optionally you send walkers through: fresh agents, one per model you have, that get only the situation. Their runs are drawn over the maze, so you see where each one actually lost time or stopped. The skill walks your agent through this. Format: [`flows-format.md`](skills/harness-maze/references/flows-format.md).
4. **`render.py`** checks the flows against the audit and writes one self-contained HTML page, light and dark. A node naming a file the scan never saw is an error. So is a contradiction whose quote is not found at the `file:line` it cites, which keeps a traced contradiction from being an invented one. A side whose source cannot be scanned carries `"unverified": "why"`; only that side goes unchecked, and the page says so.
5. **`compare.py`** tells you what moved between two audits and why. If only the harness fingerprint changed, every difference is the harness; if only the tool version or options changed, it is the tool; if both, `compare.py --git REPO OLD_REF NEW_REF` rescans both commits with the current tool so the diff is the harness alone.

The skill measures and does not fix. A map the owner trusts comes first; what to cut is a separate decision. [`reading-the-map.md`](skills/harness-maze/references/reading-the-map.md) lists what each finding usually means.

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

## A real harness, walked

![Three models walking three entries of a real harness](docs/fantasy-survival.gif)

[`examples/fantasy-survival`](examples/fantasy-survival) is the tool run on a game studio's harness in daily use (two repos, 101 files, in Korean), with three models sent through three real situations. Its data view was already clean, 0 dead links and 1 broken tool, and the agents still got lost: at a code map that exists but describes the previous game, at a rule written only for the side that hands out work, and at a skill built on a premise the platform no longer holds. None of these is a dead link, so none moved a number. The walkers are what found them. [What it showed](examples/fantasy-survival/README.md).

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

What harness-maze adds is the algorithm view: which files an agent actually reads from each way work starts, where two rules pull it opposite ways, how much it reads before the first real action, and, with walkers, where agents of different sizes really get lost. The [real-harness example](examples/fantasy-survival) is the case for it: the data view was clean, and the walkers still found a code map that describes the previous game. From these tools it borrowed `--fail-on` for CI and the idea that a rule is a claim about the code that can go stale, which became the line-number and attention checks.

## Limits

- Without `label.py`, directive/reason is a word-list guess, English and Korean only. Long Latin-script units are sorted into English or not one by one, so a Spanish file with one English rule counts that rule. Trust the direction, not the last digit. With it, the number is as good as the reader, and one reader's judgement is still one reader's.
- The evaluation above has one labeller and English public files only. The Korean list was tuned on a private harness and is not in the public gold set. The behaviour experiment is small and uses stated decisions; loops and reading cost were not tested. Agreement between two tracers was measured on two harnesses only.
- KB read is a lower bound: files counted once, tool output and conversation ignored.
- Tool tracing reads commands in backticks and code blocks. A bare path in prose counts as a tool only if it looks like one (a script extension, a flag, or a `scripts/` or `tools/` folder). Flags are looked for in the script and the local modules it imports. Data files are found when the script names them as quoted paths it reads, outside comments and help text; one built at run time is not seen. "Two tools for one job" needs a concept list (`--concepts`) or two scripts with the same name, and in a long unit counts only a tool named near the concept.
- Line numbers are found when a file name is followed by `:120`, `line 120` or `120줄`/`120행`. "Changed since" needs git on both files and only says the file moved, not that the line did. Attention reads git history and code files only; a generated or vendored folder can look busy.
- The algorithm view is a human (or agent) reading, made checkable by quoting sources. If two readers trace the same entry differently, that ambiguity is itself a finding.

## Layout

```
.claude-plugin/          plugin + marketplace manifests
skills/harness-maze/
  SKILL.md               the procedure your agent follows
  scripts/               scan.py, label.py, render.py, compare.py, lexicon.json, template.html (stdlib only)
  references/            flows.json format, how to read the map
examples/tiny-shop/      a small fictional harness with planted problems
eval/                    public gold labels, the scripts that re-measure accuracy, and the experiments
tests/                   python3 -m unittest discover tests
CHANGELOG.md             what changed in each version
```

## Credits

Plugin and marketplace layout follow the [Claude Code plugin docs](https://code.claude.com/docs/en/plugin-marketplaces). The skill format follows Anthropic's Agent Skills (`SKILL.md` with frontmatter, scripts and references loaded on demand).

## License

[MIT](LICENSE)

## Author

Made by **PaperLantern**, a game developer who builds with AI agents every day. Contact: paperstudio2077@gmail.com

[한국어 README](README.ko.md)
