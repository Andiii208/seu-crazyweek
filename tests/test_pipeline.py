from pathlib import Path

from seu_crazyweek.config import ProviderConfig, Settings
from seu_crazyweek.models import Lesson, Transcript, TranscriptSegment
from seu_crazyweek.pipeline import process_lesson


class FakeClient:
    def __init__(self, transcript):
        self.transcript = transcript

    def official_transcript(self, course_id):
        return self.transcript


def make_settings(tmp_path: Path) -> Settings:
    empty = ProviderConfig("", "https://example.invalid", "model")
    return Settings(
        stepfun=empty,
        mimo=empty,
        llm_api_key="",
        llm_base_url="",
        llm_model="",
        session_path=tmp_path / "session.json",
        output_dir=tmp_path / "output",
    )


def test_process_lesson_with_official_subtitle(tmp_path: Path):
    lesson = Lesson(id=100, tecl_id=159915, title="第3节", date="2026-09-28", period="3", teacher="祝老师")
    transcript = Transcript(
        course_id=100,
        lesson_title="",
        source="official_subtitle",
        segments=[TranscriptSegment(0, 5000, "这个公式期末一定考，必须掌握。")],
    )
    row = process_lesson(FakeClient(transcript), lesson, make_settings(tmp_path), "stepfun", allow_asr=False)
    assert row["status"] == "completed"
    assert row["source"] == "official_subtitle"
    directory = Path(row["directory"])
    assert (directory / "transcript.json").exists()
    assert (directory / "exam-points.md").exists()
    assert "期末一定考" in (directory / "exam-points.md").read_text(encoding="utf-8")
