"""Browser-based CVS login and local session storage."""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import websocket

from .config import Settings
from .errors import AuthError

CVS_ORIGIN = "https://cvs.seu.edu.cn"
CVS_UI = f"{CVS_ORIGIN}/jy-application-resourcemanage-ui/"
JWT_KEY = "jy-application-resourcemanage-ui_STORAGE_KEY_JWT_TOKEN"


class SessionStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> Dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def save(self, data: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


class CDPClient:
    def __init__(self, websocket_url: str, timeout: float = 10.0):
        self.ws = websocket.create_connection(websocket_url, timeout=timeout, origin="http://127.0.0.1")
        self.next_id = 0

    def close(self) -> None:
        self.ws.close()

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self.next_id += 1
        request_id = self.next_id
        self.ws.send(json.dumps({"id": request_id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise AuthError(f"浏览器 CDP 调用失败：{message['error']}")
            return message.get("result", {})


def find_browser(preferred: str = "auto") -> str:
    candidates: List[str] = []
    system = platform.system()
    if system == "Darwin":
        candidates = [
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ]
    elif system == "Windows":
        local = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("PROGRAMFILES", "")
        candidates = [
            str(Path(local) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(program_files) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ]
    else:
        candidates = ["microsoft-edge", "microsoft-edge-stable", "google-chrome", "chromium", "chromium-browser"]

    if preferred != "auto":
        candidates = [preferred] + candidates
    for candidate in candidates:
        if Path(candidate).is_file() or (shutil.which(candidate) is not None):
            return candidate
    raise AuthError("未找到 Edge 或 Chrome。请安装浏览器，或用 --browser 指定可执行文件。")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def cookie_header(cookies: List[Dict[str, Any]]) -> str:
    pairs = []
    for cookie in cookies:
        domain = str(cookie.get("domain", ""))
        if domain == "cvs.seu.edu.cn" or domain.endswith(".cvs.seu.edu.cn"):
            name = cookie.get("name")
            value = cookie.get("value")
            if name and value is not None:
                pairs.append(f"{name}={value}")
    return "; ".join(pairs)


def probe_session(cookie: str, jwt: str, timeout: float = 10.0) -> bool:
    headers = {"Accept": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if jwt:
        headers["jwt-token"] = jwt
    try:
        response = requests.get(
            f"{CVS_ORIGIN}/jy-application-resourcemanage/authority/me",
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
        )
        return response.status_code == 200 and "json" in response.headers.get("content-type", "")
    except requests.RequestException:
        return False


def login_with_browser(settings: Settings, browser: str = "auto", timeout_seconds: int = 300) -> Dict[str, Any]:
    executable = find_browser(browser)
    port = free_port()
    profile = settings.session_path.parent / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    command = [
        executable,
        "--remote-debugging-address=127.0.0.1",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        CVS_UI,
    ]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + timeout_seconds
    client: Optional[CDPClient] = None
    try:
        while time.time() < deadline:
            if process.poll() is not None:
                raise AuthError("浏览器启动后立即退出。请关闭已使用同一配置目录的浏览器，或更换 --browser。")
            try:
                targets = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=1).json()
                page = next((item for item in targets if item.get("type") == "page"), None)
                if page and page.get("webSocketDebuggerUrl"):
                    client = CDPClient(page["webSocketDebuggerUrl"])
                    break
            except (requests.RequestException, ValueError, OSError):
                time.sleep(0.5)
        if client is None:
            raise AuthError("等待浏览器登录超时。")

        client.call("Network.enable")
        while time.time() < deadline:
            cookies = client.call("Network.getAllCookies").get("cookies", [])
            cookie = cookie_header(cookies)
            evaluated = client.call(
                "Runtime.evaluate",
                {
                    "expression": f"sessionStorage.getItem({json.dumps(JWT_KEY)}) || ''",
                    "returnByValue": True,
                },
            )
            jwt = str((evaluated.get("result") or {}).get("value") or "")
            if cookie and probe_session(cookie, jwt):
                session = {
                    "cookies": cookie,
                    "jwt": jwt,
                    "baseUrl": CVS_ORIGIN,
                    "savedAt": int(time.time()),
                }
                SessionStore(settings.session_path).save(session)
                return session
            time.sleep(2)
        raise AuthError("登录等待超时，请确认已在浏览器中完成 CAS 登录。")
    finally:
        if client is not None:
            client.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def ensure_session(settings: Settings, allow_login: bool = True) -> Dict[str, Any]:
    session = SessionStore(settings.session_path).load()
    if session.get("cookies") and probe_session(session.get("cookies", ""), session.get("jwt", "")):
        return session
    if not allow_login:
        raise AuthError("CVS 登录态缺失或已过期，请先运行 seu-crazyweek auth。")
    return login_with_browser(settings)
