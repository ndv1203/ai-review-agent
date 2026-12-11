"""Unit tests for configuration loading and cross-validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_review.config import ConfigError, load_config

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_load_default_repo_config() -> None:
    loaded = load_config(
        config_path=REPO_ROOT / "config.yaml",
        models_path=REPO_ROOT / "models.yaml",
    )
    assert loaded.app.roles["finder"].provider == "google"
    assert loaded.app.limits.max_tokens_per_pr > 0
    spec = loaded.registry.get_model("google", loaded.app.roles["finder"].model)
    assert spec is not None
    assert spec.supports_structured_output is True


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(
            config_path=tmp_path / "missing.yaml",
            models_path=REPO_ROOT / "models.yaml",
        )


def test_load_config_rejects_unregistered_model(tmp_path: Path) -> None:
    bad_config = tmp_path / "config.yaml"
    bad_config.write_text(
        """
roles:
  finder:
    provider: google
    model: unknown-model
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Unregistered model references"):
        load_config(config_path=bad_config, models_path=REPO_ROOT / "models.yaml")


def test_load_config_rejects_unregistered_fallback(tmp_path: Path) -> None:
    bad_config = tmp_path / "config.yaml"
    bad_config.write_text(
        """
roles:
  finder:
    provider: google
    model: gemini-2.5-flash
fallbacks:
  finder:
    - provider: openai
      model: non-existent
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="fallbacks.finder"):
        load_config(config_path=bad_config, models_path=REPO_ROOT / "models.yaml")
