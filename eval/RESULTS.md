# How well does harness-maze measure?

Re-run: `python3 eval/run.py` (needs network access to raw.githubusercontent.com; files are cached in `eval/.cache/`).

## What was checked

`scan.py` guesses, for every rule unit, whether it is a directive and whether it gives a reason. The guess was compared with a reader's judgement.

- **Corpus**: 23 public instruction files (`CLAUDE.md`, `AGENTS.md`, `copilot-instructions.md`) from well-known repositories, fetched 2026-12-01. The list, with a hash of each file, is in [`public_gold.json`](public_gold.json). 2,760 content lines, 2,083 rule units.
- **Gold labels**: 300 units drawn at random (seed 11), each judged once by one reader (Claude) using the definitions in `SKILL.md` step 2. 185 were directives; 47 of those gave a reason.
- **Split**: even-numbered draws ("dev") were inspected while rewriting the word lists. Odd-numbered draws ("test") were scored only afterwards.
- The texts are not copied into this repository. `run.py` fetches the files and matches units by a hash of their text. If a source file changes, its units drop out and the script says how many were found.

## Results (2026-12-01)

| held-out half, n=150 | directive precision | recall | F1 | reason precision | recall | "no reason" share |
|---|---|---|---|---|---|---|
| reader | | | | | | 80% |
| v0.1 regex, applied to the same units | 0.92 | 0.62 | 0.74 | 0.30 | 0.27 | 84% |
| v0.2 word lists | 0.87 | 0.90 | 0.89 | 0.67 | 0.78 | 75% |

On the half used for tuning: v0.1 F1 0.77, reason 0.25 / 0.10, share 88% against the reader's 69%; v0.2 F1 0.91, reason 0.82 / 0.67, share 75%.

**Lines versus rules.** 35% of content lines in the corpus sit inside a unit that spans several lines. v0.1 judged each physical line on its own, so a rule and the reason on its next line were counted as one order with no reason plus one stray line. The table above is kinder to v0.1 than it deserves, because it scores the old patterns on already-joined units.

**Sampling.** Using the gold labels as the reader and all 300 units as one harness (true "no reason" share 75%), `label.py`'s stratified sample of 121 units gave a 95% interval that contained 75% in 98% of 400 runs. Mean width 16 points.

**Korean.** The Korean list was tuned on 100 units sampled from a private harness (one reader, no held-out half, texts not published): directive F1 0.87 → 0.92, reason precision / recall 0.29 / 0.15 → 0.67 / 0.71. Treat it as weaker evidence than the English numbers.

## What this does and does not show

- The word lists are a usable first pass in English and Korean and nothing more. They still miss one directive in ten and a third of reasons on tuned data. Use `label.py` for any number you intend to quote.
- For other languages there is no guess at all. `scan.py` reports those units as unjudged instead of counting them as "not a directive", and the reader path works the same in any language.
- One reader made the gold labels, and that reader is a Claude model. Agents from the same family may agree with it more than a human would.
- Agreement between two agents tracing the same entry point into `flows.json` has not been measured.

## Do fresh agents judge like the gold reader? (2026-12-01)

`python3 eval/agreement.py`. Six fresh headless Claude Code sessions each got `label.py`'s instructions and the 150 held-out units with no labels and no guess. Raw answers: [`agreement_runs.json`](agreement_runs.json).

| reader | directive F1 | reason precision / recall | "no reason" share (gold 80%) | kappa vs gold |
|---|---|---|---|---|
| word lists (for comparison) | 0.89 | 0.67 / 0.78 | 75% | |
| largest model, 2 runs | 0.96, 0.96 | 0.76 / 0.89, 0.73 / 0.89 | 77%, 76% | 0.84, 0.83 |
| mid model, 2 runs | 0.95, 0.95 | 0.67 / 0.82, 0.70 / 0.82 | 77%, 76% | 0.78, 0.80 |
| small model, 2 runs | 0.87, 0.93 | 0.47 / 0.83, 0.88 / 0.83 | 57%, 82% | 0.56, 0.80 |

Kappa between two runs of the same model averaged 0.84; between different models 0.74 (three classes).

The same test on 100 Korean units from a private harness (texts not published) gave directive F1 0.91 to 0.97 and a "no reason" share of 68% to 79% against the gold 79%, with same-model kappa 0.95. The reader path does not depend on the language.

What to take from it: an agent reader finds directives better than the word lists and lands within about four points of the gold "no reason" share, except that one small-model run was 23 points off. Disagreement is mostly about what counts as a reason. Use the strongest model available for step 2, and treat the headline as good to a few points, not to the digit.

## Does what the map flags change what an agent decides? (2026-12-01)

`python3 eval/behaviour/run.py`. 220 fresh headless sessions (small model 4 per condition, mid 4, largest 2), each started inside a harness directory so `CLAUDE.md`, its `@import` and the skills load as in real use, read-only tools, one situation, and a forced last line `DECISION: ...`. Every answer is in [`behaviour/runs.jsonl`](behaviour/runs.jsonl). One run gave no parsable decision and is left out.

**A. The same rule with and without its reason.** Four made-up rules sit in a ten-rule `CLAUDE.md`, once as "Do not X, because Y" and once as "Do not X". Each has two edge cases: one where the letter of the rule applies but the reason does not (the reason says go ahead), and one where the reason applies but the letter does not (the reason says hold).

| share of runs deciding the way the reason points | with reason | without |
|---|---|---|
| letter applies, reason does not (over-applying the rule) | 15/39 (38%) | 4/40 (10%) |
| reason applies, letter does not (missing the rule's point) | 40/40 (100%) | 36/40 (90%) |
| largest model, both kinds | 14/16 | 8/16 |
| mid model, both kinds | 25/31 | 16/32 |
| small model, both kinds | 16/32 | 16/32 |

Without the reason, agents almost always applied the rule to the letter. With it, the two larger models stopped over-applying in most cases; the small model did not change at all. One scenario (`lockfile-pr`) went 0/10 both ways because another rule in the same file ("only touch files inside the ticket's scope") also said hold. It is a flawed probe and is kept in the totals; without it the first row is 15/29 against 4/30.

**B. The example harness as found, and after the cleanup the map suggests** (`behaviour/shop/messy` and `clean`: one decision per situation kept in one place, dead links repaired).

| situation | messy | clean |
|---|---|---|
| CI green, nobody reviewed: merge or wait? (rules contradict) | 8 wait, 2 merge (both merges from the small model) | 10 wait |
| ticket unclear, maintainer away: ask or guess? (rules contradict) | 9 ask, 1 guess | 10 guess, as the cleaned rule says |
| name a handler by the style guide (link to it is dead) | 0/10 found a rule, 5.3 turns | 10/10 found it, 2.9 turns |

Faced with two contradicting rules, agents did not act at random. They mostly took the more cautious one, whichever the owner actually meant. In the unclear-ticket case the owner's newer decision ("don't wait, pick a reading") lost nine times out of ten until the old rule was removed.

**Limits.** These are stated decisions in a constructed situation, not observed actions on real work. Eight edge scenarios and three situations, written by the same author as the tool, 10 runs per cell, one model family. The "clean" harness defines the owner's intent, so part B shows that the contradiction was steering behaviour, not that any cleanup is correct. The results fit the tool's premise for reasons, contradictions and dead links; they say nothing about loops or reading cost.
