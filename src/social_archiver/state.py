"""SQLite job state: every post moves downloaded -> transcribed (or failed with a reason).

This makes long jobs (thousands of posts) resumable and auditable: a crash,
a rate limit or a reboot never means starting over.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    platform TEXT, account TEXT, post_id TEXT, url TEXT, published TEXT, caption TEXT,
    media_type TEXT, media_files TEXT, duration REAL, views INTEGER, likes INTEGER,
    status TEXT DEFAULT 'downloaded', language TEXT, transcript TEXT, error TEXT,
    attempts INTEGER DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (platform, post_id)
);
"""
FIELDS = ["platform", "account", "post_id", "url", "published", "caption", "media_type",
          "media_files", "duration", "views", "likes"]


class State:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def upsert_post(self, post: dict) -> None:
        """Insert or refresh metadata without losing transcription progress."""
        values = {k: post.get(k) for k in FIELDS}
        cols = ", ".join(FIELDS)
        params = ", ".join(f":{k}" for k in FIELDS)
        updates = ", ".join(f"{k}=excluded.{k}" for k in FIELDS if k not in ("platform", "post_id"))
        self.conn.execute(f"INSERT INTO posts ({cols}) VALUES ({params}) "
                          f"ON CONFLICT(platform, post_id) DO UPDATE SET {updates}, updated_at=CURRENT_TIMESTAMP", values)
        self.conn.commit()

    def pending_transcription(self, max_attempts: int = 3) -> list[sqlite3.Row]:
        return list(self.conn.execute(
            "SELECT * FROM posts WHERE media_type='video' AND status IN ('downloaded','failed') AND attempts < ? "
            "ORDER BY published", (max_attempts,)))

    def mark_transcribed(self, platform: str, post_id: str, language: str, transcript: str) -> None:
        self.conn.execute("UPDATE posts SET status='transcribed', language=?, transcript=?, error=NULL, "
                          "attempts=attempts+1, updated_at=CURRENT_TIMESTAMP WHERE platform=? AND post_id=?",
                          (language, transcript, platform, post_id))
        self.conn.commit()

    def mark_failed(self, platform: str, post_id: str, error: str) -> None:
        self.conn.execute("UPDATE posts SET status='failed', error=?, attempts=attempts+1, "
                          "updated_at=CURRENT_TIMESTAMP WHERE platform=? AND post_id=?", (error[:500], platform, post_id))
        self.conn.commit()

    def all_posts(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM posts ORDER BY platform, account, published")]

    def counts(self) -> dict[str, int]:
        return {r["status"]: r["n"] for r in self.conn.execute("SELECT status, COUNT(*) n FROM posts GROUP BY status")}

    def close(self) -> None:
        self.conn.close()
