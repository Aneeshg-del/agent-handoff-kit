# One unfinished task, two coding environments

## Agent Handoff Kit v0.1.0 · December 31, 2026

[Open-source repository](https://github.com/Aneeshg-del/agent-handoff-kit)

### The question

Can a coding assistant resume a partially completed task from an auditable repository snapshot and a structured handoff, rather than the originating chat transcript?

### Experiment

Google Antigravity built a small dependency-free Python CSV validation CLI in an isolated local Git repository. It intentionally deferred duplicate-header detection and left a synthetic fixture staged. README and HANDOFF changes remained unstaged. It used Agent Handoff Kit v0.1.0 at release commit `d4f2cf6d43fea3fb048536ff17f735f95685f850` to generate a bounded snapshot and validate the handoff.

The receiving ChatGPT/Codex-assisted session inspected the Mac checkout read-only, transferred the synthetic repository and index to an isolated Linux environment, and independently verified the Git state before making a narrowly scoped change. The maintainer also supplied Antigravity's summary report; the original Antigravity conversation was not transferred.

### Observations

| Check | Antigravity / sender | Receiver |
| --- | --- | --- |
| Branch | feat/csv-preflight-core | Unchanged |
| HEAD | 9d1425cc7cd294b2e1399033f8b3a6d74a37b6e3 | Identical |
| Initial snapshot | 571 bytes | Byte-for-byte match |
| Original handoff | 6,339 bytes, 8 sections | 8/8 structural validation passed |
| Original regression suite | 10/10 reported | 10/10 independently rerun |
| Duplicate CSV | Incorrect success, exit 0 | Detected, exit 2 |
| Final regression suite | Not implemented | 16/16 (six additional tests) |
| Staged fixture | New synthetic duplicate_headers.csv | Entire initial staged diff and Git blob preserved |
| Final snapshot | — | 795 bytes |
| Final handoff | — | 9,449 bytes, 8/8 sections |
| Final macOS regression suite | — | 16/16 reported by Antigravity after patch application |

The receiving change reports duplicate headers once in first-header order, compares trimmed names case-sensitively, retains missing-column diagnostics for combined errors, and preserves malformed-input precedence. Tests cover text/JSON outputs and synthetic row-value non-leakage. No dependencies, networking, remote or release were added.

Antigravity reported 167 seconds for its original implementation. The measured receiver interval was 96 seconds from cloud baseline through implementation and test verification, excluding transfer, documentation and packaging. These durations describe **different tasks**, not a speedup or a controlled comparison.

### Replay

A fresh private copy of the receiving repository was reversed to the sender state using the verified incremental patch. The replay independently regenerated the 571-byte snapshot, validated all eight handoff sections, ran the original ten tests, reproduced the incorrect exit 0, checked and applied the incremental patch, then reran the tests (16/16). A second handoff validation passed, and the staged diff remained byte-for-byte identical. The captioned video presents selected actual command outputs from this replay, not footage of the original Antigravity UI.

Representative diagnostic, before:

```text
OK: all 2 required column(s) present (2 data row(s)).
exit 0
```

After:

```text
DUPLICATE_COLUMNS: "order_id" (2 data row(s)).
exit 2
```

### Original Mac checkout verification

Antigravity verified the receiver patch SHA-256, ran `git apply --check`, applied it without `--index`, and reported 16/16 tests passing on Python 3.12. The original 571-byte snapshot and staged fixture were unchanged; a separate final 795-byte snapshot and the validated 9,449-byte handoff recorded the result. No commit, push or merge occurred.

A subsequent read-only check independently confirmed the original HEAD, staged blob, original snapshot and fixture hashes, final snapshot byte-for-byte regeneration, eight required headings via the actual validator, and the combined duplicate/missing JSON result (exit 2, duplicate `order_id`, missing `status`, two rows, no row values). The full macOS 16-test suite is attributed to Antigravity's report; the Linux suite was independently executed by the receiver.

### What this shows — and what it does not

- A bounded snapshot can accurately describe a partially staged, unchanged repository across two environments.
- A specific handoff can name a real incomplete task, evidence, limitations and approval boundaries.
- The receiving assistant can implement that task and rerun tests without the originating chat transcript.
- This is one synthetic example. It is not a blind study, an independent human evaluation, a token-savings benchmark, a comparison against another tool, or a privacy audit. Header names and filenames can reveal sensitive information; review all handoffs before sharing.
- The patch was subsequently applied and validated on macOS, closing the cross-environment handoff loop. The receiving session did not itself write to the Mac checkout.

### Next

Preserve both snapshots as historical evidence. Review the final result before committing or publishing anything. Invite real maintainers to try the workflow with synthetic or authorized repos and report concrete failure cases.

*Disclosure: AI-assisted implementation, verification, documentation and video editing. Metrics are directly observed or explicitly attributed to the sender.*
