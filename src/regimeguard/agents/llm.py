"""Free-tier LLM provider configuration and safe lazy crewAI initialization.

Purpose:
    Resolve `LLM_PROVIDER` (`ollama` | `gemini` | `none`) from environment or
    config and construct a `crewai.LLM` only when an active LLM is requested.

Inputs:
    Provider name, model overrides, and environment variables (`LLM_PROVIDER`,
    `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`).

Outputs:
    `LLMConfig` dataclass and optional `crewai.LLM` instance (or `None`).

Usage:
    >>> from regimeguard.agents.llm import resolve_llm_config
    >>> resolve_llm_config(provider="none").provider
    'none'
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
from typing import Any, Literal

ProviderName = Literal["ollama", "gemini", "none"]


@dataclass(frozen=True)
class LLMConfig:
    """Resolved LLM provider configuration."""

    provider: ProviderName
    model: str
    base_url: str | None = None
    api_key: str | None = None


def resolve_llm_config(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> LLMConfig:
    """Resolve free-tier LLM settings from explicit args or environment."""
    raw = (provider or os.getenv("LLM_PROVIDER", "none")).strip().lower()
    if raw not in {"ollama", "gemini", "none"}:
        raw = "none"

    if raw == "ollama":
        resolved_model = model or os.getenv("OLLAMA_MODEL", "llama3.2:3b-instruct-q4_K_M")
        resolved_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        return LLMConfig(provider="ollama", model=resolved_model, base_url=resolved_url)

    if raw == "gemini":
        resolved_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
        if not resolved_key:
            return LLMConfig(provider="none", model="deterministic-fallback")
        resolved_model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        return LLMConfig(provider="gemini", model=resolved_model, api_key=resolved_key)

    return LLMConfig(provider="none", model="deterministic-fallback")


def _ensure_writable_crewai_llm_env() -> None:
    """Ensure crewAI's startup credential/trace directory is writable."""
    _ensure_writable_crewai_env()


def _ensure_writable_crewai_env() -> None:
    """Ensure crewAI's startup credential/trace directory is writable."""
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        probe = Path(local_app) / "crewai"
        try:
            probe.mkdir(parents=True, exist_ok=True)
            test_file = probe / ".write_check"
            test_file.write_text("ok", encoding="utf-8")
            test_file.unlink(missing_ok=True)
            return
        except OSError:
            pass
    fallback_dir = Path(tempfile.gettempdir()) / "regimeguard_crewai"
    fallback_dir.mkdir(parents=True, exist_ok=True)
    os.environ["LOCALAPPDATA"] = str(fallback_dir)


def build_crewai_llm(cfg: LLMConfig) -> Any | None:
    """Construct a `crewai.LLM` for `ollama` or `gemini`, or `None` when disabled."""
    if cfg.provider == "none":
        return None
    _ensure_writable_crewai_env()
    from crewai import LLM

    if cfg.provider == "ollama":
        return LLM(model=f"ollama/{cfg.model}", base_url=cfg.base_url, temperature=0.1)
    return LLM(model=f"gemini/{cfg.model}", api_key=cfg.api_key, temperature=0.1)
