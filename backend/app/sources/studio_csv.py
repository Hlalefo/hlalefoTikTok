"""Import TikTok Studio analytics exports (.csv / .xlsx) for YOUR account.

Why: retention, average watch time, traffic sources and audience data are visible only to you inside TikTok Studio
(Analytics -> download data on desktop; TikTok keeps roughly 60 days). No official API exposes them.

I could not find an official page listing the exact export column names, and third-party guides disagree on what each
file contains. So this parser matches columns BY MEANING (loose, case/space/punctuation-insensitive), stores a raw
copy of every upload, and reports what it understood so you can see if a column was missed.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import ProfileSnapshot, StudioDaily, StudioImport, StudioVideoStat, Video, utcnow
from ..store import upsert_metric, upsert_profile_snapshot, today_utc

_N = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())  # noqa: E731

COLS = {
    "video_id": ["videoid", "itemid", "postid"],
    "link": ["videolink", "link", "url", "posturl", "videourl"],
    "title": ["videotitle", "title", "caption", "description", "videoinfo", "postdescription", "videodescription"],
    "date": ["date", "day"],
    "posted": ["posttime", "createtime", "publishtime", "posted", "timeposted", "datepublished"],
    "views": ["videoviews", "totalviews", "postviews", "views", "playcount", "plays"],
    "likes": ["likes", "totallikes"],
    "comments": ["comments", "totalcomments"],
    "shares": ["shares", "totalshares"],
    "saves": ["saves", "totalsaves", "favorites", "totalfavorites", "favourites", "collects", "bookmarks", "addedtofavorites"],
    "profile_views": ["profileviews"],
    "avg_watch": ["averagewatchtime", "avgwatchtime", "averagetimewatched", "avgtimewatched", "averageviewduration"],
    "full_watch": ["watchedfullvideo", "watchedfullvideorate", "fullvideowatchedrate", "fullvideoviewrate", "fullvideowatchrate", "completionrate", "watchedfull", "fullvideowatches"],
    "total_watch": ["totalplaytime", "totaltimewatched", "totalwatchtime", "totalplaytimesec"],
    "new_followers": ["newfollowers", "followersgained", "newfollowersfromvideo"],
    "net_followers": ["netfollowers", "followerchange"],
    "followers_total": ["followers", "totalfollowers"],
    "reach": ["reach", "reachedaudience", "uniqueviewers", "totalviewers"],
}
TRAFFIC_TOKENS = {
    "for_you": ["foryou"], "following": ["following"], "profile": ["personalprofile", "profile"],
    "search": ["search"], "sound": ["sound"], "hashtag": ["hashtag"], "other": ["other", "direct"],
}


def _find(cols: dict[str, str], key: str) -> str | None:
    """cols maps normalized -> original. Exact match first, then 'startswith/contains' on candidates."""
    cands = COLS[key]
    for c in cands:
        if c in cols:
            return cols[c]
    for c in cands:
        for n, orig in cols.items():
            if len(c) >= 6 and c in n and key not in ("followers_total",):
                return orig
    return None


def _pct(series: pd.Series) -> pd.Series:
    raw = series.astype(str).str.strip()
    has_pct_sign = raw.str.endswith("%")
    num = pd.to_numeric(raw.str.replace("%", "", regex=False).str.replace(",", "", regex=False), errors="coerce")
    if not has_pct_sign.any() and num.dropna().le(1.0).all() and num.dropna().gt(0).any():
        num = num * 100.0  # fractions like 0.42 -> 42
    return num


def _seconds(series: pd.Series) -> pd.Series:
    def one(x):
        if x is None or (isinstance(x, float) and x != x):
            return None
        s = str(x).strip().lower()
        if not s or s in ("nan", "-", "—"):
            return None
        m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", s)
        if m:
            a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
            return a * 3600 + b * 60 + int(c) if c else a * 60 + b
        s = s.replace(",", "")
        mm = re.fullmatch(r"([\d.]+)\s*(s|sec|secs|seconds|m|min|mins|minutes)?", s)
        if mm:
            val = float(mm.group(1))
            return val * 60 if (mm.group(2) or "").startswith("m") else val
        return None
    return series.map(one)


def count_value(x) -> float:
    """'1,234' -> 1234, '1.2K' -> 1200, '1M' -> 1e6 (TikTok's Posts page abbreviates), blanks/dashes -> NaN."""
    if x is None or (isinstance(x, float) and x != x):
        return float("nan")
    s = str(x).strip().replace(",", "").replace(" ", "")
    if s.lower() in ("", "nan", "none", "-", "—"):
        return float("nan")
    m = re.fullmatch(r"([\d.]+)([kmb]?)", s.lower())
    if not m:
        return float("nan")
    return float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m.group(2)]


def _int(series: pd.Series) -> pd.Series:
    return series.map(count_value)


def parse_day(x, today: date | None = None) -> date | None:
    """Studio writes days like 'November 16' with NO year (verified on a real export). Infer the most recent such date that is
    not in the future, so exports that cross New Year still land in the right year."""
    today = today or utcnow().date()
    if isinstance(x, (pd.Timestamp, datetime)):
        return None if pd.isna(x) else x.date()
    if isinstance(x, date):
        return x
    s = str(x).strip()
    if not s or s.lower() == "nan":
        return None
    if re.search(r"\b(19|20)\d{2}\b", s):
        d = pd.to_datetime(s, errors="coerce")
        return None if pd.isna(d) else d.date()
    d = pd.to_datetime(f"{s} {today.year}", errors="coerce")
    if pd.isna(d):
        return None
    d = d.date()
    return d.replace(year=d.year - 1) if d > today + timedelta(days=1) else d


def parse_traffic_text(x) -> tuple[str, float] | None:
    """'Search 99.1%' -> ('search', 99.1)."""
    m = re.fullmatch(r"\s*([A-Za-z][A-Za-z .]*?)\s+([\d.]+)\s*%\s*", str(x))
    if not m:
        return None
    name = re.sub(r"[^a-z]", "", m.group(1).lower())
    for key, toks in TRAFFIC_TOKENS.items():
        if any(name == t or t in name for t in toks):
            return key, float(m.group(2))
    return "other", float(m.group(2))


def read_tables(content: bytes, filename: str) -> list[tuple[str, pd.DataFrame]]:
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        sheets = pd.read_excel(io.BytesIO(content), sheet_name=None)
        return [(k, v) for k, v in sheets.items() if len(v)]
    text = content.decode("utf-8-sig", errors="replace")
    df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    return [("csv", df)]


def _kind(cols: dict[str, str]) -> str:
    has = lambda k: _find(cols, k) is not None  # noqa: E731
    if (has("video_id") or has("link") or has("title")) and (has("avg_watch") or has("full_watch") or has("views")) and not (has("date") and not has("title") and not has("link")):
        return "content"
    if has("date") and (has("views") or has("likes") or has("profile_views") or has("followers_total") or has("net_followers")):
        return "overview"
    if any(any(t in n for t in ("gender", "age", "territor", "country", "city", "location", "region")) for n in cols):
        return "audience"
    return "unknown"


def _video_id_from(row, id_col, link_col) -> str | None:
    if id_col and str(row.get(id_col, "")).strip() not in ("", "nan"):
        m = re.search(r"\d{10,}", str(row[id_col]))
        if m:
            return m.group(0)
    if link_col:
        m = re.search(r"/video/(\d+)", str(row.get(link_col, "")))
        if m:
            return m.group(1)
    return None


def _clean_rows(df: pd.DataFrame, limit: int = 2000) -> list[dict]:
    return df.head(limit).astype(object).where(df.head(limit).notna(), None).to_dict(orient="records")


def import_studio_file(db: Session, content: bytes, filename: str) -> dict:
    tables = read_tables(content, filename)
    results = []
    for sheet, df in tables:
        df = df.dropna(how="all")
        cols = {_N(c): c for c in df.columns}
        kind = _kind(cols)
        summary: dict = {"sheet": sheet, "kind": kind, "rows": int(len(df)), "columns": [str(c) for c in df.columns], "notes": []}
        if kind == "content":
            summary.update(_import_content(db, df, cols))
        elif kind == "overview":
            summary.update(_import_overview(db, df, cols))
        elif kind == "audience":
            summary.update(_import_audience(df, cols))
        else:
            summary["notes"].append("Could not recognise this table. Raw copy saved; send me the column names and I will add it.")
        db.add(StudioImport(filename=f"{filename}:{sheet}", kind=kind, rows=_clean_rows(df, 500), summary=summary))
        results.append(summary)
    db.commit()
    return {"filename": filename, "tables": results}


def _import_content(db: Session, df: pd.DataFrame, cols: dict[str, str]) -> dict:
    c = {k: _find(cols, k) for k in COLS}
    mine = {v.video_id: v for v in db.scalars(select(Video).where(Video.origin == "me")).all()}
    by_caption = {re.sub(r"\W+", "", (v.caption or "").lower())[:40]: v for v in mine.values() if v.caption}
    avg = _seconds(df[c["avg_watch"]]) if c["avg_watch"] else None
    full = _pct(df[c["full_watch"]]) if c["full_watch"] else None
    tot = _seconds(df[c["total_watch"]]) if c["total_watch"] else None
    newf = _int(df[c["new_followers"]]) if c["new_followers"] else None
    reach = _int(df[c["reach"]]) if c["reach"] else None
    saves = _int(df[c["saves"]]) if c["saves"] else None
    traffic_cols: dict[str, str] = {}
    for n, orig in cols.items():
        has_ctx = "traffic" in n or "source" in n
        for key, toks in TRAFFIC_TOKENS.items():
            if any((t in n if has_ctx else n == t) for t in toks) and key not in traffic_cols:
                traffic_cols[key] = orig
    traffic = {k: _pct(df[v]) for k, v in traffic_cols.items()}
    text_traffic_col = next((orig for n, orig in cols.items() if "toptraffic" in n or n in ("trafficsource", "toptrafficsource")), None)

    matched = unmatched = 0
    for i, row in df.iterrows():
        vid = _video_id_from(row, c["video_id"], c["link"])
        if not vid or vid not in mine:
            title = str(row.get(c["title"], "")) if c["title"] else ""
            key = re.sub(r"\W+", "", title.lower())[:40]
            v = by_caption.get(key) if key else None
            vid = v.video_id if v else None
        if not vid or vid not in mine:
            unmatched += 1
            continue
        matched += 1
        s = db.get(StudioVideoStat, vid) or StudioVideoStat(video_id=vid)
        db.add(s)
        def val(series, idx):
            if series is None:
                return None
            x = series.loc[idx]
            return None if pd.isna(x) else float(x)
        s.avg_watch_s = val(avg, i) if avg is not None else s.avg_watch_s
        s.full_watch_pct = val(full, i) if full is not None else s.full_watch_pct
        s.total_watch_s = val(tot, i) if tot is not None else s.total_watch_s
        s.new_followers = int(val(newf, i)) if newf is not None and val(newf, i) is not None else s.new_followers
        s.reach = int(val(reach, i)) if reach is not None and val(reach, i) is not None else s.reach
        if traffic:
            t = dict(s.traffic or {})
            for k, ser in traffic.items():
                x = val(ser, i)
                if x is not None:
                    t[k] = round(x, 2)
            s.traffic = t
        if text_traffic_col is not None:
            tt = parse_traffic_text(row.get(text_traffic_col))
            if tt:
                t2 = dict(s.traffic or {})
                t2[tt[0]] = tt[1]
                s.traffic = t2
        s.imported_at = utcnow()
        if saves is not None and val(saves, i) is not None:
            upsert_metric(db, vid, today_utc(), source="studio", saves=int(val(saves, i)))
    notes = []
    if matched == 0:
        notes.append("No rows matched your videos. Run the agent first so your videos exist, or check the link/title column.")
    found = [k for k in ("avg_watch", "full_watch", "total_watch", "new_followers", "reach", "saves") if c[k]]
    return {"matched": matched, "unmatched": unmatched, "metrics_found": found + [f"traffic:{k}" for k in traffic], "notes": notes}


def _import_overview(db: Session, df: pd.DataFrame, cols: dict[str, str]) -> dict:
    c = {k: _find(cols, k) for k in COLS}
    dates = df[c["date"]].map(parse_day)
    n = 0
    followers_rows = 0
    for i, row in df.iterrows():
        day = dates.loc[i]
        if day is None or pd.isna(day):
            continue
        rec = db.get(StudioDaily, day) or StudioDaily(day=day)
        db.add(rec)
        for key, attr in (("views", "views"), ("profile_views", "profile_views"), ("likes", "likes"),
                          ("comments", "comments"), ("shares", "shares"), ("net_followers", "net_followers")):
            if c[key]:
                x = count_value(row[c[key]])
                if not pd.isna(x):
                    setattr(rec, attr, int(x))
        n += 1
        if c["followers_total"] and not c["net_followers"]:
            x = count_value(row[c["followers_total"]])
            if not pd.isna(x):
                exists = db.scalar(select(ProfileSnapshot).where(ProfileSnapshot.handle == settings.me, ProfileSnapshot.day == day))
                if exists is None:
                    upsert_profile_snapshot(db, settings.me, day, source="studio", followers=int(x))
                    followers_rows += 1
    notes = []
    if followers_rows:
        notes.append(f"Back-filled {followers_rows} days of follower history from this file.")
    return {"days": n, "follower_days_backfilled": followers_rows, "notes": notes}


def _import_audience(df: pd.DataFrame, cols: dict[str, str]) -> dict:
    cat_col = next((orig for n, orig in cols.items() if any(t in n for t in ("gender", "age", "territor", "country", "city", "location", "region"))), None)
    pct_col = next((orig for n, orig in cols.items() if any(t in n for t in ("percent", "pct", "distribution", "share", "ratio"))), None)
    out = []
    for _, row in df.head(60).iterrows():
        label = str(row.get(cat_col, "")) if cat_col else ""
        pct = None
        if pct_col:
            p = _pct(pd.Series([row[pct_col]])).iloc[0]
            pct = None if pd.isna(p) else round(float(p), 2)
        else:
            for orig in df.columns:
                if orig == cat_col:
                    continue
                p = _pct(pd.Series([row[orig]])).iloc[0]
                if not pd.isna(p):
                    pct = round(float(p), 2)
                    break
        out.append({"category": str(cat_col), "label": label, "pct": pct})
    return {"audience": out, "notes": ["Audience tables are stored as-is; shown in the Data tab."]}
