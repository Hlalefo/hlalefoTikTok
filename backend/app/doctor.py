"""Self-check. Verifies YOUR real setup on YOUR machine, because I cannot reach TikTok or Apify from where this was built.

Run:  python -m app.cli doctor      (or press "Run self-check" in the Data tab)
It never scrapes and never spends Apify credits: Apify inputs are checked with the platform's own validate_input endpoint.
"""
from __future__ import annotations

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import llm
from .config import settings
from .db import StudioImport

PASS, WARN, FAIL, SKIP = "pass", "warn", "fail", "skip"


def _r(level: str, label: str, detail: str = "", fix: str = "") -> dict:
    return {"level": level, "label": label, "detail": detail, "fix": fix}


def run_checks(db: Session, http: httpx.Client | None = None, apify=None) -> list[dict]:
    out: list[dict] = []
    # ---- basics
    if settings.me in ("your_handle", ""):
        out.append(_r(FAIL, "Your TikTok handle", "MY_TIKTOK_HANDLE is still the placeholder", "Set MY_TIKTOK_HANDLE in backend/.env"))
    else:
        out.append(_r(PASS, "Your TikTok handle", f"@{settings.me}"))
    try:
        db.execute(text("SELECT 1"))
        out.append(_r(PASS, "Database", settings.DATABASE_URL.split("///")[-1]))
    except Exception as e:  # noqa: BLE001
        out.append(_r(FAIL, "Database", str(e)[:150]))
    # ---- ollama
    st = llm.status()
    out.append(_r(PASS if st["ready"] else (WARN if st["enabled"] else SKIP), f"Local AI ({st['model']})", st["detail"],
                  "" if st["ready"] else "Install Ollama and run: ollama pull " + st["model"] + " (optional: rule-based briefs work without it)"))
    # ---- official API
    if not settings.official_api_configured:
        out.append(_r(SKIP, "TikTok official API", "TIKTOK_CLIENT_KEY/SECRET not set (optional)"))
    else:
        from .sources import tiktok_official as off
        http = http or httpx.Client(timeout=30)
        try:
            tok = off.get_access_token(db, http)
            out.append(_r(PASS, "TikTok token refresh", "access token obtained and the rotated refresh token was saved"))
            state = {"token": tok}
            try:
                body = off._request(db, http, state, "GET", "/user/info/", params={"fields": off.STATS_FIELDS})
                u = (body.get("data") or {}).get("user") or {}
                out.append(_r(PASS, "User info + stats", f"followers: {u.get('follower_count')}, videos: {u.get('video_count')}"))
            except off.OfficialApiError as e:
                if e.code in off.SCOPE_ERRORS:
                    out.append(_r(WARN, "User info + stats", "scope user.info.stats not authorised", off.SCOPE_HELP["user"]))
                else:
                    out.append(_r(FAIL, "User info + stats", str(e)[:200]))
            try:
                body = off._request(db, http, state, "POST", "/video/list/", params={"fields": off.VIDEO_FIELDS}, json={"max_count": 1})
                n = len((body.get("data") or {}).get("videos") or [])
                out.append(_r(PASS, "Video list", f"returned {n} video(s); response shape matches"))
            except off.OfficialApiError as e:
                out.append(_r(FAIL if e.code not in off.SCOPE_ERRORS else WARN, "Video list", str(e)[:200], off.SCOPE_HELP["video"] if e.code in off.SCOPE_ERRORS else ""))
        except off.OfficialApiError as e:
            out.append(_r(FAIL, "TikTok token refresh", str(e)[:200], "Re-authorise and run: python -m app.cli tiktok-exchange <code> <redirect_uri>"))
    # ---- apify
    if not settings.apify_configured:
        out.append(_r(SKIP, "Apify", "APIFY_API_TOKEN not set (optional)"))
    else:
        try:
            if apify is None:
                from apify_client import ApifyClient
                apify = ApifyClient(settings.APIFY_API_TOKEN)
            who = apify.user().get()
            out.append(_r(PASS, "Apify token", f"valid (user: {getattr(who, 'username', None) or 'ok'})"))
            actor = apify.actor(settings.APIFY_ACTOR)
            if actor.get() is None:
                out.append(_r(FAIL, f"Apify actor {settings.APIFY_ACTOR}", "not found", "Check APIFY_ACTOR in .env"))
            else:
                from .sources.apify_source import ApifySource
                src = ApifySource(client=apify)
                samples = {"profiles (your account + peers)": src.profiles_input([settings.me], 5),
                           "hashtags (niche scan)": src.hashtags_input(["grwm"], 5),
                           "user search (creator discovery)": src.search_input(["skincare routine"], 5)}
                for label, inp in samples.items():
                    try:
                        actor.validate_input(run_input=inp)
                        out.append(_r(PASS, f"Apify input · {label}", "accepted by the actor's own input schema"))
                    except Exception as e:  # noqa: BLE001
                        out.append(_r(FAIL, f"Apify input · {label}", str(e)[:220], "The actor's input fields changed; tell me this message and I will update app/sources/apify_source.py"))
        except Exception as e:  # noqa: BLE001
            out.append(_r(FAIL, "Apify", f"{type(e).__name__}: {str(e)[:160]}", "Check APIFY_API_TOKEN"))
    # ---- studio
    n = len(db.scalars(select(StudioImport.id)).all())
    out.append(_r(PASS if n else WARN, "TikTok Studio export", f"{n} file(s) imported" if n else "none imported yet",
                  "" if n else "Desktop TikTok Studio → Analytics → download, then upload in the Data tab (unlocks retention + 60-day history)"))
    return out


def summary(results: list[dict]) -> dict:
    return {"ok": not any(r["level"] == FAIL for r in results), "fails": sum(r["level"] == FAIL for r in results),
            "warns": sum(r["level"] == WARN for r in results)}
