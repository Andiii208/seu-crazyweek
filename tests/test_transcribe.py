from pathlib import Path

from seu_crazyweek.transcribe import transcribe_audio


class FakeProvider:
    name = "stepfun"
    max_chunk_ms = 30 * 60 * 1000

    def __init__(self):
        self.calls = 0

    def transcribe(self, audio_path, language="zh", hotwords=None):
        self.calls += 1
        from seu_crazyweek.asr import ASRResult

        return ASRResult(text=f"第{self.calls}段文字", usage={}, raw={})


def test_transcribe_single_chunk_and_resume(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    monkeypatch.setattr("seu_crazyweek.transcribe.probe_duration_ms", lambda path: 10 * 60 * 1000)
    provider = FakeProvider()
    first = transcribe_audio(audio, provider, 1, "第一课", tmp_path / "asr")
    assert first.source == "asr:stepfun"
    assert first.segments[0].start_ms == 0
    assert provider.calls == 1

    second = transcribe_audio(audio, provider, 1, "第一课", tmp_path / "asr")
    assert second.segments[0].text == first.segments[0].text
    assert provider.calls == 1


def test_transcribe_splits_long_audio(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    monkeypatch.setattr("seu_crazyweek.transcribe.probe_duration_ms", lambda path: 65 * 60 * 1000)

    def fake_split(path, output_dir, max_chunk_ms):
        output_dir.mkdir(parents=True, exist_ok=True)
        chunks = []
        for index, (start, end) in enumerate([(0, 30 * 60 * 1000), (30 * 60 * 1000, 65 * 60 * 1000)]):
            chunk_path = output_dir / f"chunk-{index:04d}.mp3"
            chunk_path.write_bytes(b"audio")
            from seu_crazyweek.media import AudioChunk

            chunks.append(AudioChunk(index, start, end, chunk_path))
        return chunks

    monkeypatch.setattr("seu_crazyweek.transcribe.split_audio", fake_split)
    provider = FakeProvider()
    result = transcribe_audio(audio, provider, 1, "第一课", tmp_path / "asr")
    assert len(result.segments) == 2
    assert result.segments[1].start_ms == 30 * 60 * 1000
    assert provider.calls == 2
