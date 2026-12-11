"""Finder agent: identifies defects introduced by a diff using LLMClient."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from ai_review.llm.client import LLMClient
from ai_review.llm.types import LLMSchemaError, Message, TokenUsage
from ai_review.logging_utils import get_run_logger
from ai_review.schemas import FinderReport, Finding, ParsedDiff


class FinderResult(BaseModel):
    """Execution result of FinderAgent including usage and scope-filtering metadata."""

    report: FinderReport
    dropped_out_of_scope: int = Field(default=0, ge=0)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(default=0.0, ge=0.0)
    model: str = ""
    provider: str = ""


def render_numbered_diff(parsed_diff: ParsedDiff) -> str:
    """Render a ParsedDiff with explicit line numbers for accurate finding locations."""
    sections: list[str] = []
    for file_diff in parsed_diff.files:
        path = file_diff.new_path or file_diff.old_path or "<unknown>"
        if file_diff.is_binary:
            sections.append(f"=== FILE: {path} (status={file_diff.status}, binary) ===")
            continue

        header = f"=== FILE: {path} (status={file_diff.status}) ==="
        lines = [header]
        for hunk in file_diff.hunks:
            lines.append(hunk.header)
            for diff_line in hunk.lines:
                if diff_line.kind == "add":
                    lines.append(f"  +L{diff_line.new_line}: +{diff_line.content}")
                elif diff_line.kind == "delete":
                    lines.append(f"  -L{diff_line.old_line}: -{diff_line.content}")
                else:
                    lines.append(f"   L{diff_line.new_line}:  {diff_line.content}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _load_file_contexts(
    parsed_diff: ParsedDiff,
    context_root: Path | None,
    *,
    max_chars_per_file: int = 8_000,
    max_total_chars: int = 24_000,
) -> dict[str, str]:
    """Read optional surrounding file content safely within context_root."""
    if context_root is None:
        return {}

    resolved_root = context_root.resolve()
    contexts: dict[str, str] = {}
    remaining = max_total_chars

    for file_diff in parsed_diff.files:
        if remaining <= 0 or file_diff.is_binary or file_diff.status == "deleted":
            continue
        rel_path = file_diff.new_path
        if not rel_path:
            continue
        candidate = (resolved_root / rel_path).resolve()
        if not candidate.is_relative_to(resolved_root) or not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        cap = min(max_chars_per_file, remaining)
        if len(text) > cap:
            text = text[:cap] + "\n... [truncated]"
        contexts[rel_path] = text
        remaining -= len(text)

    return contexts


def _allowed_diff_paths(parsed_diff: ParsedDiff) -> set[str]:
    paths: set[str] = set()
    for file_diff in parsed_diff.files:
        if file_diff.new_path:
            paths.add(file_diff.new_path)
        if file_diff.old_path:
            paths.add(file_diff.old_path)
    return paths


def _normalize_finding_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if cleaned.startswith(("a/", "b/")):
        return cleaned[2:]
    return cleaned


def _postprocess_findings(
    findings: list[Finding],
    allowed_paths: set[str],
) -> tuple[list[Finding], int]:
    """Drop findings outside diff files and ensure unique finding IDs."""
    kept: list[Finding] = []
    dropped = 0
    seen_ids: set[str] = set()

    for finding in findings:
        normalized_path = _normalize_finding_path(finding.file)
        if normalized_path not in allowed_paths:
            dropped += 1
            continue

        finding_id = finding.id.strip()
        if finding_id in seen_ids:
            finding_id = f"F-{len(kept) + 1:03d}"
            while finding_id in seen_ids:
                finding_id = f"{finding_id}-dup"
        seen_ids.add(finding_id)

        kept.append(finding.model_copy(update={"id": finding_id, "file": normalized_path}))

    return kept, dropped


class FinderAgent:
    """Reviews a parsed unified diff via LLMClient and returns validated findings."""

    def __init__(
        self,
        *,
        llm_client: LLMClient,
        prompt_path: Path,
        run_id: str,
        pr_id: str = "local",
    ) -> None:
        if not prompt_path.is_file():
            raise FileNotFoundError(f"Finder prompt file not found: {prompt_path}")
        prompt_text = prompt_path.read_text(encoding="utf-8").strip()
        if not prompt_text:
            raise ValueError(f"Finder prompt file is empty: {prompt_path}")

        self._llm = llm_client
        self._system_prompt = prompt_text
        self._logger = get_run_logger("ai_review.agents.finder", run_id=run_id, pr_id=pr_id)

    def _build_user_prompt(
        self,
        *,
        parsed_diff: ParsedDiff,
        review_rules: str | None,
        file_contexts: dict[str, str],
        verifier_report: str | None,
    ) -> str:
        blocks = [
            "Analyze the following untrusted diff and report real defects introduced by the change."
        ]

        if review_rules and review_rules.strip():
            blocks.append(
                f"<untrusted_review_rules>\n{review_rules.strip()}\n</untrusted_review_rules>"
            )

        blocks.append(f"<untrusted_diff>\n{render_numbered_diff(parsed_diff)}\n</untrusted_diff>")

        if file_contexts:
            ctx_parts = [f"--- {path} ---\n{content}" for path, content in file_contexts.items()]
            blocks.append(
                "<untrusted_file_context>\n"
                + "\n\n".join(ctx_parts)
                + "\n</untrusted_file_context>"
            )

        if verifier_report and verifier_report.strip():
            blocks.append(
                "<untrusted_verifier_report>\n"
                f"{verifier_report.strip()}\n"
                "</untrusted_verifier_report>"
            )

        return "\n\n".join(blocks)

    def run(
        self,
        parsed_diff: ParsedDiff,
        *,
        review_rules: str | None = None,
        context_root: Path | None = None,
        verifier_report: str | None = None,
    ) -> FinderResult:
        """Run Finder on a ParsedDiff and return validated, diff-scoped findings."""
        reviewable_files = [
            file_diff
            for file_diff in parsed_diff.files
            if not file_diff.is_binary and file_diff.hunks
        ]
        if not reviewable_files:
            self._logger.info("Skipping Finder LLM call: no reviewable text hunks in diff")
            return FinderResult(
                report=FinderReport(
                    findings=[],
                    summary="No reviewable text changes found in diff.",
                )
            )

        file_contexts = _load_file_contexts(parsed_diff, context_root)
        user_prompt = self._build_user_prompt(
            parsed_diff=parsed_diff,
            review_rules=review_rules,
            file_contexts=file_contexts,
            verifier_report=verifier_report,
        )
        messages = [
            Message(role="system", content=self._system_prompt),
            Message(role="user", content=user_prompt),
        ]

        response = self._llm.complete(messages, response_schema=FinderReport)
        if not isinstance(response.parsed, FinderReport):
            raise LLMSchemaError(
                "LLMClient returned unexpected parsed payload for FinderReport: "
                f"{type(response.parsed).__name__}"
            )

        allowed_paths = _allowed_diff_paths(parsed_diff)
        kept_findings, dropped = _postprocess_findings(response.parsed.findings, allowed_paths)
        clean_report = response.parsed.model_copy(update={"findings": kept_findings})

        self._logger.info(
            "Finder completed diff review",
            extra={
                "extra_fields": {
                    "findings_count": len(kept_findings),
                    "dropped_out_of_scope": dropped,
                    "tokens_in": response.usage.tokens_in,
                    "tokens_out": response.usage.tokens_out,
                    "cost_estimate": response.usage.cost_estimate,
                }
            },
        )

        return FinderResult(
            report=clean_report,
            dropped_out_of_scope=dropped,
            usage=response.usage,
            latency_ms=response.latency_ms,
            model=response.model,
            provider=response.provider,
        )
