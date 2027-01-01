"""Minimal OpenAI-compatible text client for evidence-bound exam extraction."""

from __future__ import annotations

import json
from typing import Any, Dict

import requests

from .config import Settings
from .errors import ApiError


class TextModel:
    def __init__(self, settings: Settings, timeout: int = 180):
        self.settings = settings
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.settings.llm_api_key and self.settings.llm_base_url and self.settings.llm_model)

    def complete_json(self, prompt: str) -> Dict[str, Any]:
        if not self.configured:
            raise ApiError("LLM 未配置。请设置 LLM_API_KEY、LLM_BASE_URL 和 LLM_MODEL。")
        try:
            response = requests.post(
                f"{self.settings.llm_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.settings.llm_model,
                    "temperature": 0.1,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "你是课程复习整理助手。只根据用户提供的转写稿提取期末考点，"
                                "禁止补充原文没有的信息。每条考点必须引用老师原话。"
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=(30, self.timeout),
            )
            if response.status_code != 200:
                raise ApiError(f"LLM 返回 HTTP {response.status_code}：{response.text[:300]}")
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(str(item.get("text") or "") for item in content if isinstance(item, dict))
            return parse_json_object(str(content))
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ApiError(f"LLM 请求失败：{exc}") from exc


def parse_json_object(content: str) -> Dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ApiError("LLM 未返回 JSON 对象。")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ApiError("LLM 返回的 JSON 无法解析。") from exc
    if not isinstance(value, dict):
        raise ApiError("LLM 返回的 JSON 不是对象。")
    return value
