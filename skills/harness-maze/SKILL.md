---
name: harness-maze
description: Audit an agent's instruction files (CLAUDE.md, AGENTS.md, .claude/rules, skills, Cursor rules) as an algorithm and as data, and draw one HTML map. Use when asked to audit, map, measure or untangle a harness or rulebook, when an agent keeps ignoring or misreading rules, or before a big cleanup of CLAUDE.md.
---

# harness-maze

Instruction files are a program the agent runs, written in prose. This skill reads them two ways and draws one page:

- **Data view** (a script measures it, you judge the meaning): how many rules give an order, how many of those say *why*, which file links lead nowhere, which rules are copied across files.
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

Read the one-line summary it prints. Keep `audit.json`: `records` holds every rule unit (one list item, paragraph or table row) with its `file`, `line` and text, which you will quote from.

The directive / reason counts at this point are a guess from word lists (English and Korean). If the summary says some units are in a language with no word list, those are not counted at all yet. Either way, do step 2.

### 2. Judge directive and reason yourself

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/label.py sample audit.json -o labels.json
```

Open `labels.json`. For each unit set `d` and `r` to `true` or `false`, in place:

- `d`: the unit tells the agent what to do, what not to do, or how something must be done here. The grammar does not matter: an order, a ban, a norm stated as fact ("Functions get an `async_` prefix"), a permission, "when X, do Y". Not `d`: description of the codebase, command catalogues, examples, lead-in lines.
- `r`: only when `d` is true. The unit itself says why: a cause, a purpose, or what goes wrong otherwise. A pointer to another file, a decision id or "(see X)" is not a why.

Judge the meaning, in whatever language the harness is written. Use the strongest model you have for this step: in tests, small models disagreed with themselves most about what counts as a reason. The word-list guess is hidden from you on purpose; do not look it up in `audit.json`. Then:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/label.py apply audit.json labels.json
```

Up to 150 units you judge all of them and the counts are exact. Above that `label.py` samples, and prints an estimate with a 95% interval and how often the word list agreed with you. Report that interval, not a single number. Pass `--all` to `sample` if the owner wants every unit judged.

### 3. Find the entry points

An entry point is a way work starts: a user asks for a feature, a scheduled job wakes the agent, a PR review comes in, a release is due. Find them in the auto layer first (what does CLAUDE.md say to do when …?), then in skill descriptions. Two to five entries is enough. Pick the ones that happen most and the ones that go wrong.

### 4. Trace each entry to its first real action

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

### 5. Find contradictions and loops

- **Contradiction**: one situation, two quotes, two different actions. Quote the lines verbatim with `file:line`, copying from `audit.json` `records`; `render.py` rejects a quote that is not at the line you cite. If you need to stretch a reading to make them clash, it is not a contradiction; mark it `ambig` in the flow instead.
- **Loop**: a cycle the rules can drive (wake → check → nothing to do → stop → wake). Say what would end it. If nothing does, `exit` is `null`.
- Near-duplicate pairs in `audit.json` are the best place to look: copies drift apart, and drift becomes contradiction.

### 6. Write flows.json and render

Schema and a full example: [references/flows-format.md](references/flows-format.md).

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/render.py audit.json flows.json -o maze.html --title "<project> harness maze"
```

`render.py` refuses malformed flows (unknown kind, a file not in the audit, an entry without exactly one `first`, a contradiction quote that is not in the source). Fix the flows, don't loosen the check. If it says a file is not in `audit.json`, the agent really reads that file: rescan with `--include '<that path>:read'` rather than dropping the node.

### 7. Report

Lead with four numbers: % of directives with no reason, contradictions, steps and KB before the first action (worst entry), loops with no exit. Then the two or three findings that explain most of the maze, each with its quotes. Attach `maze.html`.

Say plainly how each number was made. Directive / reason: judged by you on every unit, or on a sample with the interval `label.py` printed, or (if step 2 was skipped) a word-list guess. Contradictions and flows are your reading; the quotes let the owner check it.

If the owner asks what to do next, [references/reading-the-map.md](references/reading-the-map.md) lists what each finding usually means. Propose; don't apply.

## Limits

- The word-list guess misses directives phrased as plain description and finds only about two in three reasons (measured: `eval/RESULTS.md` in the repo). It covers English and Korean only. Step 2 is what makes the number hold in other languages.
- KB read is a lower bound: it counts files once and ignores tool output and conversation.
- The algorithm view is only as good as the trace. Two people tracing the same entry should get close results; if they don't, the harness itself is ambiguous there, and that is a finding.
