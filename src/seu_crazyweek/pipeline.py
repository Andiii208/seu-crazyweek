"""Per-lesson processing pipeline."""

from __future__ import annotations

from typing import List, Optional

from .client import CVSClient
from .config import Settings
from .errors import ApiError, AuthError, KitError
from .exam_points import extract_exam_points
from .llm import TextModel
from .media import cleanup, extract_audio
from .models import Lesson, Transcript
from .output import lesson_directory, save_exam_points, save_lesson, save_transcript
from .providers.factory import get_provider
from .transcribe import transcribe_audio


def process_lesson(
    client: CVSClient,
    lesson: Lesson,
    settings: Settings,
    provider_name: str,
    allow_asr: bool,
    keep_audio: bool = False,
    hotwords: Optional[List[str]] = None,
    use_llm: bool = False,
) -> dict:
    directory = lesson_directory(settings.output_dir, lesson)
    directory.mkdir(parents=True, exist_ok=True)
    save_lesson(directory, lesson)
    transcript: Optional[Transcript] = None
    try:
        transcript = client.official_transcript(lesson.id)
    except AuthError:
        raise
    except ApiError:
        transcript = None
    if transcript is not None:
        transcript.lesson_title = lesson.title
        save_transcript(directory, transcript)
    else:
        if not allow_asr:
            raise KitError("该课次没有官方字幕，且用户未同意调用 ASR。")
        play = client.play(lesson.id)
        views = play.get("courseVodViewList") or []
        urls = [str(view.get("url")) for view in views if isinstance(view, dict) and view.get("url")]
        audio_path = directory / "audio.mp3"
        extract_audio(urls, audio_path)
        try:
            provider = get_provider(provider_name, settings)
            transcript = transcribe_audio(
                audio_path,
                provider,
                lesson.id,
                lesson.title,
                directory / "asr",
                hotwords=hotwords,
                keep_chunks=keep_audio,
            )
            save_transcript(directory, transcript)
        finally:
            if not keep_audio:
                cleanup([audio_path])

    model = TextModel(settings) if use_llm else None
    points, stats = extract_exam_points(transcript, model)
    save_exam_points(directory, transcript, points)
    return {
        "lesson": f"{lesson.date} 第{lesson.period}节",
        "lesson_id": lesson.id,
        "source": transcript.source,
        "duration_ms": transcript.duration_ms,
        "points": len(points),
        "status": "completed",
        "directory": str(directory),
        "stats": stats,
    }
