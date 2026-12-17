# harness-maze

Contributor and agent rules for maintaining this repository. Detailed contributor setup lives in [CONTRIBUTING.md](CONTRIBUTING.md).

## Invariants

- **Zero runtime dependencies:** Every file under `harness_maze/` and `skills/harness-maze/scripts/` must run on the Python 3.9+ standard library only (no third-party imports, no Python 3.10+ union syntax without `__future__`).
- **Single canonical scripts:** `skills/harness-maze/scripts/` is the canonical implementation; `harness_maze/` wraps it cleanly rather than duplicating logic.
- **Public boundary:** Keep all code, fixtures, docs, and tests generic and free of external private paths or personal info.

## Verification before PR

- Run the full unit test suite (`python -m unittest discover tests -v`) because CI runs it across Linux and Windows.
- Rebuild the tiny-shop fixture (`scan.py`, `label.py`, `render.py`) whenever scanner, labelling, rendering, or template code changes, so byte-for-byte tests stay green.
- Self-audit the repository (`python -m harness_maze scan . --dates off --fail-on dead_links,tool_problems,bottlenecks`) so our own rules and documentation never drift.

## Version & release sync

Every release update must keep all four version locations identical (enforced by tests) and publish documentation and GitHub Releases together:

1. Bump the same `X.Y.Z` string in [scan.py](skills/harness-maze/scripts/scan.py), [pyproject.toml](pyproject.toml), [plugin.json](.claude-plugin/plugin.json), and a new top `## X.Y.Z` heading in [CHANGELOG.md](CHANGELOG.md).
2. Update [README.md](README.md), [README.ko.md](README.ko.md), [SKILL.md](skills/harness-maze/SKILL.md), [reading-the-map.md](skills/harness-maze/references/reading-the-map.md), and [docs/index.html](docs/index.html) whenever CLI flags, checks, or outputs change.
3. Merge via PR (standard merge commit, never squash), then push an annotated tag matching the top changelog heading to trigger [release.yml](.github/workflows/release.yml) for wheel/sdist build and GitHub Release creation.
