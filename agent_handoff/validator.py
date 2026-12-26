"""Structural validator for agent handoff Markdown documents."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

REQUIRED_SECTIONS: tuple[str, ...] = (
    "Goal",
    "Scope",
    "Base/Head",
    "Changes",
    "Verification",
    "Limitations",
    "Next steps",
    "Approvals",
)

_ATX_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


@dataclass(frozen=True)
class ValidationResult:
    path: str
    found: tuple[str, ...]
    missing: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.missing


def _normalize_heading(raw: str) -> str:
    text = raw.strip().strip("*_`").strip()
    if text.endswith(":"):
        text = text[:-1].strip()
    return re.sub(r"\s+", " ", text).casefold()


def extract_headings(markdown: str) -> set[str]:
    """Extract normalized ATX headings while ignoring fenced code blocks."""
    headings: set[str] = set()
    fence_char: str | None = None
    fence_len = 0

    for line in markdown.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len:
                fence_char = None
                fence_len = 0
                continue
        if fence_char is not None:
            continue
        heading_match = _ATX_HEADING_RE.match(line)
        if heading_match:
            headings.add(_normalize_heading(heading_match.group(1)))
    return headings


def validate_markdown(markdown: str, label: str = "HANDOFF.md") -> ValidationResult:
    present = extract_headings(markdown)
    found: list[str] = []
    missing: list[str] = []
    for section in REQUIRED_SECTIONS:
        if _normalize_heading(section) in present:
            found.append(section)
        else:
            missing.append(section)
    return ValidationResult(path=label, found=tuple(found), missing=tuple(missing))


def validate_file(path: Path) -> ValidationResult:
    content = path.read_text(encoding="utf-8")
    return validate_markdown(content, label=path.name or str(path))


def format_validation_report(result: ValidationResult) -> str:
    lines = [
        f"Structural validation: {'PASS' if result.ok else 'FAIL'} ({result.path})",
        f"Required sections present: {len(result.found)}/{len(REQUIRED_SECTIONS)}",
    ]
    if result.missing:
        lines.append("Missing sections: " + ", ".join(result.missing))
    lines.append(
        "Note: Structural validation checks section headings only; it does not "
        "guarantee accuracy, completeness, or security."
    )
    return "\n".join(lines) + "\n"
