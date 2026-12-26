<!-- agent-handoff-kit template v0.1.0 -->
# Agent Handoff

Structured handoff record between coding agents and human maintainers. Do not include secrets, personal data, private absolute paths, or unverified test claims.

## Goal

Implement the complete v0.1 local-first specification from issue #1 (`init`, `snapshot`, `validate`, reusable templates, synthetic workflow docs, unit tests, and cross-platform GitHub Actions).

## Scope

- Included: `agent_handoff/` CLI package (stdlib only), `tests/test_agent_handoff.py`, `AGENTS.md`, `docs/HANDOFF.md`, `docs/EXAMPLE-WORKFLOW.md`, `CONTRIBUTING.md`, `README.md`, `.gitignore`, `.github/workflows/ci.yml`.
- Excluded: paid API calls, external dependencies, daemons, network requests, telemetry, modifying other user projects, merging, or publishing releases.

## Base/Head

- Base branch / commit: `main` (`3c99fe4`)
- Head branch / commit: `feat/v0.1-agent-handoff-cli` (see PR head commit)

## Changes

- Added `agent_handoff` package (`__init__.py`, `__main__.py`, `cli.py`, `git_snapshot.py`, `templates.py`, `validator.py`).
- Added `tests/test_agent_handoff.py` covering clean/dirty repos, unusual filenames (spaces, newlines, backticks, tabs, non-UTF-8), renames, unborn/detached HEAD, non-overwriting `init` (including dangling symlinks), missing/directory/unreadable/invalid-UTF-8 `validate`, non-Git directories, and `--max-files`/`--max-commits`/`--max-bytes` bounds.
- Added `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `docs/EXAMPLE-WORKFLOW.md`, `.gitignore`, and `.github/workflows/ci.yml` (Python 3.10–3.13 on `ubuntu-latest` and `macos-latest`).

## Verification

- `python3 -m unittest discover -s tests -v` (macOS 27.3 `arm64`, 8 GB RAM, Python 3.9.6): **exit 0** — **17 tests in 1.965 s, OK**.
- `python3 -m agent_handoff snapshot | wc -c`: **408 bytes** on clean checkout (measured; no token/cost savings claimed).
- `python3 -m agent_handoff validate docs/HANDOFF.md`: verified after writing (see PR description for exact output).

## Limitations

- Local macOS environment only had system Python 3.9.6; Python 3.10–3.13 execution relies on GitHub Actions CI on Linux and macOS.
- `validate` checks section heading structure only — not factual correctness or security.
- `snapshot` isolates system and global Git config (`GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=<devnull>`, `HOME` omitted), but repository-local `.git/config` may still affect Git commands; do not assume running inside an untrusted repo is side-effect-free.
- `snapshot` does not scan tracked file names for secret-looking strings (e.g., if a user committed a secret directly inside a filename); review output before sharing.
- No token/billing savings benchmarked.

## Next steps

- Review the PR diff and verify GitHub Actions passes across the Python 3.10–3.13 Linux/macOS matrix.
- Human maintainer decides whether to merge and tag a release.

## Approvals

- Maintainer approval required before merging or publishing a release.
