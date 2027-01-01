"""Filesystem output helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, List

from .exam_points import render_exam_points
from .models import ExamPoint, Lesson, Transcript, format_timestamp


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]+", "-", value).strip()
    return cleaned[:120] or "untitled"


def lesson_directory(output_dir: Path, lesson: Lesson) -> Path:
    return output_dir / safe_name(lesson.title) / safe_name(f"{lesson.date}-第{lesson.period}节-{lesson.id}")


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def save_transcript(directory: Path, transcript: Transcript) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / "transcript.json", transcript.to_dict())
    (directory / "transcript.txt").write_text(transcript.plain_text() + "\n", encoding="utf-8")


def save_lesson(directory: Path, lesson: Lesson) -> None:
    write_json(directory / "lesson.json", lesson.to_dict())


def save_exam_points(directory: Path, transcript: Transcript, points: Iterable[ExamPoint]) -> None:
    point_list = list(points)
    write_json(directory / "exam-points.json", [point.to_dict() for point in point_list])
    (directory / "exam-points.md").write_text(render_exam_points(point_list, transcript), encoding="utf-8")


def write_course_summary(output_dir: Path, course_name: str, rows: List[dict]) -> Path:
    lines = [f"# {course_name} · 处理汇总", "", "| 课次 | 来源 | 时长 | 考点数 | 状态 |", "|---|---|---:|---:|---|"]
    for row in rows:
        lines.append(
            f"| {row['lesson']} | {row['source']} | {format_timestamp(row['duration_ms'])} | "
            f"{row['points']} | {row['status']} |"
        )
    path = output_dir / safe_name(course_name) / "course-summary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
