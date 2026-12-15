"""FastAPI app. Run:  uvicorn app.main:app --reload --port 8000"""
from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, analytics, discovery, insights as ins, llm, pipeline, scheduler
from .config import settings
from .db import Brief, BrandLead, PipelineRun, PlanItem, SessionLocal, StudioImport, init_db, utcnow
from .sources import demo


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="CreatorPulse", version="2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _run_dict(r: PipelineRun | None) -> dict | None:
    if not r:
        return None
    return {"id": r.id, "status": r.status, "trigger": r.trigger, "started_at": r.started_at.isoformat() + "Z",
            "finished_at": r.finished_at.isoformat() + "Z" if r.finished_at else None, "steps": r.steps}


def _status(db: Session) -> dict:
    age = pipeline.last_success_age_hours(db)
    return {
        "running": pipeline.is_running(), "last_run": _run_dict(pipeline.last_run(db)),
        "hours_since_success": age, "stale": age is None or age > settings.STALE_AFTER_HOURS,
        "next_scheduled": scheduler.next_run_iso(), "handle": settings.me, "timezone": settings.TIMEZONE,
        "sources": {
            "official_api": settings.official_api_configured, "apify": settings.apify_configured, "demo_mode": settings.DEMO_MODE,
            "peers_configured": len(discovery.active_peers(db)), "niche_hashtags": settings.hashtags,
            "studio_import": db.scalar(select(StudioImport.id).limit(1)) is not None,
        },
        "discovery_running": discovery.state["running"], "llm": llm.status(), "daily_run_hour": settings.DAILY_RUN_HOUR,
    }


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/status")
def status(db: Session = Depends(get_db)):
    return _status(db)


@app.post("/api/run", status_code=202)
def run_now():
    if not pipeline.run_in_background("manual"):
        raise HTTPException(409, "A run is already in progress")
    return {"started": True}


@app.get("/api/doctor")
def doctor_endpoint(db: Session = Depends(get_db)):
    from .doctor import run_checks, summary
    res = run_checks(db)
    return {"results": res, **summary(res)}


@app.get("/api/runs")
def runs(limit: int = 15, db: Session = Depends(get_db)):
    rows = db.scalars(select(PipelineRun).order_by(PipelineRun.id.desc()).limit(min(limit, 50))).all()
    return [_run_dict(r) for r in rows]


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    f = analytics.compute_all(db)
    i = ins.build_insights(f)
    brief_row = db.scalar(select(Brief).order_by(Brief.id.desc()).limit(1))
    plan = []
    if brief_row:
        items = db.scalars(select(PlanItem).where(PlanItem.brief_id == brief_row.id).order_by(PlanItem.plan_date, PlanItem.id)).all()
        plan = [{"id": p.id, "plan_date": p.plan_date.isoformat(), "status": p.status, "has_script": p.script is not None, **p.payload} for p in items]
    return {
        "status": _status(db), "analytics": f, "insights": i, "readiness": ins.readiness(f), "media_kit": ins.media_kit(f),
        "brief": ({"created_at": brief_row.created_at.isoformat() + "Z", "ai_used": brief_row.ai_used, "model": brief_row.model,
                   **brief_row.payload.get("brief", {})} if brief_row else None),
        "plan": plan, "leads": _leads(db), "discovery": discovery.candidates(db),
    }


class WatchBody(BaseModel):
    handle: str = Field(min_length=1, max_length=60)
    status: str = Field(pattern="^(tracked|dismissed|remove)$")
    tier: str = Field(default="local", pattern="^(local|international)$")


@app.post("/api/watch")
def watch(body: WatchBody, db: Session = Depends(get_db)):
    try:
        discovery.set_watch(db, body.handle, body.status, body.tier)
    except ValueError:
        raise HTTPException(422, "Invalid handle")
    return discovery.candidates(db)


class DiscoverBody(BaseModel):
    queries: list[str] | None = None


@app.post("/api/discover", status_code=202)
def discover(body: DiscoverBody):
    if not settings.apify_configured:
        raise HTTPException(400, "Searching TikTok needs APIFY_API_TOKEN in backend/.env")
    if not discovery.run_search_in_background(body.queries):
        raise HTTPException(409, "A search is already running")
    return {"started": True}


class StatusBody(BaseModel):
    status: str = Field(pattern="^(planned|filmed|posted|skipped)$")


@app.post("/api/plan/{item_id}/status")
def plan_status(item_id: int, body: StatusBody, db: Session = Depends(get_db)):
    p = db.get(PlanItem, item_id)
    if not p:
        raise HTTPException(404)
    p.status = body.status
    db.commit()
    return {"ok": True}


@app.post("/api/plan/{item_id}/script")
def plan_script(item_id: int, regenerate: bool = False, db: Session = Depends(get_db)):
    p = db.get(PlanItem, item_id)
    if not p:
        raise HTTPException(404)
    if p.script is None or regenerate:
        f = analytics.compute_all(db)
        facts = ai.compact_facts(f, ins.build_insights(f))
        script, used = ai.make_script(p.payload, facts)
        p.script = {**script, "_ai": used}
        db.commit()
    return p.script


@app.post("/api/import/studio")
async def import_studio(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from .sources.studio_csv import import_studio_file
    name = file.filename or "upload"
    if not name.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(400, "Upload a .csv or .xlsx exported from TikTok Studio")
    content = await file.read()
    if len(content) > 15_000_000:
        raise HTTPException(413, "File too large")
    try:
        return import_studio_file(db, content, name)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        raise HTTPException(422, f"Could not read this file: {type(e).__name__}: {str(e)[:200]}")


@app.get("/api/imports")
def imports(db: Session = Depends(get_db)):
    rows = db.scalars(select(StudioImport).order_by(StudioImport.id.desc()).limit(20)).all()
    return [{"id": r.id, "filename": r.filename, "kind": r.kind, "imported_at": r.imported_at.isoformat() + "Z",
             "summary": r.summary, "preview": r.rows[:5]} for r in rows]


class PitchBody(BaseModel):
    brand: str = Field(min_length=1, max_length=80)
    vertical: str = "Beauty & Skincare"
    deliverables: str = "1x TikTok video"
    notes: str = ""
    save_lead: bool = True


@app.post("/api/pitch")
def pitch(body: PitchBody, db: Session = Depends(get_db)):
    f = analytics.compute_all(db)
    p, used = ai.make_pitch(body.brand, body.vertical, body.deliverables, body.notes, ins.media_kit(f))
    p["_ai"] = used
    if body.save_lead:
        db.add(BrandLead(brand=body.brand, vertical=body.vertical, status="idea", pitch=p))
        db.commit()
    return p


def _leads(db: Session):
    rows = db.scalars(select(BrandLead).order_by(BrandLead.updated_at.desc())).all()
    return [{"id": l.id, "brand": l.brand, "status": l.status, "vertical": l.vertical, "contact": l.contact, "notes": l.notes,
             "pitch": l.pitch, "updated_at": l.updated_at.isoformat() + "Z"} for l in rows]


class LeadBody(BaseModel):
    brand: str | None = None
    status: str | None = Field(default=None, pattern="^(idea|pitched|replied|negotiating|won|lost)$")
    contact: str | None = None
    notes: str | None = None


@app.post("/api/leads")
def add_lead(body: LeadBody, db: Session = Depends(get_db)):
    if not body.brand:
        raise HTTPException(422, "brand required")
    db.add(BrandLead(brand=body.brand, status=body.status or "idea", contact=body.contact, notes=body.notes))
    db.commit()
    return _leads(db)


@app.patch("/api/leads/{lead_id}")
def patch_lead(lead_id: int, body: LeadBody, db: Session = Depends(get_db)):
    l = db.get(BrandLead, lead_id)
    if not l:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(l, k, v)
    l.updated_at = utcnow()
    db.commit()
    return _leads(db)


@app.delete("/api/leads/{lead_id}")
def del_lead(lead_id: int, db: Session = Depends(get_db)):
    l = db.get(BrandLead, lead_id)
    if l:
        db.delete(l)
        db.commit()
    return _leads(db)


@app.get("/api/export/videos.csv")
def export_csv(db: Session = Depends(get_db)):
    rows = analytics.compute_all(db).get("videos", [])
    buf = io.StringIO()
    cols = ["video_id", "posted_at", "url", "caption", "duration_s", "views", "likes", "comments", "shares", "saves", "er",
            "pillar", "format", "hook", "outlier_x", "avg_watch_s", "full_watch_pct"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=my_tiktok_videos_{date.today()}.csv"})
