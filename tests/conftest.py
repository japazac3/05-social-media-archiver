"""Builds a fake archive on disk: what yt-dlp and gallery-dl would have produced."""
import json
import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

import pytest

Seg = namedtuple("Seg", "start end text")
Info = namedtuple("Info", "language language_probability")


class FakeWhisper:
    """Stands in for faster-whisper so tests don't download a model."""

    def transcribe(self, path, **kw):
        if "broken" in str(path):
            raise RuntimeError("Invalid data found when processing input")
        return iter([Seg(0.0, 2.5, " Hola a todos,"), Seg(2.5, 61.25, " bienvenidos al canal.")]), Info("es", 0.98)


def make_video(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                        "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1", "-shortest", "-y", str(path)], check=True)
    else:
        path.write_bytes(b"\x00" * 64)


@pytest.fixture
def archive(tmp_path):
    root = tmp_path / "archive"
    # 1) TikTok video (yt-dlp layout)
    d = root / "TikTok" / "demo" / "20261103_7300000000000000001"
    make_video(d / "7300000000000000001.mp4")
    (d / "7300000000000000001.info.json").write_text(json.dumps({
        "extractor_key": "TikTok", "id": "7300000000000000001", "uploader_id": "demo", "timestamp": 1793750400,
        "webpage_url": "https://www.tiktok.com/@demo/video/7300000000000000001", "description": "Mi primer video #demo",
        "duration": 61.3, "view_count": 1200, "like_count": 88}))
    # 2) broken video -> transcription must fail gracefully
    d = root / "TikTok" / "demo" / "20261104_7300000000000000002"
    d.mkdir(parents=True)
    (d / "broken.mp4").write_bytes(b"not a video")
    (d / "broken.info.json").write_text(json.dumps({
        "extractor_key": "TikTok", "id": "7300000000000000002", "uploader_id": "demo", "upload_date": "20261104",
        "webpage_url": "https://www.tiktok.com/@demo/video/7300000000000000002", "title": "corrupt download"}))
    # 3) Instagram carousel (gallery-dl layout: one json per image, same shortcode)
    d = root / "Instagram" / "demo" / "20261105_ABC123"
    d.mkdir(parents=True)
    for n in (1, 2):
        (d / f"ABC123_{n}.jpg").write_bytes(b"\xff\xd8\xff")
        (d / f"ABC123_{n}.jpg.json").write_text(json.dumps({
            "username": "demo", "post_shortcode": "ABC123", "post_date": "2026-11-05 14:00:00",
            "description": "Carrusel de fotos", "likes": 40, "num": n}))
    return root
