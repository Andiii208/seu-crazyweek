"""Provider factory."""

from __future__ import annotations

from ..asr import ASRProvider
from ..config import Settings
from ..errors import ASRError
from .mimo import MiMoProvider
from .stepfun import StepFunProvider


def get_provider(name: str, settings: Settings) -> ASRProvider:
    if name == "stepfun":
        return StepFunProvider(settings.stepfun)
    if name == "mimo":
        return MiMoProvider(settings.mimo)
    raise ASRError(f"未知 ASR Provider：{name}")
