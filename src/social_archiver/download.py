"""Downloaders and metadata ingestion.

* yt-dlp     : TikTok, YouTube, Instagram reels/videos (best quality, no re-encode)
* gallery-dl : Instagram photos and carousels (yt-dlp does not cover image posts)

Both write a JSON metadata file next to each media file; `ingest_folder`
turns those files into rows of the state database, whichever tool made them.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def ytdlp_options(out: Path, cookies_browser: str | None = None, date_after: str | None = None,
                  max_posts: int | None = None) -> dict:
    opts = {
        "outtmpl": str(out / "%(extractor_key)s" / "%(uploader_id,uploader)s" /
                       "%(upload_date)s_%(id)s" / "%(id)s.%(ext)s"),
        "format": "bv*+ba/b",                   # best video + best audio
        "merge_output_format": "mp4",
        "writeinfojson": True,
        "download_archive": str(out / ".ytdlp_archive.txt"),   # skip what's already done
        "ignoreerrors": True,
        "retries": 10, "fragment_retries": 10,
        "sleep_interval": 2, "max_sleep_interval": 8,          # human-like pacing
        "quiet": True, "no_warnings": True,
    }
    if cookies_browser:
        opts["cookiesfrombrowser"] = (cookies_browser,)
    if date_after:                                # YYYYMMDD
        from yt_dlp.utils import DateRange
        opts["daterange"] = DateRange(date_after)
    if max_posts:
        opts["playlistend"] = max_posts
    return opts


def download_ytdlp(urls: list[str], out: Path, **kw) -> None:
    import yt_dlp

    with yt_dlp.YoutubeDL(ytdlp_options(out, **kw)) as ydl:
        ydl.download(urls)


def download_gallerydl(urls: list[str], out: Path, cookies_browser: str | None = None) -> None:
    exe = shutil.which("gallery-dl")
    if not exe:
        log.warning("gallery-dl not installed: skipping image posts (pip install gallery-dl)")
        return
    cmd = [exe, "--write-metadata", "--download-archive", str(out / ".gallerydl_archive.sqlite"),
           "-o", "directory=[\"Instagram\",\"{username}\",\"{date:%Y%m%d}_{post_shortcode}\"]",
           "-d", str(out), "--sleep", "2-6"]
    if cookies_browser:
        cmd += ["--cookies-from-browser", cookies_browser]
    subprocess.run(cmd + urls, check=False)


def _from_ytdlp(info: dict) -> dict:
    ts = info.get("timestamp")
    if ts:
        published = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")
    elif info.get("upload_date"):
        published = datetime.strptime(info["upload_date"], "%Y%m%d").date().isoformat()
    else:
        published = None
    return {"platform": info.get("extractor_key"), "account": info.get("uploader_id") or info.get("uploader"),
            "post_id": str(info.get("id")), "url": info.get("webpage_url"), "published": published,
            "caption": (info.get("description") or info.get("title") or "").strip(),
            "duration": info.get("duration"), "views": info.get("view_count"), "likes": info.get("like_count")}


def _from_gallerydl(meta: dict) -> dict:
    return {"platform": "Instagram", "account": meta.get("username") or meta.get("owner_id"),
            "post_id": str(meta.get("post_shortcode") or meta.get("post_id")),
            "url": meta.get("post_url") or f"https://www.instagram.com/p/{meta.get('post_shortcode')}/",
            "published": str(meta.get("post_date") or meta.get("date") or "").replace(" ", "T") or None,
            "caption": (meta.get("description") or "").strip(), "duration": None,
            "views": None, "likes": meta.get("likes")}


def ingest_folder(root: Path) -> list[dict]:
    """Scan post folders and build one record per post (groups carousel files together)."""
    posts: dict[tuple, dict] = {}
    for meta_file in sorted(root.rglob("*.json")):
        if meta_file.name.startswith("."):
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if meta_file.name.endswith(".info.json"):
            rec = _from_ytdlp(meta)
        elif "post_shortcode" in meta or "post_id" in meta:
            rec = _from_gallerydl(meta)
        else:
            continue
        key = (rec["platform"], rec["post_id"])
        media = sorted(str(p.relative_to(root)) for p in meta_file.parent.iterdir()
                       if p.suffix.lower() in VIDEO_EXT | IMAGE_EXT)
        if key in posts:                           # carousel: several files, same post
            posts[key]["_media"].update(media)
            continue
        rec["_media"] = set(media)
        posts[key] = rec
    out = []
    for rec in posts.values():
        media = sorted(rec.pop("_media"))
        has_video = any(Path(m).suffix.lower() in VIDEO_EXT for m in media)
        rec["media_type"] = "video" if has_video else ("carousel" if len(media) > 1 else "image")
        rec["media_files"] = json.dumps(media)
        out.append(rec)
    return out
