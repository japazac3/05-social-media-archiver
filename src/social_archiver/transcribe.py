"""Local AI transcription (faster-whisper): plain text, SRT subtitles and timed JSON segments."""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)


def srt_timestamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(segments: list[dict]) -> str:
    blocks = [f"{i}\n{srt_timestamp(s['start'])} --> {srt_timestamp(s['end'])}\n{s['text'].strip()}\n"
              for i, s in enumerate(segments, 1)]
    return "\n".join(blocks)


class Transcriber:
    def __init__(self, model_size: str = "small", device: str = "auto", language: str | None = None, model=None):
        self.language = language
        if model is not None:            # injected (tests) or pre-loaded
            self.model = model
        else:
            from faster_whisper import WhisperModel
            compute = "int8" if device in ("auto", "cpu") else "float16"
            log.info("Loading Whisper model '%s' (%s)...", model_size, compute)
            self.model = WhisperModel(model_size, device=device, compute_type=compute)

    def transcribe(self, media: Path) -> tuple[str, str]:
        """Write <name>.txt / .srt / .segments.json next to the video. Returns (language, text)."""
        segs, info = self.model.transcribe(str(media), language=self.language, vad_filter=True, beam_size=5)
        segments = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segs]
        text = " ".join(s["text"] for s in segments).strip()
        media.with_suffix(".txt").write_text(text, encoding="utf-8")
        media.with_suffix(".srt").write_text(to_srt(segments), encoding="utf-8")
        media.with_suffix(".segments.json").write_text(
            json.dumps({"language": info.language, "probability": round(info.language_probability, 3),
                        "segments": segments}, ensure_ascii=False, indent=1), encoding="utf-8")
        return info.language, text
