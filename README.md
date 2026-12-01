# harness-maze

**Your CLAUDE.md is a program. Read it like one.**

Agents run on instruction files: `CLAUDE.md`, `AGENTS.md`, `.claude/rules`, skills, Cursor rules. They grow one incident at a time, and after a few months nobody can say what the agent actually does when a task starts. harness-maze reads those files two ways and draws one page:

- **as data**: how many lines give an order, how many say *why*, which links lead nowhere, which rules are copied across files;
- **as an algorithm**: from each way work can start, what the agent reads, where two rules send it opposite ways, how much it reads before doing anything real, and which loops never end.

![harness-maze map of a small example harness](docs/demo.png)

*The example harness in [`examples/tiny-shop`](examples/tiny-shop): 8 files, 3 KB. 90% of its orders give no reason, two pairs of rules contradict each other, 4 of 12 links are dead, and an hourly watchdog drives an agent around a loop with no exit. Open [`maze.html`](examples/tiny-shop/maze.html) to click through it.*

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

That gives you the data view. Add a `flows.json` (below) for the algorithm view. To rebuild the example exactly:

```bash
cd harness-maze/examples/tiny-shop
python3 ../../skills/harness-maze/scripts/scan.py harness --include 'docs/*.md:read' --concepts concepts.json -o audit.json
python3 ../../skills/harness-maze/scripts/render.py audit.json flows.json -o maze.html
```

## What it measures

| Number | Why it matters |
|---|---|
| **Directives with no reason** | A rule with no *why* can only be obeyed or broken. The agent can't tell when it applies, so it over-applies it or drops it when something sounds more urgent. |
| **Contradictions** | Same situation, two files, two actions. Usually an old rule nobody deleted. Behaviour looks random because the agent follows whichever it read last. |
| **Steps and KB before the first action** | The reading tax on every task. Rules at the end of a long path get the least attention. |
| **Dead links** | Each one is a search the agent pays for, or a rule it silently loses. |
| **Loops with no exit** | Wake → nothing to do → note → stop → wake. Burns runs forever. |
| **Repetition** | A rule copied into five files gets edited in one. That is where the next contradiction comes from. |

## How it works

```
scan.py   ──►  audit.json  ─┐
                            ├──►  render.py  ──►  maze.html
you/agent ──►  flows.json  ─┘
```

1. **`scan.py`** finds instruction files by *layer*, meaning when the agent sees them: `auto` (every turn), `path` (when a matching file opens), `skill` (when invoked), `read` (only when something points there), `memory`. It splits each content line into directive / reason by regex (English and Korean), checks every file link, and finds near-duplicate rules across files.
2. **`flows.json`** is the part a script can't do. For each entry point you trace the steps to the first real action, tagging each as `read`, `branch`, `act`, `conflict`, `dead`, `ambig` or `first`, and you quote contradictions and loops verbatim. The skill walks your agent through this. Format: [`flows-format.md`](skills/harness-maze/references/flows-format.md).
3. **`render.py`** checks the flows against the audit (a node naming a file the scan never saw is an error, not a guess) and writes one self-contained HTML page, light and dark.

The skill measures and does not fix. A map the owner trusts comes first; what to cut is a separate decision. [`reading-the-map.md`](skills/harness-maze/references/reading-the-map.md) lists what each finding usually means.

## Field note

The method came out of auditing a real production harness: one person, several agents, about six months of rules written after incidents. The numbers, anonymized:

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

## Limits

- Directive/reason detection is a regex. Trust the direction, not the last digit. English and Korean only for now.
- KB read is a lower bound: files counted once, tool output and conversation ignored.
- The algorithm view is a human (or agent) reading, made checkable by quoting sources. If two readers trace the same entry differently, that ambiguity is itself a finding.

## Layout

```
.claude-plugin/          plugin + marketplace manifests
skills/harness-maze/
  SKILL.md               the procedure your agent follows
  scripts/               scan.py, render.py, template.html (stdlib only)
  references/            flows.json format, how to read the map
examples/tiny-shop/      a small fictional harness with planted problems
```

## Credits

Plugin and marketplace layout follow the [Claude Code plugin docs](https://code.claude.com/docs/en/plugin-marketplaces). The skill format follows Anthropic's Agent Skills (`SKILL.md` with frontmatter, scripts and references loaded on demand).

## Author

Made by **PaperLantern**, a game developer who builds with AI agents every day. Contact: paperstudio2077@gmail.com

[한국어 README](README.ko.md)
