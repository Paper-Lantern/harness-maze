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
- Agreement between two agents tracing the same entry point is measured further down, on two harnesses only.

## Do fresh agents judge like the gold reader? (2026-12-01)

`python3 eval/agreement.py --how eval/how_before_codebook.txt --format dr` (the instructions as they were up to 0.3; the codebook that replaced them is tested in the next section). Six fresh headless Claude Code sessions each got `label.py`'s instructions and the 150 held-out units with no labels and no guess. Raw answers: [`agreement_runs.json`](agreement_runs.json).

| reader | directive F1 | reason precision / recall | "no reason" share (gold 80%) | kappa vs gold |
|---|---|---|---|---|
| word lists (for comparison) | 0.89 | 0.67 / 0.78 | 75% | |
| largest model, 2 runs | 0.96, 0.96 | 0.76 / 0.89, 0.73 / 0.89 | 77%, 76% | 0.84, 0.83 |
| mid model, 2 runs | 0.95, 0.95 | 0.67 / 0.82, 0.70 / 0.82 | 77%, 76% | 0.78, 0.80 |
| small model, 2 runs | 0.87, 0.93 | 0.47 / 0.83, 0.88 / 0.83 | 57%, 82% | 0.56, 0.80 |

Kappa between two runs of the same model averaged 0.84; between different models 0.74 (three classes).

The same test on 100 Korean units from a private harness (texts not published) gave directive F1 0.91 to 0.97 and a "no reason" share of 68% to 79% against the gold 79%, with same-model kappa 0.95. The reader path does not depend on the language.

What to take from it: an agent reader finds directives better than the word lists and lands within about four points of the gold "no reason" share, except that one small-model run was 23 points off. Disagreement is mostly about what counts as a reason. Use the strongest model available for step 2, and treat the headline as good to a few points, not to the digit.

## Do ideas from knowledge engineering make it measure better? (2026-12-01)

A common ladder for making an AI system dependable goes: glossary and taxonomy, ontology, knowledge graph, guardrails, with tools such as Pydantic, SHACL, SPARQL and SWRL. Each rung was turned into the one concrete change it would mean for this tool, and that change was tested against the sets above before anything was adopted. One helped.

| idea | what it would mean here | test | result | adopted |
|---|---|---|---|---|
| taxonomy | a codebook for step 2: name the kinds a unit can be and the look-alikes that are not reasons | labelling agreement, held-out | kappa between models 0.74 → 0.84, between runs of one model 0.84 → 0.96 | yes |
| ontology | give every rule a topic key, look for contradictions inside a topic | 10 planted contradictions in 418 units | 95% found against 97% without, at 2 to 5 times the cost | no |
| knowledge graph | hand the tracer the file-reference graph, flag reads the graph cannot explain | agreement between tracers on 6 entry points | no gain, and 0 of 326 reads flagged | no |
| guardrails, shape validation (Pydantic, SHACL) | validate `labels.json` and `flows.json` | none needed | `render.py` and `label.py` already refuse malformed input; in about 60 agent runs here no failure came from a malformed file | already there |
| query and rule languages (SPARQL, SWRL), RDF | store the audit as triples, query it | none | the questions asked of an audit are fixed and few, and every one is a few lines of Python over `audit.json`; a triple store would add a dependency to a tool that has none | no |

### Taxonomy: a codebook for labelling (adopted)

`python3 eval/agreement.py`. Same six-session setup as above, same 150 held-out units, with `label.py`'s new instructions: pick one of five kinds (`rule`, `fact`, `pointer`, `data`, `other`), then for a rule say whether it gives a reason, with the usual look-alikes listed (text that narrows the rule, the task a step performs, a pointer or a decision id). Raw answers: [`agreement_codebook_runs.json`](agreement_codebook_runs.json).

| | before (two yes/no answers) | with the codebook |
|---|---|---|
| kappa between two runs of one model | 0.84 | 0.96 |
| kappa between different models | 0.74 | 0.84 |
| kappa vs gold, largest model | 0.84, 0.83 | 0.88, 0.87 |
| kappa vs gold, mid model | 0.78, 0.80 | 0.76, 0.77 |
| kappa vs gold, small model | 0.56, 0.80 | 0.83, 0.84 |
| "no reason" share (gold 80%) | 57% to 82% | 78% to 83% |

On the 100 private Korean units: kappa between models 0.74 → 0.79, between runs of one model 0.95 → 0.94; against gold the largest model went from 0.81, 0.81 to 0.83, 0.85, the mid model from 0.65, 0.70 to 0.73, 0.74, the small model from 0.83, 0.81 to 0.75, 0.83.

What to take from it: readers agree with each other clearly more, which was the weak point; the stray small-model run is gone; agreement with the gold reader moves by a few hundredths either way. The mid model became stricter about what is a rule (directive recall 0.88, from 0.95) and that cost it a little against gold.

How it was made, so the numbers can be weighed: the codebook was written from disagreements on the tuning half of the English set. A first draft had no `data` kind; on the Korean sample the largest model then called glossary table rows rules and its kappa against gold fell to 0.39. The `data` kind and the line "who decided a rule, or when, is not why" came from that, so the Korean numbers are not held-out. The held-out English half was run once per draft (three times) and no wording was changed in response to its errors.

### Ontology: topic keys for finding contradictions (not adopted)

`python3 eval/contradictions/run.py`. The harness in [`contradictions/harness`](contradictions/harness) is machine-written filler for a made-up service (13 files, 418 rule units) with ten contradiction pairs and five look-alike pairs that do not clash planted by hand ([`planted.json`](contradictions/planted.json)). Twelve sessions, two per model per method. Raw answers: [`contradictions/runs.json`](contradictions/runs.json).

| method | planted contradictions found | look-alikes flagged | other pairs reported: real / not | cost |
|---|---|---|---|---|
| one pass over all units | 58 of 60 (97%) | 6 of 30 | 3 / 5 | $1.11 |
| topic key for every unit, then compare inside each topic | 57 of 60 (95%) | 4 of 30 | 1 / 10 | $2.87 |
| near-duplicate pairs from `scan.py`, no agent | 0 of 10 | | | |

Topic keys did not find more, cost more, and added a way to fail: in two small-model runs the two sides of a planted pair got different keys and could no longer meet. A model that can hold 400 rules at once does not need them sorted first. The near-duplicate result is the useful one: the planted pairs say opposite things in different words, so text similarity cannot see them, and `SKILL.md` no longer points there first.

Limits: one harness, planted contradictions that are clear-cut, 418 units. A harness too large for one pass was not tested, and there topic keys or chunks may be needed. One look-alike pair was flagged by most runs and reads as a real clash on its face; it is counted as planted. The filler also contained two contradictions nobody planted, which runs found; they are in the "real" column.

### Knowledge graph: the file-reference graph for tracing (not adopted)

`python3 eval/flows/run.py`. Sessions traced three entry points of the example harness as step 4 asks, half of them also given the list of which file points to which, built from `scan.py`'s links and imports. Three mid-model runs and one largest-model run per condition. Raw answers: [`flows/runs.json`](flows/runs.json). The same was run on a private harness of 27 files with three entry points (not published).

| | example harness, no graph | with graph | private harness, no graph | with graph |
|---|---|---|---|---|
| overlap of the files two tracers say are read (Jaccard) | 0.94 | 0.92 | 0.74 | 0.65 |
| reads the graph cannot explain | 0 of 62 | 0 of 59 | 0 of 145 | 0 of 60 |

The graph did not bring tracers closer; on the larger harness those given it listed fewer than half as many reads and agreed less. And a check that flags a `read`-layer file reached before anything points to it would have fired on none of 326 reads, so it was not built.

This is also the first measurement of how far two tracers agree: nearly the same files on a 9-file harness, about three quarters on a real 27-file one. Only the set of files read was compared, not the order of steps or the conflicts found, and eight runs per harness is a small number.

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
