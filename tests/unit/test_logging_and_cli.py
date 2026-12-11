"""Unit tests for structured logging and the review CLI."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from ai_review.cli import main
from ai_review.logging_utils import configure_logging, get_run_logger

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_json_logging_includes_run_id_and_pr_id() -> None:
    buffer = io.StringIO()
    configure_logging(level="INFO", json_format=True, stream=buffer)
    logger = get_run_logger("ai_review.test", run_id="run-abc123", pr_id="pr-42")
    logger.info("hello world", extra={"extra_fields": {"step": "parse"}})

    record = json.loads(buffer.getvalue().strip())
    assert record["run_id"] == "run-abc123"
    assert record["pr_id"] == "pr-42"
    assert record["message"] == "hello world"
    assert record["step"] == "parse"


def test_cli_review_diff_text_and_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    diff_file = tmp_path / "change.diff"
    diff_file.write_text(
        """\
diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -1 +1,2 @@
 a = 1
+b = 2
""",
        encoding="utf-8",
    )

    exit_code = main(
        [
            "review",
            "--diff",
            str(diff_file),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--pr-id",
            "pr-99",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Files: 1 (+1 / -0)" in captured.out
    assert "foo.py" in captured.out
    log_lines = [json.loads(line) for line in captured.err.strip().splitlines()]
    assert len(log_lines) >= 2
    assert all(line["pr_id"] == "pr-99" and line["run_id"].startswith("run-") for line in log_lines)

    exit_code_json = main(
        [
            "review",
            "--diff",
            str(diff_file),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--json",
        ]
    )
    assert exit_code_json == 0
    captured_json = capsys.readouterr()
    payload = json.loads(captured_json.out)
    assert payload["summary"] == {"total_files": 1, "total_additions": 1, "total_deletions": 0}


def test_cli_review_returns_nonzero_on_invalid_diff(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(
        [
            "review",
            "--diff",
            "nonexistent-ref-xyz-12345",
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
        ]
    )
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "Failed to load diff" in captured.err
