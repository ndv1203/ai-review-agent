"""Pydantic schemas for structured data across AI Review Agent."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DiffLine(BaseModel):
    """A single line inside a unified diff hunk."""

    kind: Literal["context", "add", "delete"]
    content: str
    old_line: int | None = None
    new_line: int | None = None


class DiffHunk(BaseModel):
    """A contiguous changed region in a file diff."""

    header: str
    old_start: int = Field(ge=0)
    old_count: int = Field(ge=0)
    new_start: int = Field(ge=0)
    new_count: int = Field(ge=0)
    lines: list[DiffLine] = Field(default_factory=list)

    @property
    def additions(self) -> int:
        return sum(1 for line in self.lines if line.kind == "add")

    @property
    def deletions(self) -> int:
        return sum(1 for line in self.lines if line.kind == "delete")


class FileDiff(BaseModel):
    """Parsed unified diff for a single file."""

    old_path: str | None = None
    new_path: str | None = None
    status: Literal["added", "deleted", "modified", "renamed"] = "modified"
    is_binary: bool = False
    hunks: list[DiffHunk] = Field(default_factory=list)

    @property
    def display_path(self) -> str:
        if self.status == "renamed" and self.old_path and self.new_path:
            return f"{self.old_path} -> {self.new_path}"
        return self.new_path or self.old_path or "<unknown>"

    @property
    def additions(self) -> int:
        return sum(hunk.additions for hunk in self.hunks)

    @property
    def deletions(self) -> int:
        return sum(hunk.deletions for hunk in self.hunks)


class ParsedDiff(BaseModel):
    """Structured representation of a complete unified diff."""

    source: str
    files: list[FileDiff] = Field(default_factory=list)

    @property
    def total_files(self) -> int:
        return len(self.files)

    @property
    def total_additions(self) -> int:
        return sum(file_diff.additions for file_diff in self.files)

    @property
    def total_deletions(self) -> int:
        return sum(file_diff.deletions for file_diff in self.files)
