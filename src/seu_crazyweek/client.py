"""CVS API client and official transcript parsing."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests

from .errors import ApiError, AuthError
from .models import Course, Lesson, Transcript, TranscriptSegment

API_BASE = "https://cvs.seu.edu.cn/jy-application-resourcemanage"


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(str(item) for item in value if item is not None)
    return str(value)


def _int(value: Any) -> Optional[int]:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("data", "result"):
        level = payload.get(key)
        if isinstance(level, list):
            return [item for item in level if isinstance(item, dict)]
        if isinstance(level, dict):
            for inner_key in ("records", "list", "rows"):
                rows = level.get(inner_key)
                if isinstance(rows, list):
                    return [item for item in rows if isinstance(item, dict)]
    return []


def _total(payload: Any) -> Optional[int]:
    if not isinstance(payload, dict):
        return None
    for key in ("data", "result"):
        level = payload.get(key)
        if isinstance(level, dict):
            for inner_key in ("rowCount", "total", "totalCount"):
                value = _int(level.get(inner_key))
                if value is not None:
                    return value
    return None


class CVSClient:
    def __init__(self, cookie: str, jwt: str = "", timeout: float = 30.0, session: Optional[requests.Session] = None):
        self.cookie = cookie
        self.jwt = jwt
        self.timeout = timeout
        self.http = session or requests.Session()

    def _headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/json, text/plain, */*"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if self.jwt:
            headers["jwt-token"] = self.jwt
        return headers

    def request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None, json_body: Any = None) -> Any:
        try:
            response = self.http.request(
                method,
                f"{API_BASE}{path}",
                params=params,
                json=json_body,
                headers=self._headers(),
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ApiError(f"CVS 请求失败：{exc}") from exc
        if response.status_code in (301, 302, 303, 307, 308):
            raise AuthError("CVS 会话已过期，请重新登录。")
        if response.status_code == 401:
            raise AuthError("CVS 会话已过期，请重新登录。")
        if response.status_code != 200:
            raise ApiError(f"CVS 接口返回 HTTP {response.status_code}：{path}")
        try:
            return response.json()
        except ValueError as exc:
            raise ApiError(f"CVS 接口未返回 JSON：{path}") from exc

    def all_records(
        self, path: str, params: Optional[Dict[str, Any]] = None, page_size: int = 100
    ) -> List[Dict[str, Any]]:
        query = dict(params or {})
        query.update({"page.pageIndex": 1, "page.pageSize": page_size})
        rows: List[Dict[str, Any]] = []
        seen_pages = set()
        for _ in range(1000):
            payload = self.request("GET", path, query)
            page = _records(payload)
            fingerprint = repr(page)
            if page and fingerprint in seen_pages:
                raise ApiError(f"CVS 分页重复，已停止：{path}")
            seen_pages.add(fingerprint)
            rows.extend(page)
            total = _total(payload)
            if total is not None:
                if len(rows) >= total:
                    return rows
                if not page:
                    raise ApiError(f"CVS 分页提前结束：{path}")
            elif len(page) < page_size:
                return rows
            query["page.pageIndex"] += 1
        raise ApiError(f"CVS 分页超过 1000 页，已停止：{path}")

    def terms(self) -> List[Dict[str, Any]]:
        payload = self.request("GET", "/v1/list/termYear")
        if not isinstance(payload, list):
            raise ApiError("学期接口返回格式异常。")
        return [item for item in payload if isinstance(item, dict)]

    def courses(self, acte_id: Optional[int] = None, query: str = "") -> List[Course]:
        params: Dict[str, Any] = {
            "page.orders[0].asc": "false",
            "page.orders[0].field": "updateTime",
        }
        if acte_id is not None:
            params["acteId"] = acte_id
        path = "/v1/group_subject_vod_list/t-1"
        if query:
            path = "/v1/union/vod_live_new"
            params.update({"unionName": query, "courStatus": 1})
        rows = self.all_records(path, params)
        courses: List[Course] = []
        for row in rows:
            tecl_id = _int(row.get("teclId"))
            name = _text(row.get("subjName") or row.get("courName") or row.get("title"))
            if tecl_id is None or not name:
                continue
            begin = row.get("acyeBeginYear")
            end = row.get("acyeEndYear")
            term_number = _text(row.get("acteName"))
            term = (
                f"{begin}-{end}-{term_number}" if begin is not None and end is not None else _text(row.get("acteName"))
            )
            courses.append(
                Course(
                    tecl_id=tecl_id,
                    name=name,
                    teacher=_text(row.get("teacNames") or row.get("teacher") or row.get("tecName")),
                    term=term,
                    lesson_count=_int(row.get("vodCourseNum") or row.get("courTimes")),
                    raw=row,
                )
            )
        return courses

    def lessons(self, tecl_id: int) -> List[Lesson]:
        rows = self.all_records(
            "/v1/subject_vod_list_new",
            {
                "teclIds": str(tecl_id),
                "page.orders[0].asc": "false",
                "page.orders[0].field": "courBeginTime",
                "schoolOpenStatusFlag": "false",
            },
        )
        lessons: List[Lesson] = []
        for row in rows:
            lesson_id = _int(row.get("id"))
            if lesson_id is None:
                continue
            stamp = _text(row.get("courBeginTime"))
            period = _text(row.get("letiNumber"))
            lessons.append(
                Lesson(
                    id=lesson_id,
                    tecl_id=tecl_id,
                    title=f"第{period}节" if period else _text(row.get("courName") or row.get("title")),
                    date=stamp[:10],
                    period=period,
                    teacher=_text(row.get("teacNames")),
                    classroom=_text(row.get("clroName")),
                    vod_status=_int(row.get("vodStatus")),
                    subtitle_status=_int(row.get("transcriptOptimizeTaskStatus")),
                    has_ai_content=bool(row.get("courTransferFlag")),
                    raw=row,
                )
            )
        lessons.sort(key=lambda lesson: (lesson.date, lesson.period, lesson.id))
        return lessons

    def play(self, course_id: int) -> Dict[str, Any]:
        payload = self.request("GET", "/v1/course_vod_urls_new", {"courseId": str(course_id)})
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            raise ApiError(f"课次 {course_id} 没有可用播放信息。")
        return data

    def official_transcript(self, course_id: int) -> Optional[Transcript]:
        try:
            payload = self.request("GET", "/v1/course_vod_subtitle", {"courseId": str(course_id)})
        except AuthError:
            raise
        except ApiError:
            payload = {}
        data = payload.get("data") if isinstance(payload, dict) else None
        segments = parse_subtitle_rows(data)
        if segments:
            return Transcript(course_id, "", "official_subtitle", segments)

        payload = self.request("GET", f"/v1/course/ai/translate/{course_id}", {"useOriginal": "false"})
        data = payload.get("data") if isinstance(payload, dict) else None
        rows = data.get("afterAssemblyList") if isinstance(data, dict) else None
        segments = parse_subtitle_rows(rows)
        if segments:
            return Transcript(course_id, "", "official_ai_translate", segments)
        return None

    def ai_flags(self, course_id: int) -> Dict[str, Any]:
        payload = self.request("POST", "/v1/course/ai/getAiFunctionShow", json_body={"courseId": course_id})
        data = payload.get("data") if isinstance(payload, dict) else None
        return data if isinstance(data, dict) else {}


def parse_subtitle_rows(rows: Any) -> List[TranscriptSegment]:
    if not isinstance(rows, list):
        return []
    segments: List[TranscriptSegment] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        text = str(row.get("res") or row.get("text") or "").strip()
        start = _int(row.get("bg") if row.get("bg") is not None else row.get("start_time"))
        end = _int(row.get("ed") if row.get("ed") is not None else row.get("end_time"))
        if not text or start is None or end is None or end <= start:
            continue
        segments.append(TranscriptSegment(start_ms=start, end_ms=end, text=text))
    segments.sort(key=lambda segment: segment.start_ms)
    return segments
