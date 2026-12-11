"""Pydantic schemas for structured data across AI Review Agent."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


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


Severity = Literal["blocker", "major", "minor", "nit"]
FindingCategory = Literal[
    "bug",
    "security",
    "performance",
    "correctness",
    "maintainability",
    "testing",
    "other",
]


class LineRange(BaseModel):
    """1-indexed inclusive line range inside a file."""

    start: int = Field(ge=1)
    end: int = Field(ge=1)

    @model_validator(mode="after")
    def _validate_order(self) -> LineRange:
        if self.end < self.start:
            raise ValueError(f"line_range.end ({self.end}) must be >= start ({self.start})")
        return self


class Finding(BaseModel):
    """A single code review issue reported by the Finder agent (spec/02-agents.md)."""

    id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    line_range: LineRange
    severity: Severity
    category: FindingCategory
    title: str = Field(min_length=1)
    code_snippet: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    suggested_fix: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class FinderReport(BaseModel):
    """Structured output returned by the Finder agent."""

    findings: list[Finding] = Field(default_factory=list)
    summary: str = Field(min_length=1)
