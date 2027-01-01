"""Command-line interface for agent-handoff-kit."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .git_snapshot import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_COMMITS,
    DEFAULT_MAX_FILES,
    SnapshotError,
    collect_snapshot,
    find_repo_root,
    render_snapshot,
)
from .templates import TemplateSafetyError, init_templates
from .validator import format_validation_report, validate_file


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m agent_handoff",
        description="Local-first CLI for bounded, reviewable coding-agent handoffs.",
    )
    parser.add_argument("--version", action="version", version=f"agent-handoff-kit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    init_cmd = sub.add_parser(
        "init",
        help="Install AGENTS.md and docs/HANDOFF.md templates only when absent.",
    )
    init_cmd.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Path inside the target Git repository (default: current directory).",
    )

    snap_cmd = sub.add_parser(
        "snapshot",
        help="Print a bounded Markdown snapshot of tracked Git state.",
    )
    snap_cmd.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Path inside the target Git repository (default: current directory).",
    )
    snap_cmd.add_argument(
        "--max-files",
        type=int,
        default=DEFAULT_MAX_FILES,
        help=f"Maximum tracked changed files to list (default: {DEFAULT_MAX_FILES}).",
    )
    snap_cmd.add_argument(
        "--max-commits",
        type=int,
        default=DEFAULT_MAX_COMMITS,
        help=f"Maximum recent commit IDs to list (default: {DEFAULT_MAX_COMMITS}).",
    )
    snap_cmd.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_BYTES,
        help=f"Maximum UTF-8 output size in bytes (default: {DEFAULT_MAX_BYTES}).",
    )

    val_cmd = sub.add_parser(
        "validate",
        help="Check required named sections in a handoff Markdown file.",
    )
    val_cmd.add_argument(
        "path",
        type=Path,
        help="Path to the handoff Markdown file (for example, docs/HANDOFF.md).",
    )
    val_cmd.add_argument(
        "--require-rejected-approaches",
        action="store_true",
        help="Also require the Rejected Approaches heading (legacy documents remain valid by default).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        try:
            repo_root = find_repo_root(args.repo)
            result = init_templates(repo_root)
        except (SnapshotError, TemplateSafetyError) as exc:
            sys.stderr.write(f"error: {exc}\n")
            return 2
        except OSError as exc:
            sys.stderr.write(f"error: could not initialize templates: {exc.strerror or exc}\n")
            return 2

        for rel_path in result.created:
            sys.stdout.write(f"created: {rel_path}\n")
        for rel_path in result.skipped:
            sys.stdout.write(f"skipped (already exists): {rel_path}\n")
        return 0

    if args.command == "snapshot":
        try:
            data = collect_snapshot(
                args.repo,
                max_files=args.max_files,
                max_commits=args.max_commits,
                max_bytes=args.max_bytes,
            )
        except (SnapshotError, TemplateSafetyError) as exc:
            sys.stderr.write(f"error: {exc}\n")
            return 2
        sys.stdout.write(render_snapshot(data))
        return 0

    if args.command == "validate":
        target: Path = args.path
        if not target.exists():
            sys.stderr.write(f"error: handoff file not found: {target.name}\n")
            return 2
        if not target.is_file():
            sys.stderr.write(f"error: handoff path is not a regular file: {target.name}\n")
            return 2
        try:
            result = validate_file(target, require_rejected_approaches=args.require_rejected_approaches)
        except (OSError, UnicodeDecodeError) as exc:
            sys.stderr.write(f"error: could not read handoff file ({exc.__class__.__name__})\n")
            return 2
        sys.stdout.write(format_validation_report(result))
        return 0 if result.ok else 1

    parser.error(f"Unknown command: {args.command}")
    return 2
