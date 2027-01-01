from seu_crazyweek.exam_points import extract_exam_points, llm_points, render_exam_points, rule_points
from seu_crazyweek.models import Transcript, TranscriptSegment


def transcript():
    return Transcript(
        course_id=1,
        lesson_title="第一课",
        source="official_subtitle",
        segments=[
            TranscriptSegment(0, 5000, "今天先介绍基本概念。"),
            TranscriptSegment(5000, 12000, "大家注意，这个公式期末一定考，必须掌握。"),
            TranscriptSegment(12000, 18000, "作业里面还有一道计算题。"),
        ],
    )


def test_rule_points_require_cues_and_keep_quotes():
    points = rule_points(transcript())
    assert len(points) == 2
    assert any("期末一定考" in point.quote for point in points)
    assert all(point.start_ms >= 0 for point in points)


def test_render_contains_timestamp_and_quote():
    points = rule_points(transcript())
    output = render_exam_points(points, transcript())
    assert "00:05" in output
    assert "老师原话" in output


class FakeModel:
    configured = True

    def __init__(self, payload):
        self.payload = payload

    def complete_json(self, prompt):
        return self.payload


def test_llm_points_drop_quotes_not_in_transcript():
    payload = {
        "points": [
            {"title": "有效考点", "quote": "这个公式期末一定考", "importance": "high"},
            {"title": "编造考点", "quote": "老师说明天考试", "importance": "high"},
        ]
    }
    points, rejected = llm_points(transcript(), FakeModel(payload))
    assert len(points) == 1
    assert rejected == 1
    assert points[0].quote == "这个公式期末一定考"


def test_extract_without_llm_uses_rules():
    points, stats = extract_exam_points(transcript())
    assert len(points) == 2
    assert stats["llm"] == 0
