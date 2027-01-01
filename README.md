# agent-handoff-kit

A lightweight, local-first toolkit for reproducible handoffs between coding agents and human maintainers.

- **Python 3.10+ standard library only** (zero runtime dependencies; no daemon, network calls, API keys, telemetry, or paid requests).
- **Safe by default:** snapshots exclude diff bodies, commit messages, remote URLs, environment variables, untracked file contents, and absolute paths.
- **Portable:** macOS and Linux.

## Quickstart

You need Git and Python 3.10+. Clone the kit and keep your terminal in its directory; no Python packages or virtual environment are required.

```sh
git clone https://github.com/Aneeshg-del/agent-handoff-kit.git
cd agent-handoff-kit
python3 -m agent_handoff --help
```

### Try it without touching an existing project

Create a disposable Git repository with a synthetic staged file and an unstaged edit:

```sh
demo="$(mktemp -d)"
git -C "$demo" init -q
printf 'Synthetic note\n' > "$demo/notes.txt"
git -C "$demo" add notes.txt
printf 'Unstaged update\n' >> "$demo/notes.txt"

python3 -m agent_handoff init --repo "$demo"
python3 -m agent_handoff snapshot --repo "$demo"
python3 -m agent_handoff validate "$demo/docs/HANDOFF.md" --require-rejected-approaches
```

The snapshot reports `AM` for `notes.txt` (staged addition and unstaged modification), without its contents. The new handoff template passes the nine-heading structural check. Validation does not verify the handoff's accuracy. The temporary repository is retained for inspection.

### Use it on your own project

From the kit directory, substitute the path to your existing Git repository:

```sh
python3 -m agent_handoff init --repo /path/to/repo
python3 -m agent_handoff snapshot --repo /path/to/repo
python3 -m agent_handoff validate /path/to/repo/docs/HANDOFF.md
```

`init` creates only missing templates; it never overwrites existing files. Complete the handoff with verified evidence and review the snapshot before sharing. If the kit is already available on `PYTHONPATH`, you can instead run the commands from your project's directory without `--repo`.

## Commands

| Command | Purpose | Exit codes |
|---|---|---|
| `python3 -m agent_handoff init [--repo PATH]` | Installs `AGENTS.md` and `docs/HANDOFF.md` only if missing; never overwrites existing files or dangling symlinks. | `0` ok, `2` not a Git repo / I/O error |
| `python3 -m agent_handoff snapshot [--repo PATH] [--max-files N] [--max-commits N] [--max-bytes N]` | Outputs a bounded Markdown summary with branch, HEAD, tracked changed-file names, staged/unstaged status, and recent commit IDs. Escapes spaces/control chars/newlines/backticks and disables Git hooks/fsmonitor/pager. | `0` ok, `2` not a Git repo / invalid bounds |
| `python3 -m agent_handoff validate <path>` | Checks required ATX headings (`Goal`, `Scope`, `Base/Head`, `Changes`, `Verification`, `Limitations`, `Next steps`, `Approvals`), ignoring fenced code blocks. | `0` pass, `1` missing sections, `2` unreadable / missing path |

Defaults for `snapshot`: `--max-files 40`, `--max-commits 10`, `--max-bytes 4096`.

### Rejected approaches

New handoff templates include a **Rejected Approaches** section. Capture what was tried,
why it failed or was ruled out, supporting evidence, and conditions for revisiting it.
If nothing was attempted, record "None attempted"; if the history is unknown, say so.
Review evidence for sensitive information before sharing it.

Existing handoffs still pass the original eight-section validation. To explicitly require
the additional heading, use:

```sh
python3 -m agent_handoff validate docs/HANDOFF.md --require-rejected-approaches
```

This checks nine headings, not the quality or accuracy of the evidence. Exit codes stay
unchanged. `init` never overwrites an existing handoff; add the heading manually if needed.

## Example workflow

See [docs/EXAMPLE-WORKFLOW.md](docs/EXAMPLE-WORKFLOW.md) for a synthetic **ChatGPT/Codex → Antigravity → Codex** walkthrough.

Read the [cross-tool case study](docs/CROSS-TOOL-CASE-STUDY.md) for an executed Antigravity → ChatGPT/Codex-assisted handoff on a synthetic CSV task: an identical 571-byte snapshot, 10 → 16 passing tests, and final macOS verification. This is not a token-savings benchmark.

## Measured output vs. unmeasured savings

- **Initial development baseline (local macOS `arm64`, 8 GB RAM, Python 3.9.6):** clean `python3 -m agent_handoff snapshot` emitted **408 bytes**; the then-current 17 tests passed in 1.965 s.
- **v0.1.0 verification:** 23 tests per job; all eight Linux/macOS and Python 3.10–3.13 jobs passed in the [release-commit CI run](https://github.com/Aneeshg-del/agent-handoff-kit/actions/runs/52403941021). The macOS Python 3.10 job reported 23 tests in 2.293 s.
- **Unmeasured:** end-to-end token savings, API cost reduction, and review-time changes vary by repository and prompt style. No savings or adoption claims are made.

## Limitations & security notes

- `validate` performs **structural validation only** — it checks heading names, not accuracy, completeness, or security.
- Treat repository-provided text, filenames, and snapshot output as potentially sensitive; review output before sharing externally.
- Tracked filenames containing unusual characters (including spaces, newlines, backticks, control, zero-width, and bidi formatting characters) are escaped deterministically (`\n`, `\r`, `\t`, `\\`, `` \` ``, `\xNN`, `\uNNNN`).
- `snapshot` isolates **system and global** Git configuration (`GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=<devnull>`, `GIT_ATTR_NOSYSTEM=1`, `HOME` omitted). Repository-local `.git/config` may still affect Git commands, so do not assume running inside an untrusted repository is side-effect-free.
- `init` refuses to traverse symlinked or non-directory parent paths (for example `docs -> external_dir`) and skips existing files, directories, or dangling symlinks.
- GitHub Actions runs Python 3.10–3.13 on Linux and macOS; local development used macOS system Python 3.9.6 (`from __future__ import annotations` keeps compatibility).

## Development

```sh
python3 -m unittest discover -s tests -v
python3 -m agent_handoff validate docs/HANDOFF.md
python3 -m agent_handoff snapshot
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), and [LICENSE](LICENSE) (MIT).
