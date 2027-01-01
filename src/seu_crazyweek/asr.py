"""Cloud ASR provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass
class ASRResult:
    text: str
    usage: Dict[str, Any]
    raw: Dict[str, Any]


class ASRProvider(ABC):
    name: str
    max_chunk_ms: int

    @abstractmethod
    def transcribe(self, audio_path: Path, language: str = "zh", hotwords: Optional[list[str]] = None) -> ASRResult:
        raise NotImplementedError
