from typing import Any

import pytest

from seu_crazyweek.client import CVSClient, parse_subtitle_rows
from seu_crazyweek.errors import ApiError, AuthError


class FakeResponse:
    def __init__(self, payload: Any, status: int = 200):
        self.payload = payload
        self.status_code = status
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self.payload


class FakeHTTP:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None, allow_redirects=None):
        self.calls.append({"method": method, "url": url, "params": params or {}, "json": json, "headers": headers})
        path = url.replace("https://cvs.seu.edu.cn/jy-application-resourcemanage", "")
        response = self.routes[(method, path)]
        if isinstance(response, Exception):
            raise response
        return response


def test_courses_use_expected_endpoint_and_headers():
    http = FakeHTTP(
        {
            ("GET", "/v1/group_subject_vod_list/t-1"): FakeResponse(
                {
                    "data": {
                        "records": [
                            {
                                "teclId": 159915,
                                "subjName": "统一机器人学Ⅰ",
                                "teacNames": ["祝老师"],
                                "acyeBeginYear": 2026,
                                "acyeEndYear": 2027,
                                "acteName": "2",
                            }
                        ],
                        "rowCount": 1,
                    }
                }
            )
        }
    )
    client = CVSClient("C=1", "jwt-value", session=http)
    courses = client.courses(acte_id=37)
    assert courses[0].tecl_id == 159915
    assert courses[0].teacher == "祝老师"
    assert courses[0].term == "2026-2027-2"
    assert http.calls[0]["params"]["acteId"] == 37
    assert http.calls[0]["headers"]["Cookie"] == "C=1"
    assert http.calls[0]["headers"]["jwt-token"] == "jwt-value"


def test_lessons_parse_status_fields():
    http = FakeHTTP(
        {
            ("GET", "/v1/subject_vod_list_new"): FakeResponse(
                {
                    "data": {
                        "records": [
                            {
                                "id": 100,
                                "teclId": 159915,
                                "letiNumber": 3,
                                "courBeginTime": "2026-09-28 10:00:00",
                                "teacNames": ["祝老师"],
                                "clroName": "教一",
                                "vodStatus": 5,
                                "transcriptOptimizeTaskStatus": 3,
                                "courTransferFlag": True,
                            }
                        ],
                        "rowCount": 1,
                    }
                }
            )
        }
    )
    lesson = CVSClient("", "", session=http).lessons(159915)[0]
    assert lesson.id == 100
    assert lesson.title == "第3节"
    assert lesson.video_ready is True
    assert lesson.has_ai_content is True


def test_parse_subtitle_rows():
    segments = parse_subtitle_rows(
        [
            {"bg": 1500, "ed": 2600, "res": "第二句"},
            {"bg": 0, "ed": 1000, "res": "第一句"},
            {"bg": 0, "ed": 0, "res": "无效"},
        ]
    )
    assert [segment.text for segment in segments] == ["第一句", "第二句"]
    assert segments[0].start_ms == 0


def test_official_transcript_falls_back_to_ai_translate():
    http = FakeHTTP(
        {
            ("GET", "/v1/course_vod_subtitle"): FakeResponse({"data": []}),
            ("GET", "/v1/course/ai/translate/100"): FakeResponse(
                {"data": {"afterAssemblyList": [{"bg": 0, "ed": 1200, "res": "官方转写"}]}}
            ),
        }
    )
    transcript = CVSClient("", "", session=http).official_transcript(100)
    assert transcript is not None
    assert transcript.source == "official_ai_translate"
    assert transcript.segments[0].text == "官方转写"


def test_unauthorized_is_auth_error():
    http = FakeHTTP({("GET", "/v1/list/termYear"): FakeResponse({}, status=401)})
    with pytest.raises(AuthError):
        CVSClient("", "", session=http).terms()


def test_http_error_is_api_error():
    http = FakeHTTP({("GET", "/v1/list/termYear"): FakeResponse({}, status=500)})
    with pytest.raises(ApiError):
        CVSClient("", "", session=http).terms()
