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

## What the scan could not see

`meta.unfollowed` lists links past the follow depth, `meta.symlinks` the linked folders, and the summary the units in a language with no word list. If a finding depends on one of those, say so; the map is silent there, not clean.
