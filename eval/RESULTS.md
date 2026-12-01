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
- One reader made the gold labels. A second reader would disagree on borderline units (how-to lines, norms stated as facts, permissions), so the scores carry a few points of label noise. Agreement between two readers has not been measured.
- Whether an agent, following `SKILL.md`, labels as well as the gold reader has not been measured either. Nor has agreement between two agents tracing the same entry point into `flows.json`.
- None of this says that a harness with fewer unexplained directives, contradictions or dead links makes an agent behave better. That needs a behaviour experiment: the same tasks run against a harness before and after cleanup.
