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
