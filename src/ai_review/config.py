"""Configuration loading and validation for config.yaml and models.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError


class ConfigError(Exception):
    """Raised when configuration files are missing, malformed, or inconsistent."""


class RoleModelConfig(BaseModel):
    """Model assignment for a single agent role."""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, gt=0)


class FallbackModelConfig(BaseModel):
    """Fallback provider/model entry for an agent role."""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)


class LimitsConfig(BaseModel):
    """Budget and loop-stopping guardrails."""

    max_tokens_per_pr: int = Field(default=100_000, gt=0)
    max_review_rounds: int = Field(default=3, gt=0)


class ReviewPolicyConfig(BaseModel):
    """Noise filtering and comment volume thresholds (spec/03-rules-and-risk.md)."""

    max_comments_per_review: int = Field(default=10, gt=0)
    drop_nit: bool = True
    min_confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class RetryConfig(BaseModel):
    """Retry and backoff settings for schema validation and transient API errors."""

    max_schema_retries: int = Field(default=2, ge=0)
    max_transient_retries: int = Field(default=3, ge=0)
    backoff_base_seconds: float = Field(default=1.0, ge=0.0)
    backoff_max_seconds: float = Field(default=30.0, ge=0.0)


class MetricsConfig(BaseModel):
    """Persistence settings for LLM usage metrics."""

    db_path: str = Field(default=".ai-review-metrics.sqlite3", min_length=1)


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    json_format: bool = True


class AppConfig(BaseModel):
    """Root application configuration loaded from config.yaml."""

    roles: dict[str, RoleModelConfig] = Field(min_length=1)
    fallbacks: dict[str, list[FallbackModelConfig]] = Field(default_factory=dict)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    review: ReviewPolicyConfig = Field(default_factory=ReviewPolicyConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)
    prompts_dir: str = Field(default="prompts", min_length=1)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


class ModelSpec(BaseModel):
    """Capabilities and pricing metadata for a single provider model."""

    context_window: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0)
    supports_structured_output: bool = True
    supports_tool_calling: bool = True
    input_cost_per_1m_usd: float = Field(ge=0.0)
    output_cost_per_1m_usd: float = Field(ge=0.0)


class ModelsRegistry(BaseModel):
    """Registry of supported models loaded from models.yaml."""

    models: dict[str, dict[str, ModelSpec]] = Field(min_length=1)

    def get_model(self, provider: str, model: str) -> ModelSpec | None:
        return self.models.get(provider, {}).get(model)


class LoadedConfig(BaseModel):
    """Validated pair of application config and model registry."""

    app: AppConfig
    registry: ModelsRegistry


def _read_yaml_mapping(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise ConfigError(f"Configuration file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Failed to read YAML from {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Expected a YAML mapping in {path}, got {type(raw).__name__}")
    return raw


def load_config(
    config_path: Path = Path("config.yaml"),
    models_path: Path = Path("models.yaml"),
) -> LoadedConfig:
    """Load, validate, and cross-check config.yaml and models.yaml."""
    raw_app = _read_yaml_mapping(config_path)
    raw_models = _read_yaml_mapping(models_path)

    try:
        app = AppConfig.model_validate(raw_app)
    except ValidationError as exc:
        raise ConfigError(f"Invalid configuration in {config_path}: {exc}") from exc

    try:
        registry = ModelsRegistry.model_validate(raw_models)
    except ValidationError as exc:
        raise ConfigError(f"Invalid models registry in {models_path}: {exc}") from exc

    missing: list[str] = []
    for role_name, role_cfg in app.roles.items():
        if registry.get_model(role_cfg.provider, role_cfg.model) is None:
            missing.append(f"roles.{role_name} -> {role_cfg.provider}/{role_cfg.model}")
    for role_name, fb_list in app.fallbacks.items():
        for idx, fb in enumerate(fb_list):
            if registry.get_model(fb.provider, fb.model) is None:
                missing.append(f"fallbacks.{role_name}[{idx}] -> {fb.provider}/{fb.model}")

    if missing:
        joined = ", ".join(missing)
        raise ConfigError(f"Unregistered model references in {config_path}: {joined}")

    return LoadedConfig(app=app, registry=registry)
