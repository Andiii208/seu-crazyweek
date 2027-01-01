import base64
from pathlib import Path

from seu_crazyweek.config import ProviderConfig
from seu_crazyweek.providers.mimo import MiMoProvider
from seu_crazyweek.providers.stepfun import StepFunProvider


class FakeResponse:
    status_code = 200
    headers = {"content-type": "text/event-stream"}

    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self, decode_unicode=False):
        return iter(self.lines)

    def json(self):
        return {"choices": [{"message": {"content": "MiMo 转写文本"}}], "usage": {"total_tokens": 10}}


def test_stepfun_sse_payload_and_result(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    captured = {}

    def fake_post(url, headers, json, stream, timeout):
        captured.update({"url": url, "headers": headers, "json": json})
        return FakeResponse(
            [
                'data: {"type":"transcript.text.delta","delta":"StepFun "}',
                'data: {"type":"transcript.text.delta","delta":"转写文本"}',
                'data: {"type":"transcript.text.done","text":"StepFun 转写文本","usage":{"total_tokens":20}}',
            ]
        )

    monkeypatch.setattr("seu_crazyweek.providers.stepfun.requests.post", fake_post)
    provider = StepFunProvider(ProviderConfig("key", "https://api.stepfun.ai", "stepaudio-3-asr-max"))
    result = provider.transcribe(audio, hotwords=["机器人"])
    assert result.text == "StepFun 转写文本"
    assert captured["url"].endswith("/v1/audio/asr/sse")
    assert captured["json"]["audio"]["input"]["transcription"]["hotwords"] == ["机器人"]
    assert base64.b64encode(b"audio").decode() in captured["json"]["audio"]["data"]


def test_mimo_chat_payload_and_result(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json})
        return FakeResponse([])

    monkeypatch.setattr("seu_crazyweek.providers.mimo.requests.post", fake_post)
    provider = MiMoProvider(ProviderConfig("key", "https://api.xiaomimimo.com/v1", "mimo-v2.5-asr"))
    result = provider.transcribe(audio)
    assert result.text == "MiMo 转写文本"
    assert captured["url"].endswith("/chat/completions")
    assert captured["json"]["model"] == "mimo-v2.5-asr"
    assert captured["json"]["messages"][0]["content"][0]["type"] == "input_audio"
