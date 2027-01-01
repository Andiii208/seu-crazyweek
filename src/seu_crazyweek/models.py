"""Shared data models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Course:
    tecl_id: int
    name: str
    teacher: str = ""
    term: str = ""
    lesson_count: Optional[int] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Lesson:
    id: int
    tecl_id: int
    title: str
    date: str
    period: str
    teacher: str = ""
    classroom: str = ""
    vod_status: Optional[int] = None
    subtitle_status: Optional[int] = None
    has_ai_content: bool = False
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def video_ready(self) -> bool:
        return self.vod_status in (5, 6) or self.vod_status is None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptSegment:
    start_ms: int
    end_ms: int
    text: str
    source: str = "official"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Transcript:
    course_id: int
    lesson_title: str
    source: str
    segments: List[TranscriptSegment]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "courseId": self.course_id,
            "lessonTitle": self.lesson_title,
            "source": self.source,
            "segments": [segment.to_dict() for segment in self.segments],
        }

    @property
    def duration_ms(self) -> int:
        return max((segment.end_ms for segment in self.segments), default=0)

    def plain_text(self) -> str:
        return "\n".join(f"[{format_timestamp(segment.start_ms)}] {segment.text}" for segment in self.segments)


@dataclass
class ExamPoint:
    title: str
    quote: str
    start_ms: int
    end_ms: int
    kind: str = "考点"
    importance: str = "medium"
    reason: str = ""
    origin: str = "rule"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def format_timestamp(milliseconds: int) -> str:
    seconds = max(0, milliseconds // 1000)
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"
