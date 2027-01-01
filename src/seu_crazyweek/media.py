"""Audio probing, extraction, silence-aware chunking, and cleanup."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from .errors import MediaError


@dataclass(frozen=True)
class AudioChunk:
    index: int
    start_ms: int
    end_ms: int
    path: Path


def _binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"未找到 {name}。请先安装 ffmpeg（需包含 ffprobe）。")
    return path


def probe_duration_ms(path: Path) -> int:
    result = subprocess.run(
        [
            _binary("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise MediaError(f"无法读取音频时长：{result.stderr.strip()[:200]}")
    try:
        return max(0, round(float(result.stdout.strip()) * 1000))
    except ValueError as exc:
        raise MediaError("音频时长格式异常。") from exc


def has_audio_stream(path: Path) -> bool:
    result = subprocess.run(
        [
            _binary("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        return False
    try:
        return bool(json.loads(result.stdout).get("streams"))
    except json.JSONDecodeError:
        return False


def silence_points_ms(path: Path) -> List[int]:
    result = subprocess.run(
        [
            _binary("ffmpeg"),
            "-hide_banner",
            "-i",
            str(path),
            "-af",
            "silencedetect=noise=-35dB:d=1.0",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    points = []
    for match in re.finditer(r"silence_start:\s*([0-9.]+)", result.stderr):
        points.append(round(float(match.group(1)) * 1000))
    return points


def choose_boundaries(duration_ms: int, max_chunk_ms: int, path: Optional[Path] = None) -> List[int]:
    if duration_ms <= max_chunk_ms:
        return [duration_ms]
    silences = silence_points_ms(path) if path is not None else []
    boundaries: List[int] = []
    start = 0
    while start < duration_ms:
        target = min(duration_ms, start + max_chunk_ms)
        if target >= duration_ms:
            boundaries.append(duration_ms)
            break
        lower = max(start + int(max_chunk_ms * 0.75), start + 1000)
        upper = min(duration_ms, start + int(max_chunk_ms * 1.2))
        candidates = [point for point in silences if lower <= point <= upper]
        boundary = min(candidates, key=lambda point: abs(point - target)) if candidates else target
        if boundary <= start:
            boundary = target
        boundaries.append(boundary)
        start = boundary
    return boundaries


def split_audio(path: Path, output_dir: Path, max_chunk_ms: int) -> List[AudioChunk]:
    duration = probe_duration_ms(path)
    boundaries = choose_boundaries(duration, max_chunk_ms, path)
    output_dir.mkdir(parents=True, exist_ok=True)
    chunks: List[AudioChunk] = []
    start = 0
    for index, end in enumerate(boundaries):
        destination = output_dir / f"chunk-{index:04d}.mp3"
        subprocess.run(
            [
                _binary("ffmpeg"),
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{start / 1000:.3f}",
                "-t",
                f"{(end - start) / 1000:.3f}",
                "-i",
                str(path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "64k",
                str(destination),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if not destination.exists() or destination.stat().st_size == 0:
            raise MediaError(f"音频切片失败：chunk {index}")
        chunks.append(AudioChunk(index=index, start_ms=start, end_ms=end, path=destination))
        start = end
    return chunks


def extract_audio(urls: Sequence[str], destination: Path, ffmpeg_timeout: int = 1800) -> int:
    if not urls:
        raise MediaError("该课次没有可用视频地址。")
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for url in urls:
        result = subprocess.run(
            [
                _binary("ffmpeg"),
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                url,
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "64k",
                str(destination),
            ],
            capture_output=True,
            text=True,
            timeout=ffmpeg_timeout,
        )
        if result.returncode == 0 and destination.exists() and destination.stat().st_size > 0:
            return probe_duration_ms(destination)
        last_error = result.stderr.strip()[-300:]
    raise MediaError(f"所有视频流都没有可用音轨或下载失败。{last_error}")


def mimo_max_chunk_ms(path: Path, max_encoded_bytes: int = 8 * 1024 * 1024) -> int:
    duration = probe_duration_ms(path)
    size = path.stat().st_size
    if size <= 0 or duration <= 0:
        return 5 * 60 * 1000
    bytes_per_second = size / (duration / 1000)
    max_raw_bytes = int(max_encoded_bytes * 3 / 4)
    seconds = int(max_raw_bytes / bytes_per_second * 0.9)
    return max(60 * 1000, min(20 * 60 * 1000, seconds * 1000))


def cleanup(paths: Iterable[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
