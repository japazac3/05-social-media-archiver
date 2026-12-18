import json

import openpyxl

from social_archiver.cli import main, transcribe_pending
from social_archiver.download import ingest_folder, ytdlp_options
from social_archiver.report import write_index
from social_archiver.state import State
from social_archiver.transcribe import Transcriber, srt_timestamp, to_srt

from .conftest import FakeWhisper


def test_srt_format():
    assert srt_timestamp(3725.5) == "01:02:05,500"
    srt = to_srt([{"start": 0, "end": 1.2, "text": " Hola "}])
    assert srt == "1\n00:00:00,000 --> 00:00:01,200\nHola\n"


def test_ytdlp_options_are_resumable(tmp_path):
    opts = ytdlp_options(tmp_path, cookies_browser="chrome", date_after="20260101", max_posts=50)
    assert opts["download_archive"].endswith(".ytdlp_archive.txt")
    assert opts["writeinfojson"] and opts["ignoreerrors"]
    assert opts["cookiesfrombrowser"] == ("chrome",) and opts["playlistend"] == 50


def test_ingest_groups_carousel_and_detects_types(archive):
    posts = {p["post_id"]: p for p in ingest_folder(archive)}
    assert set(posts) == {"7300000000000000001", "7300000000000000002", "ABC123"}
    carousel = posts["ABC123"]
    assert carousel["media_type"] == "carousel" and len(json.loads(carousel["media_files"])) == 2
    assert posts["7300000000000000001"]["media_type"] == "video"
    assert posts["7300000000000000001"]["published"].startswith("2026-11-")
    assert posts["7300000000000000002"]["published"] == "2026-11-04"


def test_transcription_is_resumable_and_fault_tolerant(archive):
    state = State(archive / "state.db")
    for p in ingest_folder(archive):
        state.upsert_post(p)
    tr = Transcriber(model=FakeWhisper())
    assert transcribe_pending(state, archive, tr) == 1
    assert state.counts() == {"downloaded": 1, "transcribed": 1, "failed": 1}   # carousel needs no transcript
    video = next(archive.rglob("7300000000000000001.mp4"))
    assert video.with_suffix(".srt").read_text().startswith("1\n00:00:00,000 --> 00:00:02,500")
    assert json.loads(video.with_suffix(".segments.json").read_text())["language"] == "es"
    # re-ingesting must not wipe progress
    for p in ingest_folder(archive):
        state.upsert_post(p)
    assert state.counts()["transcribed"] == 1
    # failed items are retried until max attempts
    assert len(state.pending_transcription(max_attempts=3)) == 1
    assert state.pending_transcription(max_attempts=1) == []

    xlsx = write_index(state.all_posts(), archive)
    wb = openpyxl.load_workbook(xlsx)
    assert wb.sheetnames == ["Posts", "Accounts", "Failures"]
    assert wb["Posts"].max_row == 4 and wb["Failures"].max_row == 2
    headers = [c.value for c in wb["Posts"][1]]
    url_cell = wb["Posts"].cell(2, headers.index("url") + 1)
    assert url_cell.hyperlink is not None


def test_cli_index_only(archive, tmp_path):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(f"output: {archive}\naccounts: []\n")
    main(["run", "-c", str(cfg), "--skip-download", "--skip-transcribe"])
    assert (archive / "archive_index.xlsx").exists() and (archive / "archive_index.csv").exists()
