# Reading the map

What each finding usually means, and what owners tend to do about it. Use this to propose next steps, not to apply them.

## The maze

Each entry point is drawn as a maze with one way through: a dark-walled corridor with the steps of the trace along it in order. The corridor opens to the side only where the trace does. A shaded passage is a trap: a dead end (a pointer to something that is not there), a conflict (two rules pull opposite ways) or a guess (the rules are silent). A short plain one is a choice a rule asks for. A ring in a corner is a loop. A longer stretch between two steps means more KB read there. How the corridor bends means nothing, and the faint maze around it is backdrop that cannot be entered.

If walkers were sent through, each coloured line is one agent's run. Where a line turns into a side passage, that agent lost time there; a square is where it stopped for good. A trap that every walker walks past is cheap. A trap where they all stop is the first thing to fix. When walkers stop somewhere the trace sails through, believe the walkers and look at what the trace assumed.

## Directives with no reason (high %)

A rule without a reason can only be obeyed or broken. The agent cannot tell when it applies, so it over-applies it, or drops it when another rule sounds more urgent. Rules with a reason ("…because reviewers stop reading after 400 lines") can be applied with judgment, and can be deleted with confidence when the reason goes away.

Typical fix: for the rules that fire most, add the why in one clause. Rules nobody can give a reason for are candidates for deletion.

## Contradictions

Usually two files written at different times. The newer decision lives in one place; the old one was never removed. In tests the agent mostly picked whichever sounds stricter, and did so consistently. So the symptom is not random behaviour: it is a newer, looser decision that never takes effect while the old rule is still written down somewhere.

Typical fix: decide once, keep the rule in one file, and have the other file point to it instead of restating it.

## Near-duplicates and concept repetition

A rule copied into five files will be edited in one. Repetition is where the next contradiction comes from. High repetition also means the owner does not trust the agent to remember the rule, which is often a sign the rule has no reason attached.

## Dead links

Each one is a step where the agent either searches (cost) or skips silently (the rule behind the link is lost). A dead link on an entry's path to its first action is worse than one in a side doc.

`dead_links_sure` counts markdown links and imports, which are always meant to open. The rest are paths in backticks: some are examples or files made later, so read the sentence before you fix one. A link that leaves the scanned folders is listed under `outside_links` and not counted. If the harness names the checkout next door as `../name` and the file is there, `found_in` says which one; otherwise nobody can tell from this repo alone. A file with a date in its name (`2026-01-31_notes.md`) is history, and its old paths are not counted either.

## Fix first

`fix_first` puts at most ten findings in order. The order follows what the runs in `eval/RESULTS.md` showed to change behaviour: a broken link or command, then an order with no reason. Size and repetition are left out, because no run showed that they change what an agent does. It is a place to start, not a score.

## Steps and KB before the first action

Long paths mean the agent pays a reading tax on every task, and the rules at the end of the path get the least attention. Look for files on the path that the entry does not actually need: move them to the `read` layer and link them from where they matter.

## Loops with no exit

A loop the rules can drive forever: an agent woken on a timer that finds nothing, notes it, and stops, hour after hour. It burns runs and fills logs with "nothing to do". Every loop needs an exit condition or a back-off written into the rule that wakes it.

## Ambiguous steps

Where the rules go silent, agents guess, and different runs guess differently. If two people tracing the same entry disagree, the harness is ambiguous there. That is usually the most valuable place to add one sentence.

## Tools with a problem

A rule that says "run X" is only as good as X. A missing script, a flag the script no longer takes or data that stopped updating means the agent follows the rule and gets nothing, or worse, gets old numbers and trusts them. Fix or delete the tool and the rule together; a rule pointing at a broken tool is a dead link that looks alive.

## Two tools for one job

Two scripts that answer the same question will drift, and the rules that name them will start to disagree. Pick one, point every rule at it, and remove the other.

## Line numbers that moved

A line number in a rule is a promise about a file that keeps changing. Past the end, it is a dead link; changed since, it may still be right but nobody has checked. Point at a function or a search string instead of a number, or drop the number.

## Where the work is, where the rules point

"Busy, rarely named" is the dangerous one: the team works there every day, and the docs the rules send the agent to describe something else. Check the code map or architecture doc for that folder first. "Named often, little work" is usually a tool folder (fine) or a system being retired whose docs still sit on the main road.

## Silent maze bottlenecks

Checks distilled from harness-doctor linters for bugs where no error is thrown, yet the agent silently loads the wrong file, skips a rule, or loses its place:

- **Shadowed `AGENTS.md` (`shadowed_entry`)**: Claude Code ignores `AGENTS.md` whenever a `CLAUDE.md`, `.claude/CLAUDE.md`, or gitignored `CLAUDE.local.md` sits at or above that folder without `@AGENTS.md`. Meanwhile Codex and Cursor still follow `AGENTS.md`, splitting team behaviour silently. Fix: add `@AGENTS.md` on its own line (a prose `"read AGENTS.md"` does not auto-expand), or keep one canonical file.
- **Mis-scoped rule files (`misscoped_rule`)**: Claude Code only reads `paths:` in `.claude/rules/*.md` (a Cursor-style `globs:` or Copilot `applyTo:` is silently ignored, promoting the rule into every turn's `auto` layer). Conversely, Cursor silently ignores plain `.md` files under `.cursor/rules/` unless renamed `.mdc`.
- **Dead path globs (`dead_glob`)**: A path-scoped rule (`paths:`, `globs:`, `applyTo:`) whose pattern matches zero files in the repository never loads. Fix the glob after a folder move or delete the rule.
- **Context load folds & budgets (`budget_overflow`)**: Files past platform ceilings lose rules without warning — Claude Code's 200-line adherence guideline on `auto` files, `MEMORY.md`'s 200-line / 25 KB load fold (anything past the fold is never loaded), Codex's 32 KB `AGENTS.md` truncation, and Windsurf's 12,000-character limit.
- **Skill trigger budget (`skill_budget`)**: Missing `description:` prevents triggering; a single skill over 1,536 characters gets truncated in listings; a combined catalog over ~15,000 characters pushes trailing skills out of the system prompt.
- **Deep or circular `@import` chains (`import_depth`, `import_cycle`)**: Claude Code stops expanding `@imports` past 4 hops, and circular imports indicate tangled dependencies. Flatten into root references or on-demand skills.
- **Broken section anchors (`broken_anchor`)**: The target markdown file opens cleanly, so link checks look green, but `#old-section` is gone (closest matching heading is suggested when found).
- **Emphasis saturation (`emphasis_wall`)**: When 30%+ of rules shout `CRITICAL` / `MUST` / `NEVER`, none stand out. Keep hard invariants in hooks or linters and reserve strong markers for genuine stops.
- **Two-way references (`back_reference`)**: A parent and a child file link to each other: an entry or rule and the doc it sends the agent to, or a `SKILL.md` and a file in its own folder. Every move or rename then needs two edits, and an agent can bounce between the pair instead of going deeper. Same-level docs that cross-link ("see also") are left alone. Keep the link that goes from general to specific (ICM pattern 3).
- **Entry carries body (`entry_router`)**: A root `CLAUDE.md` / `AGENTS.md` that already routes to three or more harness files but still holds more than ~60 content lines. All of it loads for every task. Move the sections only some tasks need into the files it already routes to (ICM pattern 6). Splitting adds reads, so check the walk test afterwards.
- **MCP config (`mcp_config`)**: Invalid JSON, server entries missing both `command` and `url`, missing repo-local scripts, or literal secrets inside `env` silently break integrations or leak credentials.
- **Unsafe permissions (`unsafe_permission`)**: Shared `.claude/settings.json` setting `bypassPermissions` or broad wildcards like `Bash(*)` disables safety prompts across every contributor's session.
- **Agent definition (`agent_definition`)**: `.claude/agents/`, `.cursor/agents/`, or `.github/agents/` files missing `description:`, empty prompt bodies, or duplicate `name` values stop delegation from routing cleanly.

## Walk test

Each traced path's caption ends with a walk test borrowed from the Interpretable Context Methodology: an agent with no context should know where to work from the entry file plus at most **two files it opens itself**, and **no single step should pull in more than about 8k tokens**. Files that attach on their own (`auto`, and `path` rules when their folder is touched) do not count as reads; each file counts once. The Markdown summary reports how many paths pass. It measures the trace you wrote in `flows.json`, so it is only as good as that trace. The bar is a rule of thumb, not a limit of any platform: a path that fails it is a place to look, not a bug.

## What the scan could not see

`meta.unfollowed` lists links past the follow depth, `meta.symlinks` the linked folders, and the summary the units in a language with no word list. If a finding depends on one of those, say so; the map is silent there, not clean.
