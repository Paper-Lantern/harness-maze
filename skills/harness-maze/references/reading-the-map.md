# Reading the map

What each finding usually means, and what owners tend to do about it. Use this to propose next steps, not to apply them.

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
