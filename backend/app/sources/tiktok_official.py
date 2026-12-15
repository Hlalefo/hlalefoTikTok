"""Official TikTok Display API connector (your OWN account only).

Contract VERIFIED against TikTok's current developer docs (pages last updated Aug-Nov 2026):
  * GET  https://open.tiktokapis.com/v2/user/info/?fields=...   header Authorization: Bearer <token>
        response {"data": {"user": {...}}, "error": {"code": "ok", "message": "", "log_id": "..."}}
        follower_count / following_count / likes_count / video_count need scope user.info.stats
        (NOT user.info.basic: after TikTok's scope migration, asking for them without the scope returns scope_not_authorized)
  * POST https://open.tiktokapis.com/v2/video/list/?fields=...  body {"cursor": ms-timestamp, "max_count": <=20}
        response {"data": {"videos": [...], "cursor": int, "has_more": bool}, "error": {...}}; scope video.list;
        TikTok may return fewer than max_count even when has_more is true (we keep paging while has_more).
  * POST https://open.tiktokapis.com/v2/oauth/token/  (x-www-form-urlencoded) ; access token 2h, refresh token 180d, refresh tokens ROTATE.
  * Error codes: access_token_invalid (401, refresh and retry), scope_not_authorized (401), scope_permission_missed (400),
    rate_limit_exceeded (429), invalid_params (400), internal_error (500).
Video fields: id, create_time, title, video_description, duration, cover_image_url, share_url, like_count, comment_count,
share_count, view_count. NO saves / watch time / retention / audience -> use the Studio import for those.

Not run against a live TikTok app from my sandbox (no credentials, and the network is blocked). Run `python -m app.cli doctor` on
your machine: it calls these endpoints with YOUR token and tells you pass/fail per step.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..db import OAuthToken, utcnow
from ..store import today_utc, upsert_creator, upsert_metric, upsert_profile_snapshot, upsert_video

BASE = "https://open.tiktokapis.com/v2"
VIDEO_FIELDS = "id,create_time,title,video_description,duration,cover_image_url,share_url,like_count,comment_count,share_count,view_count"
STATS_FIELDS = "open_id,display_name,follower_count,following_count,likes_count,video_count"
BASIC_FIELDS = "open_id,display_name"
SCOPE_ERRORS = {"scope_not_authorized", "scope_permission_missed"}
SCOPE_HELP = {
    "user": "Follower/like/video counts need the user.info.stats permission. In your TikTok developer app add scope user.info.stats, "
            "submit it for review, then re-authorise (TikTok: 'User Info APIs Scope Migration').",
    "video": "Listing your videos needs the video.list permission. Add it to your developer app and re-authorise.",
}


class OfficialApiError(RuntimeError):
    def __init__(self, msg: str, code: str | None = None):
        super().__init__(msg)
        self.code = code


def _token_row(db: Session) -> OAuthToken | None:
    row = db.get(OAuthToken, 1)
    if row is None and settings.TIKTOK_REFRESH_TOKEN:
        row = OAuthToken(id=1, refresh_token=settings.TIKTOK_REFRESH_TOKEN)
        db.add(row)
        db.commit()
    return row


def _save_token_response(db: Session, row: OAuthToken, data: dict) -> None:
    now = utcnow()
    row.access_token = data["access_token"]
    row.refresh_token = data.get("refresh_token", row.refresh_token)  # rotated!
    row.access_expires_at = now + timedelta(seconds=int(data.get("expires_in", 7200)))
    if data.get("refresh_expires_in"):
        row.refresh_expires_at = now + timedelta(seconds=int(data["refresh_expires_in"]))
    row.open_id = data.get("open_id", row.open_id)
    row.scope = data.get("scope", row.scope)
    db.commit()


def exchange_code(db: Session, code: str, redirect_uri: str, http: httpx.Client | None = None) -> dict:
    """One-time: turn the authorization code from TikTok's Login Kit redirect into tokens."""
    http = http or httpx.Client(timeout=30)
    r = http.post(f"{BASE}/oauth/token/", data={
        "client_key": settings.TIKTOK_CLIENT_KEY, "client_secret": settings.TIKTOK_CLIENT_SECRET,
        "code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri})
    data = r.json()
    if r.status_code != 200 or "access_token" not in data:
        raise OfficialApiError(f"token exchange failed: {data.get('error_description') or data}")
    row = db.get(OAuthToken, 1) or OAuthToken(id=1)
    db.add(row)
    _save_token_response(db, row, data)
    return {"open_id": row.open_id, "scope": row.scope}


def get_access_token(db: Session, http: httpx.Client | None = None, force: bool = False) -> str:
    row = _token_row(db)
    if row is None or not row.refresh_token:
        raise OfficialApiError("No TikTok refresh token yet. Run: python -m app.cli tiktok-exchange <code> <redirect_uri>")
    if (not force and row.access_token and row.access_expires_at and row.access_expires_at > utcnow() + timedelta(minutes=5)):
        return row.access_token
    http = http or httpx.Client(timeout=30)
    r = http.post(f"{BASE}/oauth/token/", data={
        "client_key": settings.TIKTOK_CLIENT_KEY, "client_secret": settings.TIKTOK_CLIENT_SECRET,
        "grant_type": "refresh_token", "refresh_token": row.refresh_token})
    data = r.json()
    if r.status_code != 200 or "access_token" not in data:
        raise OfficialApiError(f"token refresh failed: {data.get('error_description') or data}. If the refresh token expired (180 days) re-authorise.")
    _save_token_response(db, row, data)
    return row.access_token


def _request(db: Session, http: httpx.Client, state: dict, method: str, path: str, **kw) -> dict:
    """One API call with TikTok's documented error handling (refresh+retry on access_token_invalid)."""
    for attempt in (0, 1):
        r = http.request(method, f"{BASE}{path}", headers={"Authorization": f"Bearer {state['token']}"}, **kw)
        try:
            body = r.json()
        except ValueError:
            raise OfficialApiError(f"{path}: non-JSON response (HTTP {r.status_code})") from None
        err = body.get("error") or {}
        code = err.get("code")
        if r.status_code == 200 and code in (None, "", "ok"):
            return body
        if code == "access_token_invalid" and attempt == 0:
            state["token"] = get_access_token(db, http, force=True)
            continue
        if code == "rate_limit_exceeded" or r.status_code == 429:
            raise OfficialApiError("TikTok rate limit hit. Try again later.", "rate_limit_exceeded")
        raise OfficialApiError(f"{path}: {err.get('message') or body} (code={code}, log_id={err.get('log_id')})", code)
    raise OfficialApiError(f"{path}: token still invalid after refresh", "access_token_invalid")


def sync_own_account(db: Session, http: httpx.Client | None = None, max_pages: int = 50) -> dict:
    http = http or httpx.Client(timeout=30)
    state = {"token": get_access_token(db, http)}
    today = today_utc()
    warnings: list[str] = []

    # ---- profile numbers (degrade gracefully if the stats scope was never authorised) ----
    try:
        body = _request(db, http, state, "GET", "/user/info/", params={"fields": STATS_FIELDS})
    except OfficialApiError as e:
        if e.code not in SCOPE_ERRORS:
            raise
        warnings.append(SCOPE_HELP["user"])
        body = _request(db, http, state, "GET", "/user/info/", params={"fields": BASIC_FIELDS})
    u = (body.get("data") or {}).get("user") or {}
    upsert_creator(db, settings.me, is_me=True, source="official", nickname=u.get("display_name"))
    if u.get("follower_count") is not None:
        upsert_profile_snapshot(db, settings.me, today, source="official", followers=u.get("follower_count"),
                                following=u.get("following_count"), hearts=u.get("likes_count"), video_count=u.get("video_count"))

    # ---- videos (<=20 per page; TikTok may return fewer even when has_more is true) ----
    cursor, n, pages = None, 0, 0
    while pages < max_pages:
        payload: dict = {"max_count": 20}
        if cursor is not None:
            payload["cursor"] = cursor
        try:
            body = _request(db, http, state, "POST", "/video/list/", params={"fields": VIDEO_FIELDS}, json=payload)
        except OfficialApiError as e:
            if e.code in SCOPE_ERRORS:
                raise OfficialApiError(SCOPE_HELP["video"], e.code) from e
            raise
        data = body.get("data") or {}
        for v in data.get("videos") or []:
            caption = v.get("video_description") or v.get("title") or ""
            d = {
                "video_id": str(v["id"]), "handle": settings.me, "caption": caption,
                "hashtags": [t.lower() for t in re.findall(r"#(\w+)", caption)],
                "duration_s": v.get("duration"),
                "posted_at": datetime.fromtimestamp(v["create_time"], timezone.utc).replace(tzinfo=None) if v.get("create_time") else None,
                "url": v.get("share_url"), "cover_url": v.get("cover_image_url"),
            }
            upsert_video(db, d, origin="me", source="official")
            db.flush()
            upsert_metric(db, d["video_id"], today, source="official", views=v.get("view_count"),
                          likes=v.get("like_count"), comments=v.get("comment_count"), shares=v.get("share_count"))
            n += 1
        db.commit()
        if not data.get("has_more"):
            break
        cursor = data.get("cursor")
        pages += 1
    return {"videos": n, "followers": u.get("follower_count"), "warnings": warnings}
