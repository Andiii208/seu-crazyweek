"""StepFun HTTP+SSE ASR provider."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from ..asr import ASRProvider, ASRResult
from ..config import ProviderConfig
from ..errors import ASRError


class StepFunProvider(ASRProvider):
    name = "stepfun"
    max_chunk_ms = 30 * 60 * 1000

    def __init__(self, config: ProviderConfig, timeout: int = 900):
        self.config = config
        self.timeout = timeout

    def transcribe(self, audio_path: Path, language: str = "zh", hotwords: Optional[List[str]] = None) -> ASRResult:
        if not self.config.api_key:
            raise ASRError("未配置 STEPFUN_API_KEY。")
        encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        payload = {
            "audio": {
                "data": encoded,
                "input": {
                    "transcription": {
                        "language": language,
                        "model": self.config.model,
                        "enable_itn": True,
                        "disable_vad": False,
                        "hotwords": hotwords or [],
                    },
                    "format": {"type": "mp3"},
                },
            }
        }
        try:
            with requests.post(
                f"{self.config.base_url}/v1/audio/asr/sse",
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                json=payload,
                stream=True,
                timeout=(30, self.timeout),
            ) as response:
                if response.status_code != 200:
                    raise ASRError(f"StepFun ASR 返回 HTTP {response.status_code}：{response.text[:300]}")
                deltas: List[str] = []
                final_text = ""
                usage: Dict[str, Any] = {}
                raw_events: List[Dict[str, Any]] = []
                for line in response.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    raw_events.append(event)
                    event_type = event.get("type")
                    if event_type == "transcript.text.delta":
                        deltas.append(str(event.get("delta") or ""))
                    elif event_type == "transcript.text.done":
                        final_text = str(event.get("text") or "")
                        usage = event.get("usage") or {}
                    elif event_type == "error":
                        raise ASRError(f"StepFun ASR 失败：{event.get('message') or event}")
                text = final_text or "".join(deltas)
                if not text.strip():
                    raise ASRError("StepFun ASR 返回空文本。")
                return ASRResult(text=text.strip(), usage=usage, raw={"events": raw_events})
        except requests.RequestException as exc:
            raise ASRError(f"StepFun ASR 请求失败：{exc}") from exc
