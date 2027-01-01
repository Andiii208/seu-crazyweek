"""Xiaomi MiMo chat-completions ASR provider."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import List, Optional

import requests

from ..asr import ASRProvider, ASRResult
from ..config import ProviderConfig
from ..errors import ASRError


class MiMoProvider(ASRProvider):
    name = "mimo"
    max_chunk_ms = 20 * 60 * 1000

    def __init__(self, config: ProviderConfig, timeout: int = 900):
        self.config = config
        self.timeout = timeout

    def transcribe(self, audio_path: Path, language: str = "zh", hotwords: Optional[List[str]] = None) -> ASRResult:
        if not self.config.api_key:
            raise ASRError("未配置 MIMO_API_KEY。")
        encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        payload = {
            "model": self.config.model,
            "stream": False,
            "asr_options": {"language": language},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {"data": f"data:audio/mpeg;base64,{encoded}", "format": "mp3"},
                        }
                    ],
                }
            ],
        }
        if hotwords:
            payload["messages"][0]["content"].append({"type": "text", "text": "课程术语：" + "、".join(hotwords)})
        try:
            response = requests.post(
                f"{self.config.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=(30, self.timeout),
            )
            if response.status_code != 200:
                raise ASRError(f"MiMo ASR 返回 HTTP {response.status_code}：{response.text[:300]}")
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if isinstance(content, list):
                text = "".join(str(item.get("text") or "") for item in content if isinstance(item, dict))
            else:
                text = str(content or "")
            if not text.strip():
                raise ASRError("MiMo ASR 返回空文本。")
            return ASRResult(text=text.strip(), usage=body.get("usage") or {}, raw=body)
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ASRError(f"MiMo ASR 请求失败：{exc}") from exc
