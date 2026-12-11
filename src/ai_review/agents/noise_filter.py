"""Noise filter agent: drops duplicates, nits, low-value items, and enforces volume cap."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from ai_review.agents.finder import render_numbered_diff
from ai_review.config import ReviewPolicyConfig
from ai_review.llm.client import LLMClient
from ai_review.llm.types import LLMSchemaError, Message, TokenUsage
from ai_review.logging_utils import get_run_logger
from ai_review.schemas import (
    DismissedComment,
    FilteredFinding,
    Finding,
    NoiseDecision,
    NoiseFilterReport,
    ParsedDiff,
)

_SEVERITY_RANK: dict[str, int] = {
    "blocker": 0,
    "major": 1,
    "minor": 2,
    "nit": 3,
}


class NoiseFilterResult(BaseModel):
    """Execution result of NoiseFilterAgent with granular drop counts."""

    kept_findings: list[Finding] = Field(default_factory=list)
    dropped_findings: list[FilteredFinding] = Field(default_factory=list)
    after_llm_count: int = Field(default=0, ge=0)
    llm_dropped_count: int = Field(default=0, ge=0)
    merged_duplicate_count: int = Field(default=0, ge=0)
    nit_dropped_count: int = Field(default=0, ge=0)
    low_confidence_dropped_count: int = Field(default=0, ge=0)
    cap_dropped_count: int = Field(default=0, ge=0)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(default=0.0, ge=0.0)
    model: str = ""
    provider: str = ""


class NoiseFilterAgent:
    """Combines LLM noise filtering with deterministic policy guardrails (spec/03)."""

    def __init__(
        self,
        *,
        llm_client: LLMClient,
        prompt_path: Path,
        policy: ReviewPolicyConfig,
        run_id: str,
        pr_id: str = "local",
    ) -> None:
        if not prompt_path.is_file():
            raise FileNotFoundError(f"Noise filter prompt file not found: {prompt_path}")
        prompt_text = prompt_path.read_text(encoding="utf-8").strip()
        if not prompt_text:
            raise ValueError(f"Noise filter prompt file is empty: {prompt_path}")

        self._llm = llm_client
        self._system_prompt = prompt_text
        self._policy = policy
        self._logger = get_run_logger("ai_review.agents.noise_filter", run_id=run_id, pr_id=pr_id)

    def _build_user_prompt(
        self,
        *,
        parsed_diff: ParsedDiff,
        findings: list[Finding],
        review_rules: str | None,
        dismissed_history: list[DismissedComment] | None,
    ) -> str:
        findings_json = json.dumps(
            [finding.model_dump() for finding in findings],
            indent=2,
        )
        blocks = [
            "Evaluate each finding and decide whether to keep or drop it as noise/duplicate.",
            f"<untrusted_diff>\n{render_numbered_diff(parsed_diff)}\n</untrusted_diff>",
            f"<untrusted_findings>\n{findings_json}\n</untrusted_findings>",
        ]
        if review_rules and review_rules.strip():
            blocks.append(
                f"<untrusted_review_rules>\n{review_rules.strip()}\n</untrusted_review_rules>"
            )
        if dismissed_history:
            history_json = json.dumps(
                [item.model_dump() for item in dismissed_history],
                indent=2,
            )
            blocks.append(
                f"<untrusted_dismissed_history>\n{history_json}\n</untrusted_dismissed_history>"
            )
        return "\n\n".join(blocks)

    def run(
        self,
        parsed_diff: ParsedDiff,
        findings: list[Finding],
        *,
        review_rules: str | None = None,
        dismissed_history: list[DismissedComment] | None = None,
    ) -> NoiseFilterResult:
        """Filter noisy findings via LLM + deterministic nit/confidence/cap rules."""
        if not findings:
            self._logger.info("Skipping Noise filter: no findings to filter")
            return NoiseFilterResult()

        user_prompt = self._build_user_prompt(
            parsed_diff=parsed_diff,
            findings=findings,
            review_rules=review_rules,
            dismissed_history=dismissed_history,
        )
        messages = [
            Message(role="system", content=self._system_prompt),
            Message(role="user", content=user_prompt),
        ]

        response = self._llm.complete(messages, response_schema=NoiseFilterReport)
        if not isinstance(response.parsed, NoiseFilterReport):
            raise LLMSchemaError(
                "LLMClient returned unexpected parsed payload for NoiseFilterReport: "
                f"{type(response.parsed).__name__}"
            )

        valid_ids = {finding.id for finding in findings}
        decision_map: dict[str, NoiseDecision] = {
            decision.finding_id: decision for decision in response.parsed.decisions
        }

        after_llm: list[Finding] = []
        dropped: list[FilteredFinding] = []
        llm_dropped_count = 0
        merged_duplicate_count = 0

        for finding in findings:
            decision = decision_map.get(finding.id)
            if decision is None or decision.keep:
                after_llm.append(finding)
                continue

            merged_target = (
                decision.merged_into
                if decision.merged_into in valid_ids and decision.merged_into != finding.id
                else None
            )
            if merged_target is not None:
                merged_duplicate_count += 1
            llm_dropped_count += 1
            dropped.append(
                FilteredFinding(
                    finding=finding,
                    keep=False,
                    reason=decision.reason,
                    merged_into=merged_target,
                )
            )

        # Deterministic policy pass (spec/03-rules-and-risk.md §3.2 & §3.3)
        after_policy: list[Finding] = []
        nit_dropped_count = 0
        low_confidence_dropped_count = 0

        for finding in after_llm:
            if self._policy.drop_nit and finding.severity == "nit":
                nit_dropped_count += 1
                dropped.append(
                    FilteredFinding(
                        finding=finding,
                        keep=False,
                        reason="Dropped nit comment per review.drop_nit policy.",
                    )
                )
                continue

            if finding.confidence < self._policy.min_confidence:
                low_confidence_dropped_count += 1
                dropped.append(
                    FilteredFinding(
                        finding=finding,
                        keep=False,
                        reason=(
                            f"Dropped low-confidence finding ({finding.confidence:.2f} < "
                            f"{self._policy.min_confidence:.2f})."
                        ),
                    )
                )
                continue

            after_policy.append(finding)

        # Rank by severity (blocker > major > minor > nit) then confidence descending
        indexed = list(enumerate(after_policy))
        indexed.sort(
            key=lambda item: (
                _SEVERITY_RANK.get(item[1].severity, 99),
                -item[1].confidence,
                item[0],
            )
        )
        ranked = [finding for _, finding in indexed]

        cap = self._policy.max_comments_per_review
        kept = ranked[:cap]
        overflow = ranked[cap:]
        cap_dropped_count = len(overflow)
        for finding in overflow:
            dropped.append(
                FilteredFinding(
                    finding=finding,
                    keep=False,
                    reason=f"Exceeded max_comments_per_review limit ({cap}).",
                )
            )

        self._logger.info(
            "Noise filter completed",
            extra={
                "extra_fields": {
                    "before_count": len(findings),
                    "after_llm_count": len(after_llm),
                    "final_count": len(kept),
                    "llm_dropped_count": llm_dropped_count,
                    "merged_duplicate_count": merged_duplicate_count,
                    "nit_dropped_count": nit_dropped_count,
                    "low_confidence_dropped_count": low_confidence_dropped_count,
                    "cap_dropped_count": cap_dropped_count,
                    "tokens_in": response.usage.tokens_in,
                    "tokens_out": response.usage.tokens_out,
                    "cost_estimate": response.usage.cost_estimate,
                }
            },
        )

        return NoiseFilterResult(
            kept_findings=kept,
            dropped_findings=dropped,
            after_llm_count=len(after_llm),
            llm_dropped_count=llm_dropped_count,
            merged_duplicate_count=merged_duplicate_count,
            nit_dropped_count=nit_dropped_count,
            low_confidence_dropped_count=low_confidence_dropped_count,
            cap_dropped_count=cap_dropped_count,
            usage=response.usage,
            latency_ms=response.latency_ms,
            model=response.model,
            provider=response.provider,
        )
