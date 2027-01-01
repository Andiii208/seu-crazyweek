"""Chunk planning, resumable cloud ASR, and transcript assembly."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .asr import ASRProvider
from .errors import ASRError
from .media import AudioChunk, cleanup, mimo_max_chunk_ms, probe_duration_ms, split_audio
from .models import Transcript, TranscriptSegment


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def transcribe_audio(
    audio_path: Path,
    provider: ASRProvider,
    course_id: int,
    lesson_title: str,
    work_dir: Path,
    hotwords: Optional[List[str]] = None,
    keep_chunks: bool = False,
) -> Transcript:
    work_dir.mkdir(parents=True, exist_ok=True)
    chunk_dir = work_dir / "chunks"
    duration_ms = probe_duration_ms(audio_path)
    max_chunk_ms = provider.max_chunk_ms
    if provider.name == "mimo":
        max_chunk_ms = min(max_chunk_ms, mimo_max_chunk_ms(audio_path))

    if duration_ms <= max_chunk_ms:
        chunks = [AudioChunk(index=0, start_ms=0, end_ms=duration_ms, path=audio_path)]
    else:
        chunks = split_audio(audio_path, chunk_dir, max_chunk_ms)

    segments: List[TranscriptSegment] = []
    usage_rows: List[Dict[str, object]] = []
    try:
        for chunk in chunks:
            result_path = work_dir / f"chunk-{chunk.index:04d}.json"
            if result_path.exists():
                try:
                    saved = json.loads(result_path.read_text(encoding="utf-8"))
                    text = str(saved.get("text") or "")
                    usage = saved.get("usage") or {}
                except (OSError, json.JSONDecodeError):
                    text = ""
                    usage = {}
            else:
                text = ""
                usage = {}
            if not text.strip():
                result = provider.transcribe(chunk.path, language="zh", hotwords=hotwords)
                text = result.text
                usage = result.usage
                _write_json(
                    result_path, {"text": text, "usage": usage, "start_ms": chunk.start_ms, "end_ms": chunk.end_ms}
                )
            if text.strip():
                segments.append(
                    TranscriptSegment(
                        start_ms=chunk.start_ms,
                        end_ms=chunk.end_ms,
                        text=text.strip(),
                        source=f"asr:{provider.name}",
                    )
                )
            usage_rows.append(
                {"chunk": chunk.index, "start_ms": chunk.start_ms, "end_ms": chunk.end_ms, "usage": usage}
            )
        if not segments:
            raise ASRError("ASR 没有产生任何有效文本。")
        _write_json(
            work_dir / "asr-usage.json", {"provider": provider.name, "duration_ms": duration_ms, "chunks": usage_rows}
        )
        return Transcript(
            course_id=course_id,
            lesson_title=lesson_title,
            source=f"asr:{provider.name}",
            segments=segments,
        )
    finally:
        if not keep_chunks:
            cleanup(chunk.path for chunk in chunks if chunk.path != audio_path)
