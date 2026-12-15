"""Find creators in your niche worth benchmarking.

Two sources:
  1. FREE: creators already surfacing in your niche-hashtag scans (their videos + follower counts are in the DB).
  2. ON DEMAND: Apify user search by keyword (clockworks/tiktok-scraper, searchSection="/user"). Costs credits, so it only
     runs when you press the button.
Ranking is transparent: reach ratio (typical views / followers) x log of how often they appear. Size band is relative to YOU.
"""
from __future__ import annotations

import math
import threading

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import analytics
from .config import clean_handle, settings
from .db import Creator, CreatorWatch, SessionLocal, Video, utcnow
from .store import today_utc, upsert_creator, upsert_profile_snapshot

state: dict = {"running": False, "last": None, "error": None}
_lock = threading.Lock()


def active_peers(db: Session) -> list[str]:
    """COMPETITOR_HANDLES from .env plus everyone you pressed 'Track' on."""
    tracked = [w.handle for w in db.scalars(select(CreatorWatch).where(CreatorWatch.status == "tracked")).all()]
    out = list(settings.peers)
    for h in [clean_handle(x) for x in settings.INTERNATIONAL_HANDLES]:
        if h and h not in out and h != settings.me:
            out.append(h)
    for h in tracked:
        if h not in out and h != settings.me:
            out.append(h)
    return out


def set_watch(db: Session, handle: str, status: str, tier: str = "local") -> None:
    h = clean_handle(handle)
    if not h or h == settings.me:
        raise ValueError("invalid handle")
    row = db.get(CreatorWatch, h)
    if status == "remove":
        if row:
            db.delete(row)
        db.execute(update(Video).where(Video.handle == h, Video.origin == "peer").values(origin="niche"))
    else:
        if row is None:
            row = CreatorWatch(handle=h)
            db.add(row)
        row.status = status
        if tier in ("local", "international"):
            row.tier = tier
        row.added_at = utcnow()
        if status == "tracked":  # videos we already saw from them become peer data immediately
            db.execute(update(Video).where(Video.handle == h, Video.origin == "niche").values(origin="peer"))
    db.commit()


def _band(f: int | None, mine: int | None) -> str | None:
    if not f or not mine:
        return None
    r = f / mine
    return "smaller than you" if r < 0.5 else "similar size" if r <= 3 else "next step up" if r <= 30 else "much bigger"


def candidates(db: Session, limit: int = 30) -> dict:
    watch = {w.handle: w.status for w in db.scalars(select(CreatorWatch)).all()}
    df = analytics.build_video_frame(db)
    followers = analytics.latest_followers(db)
    mine = followers.get(settings.me)
    peers_with_videos = set(df.loc[df["origin"] == "peer", "handle"]) if not df.empty else set()
    env = set(settings.peers)
    rows = []
    for c in db.scalars(select(Creator)).all():
        h = c.handle
        if c.is_me or h in env or h in peers_with_videos or watch.get(h) in ("tracked", "dismissed"):
            continue
        sub = df[df["handle"] == h] if not df.empty else df
        mature = sub[sub["mature"] & (sub["views"] > 0)] if len(sub) else sub
        f = followers.get(h)
        mv = analytics.med(mature["views"]) if len(mature) else None
        rr = (mv / f) if (mv and f) else None
        n = int(len(sub))
        pill = mature["pillar"].value_counts().index[0] if len(mature) else None
        score = (min(rr, 3.0) * (1 + math.log2(1 + n))) if rr else 0.05
        rows.append({"handle": h, "nickname": c.nickname, "bio": (c.bio or "")[:140], "followers": f, "videos_seen": n,
                     "median_views": mv, "reach_ratio": rr, "top_pillar": pill, "band": _band(f, mine), "score": round(score, 3),
                     "best_views": int(sub["views"].max()) if len(sub) else None, "verified": c.verified,
                     "url": f"https://www.tiktok.com/@{h}"})
    rows.sort(key=lambda r: (r["score"], r["followers"] or 0), reverse=True)
    tiers = analytics.tier_map(db)
    tracked = [{"handle": w.handle, "followers": followers.get(w.handle), "env": False, "tier": w.tier or "local"} for w in db.scalars(select(CreatorWatch).where(CreatorWatch.status == "tracked")).all()]
    tracked += [{"handle": h, "followers": followers.get(h), "env": True, "tier": tiers.get(h, "local")} for h in tiers if h not in {t["handle"] for t in tracked}]
    return analytics.jsonable({"candidates": rows[:limit], "tracked": tracked, "can_search": settings.apify_configured,
                               "default_queries": settings.DISCOVERY_QUERIES, "international_queries": settings.INTERNATIONAL_QUERIES, "state": dict(state)})


def run_search(queries: list[str] | None = None, src=None) -> dict:
    """Blocking. Stores found creators (with follower snapshots) so they show up as candidates."""
    from .sources.apify_source import ApifySource, normalize_profile
    qs = [q.strip() for q in (queries or settings.DISCOVERY_QUERIES) if q.strip()][:8]
    per = settings.DISCOVERY_PROFILES_PER_QUERY
    src = src or ApifySource()
    raw = src.run_actor(src.search_input(qs, per), per * len(qs))
    db = SessionLocal()
    try:
        n = 0
        for item in raw:
            d = normalize_profile(item)
            if not d:
                continue
            upsert_creator(db, d["handle"], is_me=False, source="apify", nickname=d["nickname"], verified=d["verified"],
                           bio=d["bio"], bio_link=d["bio_link"])
            upsert_profile_snapshot(db, d["handle"], today_utc(), source="apify", followers=d["followers"],
                                    following=d["following"], hearts=d["hearts"], video_count=d["video_count"])
            n += 1
        db.commit()
        return {"queries": qs, "profiles_found": n}
    finally:
        db.close()


def run_search_in_background(queries: list[str] | None = None) -> bool:
    if not _lock.acquire(blocking=False):
        return False

    def work():
        state.update(running=True, error=None)
        try:
            state["last"] = run_search(queries)
        except Exception as e:  # noqa: BLE001
            from .pipeline import redact
            state["error"] = redact(f"{type(e).__name__}: {e}")
        finally:
            state["running"] = False
            _lock.release()
    threading.Thread(target=work, daemon=True, name="discovery").start()
    return True
