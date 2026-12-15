"""Idempotent upserts shared by every data source."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Creator, ProfileSnapshot, Video, VideoMetric, utcnow


def upsert_creator(db: Session, handle: str, *, is_me: bool, source: str, **fields) -> Creator:
    c = db.get(Creator, handle)
    if c is None:
        c = Creator(handle=handle, is_me=is_me, source=source)
        db.add(c)
    c.is_me = is_me or c.is_me
    c.source = source  # a real run must take ownership of a row that demo data created
    for k, v in fields.items():
        if v not in (None, ""):
            setattr(c, k, v)
    return c


def upsert_profile_snapshot(db: Session, handle: str, day: date, *, source: str, **vals) -> None:
    row = db.scalar(select(ProfileSnapshot).where(ProfileSnapshot.handle == handle, ProfileSnapshot.day == day))
    if row is None:
        row = ProfileSnapshot(handle=handle, day=day, source=source)
        db.add(row)
    for k, v in vals.items():
        if v is not None:
            setattr(row, k, v)
    row.source = source


def upsert_video(db: Session, d: dict, *, origin: str, source: str) -> Video:
    v = db.get(Video, d["video_id"])
    if v is None:
        v = Video(video_id=d["video_id"], handle=d["handle"], origin=origin, source=source)
        db.add(v)
    # a video seen as "me" must never be demoted to peer/niche
    if v.origin != "me":
        v.origin = origin
    for k in ("caption", "hashtags", "duration_s", "posted_at", "music_name", "music_original", "is_slideshow",
              "is_pinned", "is_ad", "is_sponsored", "mentions", "language", "url", "cover_url"):
        val = d.get(k)
        if val is not None and val != "":
            setattr(v, k, val)
    v.source = source
    return v


def upsert_metric(db: Session, video_id: str, day: date, *, source: str, views=None, likes=None, comments=None,
                  shares=None, saves=None) -> None:
    """Merge by non-null: the official API (no saves) and a scraper (has saves) can both write the same day."""
    row = db.scalar(select(VideoMetric).where(VideoMetric.video_id == video_id, VideoMetric.day == day))
    if row is None:
        row = VideoMetric(video_id=video_id, day=day, source=source)
        db.add(row)
    for k, val in (("views", views), ("likes", likes), ("comments", comments), ("shares", shares), ("saves", saves)):
        if val is not None:
            setattr(row, k, int(val))
    if source != "studio" or row.source == "demo":
        row.source = source  # never leave a real row tagged 'demo' (it would be purged)


def today_utc() -> date:
    return utcnow().date()


def parse_dt(v) -> datetime | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, timezone.utc).replace(tzinfo=None)
    s = str(v).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo:
        from datetime import timezone
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt
