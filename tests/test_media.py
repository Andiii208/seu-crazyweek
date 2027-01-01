from pathlib import Path

from seu_crazyweek.media import choose_boundaries, mimo_max_chunk_ms


def test_choose_boundaries_keeps_short_audio_whole():
    assert choose_boundaries(10 * 60 * 1000, 30 * 60 * 1000) == [10 * 60 * 1000]


def test_choose_boundaries_splits_long_audio_without_silence_data():
    boundaries = choose_boundaries(75 * 60 * 1000, 30 * 60 * 1000)
    assert boundaries == [30 * 60 * 1000, 60 * 60 * 1000, 75 * 60 * 1000]


def test_choose_boundaries_prefers_nearby_silence(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"x" * 1000)
    monkeypatch.setattr("seu_crazyweek.media.probe_duration_ms", lambda path: 65 * 60 * 1000)
    monkeypatch.setattr("seu_crazyweek.media.silence_points_ms", lambda path: [28 * 60 * 1000, 31 * 60 * 1000])
    boundaries = choose_boundaries(65 * 60 * 1000, 30 * 60 * 1000, audio)
    assert boundaries[0] == 31 * 60 * 1000


def test_mimo_chunk_size_is_bounded(tmp_path: Path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"x" * 1024)
    monkeypatch.setattr("seu_crazyweek.media.probe_duration_ms", lambda path: 60 * 60 * 1000)
    assert 60 * 1000 <= mimo_max_chunk_ms(audio) <= 20 * 60 * 1000
