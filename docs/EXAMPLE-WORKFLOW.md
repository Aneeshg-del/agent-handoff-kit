# Example Workflow (Synthetic Data)

Demonstrates a **ChatGPT/Codex → Antigravity → Codex** handoff using synthetic repository data. No real credentials, user data, or paid API calls are involved.

## 1. ChatGPT/Codex prepares the task

In a fresh clone of a synthetic project `demo-notes`:

```sh
python3 -m agent_handoff init
```

Output:
```text
created: AGENTS.md
created: docs/HANDOFF.md
```

Codex writes a small task spec in an issue (for example: add input validation to `notes.py`), without copying the whole codebase into a prompt.

## 2. Antigravity implements and produces a bounded handoff

Antigravity works on `feat/validate-note-length`, runs unit tests locally, and captures state:

```sh
python3 -m agent_handoff snapshot --max-files 20 --max-commits 5
```

Example synthetic snapshot output:

```markdown
# Repository Snapshot

- Branch: `feat/validate-note-length`
- HEAD: `a1b2c3d4e5f6`
- Tracked changed files: 2

## Tracked changes (staged / unstaged)
- ` M` (staged: unmodified, unstaged: modified) `notes.py`
- `A ` (staged: added, unstaged: unmodified) `tests/test_notes.py`

## Recent commit IDs
- `a1b2c3d`
- `0f9e8d7`

> Safety note: No diff bodies, commit messages, remote URLs, environment variables, untracked file contents, or absolute paths are included. Review output before sharing.
```

Antigravity fills `docs/HANDOFF.md` with the 8 required sections and checks its structure:

```sh
python3 -m agent_handoff validate docs/HANDOFF.md
```

Output:
```text
Structural validation: PASS (HANDOFF.md)
Required sections present: 8/8
Note: Structural validation checks section headings only; it does not guarantee accuracy, completeness, or security.
```

For new templates, also record rejected approaches. An illustrative (not measured) entry:

```markdown
## Rejected Approaches

- Tried: silently truncating overlong notes.
- Rejected because: truncation loses user content.
- Evidence: a synthetic test would show the stored text differs from the submitted note.
- Revisit only if: the product explicitly supports opt-in truncation.
```

To require this heading as well, run
`python3 -m agent_handoff validate docs/HANDOFF.md --require-rejected-approaches`.
The default eight-section check remains compatible with older handoffs.

## 3. Codex reviews the focused diff

Codex receives only:
- the bounded snapshot above,
- the validated `docs/HANDOFF.md`, and
- the targeted PR diff for `notes.py` and `tests/test_notes.py`.

Human maintainer approves merge and any release.

## Measured vs. unmeasured claims

- **Measured:** Snapshot byte size is directly bounded and verifiable (for example, `python3 -m agent_handoff snapshot | wc -c`). Actual measurements from running this repository's test suite are recorded in [README.md](../README.md).
- **Unmeasured:** End-to-end token savings, billing reduction, and review-time speedup depend on each team's repository size, prompt style, and model pricing. This project makes **no** unmeasured savings or adoption claims.
