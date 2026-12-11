"""Unit tests for unified diff parsing and loading."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ai_review.diff_parser import DiffLoadError, load_diff, parse_unified_diff

SAMPLE_DIFF = """\
diff --git a/app/math.py b/app/math.py
index 1111111..2222222 100644
--- a/app/math.py
+++ b/app/math.py
@@ -1,3 +1,4 @@
 def add(a: int, b: int) -> int:
-    return a - b
+    return a + b
+
 # end
\\ No newline at end of file
diff --git a/app/new_file.py b/app/new_file.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/app/new_file.py
@@ -0,0 +1,2 @@
+def greet() -> str:
+    return "hello"
diff --git a/old.txt b/new.txt
similarity index 100%
rename from old.txt
rename to new.txt
diff --git a/logo.png b/logo.png
index 1234567..89abcdef 100644
Binary files a/logo.png and b/logo.png differ
"""


def test_parse_unified_diff_tracks_statuses_and_line_numbers() -> None:
    parsed = parse_unified_diff(SAMPLE_DIFF, source="test")
    assert parsed.total_files == 4
    assert parsed.total_additions == 4
    assert parsed.total_deletions == 1

    modified, added, renamed, binary = parsed.files
    assert modified.status == "modified"
    assert modified.display_path == "app/math.py"
    assert len(modified.hunks) == 1
    hunk_lines = modified.hunks[0].lines
    assert [(line.kind, line.old_line, line.new_line) for line in hunk_lines] == [
        ("context", 1, 1),
        ("delete", 2, None),
        ("add", None, 2),
        ("add", None, 3),
        ("context", 3, 4),
    ]

    assert added.status == "added"
    assert added.old_path is None
    assert added.new_path == "app/new_file.py"
    assert added.additions == 2

    assert renamed.status == "renamed"
    assert renamed.display_path == "old.txt -> new.txt"

    assert binary.is_binary is True
    assert binary.hunks == []


def test_load_diff_from_file(tmp_path: Path) -> None:
    diff_file = tmp_path / "sample.diff"
    diff_file.write_text(SAMPLE_DIFF, encoding="utf-8")

    parsed = load_diff(str(diff_file))
    assert parsed.source.startswith("file:")
    assert parsed.total_files == 4


def test_load_diff_from_git_ref(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    sample = tmp_path / "hello.py"
    sample.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "hello.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    sample.write_text("x = 2\ny = 3\n", encoding="utf-8")
    subprocess.run(["git", "add", "hello.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "update"], cwd=tmp_path, check=True, capture_output=True)

    parsed = load_diff("HEAD~1..HEAD", cwd=tmp_path)
    assert parsed.source == "git:HEAD~1..HEAD"
    assert parsed.total_files == 1
    assert parsed.total_additions == 2
    assert parsed.total_deletions == 1


def test_load_diff_rejects_disallowed_git_option() -> None:
    with pytest.raises(DiffLoadError, match="Unsupported git option"):
        load_diff("--output=/tmp/should-not-run")


def test_load_diff_rejects_empty_target() -> None:
    with pytest.raises(DiffLoadError, match="must not be empty"):
        load_diff("   ")
