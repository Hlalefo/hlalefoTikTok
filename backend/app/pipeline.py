"""The daily loop: ingest -> analyse -> brief + plan. Runs in a background thread so the UI never times out."""
from __future__ import annotations

import re
import threading
from datetime import timedelta

from sqlalchemy import select

from . import ai, analytics, insights as ins
from .config import settings
from .db import Brief, PipelineRun, PlanItem, SessionLocal, init_db, utcnow
from .sources import demo
from .discovery import active_peers

_lock = threading.Lock()
_SECRET = re.compile(r"(apify_api_\w+|act\.[\w-]+|rft\.[\w-]+|client_secret=[^&\s]+)", re.I)


def redact(s: str) -> str:
    return _SECRET.sub("***", str(s))[:300]


def is_running() -> bool:
    return _lock.locked()


def _step(db, run: PipelineRun, name: str, fn):
    """Run one step; record success/failure without ever killing the whole run."""
    entry = {"name": name, "status": "running", "detail": ""}
    run.steps = [*run.steps, dict(entry)]  # copy: never mutate a dict SQLAlchemy already holds
    db.commit()
    try:
        detail = fn()
        entry.update(status="done", detail=str(detail) if detail is not None else "")
        ok = True
    except Exception as e:  # noqa: BLE001
        entry.update(status="failed", detail=redact(f"{type(e).__name__}: {e}"))
        ok = False
    run.steps = [*run.steps[:-1], dict(entry)]
    db.commit()
    return ok


def _skip(db, run, name, why):
    run.steps = [*run.steps, {"name": name, "status": "skipped", "detail": why}]
    db.commit()


def run_pipeline(trigger: str = "manual") -> int | None:
    """Blocking. Returns run id, or None if another run is already in progress."""
    if not _lock.acquire(blocking=False):
        return None
    db = SessionLocal()
    try:
        init_db()
        run = PipelineRun(trigger=trigger)
        db.add(run)
        db.commit()
        real_ok = False
        any_fail = False

        # 1) official API (own account)
        if settings.official_api_configured:
            from .sources import tiktok_official as off
            ok = _step(db, run, "TikTok official API (your account)", lambda: off.sync_own_account(db))
            real_ok |= ok
            any_fail |= not ok
        else:
            _skip(db, run, "TikTok official API (your account)", "not configured (optional)")

        # 2) Apify
        if settings.apify_configured:
            from .sources.apify_source import ApifySource
            src = ApifySource()
            me = settings.me
            peer_list = active_peers(db)
            origin = lambda h: "me" if h == me else ("peer" if h in peer_list else "niche")  # noqa: E731

            def own():
                raw = src.run_actor(src.profiles_input([me], settings.OWN_POSTS_TO_SCRAPE), settings.OWN_POSTS_TO_SCRAPE)
                return src.store(db, raw, origin_for=origin)
            ok = _step(db, run, "Scrape your profile (saves + full history)", own)
            real_ok |= ok
            any_fail |= not ok
            if settings.SCRAPE_PEERS and peer_list:
                def peers():
                    raw = src.run_actor(src.profiles_input(peer_list, settings.PEER_POSTS_TO_SCRAPE),
                                        settings.PEER_POSTS_TO_SCRAPE * len(peer_list))
                    return src.store(db, raw, origin_for=origin)
                ok = _step(db, run, f"Scrape {len(peer_list)} peer creators", peers)
                real_ok |= ok
                any_fail |= not ok
            else:
                _skip(db, run, "Scrape peer creators", "no peers yet: track some in Niche → Discover" if not peer_list else "SCRAPE_PEERS=false")
            if settings.SCRAPE_NICHE_HASHTAGS and settings.hashtags:
                def tags():
                    raw = src.run_actor(src.hashtags_input(settings.hashtags, settings.HASHTAG_POSTS_TO_SCRAPE),
                                        settings.HASHTAG_POSTS_TO_SCRAPE * len(settings.hashtags))
                    return src.store(db, raw, origin_for=origin)
                ok = _step(db, run, f"Scan {len(settings.hashtags)} niche hashtags", tags)
                real_ok |= ok
                any_fail |= not ok
        else:
            _skip(db, run, "Apify scraping (peers, niche, saves)", "APIFY_API_TOKEN not set (optional)")

        # 3) demo / purge
        if real_ok and demo.has_demo_data(db):
            _step(db, run, "Remove demo data (real data arrived)", lambda: demo.purge_demo(db))
        elif settings.DEMO_MODE and not demo.has_real_data(db) and not demo.has_demo_data(db):
            _step(db, run, "Load demo data", lambda: demo.seed_demo(db))

        # 4) analyse + brief + plan
        holder: dict = {}

        def analyse():
            f = analytics.compute_all(db)
            holder["f"] = f
            holder["ins"] = ins.build_insights(f)
            holder["ready"] = ins.readiness(f)
            return f"{len(holder['ins'])} insights, {f.get('kpis', {}).get('videos_total', 0)} videos"
        ok = _step(db, run, "Analyse performance", analyse)
        any_fail |= not ok
        if ok:
            def brief():
                f, i, r = holder["f"], holder["ins"], holder["ready"]
                facts = ai.compact_facts(f, i, r)
                b, used = ai.make_brief(facts, i)
                plan, used_plan = ai.make_plan(f, facts)
                rec = Brief(run_id=run.id, ai_used=used or used_plan, model=settings.OLLAMA_MODEL if (used or used_plan) else "rule-based",
                            payload={"brief": b, "insights": i, "readiness": r, "plan_ai": used_plan})
                db.add(rec)
                db.flush()
                for idea in plan:
                    from datetime import date
                    db.add(PlanItem(brief_id=rec.id, plan_date=date.fromisoformat(idea["plan_date"]), payload=idea))
                db.commit()
                return f"{'AI' if (used or used_plan) else 'rule-based'} brief + {len(plan)} ideas"
            ok = _step(db, run, "Write daily brief + content plan", brief)
            any_fail |= not ok

        run.status = "failed" if not real_ok and not settings.DEMO_MODE and not demo.has_demo_data(db) and any_fail else ("partial" if any_fail else "success")
        run.finished_at = utcnow()
        db.commit()
        return run.id
    finally:
        db.close()
        _lock.release()


def run_in_background(trigger: str = "manual") -> bool:
    if is_running():
        return False
    threading.Thread(target=run_pipeline, args=(trigger,), daemon=True, name="pipeline").start()
    return True


def last_run(db) -> PipelineRun | None:
    return db.scalar(select(PipelineRun).order_by(PipelineRun.id.desc()).limit(1))


def last_success_age_hours(db) -> float | None:
    r = db.scalar(select(PipelineRun).where(PipelineRun.status.in_(["success", "partial"])).order_by(PipelineRun.id.desc()).limit(1))
    if not r or not r.finished_at:
        return None
    return (utcnow() - r.finished_at) / timedelta(hours=1)
