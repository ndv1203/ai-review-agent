"""Unified diff loader (file path or git ref) and parser."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ai_review.schemas import DiffHunk, DiffLine, FileDiff, ParsedDiff

_DIFF_GIT_RE = re.compile(r"^diff --git a/(.*?) b/(.*)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_ALLOWED_GIT_FLAGS = frozenset({"--staged", "--cached"})


class DiffLoadError(Exception):
    """Raised when a diff cannot be loaded from a file or git reference."""


def _normalize_diff_path(raw_path: str) -> str | None:
    cleaned = raw_path.strip()
    if cleaned == "/dev/null":
        return None
    if cleaned.startswith(("a/", "b/")):
        return cleaned[2:]
    return cleaned


def parse_unified_diff(raw_diff: str, *, source: str) -> ParsedDiff:
    """Parse a unified diff string into a validated ParsedDiff schema."""
    files: list[FileDiff] = []
    current_file: FileDiff | None = None
    current_hunk: DiffHunk | None = None
    old_line_no = 0
    new_line_no = 0

    for line in raw_diff.splitlines():
        git_match = _DIFF_GIT_RE.match(line)
        if git_match:
            current_hunk = None
            current_file = FileDiff(
                old_path=git_match.group(1),
                new_path=git_match.group(2),
                status="modified",
            )
            files.append(current_file)
            continue

        if line.startswith("--- ") and (current_file is None or current_hunk is None):
            if current_file is None:
                current_file = FileDiff(status="modified")
                files.append(current_file)
            old_path = _normalize_diff_path(line[4:])
            current_file.old_path = old_path
            if old_path is None:
                current_file.status = "added"
            continue

        if line.startswith("+++ ") and current_file is not None and current_hunk is None:
            new_path = _normalize_diff_path(line[4:])
            current_file.new_path = new_path
            if new_path is None:
                current_file.status = "deleted"
            continue

        if current_file is None:
            continue

        if current_hunk is None:
            if line.startswith("new file mode "):
                current_file.status = "added"
                current_file.old_path = None
                continue
            if line.startswith("deleted file mode "):
                current_file.status = "deleted"
                current_file.new_path = None
                continue
            if line.startswith("rename from "):
                current_file.status = "renamed"
                current_file.old_path = line[len("rename from ") :].strip()
                continue
            if line.startswith("rename to "):
                current_file.status = "renamed"
                current_file.new_path = line[len("rename to ") :].strip()
                continue
            if line.startswith("Binary files ") or line == "GIT binary patch":
                current_file.is_binary = True
                continue

        hunk_match = _HUNK_HEADER_RE.match(line)
        if hunk_match:
            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2)) if hunk_match.group(2) is not None else 1
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4)) if hunk_match.group(4) is not None else 1
            current_hunk = DiffHunk(
                header=line,
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
            )
            current_file.hunks.append(current_hunk)
            old_line_no = old_start
            new_line_no = new_start
            continue

        if current_hunk is None:
            continue

        if line.startswith("+"):
            current_hunk.lines.append(
                DiffLine(kind="add", content=line[1:], old_line=None, new_line=new_line_no)
            )
            new_line_no += 1
        elif line.startswith("-"):
            current_hunk.lines.append(
                DiffLine(kind="delete", content=line[1:], old_line=old_line_no, new_line=None)
            )
            old_line_no += 1
        elif line.startswith(" "):
            current_hunk.lines.append(
                DiffLine(
                    kind="context",
                    content=line[1:],
                    old_line=old_line_no,
                    new_line=new_line_no,
                )
            )
            old_line_no += 1
            new_line_no += 1
        elif line == r"\ No newline at end of file":
            continue

    return ParsedDiff(source=source, files=files)


def load_diff(target: str, *, cwd: Path | None = None) -> ParsedDiff:
    """Load a unified diff from an existing file path or via git diff <ref>."""
    cleaned = target.strip()
    if not cleaned:
        raise DiffLoadError("Diff target must not be empty.")

    candidate = Path(cleaned)
    if not candidate.is_absolute() and cwd is not None:
        candidate = cwd / candidate

    if candidate.is_file():
        try:
            raw_diff = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise DiffLoadError(f"Failed to read diff file {candidate}: {exc}") from exc
        return parse_unified_diff(raw_diff, source=f"file:{candidate}")

    if cleaned.startswith("-") and cleaned not in _ALLOWED_GIT_FLAGS:
        raise DiffLoadError(
            f"Unsupported git option '{cleaned}'. Pass a diff file path, a git ref, or --staged."
        )

    cmd = ["git", "diff", "--no-ext-diff", "--unified=3"]
    if cleaned in _ALLOWED_GIT_FLAGS:
        cmd.append(cleaned)
    else:
        cmd.extend([cleaned, "--"])

    try:
        completed = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise DiffLoadError(f"Failed to invoke git diff for '{cleaned}': {exc}") from exc

    if completed.returncode != 0:
        detail = completed.stderr.strip() or f"exit code {completed.returncode}"
        raise DiffLoadError(f"git diff failed for '{cleaned}': {detail}")

    return parse_unified_diff(completed.stdout, source=f"git:{cleaned}")
