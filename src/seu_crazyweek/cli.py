"""Interactive command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .auth import ensure_session
from .client import CVSClient
from .config import Settings
from .dotenv import load_dotenv
from .errors import KitError
from .exam_points import extract_exam_points
from .llm import TextModel
from .models import Lesson, Transcript, TranscriptSegment
from .output import save_exam_points, write_course_summary
from .pipeline import process_lesson

console = Console()


def _client(settings: Settings) -> CVSClient:
    session = ensure_session(settings)
    return CVSClient(session.get("cookies", ""), session.get("jwt", ""))


def _choose(label: str, options: Sequence[str]) -> int:
    console.print(f"\n[bold]{label}[/bold]")
    for index, option in enumerate(options, 1):
        console.print(f"  [cyan]{index}[/cyan]. {option}")
    while True:
        raw = Prompt.ask("请输入编号", default="1").strip()
        try:
            index = int(raw)
        except ValueError:
            console.print("[red]请输入数字编号。[/red]")
            continue
        if 1 <= index <= len(options):
            return index - 1
        console.print(f"[red]编号必须在 1–{len(options)} 之间。[/red]")


def _term_label(term: Dict[str, Any]) -> str:
    year = term.get("acyeCode") or ""
    number = term.get("acteTerm") or ""
    current = "（当前）" if term.get("currentTerm") is True else ""
    return f"{year} 第{number}学期 {current}".strip()


def _show_courses(courses: Sequence[Any]) -> None:
    table = Table(title="课程")
    table.add_column("#", justify="right")
    table.add_column("课程")
    table.add_column("老师")
    table.add_column("学期")
    table.add_column("teclId")
    for index, course in enumerate(courses, 1):
        table.add_row(str(index), course.name, course.teacher, course.term, str(course.tecl_id))
    console.print(table)


def _show_lessons(lessons: Sequence[Lesson]) -> None:
    table = Table(title="课次")
    table.add_column("#", justify="right")
    table.add_column("日期")
    table.add_column("节次")
    table.add_column("老师")
    table.add_column("字幕状态")
    table.add_column("视频状态")
    table.add_column("courseId")
    for index, lesson in enumerate(lessons, 1):
        if lesson.subtitle_status in (3, 6) or lesson.subtitle_status is None:
            subtitle = "可用/未知"
        elif lesson.subtitle_status in (0, 1):
            subtitle = "转写中"
        elif lesson.subtitle_status == 4:
            subtitle = "转写失败"
        else:
            subtitle = str(lesson.subtitle_status)
        video = "可用" if lesson.video_ready else f"状态 {lesson.vod_status}"
        table.add_row(str(index), lesson.date, lesson.period, lesson.teacher, subtitle, video, str(lesson.id))
    console.print(table)


def _filter_lessons(lessons: Sequence[Lesson]) -> List[Lesson]:
    options = ["单节课", "指定周次", "指定日期", "全部有可用视频的课次", "全部课次（跳过暂不可用的）"]
    choice = _choose("处理哪些课次？", options)
    if choice == 0:
        index = _choose("选择课次", [f"{lesson.date} 第{lesson.period}节 · {lesson.teacher}" for lesson in lessons])
        return [lessons[index]]
    if choice == 1:
        raw = Prompt.ask("输入周次，逗号分隔，例如 6,7,8").strip()
        weeks = {item.strip() for item in raw.replace("，", ",").split(",") if item.strip()}
        selected = [
            lesson for lesson in lessons if str(lesson.raw.get("weekNo") or lesson.raw.get("weekNumber") or "") in weeks
        ]
        if not selected:
            raise KitError("没有找到匹配周次的课次。")
        return selected
    if choice == 2:
        date = Prompt.ask("输入日期，格式 YYYY-MM-DD").strip()
        selected = [lesson for lesson in lessons if lesson.date == date]
        if not selected:
            raise KitError("该日期没有课次。")
        return selected
    if choice == 3:
        return [lesson for lesson in lessons if lesson.video_ready]
    return [lesson for lesson in lessons if lesson.video_ready]


def _provider_choice(settings: Settings) -> str:
    options = []
    if settings.stepfun.api_key:
        options.append("stepfun")
    if settings.mimo.api_key:
        options.append("mimo")
    if not options:
        raise KitError("未配置 STEPFUN_API_KEY 或 MIMO_API_KEY，无法调用云 ASR。")
    if len(options) == 1:
        return options[0]
    return options[
        _choose(
            "选择 ASR 服务",
            [
                "StepFun（推荐，30 分钟内整段提交）" if item == "stepfun" else "MiMo（按文件大小切片）"
                for item in options
            ],
        )
    ]


def _hotwords() -> List[str]:
    raw = Prompt.ask("课程术语/老师姓名/易错词（逗号分隔，可直接回车）", default="").strip()
    return [item.strip() for item in raw.replace("，", ",").split(",") if item.strip()]


def _load_transcript(path: Path) -> Transcript:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return Transcript(
        course_id=int(payload["courseId"]),
        lesson_title=str(payload.get("lessonTitle") or ""),
        source=str(payload.get("source") or ""),
        segments=[TranscriptSegment(**segment) for segment in payload.get("segments", [])],
    )


def wizard(settings: Settings) -> int:
    console.print("[bold green]SEU CrazyWeek[/bold green] · 官方字幕 / 云 ASR / 期末考点")
    client = _client(settings)
    terms = client.terms()
    term_options = ["当前学期（不过滤）", "全部学期（不过滤）"] + [_term_label(term) for term in terms]
    term_choice = _choose("选择学期范围", term_options)
    acte_id = None
    if term_choice >= 2:
        acte_id = int(terms[term_choice - 2]["id"])

    keyword = Prompt.ask("课程名或关键词（回车列出当前学期课程）", default="").strip()
    teacher = Prompt.ask("老师姓名过滤（可直接回车）", default="").strip()
    courses = client.courses(acte_id=acte_id, query=keyword)
    if teacher:
        courses = [course for course in courses if teacher in course.teacher]
    if not courses:
        raise KitError("没有找到匹配课程，请换个关键词或老师。")
    _show_courses(courses)
    course = courses[_choose("选择课程", [f"{course.name} · {course.teacher} · {course.term}" for course in courses])]

    lessons = client.lessons(course.tecl_id)
    if not lessons:
        raise KitError("这门课没有可读取的课次。")
    _show_lessons(lessons)
    selected = _filter_lessons(lessons)
    console.print(f"\n已选择 [bold]{len(selected)}[/bold] 节课。")

    allow_asr = Confirm.ask("若某节课没有官方字幕，是否允许下载音轨并调用付费云 ASR？", default=False)
    provider = _provider_choice(settings) if allow_asr else "stepfun"
    keep_audio = Confirm.ask("转写完成后是否保留本地音频？", default=False) if allow_asr else False
    hotwords = _hotwords() if allow_asr else []

    rows: List[dict] = []
    for lesson in selected:
        console.print(f"\n[bold]处理 {lesson.date} 第{lesson.period}节…[/bold]")
        try:
            row = process_lesson(
                client,
                lesson,
                settings,
                provider_name=provider,
                allow_asr=allow_asr,
                keep_audio=keep_audio,
                hotwords=hotwords,
                use_llm=False,
            )
            rows.append(row)
            console.print(f"[green]完成[/green] · {row['source']} · {row['points']} 条规则考点")
        except KitError as exc:
            rows.append(
                {
                    "lesson": f"{lesson.date} 第{lesson.period}节",
                    "lesson_id": lesson.id,
                    "source": "-",
                    "duration_ms": 0,
                    "points": 0,
                    "status": f"失败：{exc}",
                }
            )
            console.print(f"[red]失败[/red] · {exc}")

    text_model = TextModel(settings)
    if text_model.configured and Confirm.ask(
        "是否调用 LLM 进一步整理考点？会把转写文字发送到配置的文本模型。", default=False
    ):
        for row in rows:
            if row["status"] != "completed":
                continue
            directory = Path(row["directory"])
            transcript = _load_transcript(directory / "transcript.json")
            points, stats = extract_exam_points(transcript, text_model)
            save_exam_points(directory, transcript, points)
            row["points"] = len(points)
            row["stats"] = stats
            console.print(f"LLM 考点整理：{directory.name} · {len(points)} 条 · 丢弃 {stats['rejected']} 条无效引用")

    summary = write_course_summary(settings.output_dir, course.name, rows)
    console.print(f"\n[bold green]处理完成。[/bold green] 汇总：{summary}")
    return 0


def command_auth(settings: Settings, browser: str) -> int:
    from .auth import login_with_browser

    session = login_with_browser(settings, browser=browser)
    console.print("[green]登录成功，会话已保存到本机。[/green]")
    return 0 if session else 1


def command_courses(settings: Settings, term: Optional[int], query: str) -> int:
    courses = _client(settings).courses(acte_id=term, query=query)
    if not courses:
        console.print("[yellow]没有找到课程。[/yellow]")
        return 1
    _show_courses(courses)
    return 0


def command_lessons(settings: Settings, tecl_id: int) -> int:
    lessons = _client(settings).lessons(tecl_id)
    if not lessons:
        console.print("[yellow]没有找到课次。[/yellow]")
        return 1
    _show_lessons(lessons)
    return 0


def command_run(
    settings: Settings,
    tecl_id: int,
    course_id: int,
    provider: str,
    allow_asr: bool,
    keep_audio: bool,
    use_llm: bool,
    hotwords: List[str],
) -> int:
    client = _client(settings)
    lesson = next((item for item in client.lessons(tecl_id) if item.id == course_id), None)
    if lesson is None:
        raise KitError("指定课程中找不到该 courseId。")
    row = process_lesson(client, lesson, settings, provider, allow_asr, keep_audio, hotwords, use_llm)
    console.print(json.dumps(row, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="seu-crazyweek", description="SEU CVS subtitles, cloud ASR, and exam points")
    subparsers = parser.add_subparsers(dest="command")
    auth_parser = subparsers.add_parser("auth", help="登录 CVS")
    auth_parser.add_argument("--browser", default="auto")
    courses_parser = subparsers.add_parser("courses", help="搜索课程")
    courses_parser.add_argument("--term", type=int)
    courses_parser.add_argument("--query", default="")
    lessons_parser = subparsers.add_parser("lessons", help="列出课次")
    lessons_parser.add_argument("tecl_id", type=int)
    run_parser = subparsers.add_parser("run", help="处理单节课")
    run_parser.add_argument("--tecl-id", type=int, required=True)
    run_parser.add_argument("course_id", type=int)
    run_parser.add_argument("--asr", choices=["stepfun", "mimo"], default="stepfun")
    run_parser.add_argument("--allow-asr", action="store_true")
    run_parser.add_argument("--keep-audio", action="store_true")
    run_parser.add_argument("--llm", action="store_true")
    run_parser.add_argument("--hotwords", default="")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    load_dotenv()
    settings = Settings.load()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "auth":
            return command_auth(settings, args.browser)
        if args.command == "courses":
            return command_courses(settings, args.term, args.query)
        if args.command == "lessons":
            return command_lessons(settings, args.tecl_id)
        if args.command == "run":
            hotwords = [item.strip() for item in args.hotwords.replace("，", ",").split(",") if item.strip()]
            return command_run(
                settings, args.tecl_id, args.course_id, args.asr, args.allow_asr, args.keep_audio, args.llm, hotwords
            )
        return wizard(settings)
    except (KitError, KeyboardInterrupt) as exc:
        console.print(f"[red]{exc or '已取消'}[/red]")
        return 1


if __name__ == "__main__":
    sys.exit(main())
