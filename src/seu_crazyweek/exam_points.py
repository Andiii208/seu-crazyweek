"""Evidence-bound exam point extraction."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .llm import TextModel
from .models import ExamPoint, Transcript, TranscriptSegment, format_timestamp

HIGH_CUES = (
    "期末",
    "考试",
    "必考",
    "常考",
    "重点",
    "考点",
    "一定要",
    "必须掌握",
    "必须记住",
    "肯定考",
    "一定会考",
    "往年",
    "经常考",
    "容易错",
    "易错",
    "注意",
)
MEDIUM_CUES = (
    "掌握",
    "理解",
    "熟悉",
    "复习",
    "作业",
    "题型",
    "名词解释",
    "简答",
    "论述",
    "计算",
    "证明",
    "公式",
    "定理",
    "结论",
    "体会",
    "了解",
)


@dataclass(frozen=True)
class Sentence:
    text: str
    start_ms: int
    end_ms: int
    segment_index: int


def split_sentences(transcript: Transcript) -> List[Sentence]:
    sentences: List[Sentence] = []
    for index, segment in enumerate(transcript.segments):
        parts = [part.strip() for part in re.split(r"(?<=[。！？!?；;])\s*", segment.text) if part.strip()]
        for part in parts:
            sentences.append(Sentence(part, segment.start_ms, segment.end_ms, index))
    return sentences


def _dedupe(points: Iterable[ExamPoint]) -> List[ExamPoint]:
    seen = set()
    result = []
    for point in points:
        key = re.sub(r"\W+", "", point.quote)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(point)
    return result


def rule_points(transcript: Transcript) -> List[ExamPoint]:
    sentences = split_sentences(transcript)
    points: List[ExamPoint] = []
    for index, sentence in enumerate(sentences):
        text = sentence.text
        high = sum(cue in text for cue in HIGH_CUES)
        medium = sum(cue in text for cue in MEDIUM_CUES)
        if high == 0 and medium == 0:
            continue
        previous = sentences[index - 1].text if index > 0 else ""
        following = sentences[index + 1].text if index + 1 < len(sentences) else ""
        context = " ".join(part for part in (previous, text, following) if part)
        quote = context if len(context) <= 240 else text
        kind = "题型/要求"
        for cue in ("名词解释", "简答", "论述", "计算", "证明"):
            if cue in text:
                kind = f"{cue}相关"
                break
        importance = "high" if high else "medium"
        reason = "老师明确提到考试、重点或掌握要求" if high else "老师提到需要理解或复习的内容"
        points.append(
            ExamPoint(
                title=_title(text),
                quote=quote,
                start_ms=sentence.start_ms,
                end_ms=sentence.end_ms,
                kind=kind,
                importance=importance,
                reason=reason,
                origin="rule",
            )
        )
    return _dedupe(points)


def _title(text: str) -> str:
    cleaned = re.sub(r"^(那个|这个|大家|注意|就是说|然后|所以|因此)+[,，]?", "", text.strip())
    cleaned = cleaned.strip("。！？!?；;")
    return cleaned[:42] + ("…" if len(cleaned) > 42 else "")


def _normalize_quote(text: str) -> str:
    return re.sub(r"\s+", "", text).strip()


def _find_quote(transcript: Transcript, quote: str) -> Optional[TranscriptSegment]:
    normalized = _normalize_quote(quote)
    if not normalized:
        return None
    for segment in transcript.segments:
        if normalized in _normalize_quote(segment.text):
            return segment
    return None


def llm_points(transcript: Transcript, model: TextModel) -> Tuple[List[ExamPoint], int]:
    indexed = [
        {
            "index": index,
            "start": format_timestamp(segment.start_ms),
            "end": format_timestamp(segment.end_ms),
            "text": segment.text,
        }
        for index, segment in enumerate(transcript.segments)
    ]
    prompt = (
        "下面是一门课程的转写稿。请提取老师明确表达过的期末重要考点。\n"
        "要求：\n"
        "1. 只输出 JSON，不要 Markdown。\n"
        "2. 每条包含 title、quote、segment_index、kind、importance、reason。\n"
        "3. quote 必须是转写稿中某一段的连续原话，不能改写。\n"
        "4. importance 只能是 high、medium、low。\n"
        "5. 没有明确考点信号时返回空 points。\n\n"
        f"转写稿：\n{json.dumps(indexed, ensure_ascii=False)}"
    )
    payload = model.complete_json(prompt)
    rows = payload.get("points")
    if not isinstance(rows, list):
        return [], 0
    points: List[ExamPoint] = []
    rejected = 0
    for row in rows:
        if not isinstance(row, dict):
            rejected += 1
            continue
        quote = str(row.get("quote") or "").strip()
        segment = _find_quote(transcript, quote)
        if segment is None:
            rejected += 1
            continue
        title = str(row.get("title") or "").strip() or _title(quote)
        importance = str(row.get("importance") or "medium")
        if importance not in ("high", "medium", "low"):
            importance = "medium"
        points.append(
            ExamPoint(
                title=title,
                quote=quote,
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                kind=str(row.get("kind") or "考点"),
                importance=importance,
                reason=str(row.get("reason") or "老师原话中明确出现考点信号"),
                origin="llm",
            )
        )
    return _dedupe(points), rejected


def extract_exam_points(
    transcript: Transcript, model: Optional[TextModel] = None
) -> Tuple[List[ExamPoint], Dict[str, int]]:
    rules = rule_points(transcript)
    if model is None or not model.configured:
        return rules, {"rule": len(rules), "llm": 0, "rejected": 0}
    points, rejected = llm_points(transcript, model)
    if not points:
        return rules, {"rule": len(rules), "llm": 0, "rejected": rejected}
    return points, {"rule": len(rules), "llm": len(points), "rejected": rejected}


def render_exam_points(points: Sequence[ExamPoint], transcript: Transcript) -> str:
    order = {"high": 0, "medium": 1, "low": 2}
    points = sorted(points, key=lambda point: (order.get(point.importance, 3), point.start_ms))
    lines = [
        f"# 期末考点 · {transcript.lesson_title or transcript.course_id}",
        "",
        f"转写来源：`{transcript.source}`；共 {len(points)} 条可核验考点。",
        "",
    ]
    if not points:
        lines.append("未在转写稿中发现明确的期末考点信号。")
        return "\n".join(lines) + "\n"
    for index, point in enumerate(points, 1):
        lines.extend(
            [
                f"## {index}. {point.title}",
                "",
                f"- 时间：{format_timestamp(point.start_ms)}–{format_timestamp(point.end_ms)}",
                f"- 类型：{point.kind}",
                f"- 重要程度：{point.importance}",
                f"- 判断依据：{point.reason}",
                f"- 老师原话：“{point.quote}”",
                "",
            ]
        )
    return "\n".join(lines)
