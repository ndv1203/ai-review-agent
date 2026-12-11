"""Pre-existing checker agent: filters out issues already present in base code."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from ai_review.agents.finder import render_numbered_diff
from ai_review.llm.client import LLMClient
from ai_review.llm.types import LLMSchemaError, Message, TokenUsage
from ai_review.logging_utils import get_run_logger
from ai_review.schemas import (
    Finding,
    ParsedDiff,
    PreExistingDecision,
    PreExistingFinding,
    PreExistingReport,
)


class PreExistingResult(BaseModel):
    """Execution result of PreExistingChecker with separated introduced vs pre-existing issues."""

    introduced_findings: list[Finding] = Field(default_factory=list)
    preexisting_findings: list[PreExistingFinding] = Field(default_factory=list)
    decisions: list[PreExistingFinding] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(default=0.0, ge=0.0)
    model: str = ""
    provider: str = ""


class PreExistingChecker:
    """Classifies candidate findings as newly introduced vs pre-existing (spec/02-agents.md)."""

    def __init__(
        self,
        *,
        llm_client: LLMClient,
        prompt_path: Path,
        run_id: str,
        pr_id: str = "local",
    ) -> None:
        if not prompt_path.is_file():
            raise FileNotFoundError(f"Pre-existing prompt file not found: {prompt_path}")
        prompt_text = prompt_path.read_text(encoding="utf-8").strip()
        if not prompt_text:
            raise ValueError(f"Pre-existing prompt file is empty: {prompt_path}")

        self._llm = llm_client
        self._system_prompt = prompt_text
        self._logger = get_run_logger("ai_review.agents.preexisting", run_id=run_id, pr_id=pr_id)

    def _build_user_prompt(
        self,
        *,
        parsed_diff: ParsedDiff,
        findings: list[Finding],
        base_files: dict[str, str] | None,
    ) -> str:
        findings_json = json.dumps(
            [finding.model_dump() for finding in findings],
            indent=2,
        )
        blocks = [
            "Classify each candidate finding as introduced by this diff or pre-existing in base.",
            f"<untrusted_diff>\n{render_numbered_diff(parsed_diff)}\n</untrusted_diff>",
            f"<untrusted_findings>\n{findings_json}\n</untrusted_findings>",
        ]
        if base_files:
            base_sections = [f"--- {path} ---\n{content}" for path, content in base_files.items()]
            blocks.append(
                "<untrusted_base_context>\n"
                + "\n\n".join(base_sections)
                + "\n</untrusted_base_context>"
            )
        return "\n\n".join(blocks)

    def run(
        self,
        parsed_diff: ParsedDiff,
        findings: list[Finding],
        *,
        base_files: dict[str, str] | None = None,
    ) -> PreExistingResult:
        """Run Pre-existing checker on candidate findings."""
        if not findings:
            self._logger.info("Skipping Pre-existing checker: no candidate findings")
            return PreExistingResult()

        user_prompt = self._build_user_prompt(
            parsed_diff=parsed_diff,
            findings=findings,
            base_files=base_files,
        )
        messages = [
            Message(role="system", content=self._system_prompt),
            Message(role="user", content=user_prompt),
        ]

        response = self._llm.complete(messages, response_schema=PreExistingReport)
        if not isinstance(response.parsed, PreExistingReport):
            raise LLMSchemaError(
                "LLMClient returned unexpected parsed payload for PreExistingReport: "
                f"{type(response.parsed).__name__}"
            )

        decision_map: dict[str, PreExistingDecision] = {
            decision.finding_id: decision for decision in response.parsed.decisions
        }

        introduced: list[Finding] = []
        preexisting: list[PreExistingFinding] = []
        all_decisions: list[PreExistingFinding] = []

        for finding in findings:
            decision = decision_map.get(finding.id)
            if decision is None:
                entry = PreExistingFinding(
                    finding=finding,
                    introduced_by_this_change=True,
                    reason="No explicit classification returned; kept conservatively.",
                )
            else:
                entry = PreExistingFinding(
                    finding=finding,
                    introduced_by_this_change=decision.introduced_by_this_change,
                    reason=decision.reason,
                )
            all_decisions.append(entry)
            if entry.introduced_by_this_change:
                introduced.append(finding)
            else:
                preexisting.append(entry)

        self._logger.info(
            "Pre-existing checker completed",
            extra={
                "extra_fields": {
                    "before_count": len(findings),
                    "after_count": len(introduced),
                    "preexisting_dropped_count": len(preexisting),
                    "tokens_in": response.usage.tokens_in,
                    "tokens_out": response.usage.tokens_out,
                    "cost_estimate": response.usage.cost_estimate,
                }
            },
        )

        return PreExistingResult(
            introduced_findings=introduced,
            preexisting_findings=preexisting,
            decisions=all_decisions,
            usage=response.usage,
            latency_ms=response.latency_ms,
            model=response.model,
            provider=response.provider,
        )
