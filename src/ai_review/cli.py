"""Command-line interface for AI Review Agent."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from ai_review.agents.finder import FinderAgent, FinderResult
from ai_review.config import ConfigError, load_config
from ai_review.diff_parser import DiffLoadError, load_diff
from ai_review.llm.client import LLMClient, build_role_client
from ai_review.llm.types import LLMError
from ai_review.logging_utils import configure_logging, generate_run_id, get_run_logger
from ai_review.metrics.tracker import MetricsRecorder
from ai_review.orchestrator.pipeline import build_review_pipeline
from ai_review.schemas import Finding, ParsedDiff, ReviewPipelineResult


def build_parser() -> argparse.ArgumentParser:
    """Create the root CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="ai-review",
        description="Multi-agent AI code review CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser(
        "review",
        help="Review (or parse) a diff from a file or git reference",
    )
    review_parser.add_argument(
        "--diff",
        required=True,
        dest="diff_target",
        help="Path to a unified diff file or a git reference (e.g., HEAD~1..HEAD or --staged)",
    )
    review_parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="Path to config.yaml (default: config.yaml)",
    )
    review_parser.add_argument(
        "--models",
        type=Path,
        default=Path("models.yaml"),
        help="Path to models.yaml (default: models.yaml)",
    )
    review_parser.add_argument(
        "--rules",
        type=Path,
        default=None,
        help="Path to REVIEW_RULES.md (default: ./REVIEW_RULES.md if present)",
    )
    review_parser.add_argument(
        "--context-root",
        type=Path,
        default=None,
        help="Optional root directory to read surrounding file context",
    )
    review_parser.add_argument(
        "--pr-id",
        default="local",
        help="PR identifier attached to structured logs (default: local)",
    )
    review_parser.add_argument(
        "--parse-only",
        action="store_true",
        help="Only parse and print diff structure without calling any LLM",
    )
    review_parser.add_argument(
        "--finder-only",
        action="store_true",
        help="Run only the Finder agent without Pre-existing checker or Noise filter",
    )
    review_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the output as formatted JSON",
    )
    return parser


def format_diff_summary(parsed: ParsedDiff) -> str:
    """Format a human-readable summary of a ParsedDiff."""
    lines = [
        f"Source: {parsed.source}",
        f"Files: {parsed.total_files} (+{parsed.total_additions} / -{parsed.total_deletions})",
    ]
    if not parsed.files:
        lines.append("No changed files found in diff.")
        return "\n".join(lines)

    for file_diff in parsed.files:
        binary_tag = " [binary]" if file_diff.is_binary else ""
        lines.append(
            f"- [{file_diff.status}] {file_diff.display_path}{binary_tag}: "
            f"{len(file_diff.hunks)} hunk(s), +{file_diff.additions}/-{file_diff.deletions}"
        )
        for hunk in file_diff.hunks:
            lines.append(f"    {hunk.header}")
    return "\n".join(lines)


def _format_finding_lines(finding: Finding) -> list[str]:
    loc = f"{finding.file}:{finding.line_range.start}-{finding.line_range.end}"
    return [
        (
            f"\n[{finding.severity.upper()}] ({finding.category}, "
            f"conf={finding.confidence:.2f}) {finding.id}: {finding.title}"
        ),
        f"  Location: {loc}",
        f"  Code: {finding.code_snippet}",
        f"  Why: {finding.explanation}",
        f"  Fix: {finding.suggested_fix}",
    ]


def format_finder_report(parsed: ParsedDiff, result: FinderResult) -> str:
    """Format a human-readable Finder-only review report."""
    lines = [
        f"Source: {parsed.source}",
        f"Files: {parsed.total_files} (+{parsed.total_additions} / -{parsed.total_deletions})",
        f"Summary: {result.report.summary}",
        f"Findings: {len(result.report.findings)}",
    ]
    if result.model:
        lines.append(
            f"LLM: {result.provider}/{result.model} | "
            f"tokens={result.usage.tokens_in}in/{result.usage.tokens_out}out | "
            f"est_cost=${result.usage.cost_estimate:.6f} | "
            f"latency={result.latency_ms:.0f}ms"
        )

    for finding in result.report.findings:
        lines.extend(_format_finding_lines(finding))
    return "\n".join(lines)


def format_pipeline_report(parsed: ParsedDiff, result: ReviewPipelineResult) -> str:
    """Format a human-readable full pipeline report with before/after filter stats."""
    stats = result.stats
    lines = [
        f"Source: {parsed.source}",
        f"Files: {parsed.total_files} (+{parsed.total_additions} / -{parsed.total_deletions})",
        f"Summary: {result.summary}",
        (
            f"Filter stats: finder={stats.finder_count} "
            f"-> after_preexisting={stats.after_preexisting_count} "
            f"(preexisting_dropped={stats.preexisting_dropped_count}) "
            f"-> final={stats.final_count} "
            f"(noise_llm_dropped={stats.noise_llm_dropped_count}, "
            f"merged={stats.merged_duplicate_count}, "
            f"nit_dropped={stats.nit_dropped_count}, "
            f"low_conf_dropped={stats.low_confidence_dropped_count}, "
            f"cap_dropped={stats.cap_dropped_count})"
        ),
        (
            f"LLM usage: tokens={result.total_tokens_in}in/{result.total_tokens_out}out | "
            f"est_cost=${result.total_cost_estimate:.6f} | "
            f"latency={result.total_latency_ms:.0f}ms"
        ),
        f"Findings: {len(result.findings)}",
    ]

    for finding in result.findings:
        lines.extend(_format_finding_lines(finding))

    if result.preexisting_findings:
        pre_count = len(result.preexisting_findings)
        lines.append(f"\nPre-existing issues excluded from main comments ({pre_count}):")
        for item in result.preexisting_findings:
            f = item.finding
            lines.append(
                f"  - [{f.severity}] {f.file}:{f.line_range.start}-{f.line_range.end} "
                f"{f.title} (reason: {item.reason})"
            )

    return "\n".join(lines)


def _read_optional_rules(rules_path: Path | None) -> str | None:
    if rules_path is not None:
        if not rules_path.is_file():
            raise ConfigError(f"Review rules file not found: {rules_path}")
        return rules_path.read_text(encoding="utf-8")
    default_rules = Path("REVIEW_RULES.md")
    if default_rules.is_file():
        return default_rules.read_text(encoding="utf-8")
    return None


def main(
    argv: Sequence[str] | None = None,
    *,
    llm_client: LLMClient | None = None,
) -> int:
    """Run the ai-review CLI and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    run_id = generate_run_id()
    if args.command == "review":
        try:
            loaded_cfg = load_config(config_path=args.config, models_path=args.models)
        except ConfigError as exc:
            configure_logging(level="ERROR", json_format=False)
            logger = get_run_logger("ai_review.cli", run_id=run_id, pr_id=args.pr_id)
            logger.error("Configuration error: %s", exc)
            return 1

        configure_logging(
            level=loaded_cfg.app.logging.level,
            json_format=loaded_cfg.app.logging.json_format,
        )
        logger = get_run_logger("ai_review.cli", run_id=run_id, pr_id=args.pr_id)
        logger.info(
            "Loaded configuration and starting diff analysis",
            extra={
                "extra_fields": {
                    "config_path": str(args.config),
                    "models_path": str(args.models),
                    "diff_target": args.diff_target,
                    "parse_only": args.parse_only,
                    "finder_only": args.finder_only,
                }
            },
        )

        try:
            parsed = load_diff(args.diff_target)
        except DiffLoadError as exc:
            logger.error("Failed to load diff: %s", exc)
            return 1

        logger.info(
            "Parsed diff successfully",
            extra={
                "extra_fields": {
                    "source": parsed.source,
                    "total_files": parsed.total_files,
                    "total_additions": parsed.total_additions,
                    "total_deletions": parsed.total_deletions,
                }
            },
        )

        if args.parse_only:
            if args.as_json:
                payload = parsed.model_dump()
                payload["summary"] = {
                    "total_files": parsed.total_files,
                    "total_additions": parsed.total_additions,
                    "total_deletions": parsed.total_deletions,
                }
                print(json.dumps(payload, indent=2))
            else:
                print(format_diff_summary(parsed))
            return 0

        recorder: MetricsRecorder | None = None
        try:
            review_rules = _read_optional_rules(args.rules)
            prompts_dir = Path(loaded_cfg.app.prompts_dir)
            if not prompts_dir.is_absolute() and not prompts_dir.exists():
                prompts_dir = args.config.resolve().parent / prompts_dir

            if llm_client is None:
                recorder = MetricsRecorder(db_path=loaded_cfg.app.metrics.db_path)

            if args.finder_only:
                active_client: LLMClient = llm_client or build_role_client(
                    loaded_cfg,
                    role="finder",
                    run_id=run_id,
                    pr_id=args.pr_id,
                    metrics=recorder,
                )
                finder = FinderAgent(
                    llm_client=active_client,
                    prompt_path=prompts_dir / "finder.md",
                    run_id=run_id,
                    pr_id=args.pr_id,
                )
                finder_result = finder.run(
                    parsed,
                    review_rules=review_rules,
                    context_root=args.context_root,
                )
                if args.as_json:
                    payload = {
                        "run_id": run_id,
                        "pr_id": args.pr_id,
                        "source": parsed.source,
                        "diff_summary": {
                            "total_files": parsed.total_files,
                            "total_additions": parsed.total_additions,
                            "total_deletions": parsed.total_deletions,
                        },
                        "finder": finder_result.model_dump(),
                    }
                    print(json.dumps(payload, indent=2))
                else:
                    print(format_finder_report(parsed, finder_result))
                return 0

            pipeline = build_review_pipeline(
                loaded_cfg,
                prompts_dir=prompts_dir,
                run_id=run_id,
                pr_id=args.pr_id,
                metrics=recorder,
                finder_client=llm_client,
                preexisting_client=llm_client,
                noise_client=llm_client,
            )
            pipeline_result = pipeline.run(
                parsed,
                review_rules=review_rules,
                context_root=args.context_root,
            )
        except (ConfigError, FileNotFoundError, ValueError, LLMError) as exc:
            logger.error("Review pipeline failed: %s", exc)
            return 1
        finally:
            if recorder is not None:
                recorder.close()

        if args.as_json:
            payload = {
                "run_id": run_id,
                "pr_id": args.pr_id,
                "source": parsed.source,
                "diff_summary": {
                    "total_files": parsed.total_files,
                    "total_additions": parsed.total_additions,
                    "total_deletions": parsed.total_deletions,
                },
                "pipeline": pipeline_result.model_dump(),
            }
            print(json.dumps(payload, indent=2))
        else:
            print(format_pipeline_report(parsed, pipeline_result))
        return 0

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
