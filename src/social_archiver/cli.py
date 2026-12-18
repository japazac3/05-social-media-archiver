"""social-archiver: download -> ingest -> transcribe -> index, resumable at every step.

    social-archiver run                       # everything, using config.yaml
    social-archiver run --skip-download       # re-transcribe / re-index only
    social-archiver status
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import yaml

from .download import VIDEO_EXT, download_gallerydl, download_ytdlp, ingest_folder
from .report import write_index
from .state import State
from .transcribe import Transcriber

log = logging.getLogger("social_archiver")


def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    cfg.setdefault("output", "archive")
    cfg.setdefault("accounts", [])
    cfg.setdefault("whisper", {})
    return cfg


def transcribe_pending(state: State, root: Path, transcriber: Transcriber) -> int:
    done = 0
    pending = state.pending_transcription()
    for i, post in enumerate(pending, 1):
        videos = [root / m for m in json.loads(post["media_files"] or "[]") if Path(m).suffix.lower() in VIDEO_EXT]
        if not videos:
            state.mark_failed(post["platform"], post["post_id"], "video file missing")
            continue
        log.info("[%d/%d] transcribing %s", i, len(pending), videos[0].name)
        try:
            lang, text = transcriber.transcribe(videos[0])
            state.mark_transcribed(post["platform"], post["post_id"], lang, text)
            done += 1
        except Exception as exc:  # corrupt media, no audio track, ...
            log.warning("transcription failed for %s: %s", videos[0].name, exc)
            state.mark_failed(post["platform"], post["post_id"], repr(exc))
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description="Archive social media accounts with AI transcripts")
    ap.add_argument("command", choices=["run", "status"])
    ap.add_argument("-c", "--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--skip-download", action="store_true")
    ap.add_argument("--skip-transcribe", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")

    cfg = load_config(args.config)
    root = Path(cfg["output"])
    root.mkdir(parents=True, exist_ok=True)
    state = State(root / "state.db")

    if args.command == "status":
        print(state.counts() or "empty archive")
        return

    if not args.skip_download:
        for acc in cfg["accounts"]:
            urls = [acc["url"]]
            kw = dict(cookies_browser=acc.get("cookies_from_browser") or cfg.get("cookies_from_browser"))
            log.info("Downloading %s", acc["url"])
            if acc.get("images"):  # Instagram photos/carousels
                download_gallerydl(urls, root, **kw)
            download_ytdlp(urls, root, date_after=acc.get("date_after"), max_posts=acc.get("max_posts"), **kw)

    for post in ingest_folder(root):
        state.upsert_post(post)
    log.info("State: %s", state.counts())

    if not args.skip_transcribe and state.pending_transcription():
        w = cfg["whisper"]
        transcriber = Transcriber(w.get("model", "small"), w.get("device", "auto"), w.get("language"))
        log.info("Transcribed %d videos", transcribe_pending(state, root, transcriber))

    path = write_index(state.all_posts(), root)
    log.info("Index: %s · %s", path, state.counts())
    state.close()


if __name__ == "__main__":
    main()
