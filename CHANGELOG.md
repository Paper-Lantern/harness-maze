# Changelog

## 0.3.1

Fewer false alarms in the `tools` section:

- Arguments after a lone `--` belong to the script the runner starts (`node run.mjs case.txt -- --point 3`), so they are no longer checked against the runner's flags.
- A flag that is not in the script itself is also looked for in the local modules it imports, including a package with the script's own name (a thin `sync.py` that hands off to `sync/`).
- Data paths in comments, docstrings and help, usage or example text, paths the script writes, and placeholder names (`x.md`, `a.md`, `example.json`) no longer count as missing data.

## 0.3.0

- **Links are followed.** A file the harness links to or names by path is scanned as `read`, up to `--follow-depth` links deep. Each file records who linked it; links left unfollowed are listed in `meta.unfollowed`.
- **Symlinked folders** are read and listed in `meta.symlinks` (`--no-follow-symlinks` to list only).
- **Rules are traced to tools.** A new `tools` section lists each script or command the rules name, with its problems: missing, a flag the script does not take, a data file that is missing or has not changed in `--stale-days` days (`--dates git|mtime|off`). Two tools for one job are reported as forks.
- **Text from outside the repo** joins the audit with `--external NAME=FILE` and is quoted as `ext:NAME:LINE`.
- **Per-side unverified quotes.** A contradiction side marked `"unverified": "why"` is the only one left unchecked; the page marks it. `--skip-quote-check` is kept but deprecated.
- **Meta and compare.** `audit.json` now records the tool version, the options and a fingerprint of the harness text. New `compare.py` says whether a change between two audits came from the harness, the tool or both, and `--git` rescans an old ref with the current tool so the harness part stands alone.
- **Stable labelling.** The sample is ordered by a hash of each unit's text, `label.py sample --reuse` carries answers over by text, and `label.py agree` reports agreement and Cohen's kappa between two readers.
- **Languages per unit.** A long unit in a language with no word list is set aside on its own instead of with its whole file.
- The example harness now shows a broken tool, a tool fork, a platform-prompt contradiction and followed links.

## 0.2.0

- Directive and reason are judged by a reader (`label.py`), with the word-list guess kept as a baseline and its agreement reported.
- Contradiction quotes are checked against the scanned text at their `file:line`.
- Labelling-agreement and behaviour experiments in `eval/`.

## 0.1.0

- First release: `scan.py`, `render.py`, the skill and the tiny-shop example.
