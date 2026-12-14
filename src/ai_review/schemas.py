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


class PreExistingDecision(BaseModel):
    """Per-finding classification from the Pre-existing checker."""

    finding_id: str = Field(min_length=1)
    introduced_by_this_change: bool
    reason: str = Field(min_length=1)


class PreExistingReport(BaseModel):
    """Structured output returned by the Pre-existing checker LLM call."""

    decisions: list[PreExistingDecision] = Field(default_factory=list)


class PreExistingFinding(BaseModel):
    """Finding paired with its pre-existing classification."""

    finding: Finding
    introduced_by_this_change: bool
    reason: str = Field(min_length=1)


class NoiseDecision(BaseModel):
    """Per-finding keep/drop decision from the Noise filter."""

    finding_id: str = Field(min_length=1)
    keep: bool
    reason: str = Field(min_length=1)
    merged_into: str | None = None


class NoiseFilterReport(BaseModel):
    """Structured output returned by the Noise filter LLM call."""

    decisions: list[NoiseDecision] = Field(default_factory=list)


class FilteredFinding(BaseModel):
    """Finding paired with its noise-filter decision and optional merge target."""

    finding: Finding
    keep: bool
    reason: str = Field(min_length=1)
    merged_into: str | None = None


class DismissedComment(BaseModel):
    """Historical finding dismissed by the author in a prior review."""

    file: str = Field(min_length=1)
    title: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class FilterStats(BaseModel):
    """Before/after finding counts recorded across the M3 filtering pipeline."""

    finder_count: int = Field(default=0, ge=0)
    finder_dropped_out_of_scope: int = Field(default=0, ge=0)
    after_preexisting_count: int = Field(default=0, ge=0)
    preexisting_dropped_count: int = Field(default=0, ge=0)
    after_noise_llm_count: int = Field(default=0, ge=0)
    noise_llm_dropped_count: int = Field(default=0, ge=0)
    merged_duplicate_count: int = Field(default=0, ge=0)
    nit_dropped_count: int = Field(default=0, ge=0)
    low_confidence_dropped_count: int = Field(default=0, ge=0)
    cap_dropped_count: int = Field(default=0, ge=0)
    final_count: int = Field(default=0, ge=0)

    @property
    def total_dropped_count(self) -> int:
        return max(0, self.finder_count - self.final_count)


class ReviewPipelineResult(BaseModel):
    """Full output of Finder -> Pre-existing checker -> Noise filter."""

    summary: str = Field(min_length=1)
    findings: list[Finding] = Field(default_factory=list)
    preexisting_findings: list[PreExistingFinding] = Field(default_factory=list)
    dropped_noise_findings: list[FilteredFinding] = Field(default_factory=list)
    stats: FilterStats = Field(default_factory=FilterStats)
    total_tokens_in: int = Field(default=0, ge=0)
    total_tokens_out: int = Field(default=0, ge=0)
    total_cost_estimate: float = Field(default=0.0, ge=0.0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
