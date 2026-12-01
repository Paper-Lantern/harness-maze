# A real harness: a game studio run by agents

![Three models walking three entries of a real harness](../../docs/fantasy-survival.gif)

This is harness-maze run on a harness in daily use: a small game project (Godot) whose agents work from two repositories, an operations repo (studio rules, decision table, owner-facing skills) and the game repo (build rules, ledger, art and code skills). Everything is in Korean. Open [`maze.html`](maze.html) to click through it.

The source repositories are private, so only the page and the trace are here; `audit.json` (which holds every rule's text) is not.

## How it was run

- `scan.py` over both repos with the docs the harness tells agents to read: 101 files, 2.2 MB, 7,798 rule units. 80% of directives give no reason by the word-list guess; step 2 (a reader judging) was not run this time.
- Three entries, each a real situation from that week, given in plain words to fresh agents: a coordinator hands a thread a ledger row; the owner tells a working thread about a bug; the owner asks for a sprite to be redrawn.
- One walker per model (a large, a mid and a small model), nine runs, each in a copy of both repos with no remote, read-only tools, nobody to ask, told to stop just before the first real change and then write a work log. About 5.70 USD in all. One run per walker is an example, not a rate.

## What it showed

**The data view was clean and the agents still got lost.** This harness had already been fixed against earlier versions of the tool: after the owner's list of known exceptions, 0 dead links, 1 tool with a problem, 3 near-duplicate pairs. The walkers lost time at six places, and only one of them is something `scan.py` looks for. The rest:

- **A live pointer to the wrong map.** The code map the rules send agents to when they don't know where to look exists, opens, and never mentions the folder where the current game's battle code lives. It maps the previous game. Sent after a bug in hero combat, the large model searched and gave up, the small one went to code that is being removed and built a theory there, and only the mid model reached the right file, by searching rather than by the map. No link is dead, so no number moved.
- **A stale line number in prose.** "the shadow is drawn around line 1165" — it is at line 1803 now.
- **A rule for one side only.** "Only start rows whose status is *criteria fixed* or later" tells the coordinator what to hand out. Nothing tells a thread what to do when it is handed a row that is not. All three walkers stopped at that branch and took three different ways out: ask and stop, write the code but don't merge, stop to ask about a detail. The owner's own earlier trace had an answer there ("ask in the evening batch") that no walker found.
- **A rule built on a premise that no longer holds.** A skill says threads never talk to the owner directly, so only the coordinator records what the owner says. On the platform this studio uses, the owner writes straight into threads. Two walkers opened that skill, found it was not for them, and had no other procedure.
- **One request, several targets.** "Redraw the flag": there are three flags on screen, and another thread is rebuilding one of them. Two walkers stopped to ask which; the large model picked one and went on.

**What 0.6.0 adds, from this run.** Two of the traps above are now measured. `attention` sets commits per code folder in the last 30 days against how often the rules name it: the battle-code folder had 23% of the commits and 3% of the mentions and is the first folder flagged. `line_refs` checks every line number a rule names: the "around line 1165" comes up with 9 commits to that file since the rule was written, alongside four others. The page in this folder is drawn with 0.6.0 and without the owner's list of known exceptions, so it shows the raw 32 dead links and 7 tool problems; all 32 links and 6 of the 7 tools point at run outputs, local settings, test data or the previous project's repo, which the owner lists as expected. The one left is the content registry below.

**What the scan got right and wrong**, checked by hand (0.5.0):

| finding | verdict |
|---|---|
| tool with a problem: a content registry script reads three docs that no longer exist | real. An art skill tells agents to run `--check`, and it prints an error |
| near-duplicate pairs | 2 of 3 are the same rule copied into the two always-loaded files, one of them drifted (one copy lost a clause) |
| tool fork: the merge check and the determinism lint "do the same job" | false. Both tools are named in one row of the decision table, and every tool in a matching unit was counted for the concept. Fixed in 0.6.0: each mention of the concept claims only the nearest tool |

**Walkers need checking too.** The small model reported a missing section that is there, and read a table and a sentence that agree as a contradiction. The `did` lines on the page are the walkers' own accounts; where one was wrong, the page says so.

**The step-4b prompt tripped a safeguard.** Asking the mid model for "a numbered account of where you had to decide and what you chose" was refused by the model's safeguards on all three entries before it read a file. Asking for a short work log (files opened, rules followed, what was guessed, what was missing, where it stopped) went through.
