"""Command-line interface for AI Review Agent."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from ai_review.config import ConfigError, load_config
from ai_review.diff_parser import DiffLoadError, load_diff
from ai_review.logging_utils import configure_logging, generate_run_id, get_run_logger
from ai_review.schemas import ParsedDiff


def build_parser() -> argparse.ArgumentParser:
    """Create the root CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="ai-review",
        description="Multi-agent AI code review CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser(
        "review",
        help="Parse and inspect a diff from a file or git reference",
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
        "--pr-id",
        default="local",
        help="PR identifier attached to structured logs (default: local)",
    )
    review_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the parsed diff as formatted JSON",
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


def main(argv: Sequence[str] | None = None) -> int:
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

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
