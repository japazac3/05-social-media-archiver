"""Client deliverable: Excel index (Posts + Accounts summary + Failures) and CSV."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

HEAD = (Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864"))
COLUMNS = ["platform", "account", "published", "url", "caption", "media_type", "file", "files_count",
           "duration_s", "views", "likes", "language", "status", "transcript"]


def build_frames(posts: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows = []
    for p in posts:
        media = json.loads(p.get("media_files") or "[]")
        rows.append({**p, "file": media[0] if media else None, "files_count": len(media), "duration_s": p.get("duration")})
    df = pd.DataFrame(rows, columns=list(dict.fromkeys(COLUMNS + ["error"])))
    if df.empty:
        return df[COLUMNS], pd.DataFrame(), pd.DataFrame()
    summary = (df.groupby(["platform", "account"])
                 .agg(posts=("url", "count"), videos=("media_type", lambda s: int((s == "video").sum())),
                      transcribed=("status", lambda s: int((s == "transcribed").sum())),
                      hours_of_video=("duration_s", lambda s: round((s.fillna(0).sum()) / 3600, 2)),
                      first_post=("published", "min"), last_post=("published", "max"),
                      total_views=("views", "sum"))
                 .reset_index())
    failures = df[df["status"] == "failed"][["platform", "account", "url", "file", "error"]]
    return df[COLUMNS], summary, failures


def _header(ws):
    for c in ws[1]:
        c.font, c.fill = HEAD
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def write_index(posts: list[dict], root: Path) -> Path:
    df, summary, failures = build_frames(posts)
    xlsx = root / "archive_index.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Posts", index=False)
        ws = xw.sheets["Posts"]
        _header(ws)
        widths = dict(zip(COLUMNS, [10, 18, 20, 40, 50, 10, 45, 7, 10, 10, 9, 9, 12, 80], strict=True))
        col = {c.value: c.column_letter for c in ws[1]}
        for name, w in widths.items():
            ws.column_dimensions[col[name]].width = w
        for row in ws.iter_rows(min_row=2):
            cells = {ws.cell(1, c.column).value: c for c in row}
            for name in ("caption", "transcript"):
                cells[name].alignment = Alignment(wrap_text=True, vertical="top")
            for name in ("url", "file"):  # clickable: post online / local file (relative link)
                if cells[name].value:
                    cells[name].hyperlink, cells[name].style = cells[name].value, "Hyperlink"
        for name, frame in (("Accounts", summary), ("Failures", failures)):
            frame.to_excel(xw, sheet_name=name, index=False)
            if len(frame.columns):
                _header(xw.sheets[name])
                for c in xw.sheets[name][1]:
                    xw.sheets[name].column_dimensions[c.column_letter].width = max(14, len(str(c.value)) + 4)
    df.to_csv(root / "archive_index.csv", index=False, encoding="utf-8-sig")
    return xlsx
