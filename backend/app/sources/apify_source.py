"""Apify scraping: own account (includes saves), peer creators, niche hashtags.

Field names verified against the Clockworks actor page: playCount, diggCount, commentCount, shareCount,
collectCount (saves), authorMeta.{name,fans,following,heart,video,verified,signature,bioLink},
videoMeta.duration, musicMeta.{musicName,musicOriginal}, hashtags[{name}], createTimeISO, webVideoUrl,
isSlideshow, isPinned, isAd, textLanguage. Failed items come back as {"error", "errorCode"}.

NOTE: TikTok's Terms of Service restrict automated collection without written approval. Read them, and prefer
the official API + Studio export for your OWN data. Keep this for peers/niche research at modest volume.
"""
from __future__ import annotations

import re
from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from ..config import settings
from ..store import parse_dt, today_utc, upsert_creator, upsert_metric, upsert_profile_snapshot, upsert_video


def _get(item: dict, dotted: str, default=None):
    """Datasets can be nested ({'authorMeta': {'name':..}}) or flattened ({'authorMeta.name': ..})."""
    if dotted in item:
        return item[dotted]
    cur = item
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def normalize_item(item: dict) -> dict | None:
    """One Apify dataset item -> a clean dict, or None for error/empty rows."""
    if not isinstance(item, dict) or item.get("errorCode") or item.get("error"):
        return None
    vid = item.get("id")
    handle = _get(item, "authorMeta.name")
    if not vid or not handle:
        return None
    caption = item.get("text") or ""
    tags = [h.get("name", "").lower() for h in (item.get("hashtags") or []) if isinstance(h, dict) and h.get("name")]
    if not tags:
        tags = [t.lower() for t in re.findall(r"#(\w+)", caption)]
    sponsor_tags = {"ad", "sponsored", "gifted", "paidpartnership", "paidpartner", "collab", "prpackage", "prgifted", "partner", "brandpartner"}
    mentions: list[str] = []
    for m in (item.get("mentions") or []):
        nm = m if isinstance(m, str) else (m.get("name") or m.get("uniqueId") or m.get("user_unique_id") if isinstance(m, dict) else None)
        if nm:
            mentions.append(str(nm).lower().lstrip("@"))
    for m in re.findall(r"@([\w.]+)", caption):
        if m.lower() not in mentions:
            mentions.append(m.lower())
    return {
        "is_sponsored": bool(item.get("isSponsored")) or bool(item.get("isAd")) or any(t in sponsor_tags for t in tags),
        "mentions": mentions[:10],
        "video_id": str(vid),
        "handle": str(handle).lower(),
        "caption": caption,
        "hashtags": tags,
        "duration_s": _int(_get(item, "videoMeta.duration")),
        "posted_at": parse_dt(item.get("createTimeISO") or item.get("createTime")),
        "music_name": _get(item, "musicMeta.musicName"),
        "music_original": _get(item, "musicMeta.musicOriginal"),
        "is_slideshow": bool(item.get("isSlideshow")),
        "is_pinned": bool(item.get("isPinned")),
        "is_ad": bool(item.get("isAd")),
        "language": item.get("textLanguage"),
        "url": item.get("webVideoUrl"),
        "cover_url": _get(item, "videoMeta.coverUrl"),
        "views": _int(item.get("playCount")),
        "likes": _int(item.get("diggCount")),
        "comments": _int(item.get("commentCount")),
        "shares": _int(item.get("shareCount")),
        "saves": _int(item.get("collectCount")),
        "author": {
            "nickname": _get(item, "authorMeta.nickName"),
            "verified": bool(_get(item, "authorMeta.verified", False)),
            "bio": _get(item, "authorMeta.signature"),
            "bio_link": _get(item, "authorMeta.bioLink"),
            "followers": _int(_get(item, "authorMeta.fans")),
            "following": _int(_get(item, "authorMeta.following")),
            "hearts": _int(_get(item, "authorMeta.heart")),
            "video_count": _int(_get(item, "authorMeta.video")),
        },
    }


def normalize_profile(item: dict) -> dict | None:
    """A user-search result -> creator dict. Handles authorMeta.* and top-level name/fans/video shapes."""
    if not isinstance(item, dict) or item.get("errorCode") or item.get("error"):
        return None
    g = lambda key: _get(item, f"authorMeta.{key}", item.get(key))  # noqa: E731
    name = g("name")
    if not name or g("privateAccount"):
        return None
    return {"handle": str(name).lower().lstrip("@"), "nickname": g("nickName"), "verified": bool(g("verified")),
            "bio": g("signature"), "bio_link": g("bioLink"), "followers": _int(g("fans")), "following": _int(g("following")),
            "hearts": _int(g("heart")), "video_count": _int(g("video"))}


class ApifySource:
    def __init__(self, client=None):
        if client is None:
            from apify_client import ApifyClient
            client = ApifyClient(settings.APIFY_API_TOKEN)
        self.client = client

    def run_actor(self, run_input: dict, max_items: int) -> list[dict]:
        """Run the actor with a hard spending cap, then read its dataset."""
        run = self.client.actor(settings.APIFY_ACTOR).call(
            run_input=run_input,
            max_items=max_items,
            max_total_charge_usd=Decimal(str(settings.APIFY_MAX_SPEND_USD_PER_RUN)),
            run_timeout=timedelta(minutes=15),
            timeout=timedelta(minutes=16),
            logger=None,
        )
        if run is None:
            return []
        ds = getattr(run, "default_dataset_id", None) or (run.get("defaultDatasetId") if isinstance(run, dict) else None)
        if not ds:
            return []
        return list(self.client.dataset(ds).iterate_items())

    def profiles_input(self, handles: list[str], per_profile: int) -> dict:
        return {"profiles": handles, "resultsPerPage": per_profile, "shouldDownloadVideos": False,
                "shouldDownloadCovers": False, "shouldDownloadSlideshowImages": False,
                "shouldDownloadSubtitles": False}

    def hashtags_input(self, tags: list[str], per_tag: int) -> dict:
        return {"hashtags": tags, "resultsPerPage": per_tag, "shouldDownloadVideos": False,
                "shouldDownloadCovers": False, "shouldDownloadSlideshowImages": False,
                "shouldDownloadSubtitles": False}

    # ---- persistence ----
    def store(self, db: Session, raw: list[dict], *, origin_for) -> dict:
        """origin_for(handle) -> 'me' | 'peer' | 'niche'. Returns counts."""
        n_videos = n_skipped = 0
        seen_profiles: set[str] = set()
        today = today_utc()
        for item in raw:
            d = normalize_item(item)
            if d is None:
                n_skipped += 1
                continue
            origin = origin_for(d["handle"])
            a = d["author"]
            if d["handle"] not in seen_profiles:
                seen_profiles.add(d["handle"])
                upsert_creator(db, d["handle"], is_me=(origin == "me"), source="apify", nickname=a["nickname"],
                               verified=a["verified"], bio=a["bio"], bio_link=a["bio_link"])
                upsert_profile_snapshot(db, d["handle"], today, source="apify", followers=a["followers"],
                                        following=a["following"], hearts=a["hearts"], video_count=a["video_count"])
            upsert_video(db, d, origin=origin, source="apify")
            db.flush()
            upsert_metric(db, d["video_id"], today, source="apify", views=d["views"], likes=d["likes"],
                          comments=d["comments"], shares=d["shares"], saves=d["saves"])
            n_videos += 1
        db.commit()
        return {"videos": n_videos, "skipped": n_skipped, "creators": len(seen_profiles)}

    def search_input(self, queries: list[str], per_query: int) -> dict:
        return {"searchQueries": queries, "searchSection": "/user", "maxProfilesPerQuery": per_query,
                "shouldDownloadVideos": False, "shouldDownloadCovers": False}
