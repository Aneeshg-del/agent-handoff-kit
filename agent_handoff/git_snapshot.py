"""Safe, bounded Git snapshot generator using Python's standard library."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import unicodedata

DEFAULT_MAX_FILES = 40
DEFAULT_MAX_COMMITS = 10
DEFAULT_MAX_BYTES = 4096
MIN_MAX_BYTES = 256

_SAFE_ENV_KEYS = ("PATH", "TMPDIR", "SystemRoot")
_GIT_PREFIX = (
    "git",
    "--no-pager",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "color.ui=false",
    "-c",
    "core.quotepath=false",
)
_STATUS_NAMES = {
    " ": "unmodified",
    "M": "modified",
    "T": "typechange",
    "A": "added",
    "D": "deleted",
    "R": "renamed",
    "C": "copied",
    "U": "unmerged",
}


class SnapshotError(RuntimeError):
    """Raised when a Git repository cannot be inspected safely."""


@dataclass(frozen=True)
class ChangedEntry:
    xy: str
    path: str
    orig_path: str | None = None

    @property
    def staged_label(self) -> str:
        return _STATUS_NAMES.get(self.xy[0], self.xy[0])

    @property
    def unstaged_label(self) -> str:
        return _STATUS_NAMES.get(self.xy[1], self.xy[1])


@dataclass(frozen=True)
class SnapshotData:
    branch: str
    head: str
    entries: tuple[ChangedEntry, ...]
    recent_commits: tuple[str, ...]
    max_files: int
    max_commits: int
    max_bytes: int


def _minimal_env() -> dict[str, str]:
    env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_PAGER"] = "cat"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_ATTR_NOSYSTEM"] = "1"
    env["LC_ALL"] = "C"
    return env


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            [*_GIT_PREFIX, *args],
            cwd=cwd,
            env=_minimal_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        raise SnapshotError(f"Failed to invoke git: {exc.__class__.__name__}") from exc


def find_repo_root(start: Path | None = None) -> Path:
    """Return the enclosing Git repository root, or raise SnapshotError."""
    cwd = (start or Path.cwd()).resolve()
    if not cwd.is_dir():
        raise SnapshotError("Target path is not an existing directory.")
    proc = _run_git(cwd, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        raise SnapshotError("Not inside a Git repository.")
    root_bytes = proc.stdout.rstrip(b"\r\n")
    if not root_bytes:
        raise SnapshotError("Could not determine Git repository root.")
    return Path(os.fsdecode(root_bytes))


def escape_filename(raw: bytes | str) -> str:
    """Escape control, markdown-breaking, and non-printable characters safely."""
    text = raw.decode("utf-8", errors="surrogateescape") if isinstance(raw, bytes) else raw
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0xDC80 <= code <= 0xDCFF:
            out.append(f"\\x{code - 0xDC00:02x}")
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "`":
            out.append("\\`")
        elif code < 0x20 or 0x7F <= code <= 0x9F:
            out.append(f"\\x{code:02x}")
        elif not ch.isprintable() or unicodedata.category(ch)[0] == "C":
            if code <= 0xFFFF:
                out.append(f"\\u{code:04x}")
            else:
                out.append(f"\\U{code:08x}")
        else:
            out.append(ch)
    return "".join(out)


def parse_porcelain_z(payload: bytes) -> list[ChangedEntry]:
    """Parse `git status --porcelain=v1 -z --untracked-files=no` output."""
    tokens = payload.split(b"\0")
    entries: list[ChangedEntry] = []
    idx = 0
    while idx < len(tokens):
        record = tokens[idx]
        idx += 1
        if not record:
            continue
        if len(record) < 4 or record[2:3] != b" ":
            continue
        xy = record[:2].decode("ascii", errors="replace")
        # Porcelain v1 skips untracked ('??') and ignored ('!!') even as a guard.
        if xy in ("??", "!!"):
            continue
        path = escape_filename(record[3:])
        orig_path: str | None = None
        if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
            if idx < len(tokens) and tokens[idx]:
                orig_path = escape_filename(tokens[idx])
            idx += 1
        entries.append(ChangedEntry(xy=xy, path=path, orig_path=orig_path))
    entries.sort(key=lambda item: (item.path, item.xy, item.orig_path or ""))
    return entries


def collect_snapshot(
    start: Path | None = None,
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_commits: int = DEFAULT_MAX_COMMITS,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> SnapshotData:
    if max_files < 1:
        raise SnapshotError("--max-files must be at least 1.")
    if max_commits < 1:
        raise SnapshotError("--max-commits must be at least 1.")
    if max_bytes < MIN_MAX_BYTES:
        raise SnapshotError(f"--max-bytes must be at least {MIN_MAX_BYTES}.")

    repo_root = find_repo_root(start)

    head_proc = _run_git(repo_root, "rev-parse", "--verify", "--short=12", "HEAD")
    has_commits = head_proc.returncode == 0
    head = head_proc.stdout.decode("ascii", errors="replace").strip() if has_commits else "(no commits yet)"

    branch_proc = _run_git(repo_root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if branch_proc.returncode == 0 and branch_proc.stdout.strip():
        branch = escape_filename(branch_proc.stdout.rstrip(b"\r\n"))
    elif has_commits:
        branch = "detached"
    else:
        branch = "unborn"

    status_proc = _run_git(repo_root, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if status_proc.returncode != 0:
        raise SnapshotError("Failed to inspect tracked Git status.")
    entries = parse_porcelain_z(status_proc.stdout)

    commits: list[str] = []
    if has_commits:
        log_proc = _run_git(repo_root, "log", "--format=%h", f"-n{max_commits}")
        if log_proc.returncode != 0:
            raise SnapshotError("Failed to read recent commit IDs.")
        for line in log_proc.stdout.splitlines():
            commit_id = line.decode("ascii", errors="replace").strip()
            if commit_id:
                commits.append(commit_id)

    return SnapshotData(
        branch=branch,
        head=head,
        entries=tuple(entries),
        recent_commits=tuple(commits),
        max_files=max_files,
        max_commits=max_commits,
        max_bytes=max_bytes,
    )


def _truncate_utf8(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    notice = f"\n[truncated to stay within {max_bytes} bytes]\n".encode("utf-8")
    if len(notice) >= max_bytes:
        return notice[:max_bytes].decode("utf-8", errors="ignore")
    budget = max_bytes - len(notice)
    head = encoded[:budget].decode("utf-8", errors="ignore")
    # Prefer cutting on a line boundary so Markdown lines stay clean.
    last_nl = head.rfind("\n")
    if last_nl > 0:
        head = head[:last_nl]
    return head + notice.decode("utf-8")


def render_snapshot(data: SnapshotData) -> str:
    lines = [
        "# Repository Snapshot",
        "",
        f"- Branch: `{data.branch}`",
        f"- HEAD: `{data.head}`",
        f"- Tracked changed files: {len(data.entries)}",
        "",
        "## Tracked changes (staged / unstaged)",
    ]
    if not data.entries:
        lines.append("- Clean (no staged or unstaged tracked changes).")
    else:
        shown = data.entries[: data.max_files]
        for entry in shown:
            if entry.orig_path is not None:
                display = f"`{entry.orig_path}` -> `{entry.path}`"
            else:
                display = f"`{entry.path}`"
            lines.append(
                f"- `{entry.xy}` (staged: {entry.staged_label}, unstaged: {entry.unstaged_label}) {display}"
            )
        omitted = len(data.entries) - len(shown)
        if omitted > 0:
            lines.append(f"- ... and {omitted} more tracked changed file(s) omitted")

    lines.extend(["", "## Recent commit IDs"])
    if not data.recent_commits:
        lines.append("- None (no commits yet).")
    else:
        for commit_id in data.recent_commits:
            lines.append(f"- `{commit_id}`")

    lines.extend(
        [
            "",
            "> Safety note: No diff bodies, commit messages, remote URLs, environment "
            "variables, untracked file contents, or absolute paths are included. "
            "Review output before sharing.",
            "",
        ]
    )
    return _truncate_utf8("\n".join(lines), data.max_bytes)
