"""Unit tests for agent-handoff-kit using temporary local Git repositories."""

from __future__ import annotations

import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from agent_handoff.cli import main
from agent_handoff.git_snapshot import _truncate_utf8, escape_filename, parse_porcelain_z
from agent_handoff.templates import AGENTS_TEMPLATE, HANDOFF_TEMPLATE
from agent_handoff.validator import REQUIRED_SECTIONS, validate_markdown


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(cwd),
        "GIT_AUTHOR_NAME": "Test User",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test User",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )


def _init_repo(root: Path, *, with_commit: bool = True, branch: str = "main") -> Path:
    _run_git(root, "init", "-b", branch)
    if with_commit:
        (root / "hello.txt").write_text("hello world\n", encoding="utf-8")
        _run_git(root, "add", "hello.txt")
        _run_git(root, "commit", "-m", "SECRET_COMMIT_MESSAGE_DO_NOT_LEAK")
    return root


def _invoke_cli(*args: str) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class InitTests(unittest.TestCase):
    def test_init_creates_templates_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("created: AGENTS.md", out)
            self.assertIn("created: docs/HANDOFF.md", out)
            self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), AGENTS_TEMPLATE)
            self.assertEqual((repo / "docs/HANDOFF.md").read_text(encoding="utf-8"), HANDOFF_TEMPLATE)

            # Generated template must pass structural validation cleanly.
            val_code, val_out, val_err = _invoke_cli("validate", str(repo / "docs/HANDOFF.md"))
            self.assertEqual(val_code, 0, val_err)
            self.assertIn("Structural validation: PASS", val_out)

    def test_init_never_overwrites_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            (repo / "AGENTS.md").write_text("custom agents\n", encoding="utf-8")
            (repo / "docs").mkdir()
            (repo / "docs/HANDOFF.md").write_text("custom handoff\n", encoding="utf-8")

            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("skipped (already exists): AGENTS.md", out)
            self.assertIn("skipped (already exists): docs/HANDOFF.md", out)
            self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), "custom agents\n")
            self.assertEqual((repo / "docs/HANDOFF.md").read_text(encoding="utf-8"), "custom handoff\n")

    def test_init_skips_dangling_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            link = repo / "AGENTS.md"
            os.symlink("does-not-exist", link)
            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("skipped (already exists): AGENTS.md", out)
            self.assertIn("created: docs/HANDOFF.md", out)
            self.assertTrue(link.is_symlink())

    def test_init_refuses_symlinked_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            repo = _init_repo(Path(tmp))
            os.symlink(outside, repo / "docs")
            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 2)
            self.assertEqual(out, "")
            self.assertIn("symlinked parent directory", err)
            self.assertFalse((repo / "AGENTS.md").exists())
            self.assertFalse((Path(outside) / "HANDOFF.md").exists())

    def test_init_skips_existing_directories_named_like_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            (repo / "AGENTS.md").mkdir()
            (repo / "docs" / "HANDOFF.md").mkdir(parents=True)
            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("skipped (already exists): AGENTS.md", out)
            self.assertIn("skipped (already exists): docs/HANDOFF.md", out)
            self.assertTrue((repo / "AGENTS.md").is_dir())
            self.assertTrue((repo / "docs" / "HANDOFF.md").is_dir())

    def test_init_refuses_non_directory_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            (repo / "docs").write_text("not a directory\n", encoding="utf-8")
            code, out, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 2)
            self.assertEqual(out, "")
            self.assertIn("parent path is not a directory", err)
            self.assertFalse((repo / "AGENTS.md").exists())
            self.assertEqual((repo / "docs").read_text(encoding="utf-8"), "not a directory\n")

    def test_init_in_non_git_directory_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = _invoke_cli("init", "--repo", tmp)
            self.assertEqual(code, 2)
            self.assertEqual(out, "")
            self.assertIn("Not inside a Git repository", err)


class SnapshotTests(unittest.TestCase):
    def test_clean_repo_and_no_secret_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            _run_git(repo, "remote", "add", "origin", "https://user:token@example.invalid/private/repo.git")
            (repo / "untracked.env").write_text("API_KEY=SUPER_SECRET_VALUE\n", encoding="utf-8")

            old_env = os.environ.get("TEST_SECRET_ENV")
            os.environ["TEST_SECRET_ENV"] = "ENV_SECRET_DO_NOT_LEAK"
            try:
                code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            finally:
                if old_env is None:
                    os.environ.pop("TEST_SECRET_ENV", None)
                else:
                    os.environ["TEST_SECRET_ENV"] = old_env

            self.assertEqual(code, 0, err)
            self.assertIn("- Branch: `main`", out)
            self.assertIn("Clean (no staged or unstaged tracked changes).", out)
            for forbidden in (
                "SECRET_COMMIT_MESSAGE_DO_NOT_LEAK",
                "example.invalid",
                "SUPER_SECRET_VALUE",
                "untracked.env",
                "ENV_SECRET_DO_NOT_LEAK",
                str(Path(tmp).resolve()),
                tmp,
            ):
                self.assertNotIn(forbidden, out)

    def test_dirty_staged_and_unstaged_repo_omits_diff_body(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            (repo / "hello.txt").write_text("DIFF_SECRET_LINE\n", encoding="utf-8")
            (repo / "staged.txt").write_text("STAGED_SECRET_LINE\n", encoding="utf-8")
            _run_git(repo, "add", "staged.txt")

            code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("- Tracked changed files: 2", out)
            self.assertIn("` M` (staged: unmodified, unstaged: modified) `hello.txt`", out)
            self.assertIn("`A ` (staged: added, unstaged: unmodified) `staged.txt`", out)
            self.assertNotIn("DIFF_SECRET_LINE", out)
            self.assertNotIn("STAGED_SECRET_LINE", out)

    def test_unusual_filenames_spaces_newlines_and_backticks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            tricky = "file with spaces\nand `backtick`.txt"
            (repo / tricky).write_text("data\n", encoding="utf-8")
            _run_git(repo, "add", "--", tricky)

            code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn(r"file with spaces\nand \`backtick\`.txt", out)
            # Raw newline inside the filename must never split the Markdown bullet line.
            matching_lines = [line for line in out.splitlines() if "file with spaces" in line]
            self.assertEqual(len(matching_lines), 1)

    def test_rename_entry_parsing_with_porcelain_z(self) -> None:
        payload = b"R  new name.txt\0old name.txt\0?? ignored.txt\0"
        entries = parse_porcelain_z(payload)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].xy, "R ")
        self.assertEqual(entries[0].path, "new name.txt")
        self.assertEqual(entries[0].orig_path, "old name.txt")

    def test_escape_filename_handles_control_and_non_utf8(self) -> None:
        self.assertEqual(escape_filename(b"a\tb\rc\nd\\\x7f\xff`"), r"a\tb\rc\nd\\\x7f\xff\`")

    def test_escape_filename_escapes_bidi_and_zero_width(self) -> None:
        sample = "a\u202eb\u202ac\u2066d\u2069e\u200bf\u200cg\u200dh\ufeffi"
        escaped = escape_filename(sample)
        for seq in (r"\u202e", r"\u202a", r"\u2066", r"\u2069", r"\u200b", r"\u200c", r"\u200d", r"\ufeff"):
            self.assertIn(seq, escaped)
        for raw_char in ("\u202e", "\u202a", "\u2066", "\u2069", "\u200b", "\u200c", "\u200d", "\ufeff"):
            self.assertNotIn(raw_char, escaped)

    def test_snapshot_ignores_global_gitconfig_and_include_if(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fake_home:
            repo = _init_repo(Path(tmp))
            marker = Path(fake_home) / "global_config_ran"
            included = Path(fake_home) / "included.gitconfig"
            included.write_text(
                f"[format]\n\tpretty = format:POISON_GLOBAL_FORMAT\n"
                f"[core]\n\tfsmonitor = touch {marker}\n",
                encoding="utf-8",
            )
            global_cfg = Path(fake_home) / ".gitconfig"
            global_cfg.write_text(
                f"[includeIf \"gitdir:/\"]\n\tpath = {included}\n"
                f"[core]\n\tpager = echo POISON_PAGER\n"
                f"\tquotepath = true\n",
                encoding="utf-8",
            )
            env_overrides = {
                "HOME": fake_home,
                "GIT_CONFIG_GLOBAL": str(global_cfg),
                "GIT_CONFIG_SYSTEM": str(global_cfg),
            }
            saved = {k: os.environ.get(k) for k in env_overrides}
            os.environ.update(env_overrides)
            try:
                code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

            self.assertEqual(code, 0, err)
            self.assertNotIn("POISON_GLOBAL_FORMAT", out)
            self.assertNotIn("POISON_PAGER", out)
            self.assertFalse(marker.exists())
            sha = _run_git(repo, "rev-parse", "--short=12", "HEAD").stdout.strip()
            self.assertIn(sha, out)

    def test_truncate_utf8_multibyte_and_long_line_at_256_bytes(self) -> None:
        single_long = "🚀日本語é" * 60
        result = _truncate_utf8(single_long, 256)
        raw = result.encode("utf-8")
        self.assertLessEqual(len(raw), 256)
        self.assertIn("[truncated to stay within 256 bytes]", result)
        # Ensure clean UTF-8 round-trip.
        self.assertEqual(raw.decode("utf-8"), result)

        multiline = "\n".join(f"- `M ` `café_日本語_{i:02d}_" + "🚀" * 10 + ".txt`" for i in range(10))
        res_multi = _truncate_utf8(multiline, 256)
        raw_multi = res_multi.encode("utf-8")
        self.assertLessEqual(len(raw_multi), 256)
        self.assertIn("[truncated to stay within 256 bytes]", res_multi)
        self.assertEqual(raw_multi.decode("utf-8"), res_multi)

        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            name = "日本語_" + "é" * 80 + ".txt"
            (repo / name).write_text("v1\n", encoding="utf-8")
            _run_git(repo, "add", "--", name)
            code, out, err = _invoke_cli("snapshot", "--repo", str(repo), "--max-bytes", "256")
            self.assertEqual(code, 0, err)
            encoded = out.encode("utf-8")
            self.assertLessEqual(len(encoded), 256)
            self.assertIn("[truncated to stay within 256 bytes]", out)

    def test_unborn_repo_without_commits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp), with_commit=False)
            code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("- Branch: `main`", out)
            self.assertIn("- HEAD: `(no commits yet)`", out)
            self.assertIn("- None (no commits yet).", out)

    def test_detached_head(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            sha = _run_git(repo, "rev-parse", "HEAD").stdout.strip()
            _run_git(repo, "checkout", "--detach", sha)
            code, out, err = _invoke_cli("snapshot", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            self.assertIn("- Branch: `detached`", out)
            self.assertIn(sha[:12], out)

    def test_output_bounds_max_files_commits_and_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            for i in range(6):
                p = repo / f"file_{i:02d}_" / ("x" * 25 + ".txt")
                p.parent.mkdir(exist_ok=True)
                p.write_text("v1\n", encoding="utf-8")
                _run_git(repo, "add", str(p.relative_to(repo)))
            _run_git(repo, "commit", "-m", "second")
            for i in range(6):
                p = repo / f"file_{i:02d}_" / ("x" * 25 + ".txt")
                p.write_text("v2\n", encoding="utf-8")

            code, out, err = _invoke_cli(
                "snapshot", "--repo", str(repo), "--max-files", "2", "--max-commits", "1"
            )
            self.assertEqual(code, 0, err)
            self.assertIn("... and 4 more tracked changed file(s) omitted", out)
            commit_lines = [
                line for line in out.split("## Recent commit IDs")[1].splitlines() if line.startswith("- `")
            ]
            self.assertEqual(len(commit_lines), 1)

            code_b, out_b, err_b = _invoke_cli(
                "snapshot", "--repo", str(repo), "--max-bytes", "256"
            )
            self.assertEqual(code_b, 0, err_b)
            self.assertLessEqual(len(out_b.encode("utf-8")), 256)
            self.assertIn("[truncated to stay within 256 bytes]", out_b)

    def test_snapshot_invalid_bounds_and_non_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = _invoke_cli("snapshot", "--repo", tmp)
            self.assertEqual(code, 2)
            self.assertIn("Not inside a Git repository", err)

            repo = _init_repo(Path(tmp))
            for flag, value in (("--max-files", "0"), ("--max-commits", "0"), ("--max-bytes", "100")):
                code_bad, _, _ = _invoke_cli("snapshot", "--repo", str(repo), flag, value)
                self.assertEqual(code_bad, 2)


class ValidateTests(unittest.TestCase):
    def test_valid_handoff_passes(self) -> None:
        res = validate_markdown(HANDOFF_TEMPLATE, label="HANDOFF.md")
        self.assertTrue(res.ok)
        self.assertEqual(len(res.found), len(REQUIRED_SECTIONS))

    def test_rejected_approaches_is_in_generated_template(self) -> None:
        self.assertIn("## Rejected Approaches\n", HANDOFF_TEMPLATE)
        self.assertIn("None attempted.", HANDOFF_TEMPLATE)
        result = validate_markdown(HANDOFF_TEMPLATE, require_rejected_approaches=True)
        self.assertTrue(result.ok)
        self.assertEqual(len(result.found), 9)

    def test_legacy_handoff_passes_default_but_fails_opt_in(self) -> None:
        legacy = "\n".join(f"## {section}\nExample" for section in REQUIRED_SECTIONS)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "HANDOFF.md"
            path.write_text(legacy, encoding="utf-8")
            code, out, err = _invoke_cli("validate", str(path))
            self.assertEqual(code, 0, err)
            self.assertIn("Required sections present: 8/8", out)
            code, out, err = _invoke_cli("validate", str(path), "--require-rejected-approaches")
            self.assertEqual(code, 1, err)
            self.assertIn("Required sections present: 8/9", out)
            self.assertIn("Missing sections: Rejected Approaches", out)

    def test_opt_in_ignores_rejected_approaches_inside_fence(self) -> None:
        legacy = "\n".join(f"## {section}" for section in REQUIRED_SECTIONS)
        result = validate_markdown(
            legacy + "\n```markdown\n## Rejected Approaches\n```",
            require_rejected_approaches=True,
        )
        self.assertEqual(result.missing, ("Rejected Approaches",))

    def test_opt_in_accepts_generated_template_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp))
            code, _, err = _invoke_cli("init", "--repo", str(repo))
            self.assertEqual(code, 0, err)
            path = repo / "docs" / "HANDOFF.md"
            code, out, err = _invoke_cli("validate", str(path), "--require-rejected-approaches")
            self.assertEqual(code, 0, err)
            self.assertIn("Required sections present: 9/9", out)

    def test_missing_sections_and_fenced_code_ignored(self) -> None:
        doc = "\n".join(
            [
                "# Handoff",
                "## Goal",
                "Demo",
                "```markdown",
                "## Scope",
                "## Base/Head",
                "## Changes",
                "## Verification",
                "## Limitations",
                "## Next steps",
                "## Approvals",
                "```",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "HANDOFF.md"
            p.write_text(doc, encoding="utf-8")
            code, out, err = _invoke_cli("validate", str(p))
            self.assertEqual(code, 1, err)
            self.assertIn("Structural validation: FAIL", out)
            self.assertIn("Missing sections: Scope, Base/Head, Changes, Verification, Limitations, Next steps, Approvals", out)
            self.assertIn("does not guarantee accuracy, completeness, or security", out)

    def test_missing_or_directory_or_unreadable_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.md"
            code_m, _, err_m = _invoke_cli("validate", str(missing))
            self.assertEqual(code_m, 2)
            self.assertIn("not found", err_m)

            code_d, _, err_d = _invoke_cli("validate", tmp)
            self.assertEqual(code_d, 2)
            self.assertIn("not a regular file", err_d)

            bad_utf8 = Path(tmp) / "bad.md"
            bad_utf8.write_bytes(b"\xff\xfe\x00")
            code_u, _, err_u = _invoke_cli("validate", str(bad_utf8))
            self.assertEqual(code_u, 2)
            self.assertIn("could not read", err_u)

            unreadable = Path(tmp) / "unreadable.md"
            unreadable.write_text("## Goal\n", encoding="utf-8")
            os.chmod(unreadable, 0)
            try:
                # Skip assertion when running as root where chmod 000 is still readable.
                if os.geteuid() != 0:
                    code_r, _, err_r = _invoke_cli("validate", str(unreadable))
                    self.assertEqual(code_r, 2)
                    self.assertIn("could not read", err_r)
            finally:
                os.chmod(unreadable, stat.S_IRUSR | stat.S_IWUSR)

    def test_module_entrypoint_runs(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "agent_handoff", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "agent-handoff-kit 0.1.1")


if __name__ == "__main__":
    unittest.main()
