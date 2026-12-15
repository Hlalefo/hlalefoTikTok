"""Once-a-day loop + catch-up if the laptop was off at run time."""
from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from .config import settings
from .db import SessionLocal
from . import pipeline

_sched: BackgroundScheduler | None = None


def start() -> None:
    global _sched
    if _sched:
        return
    _sched = BackgroundScheduler(timezone=settings.TIMEZONE)
    # misfire_grace_time: if the machine wakes up late, still run (up to 6h late)
    _sched.add_job(lambda: pipeline.run_in_background("schedule"), "cron", hour=settings.DAILY_RUN_HOUR, minute=0,
                   id="daily", misfire_grace_time=6 * 3600, coalesce=True)
    _sched.start()
    if settings.CATCH_UP_ON_STARTUP:
        db = SessionLocal()
        try:
            age = pipeline.last_success_age_hours(db)
        finally:
            db.close()
        if age is None or age > settings.STALE_AFTER_HOURS:
            pipeline.run_in_background("catch-up")


def stop() -> None:
    global _sched
    if _sched:
        _sched.shutdown(wait=False)
        _sched = None


def next_run_iso() -> str | None:
    if not _sched:
        return None
    j = _sched.get_job("daily")
    return j.next_run_time.isoformat() if j and j.next_run_time else None
