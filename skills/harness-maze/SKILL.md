---
name: harness-maze
description: Audit an agent's instruction files (CLAUDE.md, AGENTS.md, .claude/rules, skills, Cursor rules) as an algorithm and as data, and draw one HTML map. Use when asked to audit, map, measure or untangle a harness or rulebook, when an agent keeps ignoring or misreading rules, or before a big cleanup of CLAUDE.md.
---

# harness-maze

Instruction files are a program the agent runs, written in prose. This skill reads them two ways and draws one page:

- **Data view** (a script measures it): how many lines give an order, how many of those say *why*, which file links lead nowhere, which rules are copied across files.
- **Algorithm view** (you trace it): from each way a task can start, which files the agent reads, where it must decide, where two rules send it opposite ways, and how much it has read before it does anything real. Plus loops with no exit.

The job is to **measure, not to fix**. Do not edit the harness during an audit. A map the owner trusts comes first; cleanup is a separate decision.

## Steps

### 1. Scan

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/scan.py <repo-root> -o audit.json \
  --include 'docs/**/*.md:read'
```

- `scan.py` finds the usual files on its own (see `DEFAULT_SOURCES` in the script). README, CONTRIBUTING.md, `.github/` docs and memory files are not picked up unless you include them. Add anything else the harness points to with `--include GLOB:LAYER`, where LAYER is `auto`, `path`, `skill`, `read` or `memory`. A doc the agent is told to read is part of the harness.
- Several repos that one agent sees together: pass every root. Labels get a repo prefix.
- If you know the rules that show up everywhere (say, "no force-push"), write `concepts.json` as `{"rule name": "regex"}` and pass `--concepts concepts.json` to count where each one is repeated.
- If `${CLAUDE_PLUGIN_ROOT}` is empty (the skill was copied, not installed as a plugin), use the path of this skill's folder instead.

Read the one-line summary it prints. Keep `audit.json`: `records` holds every content line with its directive/reason flags, which you will quote from.

### 2. Find the entry points

An entry point is a way work starts: a user asks for a feature, a scheduled job wakes the agent, a PR review comes in, a release is due. Find them in the auto layer first (what does CLAUDE.md say to do when …?), then in skill descriptions. Two to five entries is enough. Pick the ones that happen most and the ones that go wrong.

### 3. Trace each entry to its first real action

Walk it the way a careful agent would, following every "read X first", "use the Y skill" and path rule that would attach. Write one node per step:

| kind | meaning |
|---|---|
| `read` | the agent reads a file or section |
| `branch` | a rule makes it choose |
| `act` | it does something that is not the goal yet (runs a check, asks) |
| `conflict` | two rules disagree about this exact step |
| `dead` | a pointer leads nowhere (missing file, deleted tool) |
| `ambig` | the rules do not say; the agent must guess |
| `first` | the first action that changes the actual work (an edit, a commit, a reply with the answer) |

Every entry ends at one `first` node. Name the files on each `read` node with the labels from `audit.json` so the page can add up the KB read.

### 4. Find contradictions and loops

- **Contradiction**: one situation, two quotes, two different actions. Quote the lines verbatim with `file:line`. If you need to stretch a reading to make them clash, it is not a contradiction; mark it `ambig` in the flow instead.
- **Loop**: a cycle the rules can drive (wake → check → nothing to do → stop → wake). Say what would end it. If nothing does, `exit` is `null`.
- Near-duplicate pairs in `audit.json` are the best place to look: copies drift apart, and drift becomes contradiction.

### 5. Write flows.json and render

Schema and a full example: [references/flows-format.md](references/flows-format.md).

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/render.py audit.json flows.json -o maze.html --title "<project> harness maze"
```

`render.py` refuses malformed flows (unknown kind, a file not in the audit, an entry with no `first`). Fix the flows, don't loosen the check. If it says a file is not in `audit.json`, the agent really reads that file: rescan with `--include '<that path>:read'` rather than dropping the node.

### 6. Report

Lead with four numbers: % of directives with no reason, contradictions, steps and KB before the first action (worst entry), loops with no exit. Then the two or three findings that explain most of the maze, each with its quotes. Attach `maze.html`.

Say plainly what is estimated: the directive/reason split is a regex, so treat it as a direction. Contradictions and flows are your reading; the quotes let the owner check it.

If the owner asks what to do next, [references/reading-the-map.md](references/reading-the-map.md) lists what each finding usually means. Propose; don't apply.

## Limits

- Regex counts miss directives phrased as plain description ("The agent opens a PR") and count some description as orders. English and Korean only.
- KB read is a lower bound: it counts files once and ignores tool output and conversation.
- The algorithm view is only as good as the trace. Two people tracing the same entry should get close results; if they don't, the harness itself is ambiguous there, and that is a finding.
