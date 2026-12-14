"""Review pipeline orchestrator: Finder -> Pre-existing checker -> Noise filter."""

from __future__ import annotations

from pathlib import Path

from ai_review.agents.finder import FinderAgent
from ai_review.agents.noise_filter import NoiseFilterAgent
from ai_review.agents.preexisting import PreExistingChecker
from ai_review.config import LoadedConfig
from ai_review.llm.client import LLMClient, build_role_client
from ai_review.logging_utils import get_run_logger
from ai_review.metrics.tracker import MetricsRecorder
from ai_review.schemas import (
    DismissedComment,
    FilterStats,
    ParsedDiff,
    ReviewPipelineResult,
)


class ReviewPipeline:
    """Runs Finder, Pre-existing checker, and Noise filter with full before/after stats."""

    def __init__(
        self,
        *,
        finder: FinderAgent,
        preexisting: PreExistingChecker,
        noise_filter: NoiseFilterAgent,
        run_id: str,
        pr_id: str = "local",
    ) -> None:
        self._finder = finder
        self._preexisting = preexisting
        self._noise_filter = noise_filter
        self._logger = get_run_logger("ai_review.orchestrator.pipeline", run_id=run_id, pr_id=pr_id)

    def run(
        self,
        parsed_diff: ParsedDiff,
        *,
        review_rules: str | None = None,
        context_root: Path | None = None,
        base_files: dict[str, str] | None = None,
        verifier_report: str | None = None,
        dismissed_history: list[DismissedComment] | None = None,
    ) -> ReviewPipelineResult:
        """Execute the 3-stage AI review pipeline and record before/after filter statistics."""
        finder_res = self._finder.run(
            parsed_diff,
            review_rules=review_rules,
            context_root=context_root,
            verifier_report=verifier_report,
        )
        finder_findings = finder_res.report.findings

        pre_res = self._preexisting.run(
            parsed_diff,
            finder_findings,
            base_files=base_files,
        )

        noise_res = self._noise_filter.run(
            parsed_diff,
            pre_res.introduced_findings,
            review_rules=review_rules,
            dismissed_history=dismissed_history,
        )

        stats = FilterStats(
            finder_count=len(finder_findings),
            finder_dropped_out_of_scope=finder_res.dropped_out_of_scope,
            after_preexisting_count=len(pre_res.introduced_findings),
            preexisting_dropped_count=len(pre_res.preexisting_findings),
            after_noise_llm_count=noise_res.after_llm_count,
            noise_llm_dropped_count=noise_res.llm_dropped_count,
            merged_duplicate_count=noise_res.merged_duplicate_count,
            nit_dropped_count=noise_res.nit_dropped_count,
            low_confidence_dropped_count=noise_res.low_confidence_dropped_count,
            cap_dropped_count=noise_res.cap_dropped_count,
            final_count=len(noise_res.kept_findings),
        )

        total_tokens_in = (
            finder_res.usage.tokens_in + pre_res.usage.tokens_in + noise_res.usage.tokens_in
        )
        total_tokens_out = (
            finder_res.usage.tokens_out + pre_res.usage.tokens_out + noise_res.usage.tokens_out
        )
        total_cost = round(
            finder_res.usage.cost_estimate
            + pre_res.usage.cost_estimate
            + noise_res.usage.cost_estimate,
            8,
        )
        total_latency = round(
            finder_res.latency_ms + pre_res.latency_ms + noise_res.latency_ms,
            2,
        )

        self._logger.info(
            "Review pipeline completed",
            extra={
                "extra_fields": {
                    "finder_count": stats.finder_count,
                    "after_preexisting_count": stats.after_preexisting_count,
                    "preexisting_dropped_count": stats.preexisting_dropped_count,
                    "after_noise_llm_count": stats.after_noise_llm_count,
                    "final_count": stats.final_count,
                    "total_dropped_count": stats.total_dropped_count,
                    "total_tokens_in": total_tokens_in,
                    "total_tokens_out": total_tokens_out,
                    "total_cost_estimate": total_cost,
                    "total_latency_ms": total_latency,
                }
            },
        )

        return ReviewPipelineResult(
            summary=finder_res.report.summary,
            findings=noise_res.kept_findings,
            preexisting_findings=pre_res.preexisting_findings,
            dropped_noise_findings=noise_res.dropped_findings,
            stats=stats,
            total_tokens_in=total_tokens_in,
            total_tokens_out=total_tokens_out,
            total_cost_estimate=total_cost,
            total_latency_ms=total_latency,
        )


def build_review_pipeline(
    loaded_config: LoadedConfig,
    *,
    prompts_dir: Path,
    run_id: str,
    pr_id: str = "local",
    metrics: MetricsRecorder | None = None,
    finder_client: LLMClient | None = None,
    preexisting_client: LLMClient | None = None,
    noise_client: LLMClient | None = None,
) -> ReviewPipeline:
    """Build a ReviewPipeline using role-specific LLM clients from config.yaml."""
    resolved_finder = finder_client or build_role_client(
        loaded_config,
        role="finder",
        run_id=run_id,
        pr_id=pr_id,
        metrics=metrics,
    )
    resolved_preexisting = preexisting_client or build_role_client(
        loaded_config,
        role="preexisting",
        run_id=run_id,
        pr_id=pr_id,
        metrics=metrics,
    )
    resolved_noise = noise_client or build_role_client(
        loaded_config,
        role="noise",
        run_id=run_id,
        pr_id=pr_id,
        metrics=metrics,
    )

    return ReviewPipeline(
        finder=FinderAgent(
            llm_client=resolved_finder,
            prompt_path=prompts_dir / "finder.md",
            run_id=run_id,
            pr_id=pr_id,
        ),
        preexisting=PreExistingChecker(
            llm_client=resolved_preexisting,
            prompt_path=prompts_dir / "preexisting.md",
            run_id=run_id,
            pr_id=pr_id,
        ),
        noise_filter=NoiseFilterAgent(
            llm_client=resolved_noise,
            prompt_path=prompts_dir / "noise_filter.md",
            policy=loaded_config.app.review,
            run_id=run_id,
            pr_id=pr_id,
        ),
        run_id=run_id,
        pr_id=pr_id,
    )
