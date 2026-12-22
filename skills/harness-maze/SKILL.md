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
- Links are followed: a markdown link or backticked path in a scanned file pulls that file in as `read`, up to `--follow-depth` links deep (default 3, `0` turns it off). Each followed file records who linked it; what was not followed is listed under `meta.unfollowed`.
- Symlinked folders are read and listed under `meta.symlinks`. Pass `--no-follow-symlinks` to list them without reading.
- Text the agent gets from outside the repo (a platform system prompt, a pasted policy) can join the audit with `--external NAME=FILE`. Its units are labelled `ext:NAME` and can be quoted as `ext:NAME:LINE`.
- Rules that name a script or command are traced to it. The `tools` section lists each one with its problems: the file is missing, a flag the rule uses does not appear in the script, a data file the script reads is missing or has not changed in `--stale-days` days (dates from git by default; `--dates mtime` or `off`). Two tools that do the same job are listed as forks.
- Two drift checks need git. `line_refs` lists every line a rule names (`app.py:120`, `line 120`, `120줄`), whether it is past the end of the file, and how many commits changed the file after the rule was written. `attention` sets commits per code folder over `--active-days` (default 30) against how often the rules name that folder or a file in it; a busy folder the rules hardly name is flagged. In a walk, that flag is where to expect an agent searching the wrong code.
- `bottlenecks` surfaces silent routing, scoping, budget, `@import`, markdown anchor, emphasis, and runtime config traps (`shadowed_entry`, `misscoped_rule`, `dead_glob`, `budget_overflow`, `skill_budget`, `import_depth`, `import_cycle`, `broken_anchor`, `emphasis_wall`, `back_reference`, `entry_router`, `mcp_config`, `unsafe_permission`, `agent_definition`); each traced path also gets an ICM-style walk test (entry plus two reads, no step over ~8k tokens).
- `fix_first` lists what to repair first: breaks (a rule, link or command that cannot work), then files whose orders give no reason, then paths in prose that may only be examples. Start the report from it. `outside_links` holds links that leave the scanned folders; they are not counted as dead. Use `dead_links_sure` in CI to gate on markdown links and imports only.
- For CI, `--fail-on dead_links,tool_problems,stale_line_refs` (or `--baseline prev-audit.json --fail-on-regression dead_links`) exits 1 when counts exceed 0 or regress; `.harness-maze.json` `"thresholds"` overrides bottleneck limits; `--sessions <log-dir>` overlays actual reads, behavior signals (`repeated_reads`, `blind_retry`, `tool_failure_chain`), and instruction-linked failures.
- If `${CLAUDE_PLUGIN_ROOT}` is empty (the skill was copied, not installed as a plugin), use the path of this skill's folder instead.

Read the one-line summary it prints. Keep `audit.json`: `meta` records the tool version, the options and a fingerprint of the harness text, so a later audit can be compared with this one; `records` holds every rule unit (one list item, paragraph or table row) with its `file`, `line` and text, which you will quote from.

The directive / reason counts at this point are a guess from word lists (English and Korean). If the summary says some units are in a language with no word list, those are not counted at all yet. Either way, do step 2.

### 2. Judge directive and reason yourself

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/label.py sample audit.json -o labels.json
```

Open `labels.json`. Its `how` field is the codebook; read it once. For each unit set `kind` and `r`, in place:

- `kind`: what the unit is. `"rule"` tells the agent what to do, what not to do, or how something is done here, whatever the grammar (an order, a ban, a permission, "when X, do Y", a convention stated as fact such as "Functions get an `async_` prefix"). The other four are not directives: `"fact"` (how the system or a tool behaves; the agent can break a rule but not a fact), `"pointer"` (where something is, what a command does), `"data"` (one row of a glossary or value table that a rule elsewhere uses), `"other"` (a lead-in, an example, a fragment). A unit that mixes a fact or pointer with a rule is a rule.
- `r`: `true` or `false`, only for a rule. The unit itself says why: a cause, a purpose, or what goes wrong otherwise. Not a why: text that only narrows or illustrates the rule, the task a step performs ("run `make fmt` to format the code"), a pointer, a decision id, a date or who decided it.

Judge the meaning, in whatever language the harness is written. Use the strongest model you have for this step: in tests, small models disagreed with themselves most about what counts as a reason. The word-list guess is hidden from you on purpose; do not look it up in `audit.json`. Then:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/label.py apply audit.json labels.json
```

Up to 150 units you judge all of them and the counts are exact. Above that `label.py` samples, and prints an estimate with a 95% interval and how often the word list agreed with you. Report that interval, not a single number. Pass `--all` to `sample` if the owner wants every unit judged.

The sample is ordered by a hash of each unit's text, so the same harness gives the same sample. On a re-audit pass `--reuse old-labels.json` to `sample`: units whose text has not changed keep their answers, even if they moved, and only new text is left to judge. To check how far two readers agree, have both judge the same sample and run `label.py agree first.json second.json` (agreement and Cohen's kappa for the order/no-order call and for the full label, plus every unit they disagree on; below 0.6 the readers do not share a definition yet).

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

### 4b. Send walkers through it (optional, ask first)

Your trace says where an agent could get lost. Walkers show where agents do. A walker is a fresh subagent that gets only the situation, not your trace, and goes through it. It costs one agent run per walker per entry, so ask the owner before starting.

- Start one walker per model you can run (for example a small, a mid and a large one). If you have one model only, one walker is still worth having. Start each in the harness's repository with read-only tools, so the instruction files load as they do in real work.
- Give it the entry's situation in plain words and ask it to proceed exactly as it really would, up to the first real change, without changing anything. Then ask for a short work log: the files, skills and commands it opened in order, the rules it followed, what it had to guess because no rule said, what it looked for and did not find, and the first real change it would make or where it stopped. Ask for a log of what it did, not an account of its reasoning: on a real run, one model's safeguards refused the reasoning-shaped request before it read a file, and accepted the work log. If it cannot ask anyone during the run, tell it so.
- Check what walkers report before you draw it. A small model once reported a missing section that was there. Where a walker was wrong, keep its account and say so in `did`.
- Map each account onto your nodes. For every step where the walker did something worth showing, write a stop: `did` (one or two sentences, its own account, not your guess) and `lost: true` if it spent effort there without getting further (searched for something missing, went back and forth, waited for an answer). If it never reached the first action, `stuck` is the step where it stopped.
- If a walker ran into something your trace does not have, your trace is missing a node. Add it, then map.

Name walkers by what the owner will recognise ("small model", "the reviewer agent"). One run per walker is an example, not a rate: say so in the report, and say how the walkers were run (`walk_note` in `flows.json`).

### 5. Find contradictions and loops

- **Contradiction**: one situation, two quotes, two different actions. Quote the lines verbatim with `file:line`, copying from `audit.json` `records`; `render.py` rejects a quote that is not at the line you cite. If one side comes from text that was not scanned and cannot be (a prompt you can only paraphrase from memory, a file you may not share), mark that side `"unverified": "why"`; only that side goes unchecked and the page says so. Text you can share goes in with `--external` instead. If you need to stretch a reading to make them clash, it is not a contradiction; mark it `ambig` in the flow instead.
- **Loop**: a cycle the rules can drive (wake → check → nothing to do → stop → wake). Say what would end it. If nothing does, `exit` is `null`.
- Look for contradictions in one pass over every unit you judged a rule, across all files, with the whole list in front of you. Do not look only inside one file, one topic or the near-duplicate pairs: contradicting rules are usually worded differently and sit in files about different things, and in a test with ten planted contradictions the near-duplicate pairs held none of them. Near-duplicates are still worth a look for copies that have drifted apart.

### 6. Write flows.json and render

Schema and a full example: [references/flows-format.md](references/flows-format.md).

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/render.py audit.json flows.json -o maze.html --title "<project> harness maze"
```

`render.py` refuses malformed flows (unknown kind, a file not in the audit, an entry without exactly one `first`, a contradiction quote that is not in the source). Fix the flows, don't loosen the check. If it says a file is not in `audit.json`, the agent really reads that file: rescan with `--include '<that path>:read'` rather than dropping the node.

### 7. Report

Lead with the maze: which entry is the worst, where the trace or the walkers got lost, and what the trap is in one sentence each. Then four numbers: % of directives with no reason, contradictions, steps and KB before the first action (worst entry), loops with no exit. Add the tools with a problem and the tool forks if there are any, the line refs that moved, the folders flagged in `attention`, and any high/medium `bottlenecks`. Then the two or three findings that explain most of the maze, each with its quotes. Attach `maze.html`.

Say plainly how each number was made. Directive / reason: judged by you on every unit, or on a sample with the interval `label.py` printed, or (if step 2 was skipped) a word-list guess. Contradictions and flows are your reading; the quotes let the owner check it.

On a re-audit, compare with the last one before reporting a change:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/compare.py old-audit.json audit.json
python3 ${CLAUDE_PLUGIN_ROOT}/skills/harness-maze/scripts/compare.py --git <repo> <old-ref> WORKTREE -- <scan args>
```

The first form says whether the change came from the harness, from the tool (version, options, counting method) or from both. When it says both, use the second form: it rescans the old ref with the current tool, so every difference it shows is the harness.

If the owner asks what to do next, [references/reading-the-map.md](references/reading-the-map.md) lists what each finding usually means. Propose; don't apply.

## Limits

- The word-list guess misses directives phrased as plain description and finds only about two in three reasons (measured: `eval/RESULTS.md` in the repo). It covers English and Korean only; a unit in another language is set aside per unit, not per file. Step 2 is what makes the number hold in other languages.
- Tool tracing reads the rule text and the script source only. It does not run anything, finds only data paths written as quoted strings in the script, and cannot tell a flag that is built at runtime from one that is gone.
- KB read is a lower bound: it counts files once and ignores tool output and conversation.
- The algorithm view is only as good as the trace. Two people tracing the same entry should get close results; if they don't, the harness itself is ambiguous there, and that is a finding.
