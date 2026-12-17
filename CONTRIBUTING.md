# Contributing to harness-maze

Thanks for helping make `harness-maze` better.

## Design principles

- **Zero runtime dependencies**: Everything in `harness_maze/` and `skills/harness-maze/scripts/` runs on the Python 3.9+ standard library only.
- **Single source for scripts**: `skills/harness-maze/scripts/` is the canonical implementation used both by the Claude Code plugin and by the packaged `harness-maze` CLI.
- **Self-contained output**: `render.py` produces one standalone HTML file (`maze.html`) with no external network requests.
- **Measure honestly**: Every metric should state how it was computed, and any claim in `eval/` should be backed by reproducible scripts and raw data.

## Local development

Run the full test suite (no third-party packages required):

```bash
python3 -m unittest discover tests -v
```

If you change `scan.py`, `label.py`, `render.py`, or `template.html`, rebuild the `examples/tiny-shop` fixture before opening a PR (the test suite asserts byte-for-byte reproducibility):

```bash
cd examples/tiny-shop
S=../../skills/harness-maze/scripts
python3 $S/scan.py harness --include 'docs/*.md:read' --concepts concepts.json --external platform=platform.md --dates off -o audit.json
python3 $S/label.py apply audit.json labels.json
python3 $S/render.py audit.json flows.json -o maze.html
```

Self-audit the repository rules and docs before committing:

```bash
python3 -m harness_maze scan . --dates off --fail-on dead_links,tool_problems,bottlenecks
```

## Version & release checklist

1. Keep the exact same `X.Y.Z` version in `skills/harness-maze/scripts/scan.py` (`VERSION`), `pyproject.toml`, `.claude-plugin/plugin.json`, and the top `## X.Y.Z` heading in `CHANGELOG.md` (enforced by `tests/test_harness_maze.py`).
2. Keep `README.md`, `README.ko.md`, `docs/index.html`, `skills/harness-maze/SKILL.md`, and `skills/harness-maze/references/reading-the-map.md` in sync with any new flags, checks, or outputs.
3. After merging to `main`, tag `vX.Y.Z` and push the tag — `.github/workflows/release.yml` builds wheels/sdists and publishes the GitHub Release automatically.
