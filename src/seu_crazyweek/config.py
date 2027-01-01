"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _optional_float(name: str) -> Optional[float]:
    raw = _env(name)
    if raw == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass(frozen=True)
class ProviderConfig:
    api_key: str
    base_url: str
    model: str
    price_per_hour: Optional[float] = None


@dataclass(frozen=True)
class Settings:
    stepfun: ProviderConfig
    mimo: ProviderConfig
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    session_path: Path
    output_dir: Path

    @classmethod
    def load(cls) -> "Settings":
        home = Path.home()
        return cls(
            stepfun=ProviderConfig(
                api_key=_env("STEPFUN_API_KEY"),
                base_url=_env("STEPFUN_ASR_BASE_URL", "https://api.stepfun.ai").rstrip("/"),
                model=_env("STEPFUN_ASR_MODEL", "stepaudio-3-asr-max"),
                price_per_hour=_optional_float("STEPFUN_ASR_PRICE_PER_HOUR"),
            ),
            mimo=ProviderConfig(
                api_key=_env("MIMO_API_KEY"),
                base_url=_env("MIMO_ASR_BASE_URL", "https://api.xiaomimimo.com/v1").rstrip("/"),
                model=_env("MIMO_ASR_MODEL", "mimo-v2.5-asr"),
                price_per_hour=_optional_float("MIMO_ASR_PRICE_PER_HOUR"),
            ),
            llm_api_key=_env("LLM_API_KEY"),
            llm_base_url=_env("LLM_BASE_URL", "https://api.stepfun.ai/v1").rstrip("/"),
            llm_model=_env("LLM_MODEL"),
            session_path=Path(
                os.environ.get("SEU_CRAZYWEEK_SESSION", str(home / ".config" / "seu-crazyweek" / "session.json"))
            ),
            output_dir=Path(os.environ.get("SEU_CRAZYWEEK_OUTPUT", "output")).expanduser(),
        )
