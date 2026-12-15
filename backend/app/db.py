"""Database models (SQLAlchemy 2.x). All datetimes are stored as naive UTC."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import JSON, inspect, text, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Creator(Base):
    __tablename__ = "creators"
    handle: Mapped[str] = mapped_column(String, primary_key=True)
    is_me: Mapped[bool] = mapped_column(Boolean, default=False)
    nickname: Mapped[str | None] = mapped_column(String)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    bio: Mapped[str | None] = mapped_column(Text)
    bio_link: Mapped[str | None] = mapped_column(String)
    source: Mapped[str] = mapped_column(String, default="apify")  # apify | official | demo
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ProfileSnapshot(Base):
    """One row per creator per day -> follower growth over time."""
    __tablename__ = "profile_snapshots"
    __table_args__ = (UniqueConstraint("handle", "day", name="uq_profile_day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handle: Mapped[str] = mapped_column(String, index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    followers: Mapped[int | None] = mapped_column(Integer)
    following: Mapped[int | None] = mapped_column(Integer)
    hearts: Mapped[int | None] = mapped_column(Integer)
    video_count: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String, default="apify")


class Video(Base):
    __tablename__ = "videos"
    video_id: Mapped[str] = mapped_column(String, primary_key=True)
    handle: Mapped[str] = mapped_column(String, index=True)
    origin: Mapped[str] = mapped_column(String, default="me")  # me | peer | niche
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    duration_s: Mapped[int | None] = mapped_column(Integer)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    music_name: Mapped[str | None] = mapped_column(String)
    music_original: Mapped[bool | None] = mapped_column(Boolean)
    is_slideshow: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ad: Mapped[bool] = mapped_column(Boolean, default=False)
    is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)
    mentions: Mapped[list] = mapped_column(JSON, default=list)
    language: Mapped[str | None] = mapped_column(String)
    url: Mapped[str | None] = mapped_column(String)
    cover_url: Mapped[str | None] = mapped_column(String)
    source: Mapped[str] = mapped_column(String, default="apify")
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class VideoMetric(Base):
    """One row per video per day -> lets us measure velocity (views gained per day)."""
    __tablename__ = "video_metrics"
    __table_args__ = (UniqueConstraint("video_id", "day", name="uq_metric_day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[str] = mapped_column(String, ForeignKey("videos.video_id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    saves: Mapped[int | None] = mapped_column(Integer)  # NULL = unknown (official API has no saves)
    source: Mapped[str] = mapped_column(String, default="apify")


class StudioVideoStat(Base):
    """Per-video numbers only you can see (TikTok Studio export): retention + traffic sources."""
    __tablename__ = "studio_video_stats"
    video_id: Mapped[str] = mapped_column(String, primary_key=True)
    avg_watch_s: Mapped[float | None] = mapped_column(Float)
    full_watch_pct: Mapped[float | None] = mapped_column(Float)
    total_watch_s: Mapped[float | None] = mapped_column(Float)
    new_followers: Mapped[int | None] = mapped_column(Integer)
    reach: Mapped[int | None] = mapped_column(Integer)
    traffic: Mapped[dict] = mapped_column(JSON, default=dict)  # {"for_you": 91.2, "search": 2.1, ...}
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StudioImport(Base):
    """Raw copy of every uploaded Studio file, so nothing is ever lost even if columns change."""
    __tablename__ = "studio_imports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    filename: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)  # content | overview | audience | unknown
    rows: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)


class StudioDaily(Base):
    __tablename__ = "studio_daily"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    views: Mapped[int | None] = mapped_column(Integer)
    profile_views: Mapped[int | None] = mapped_column(Integer)
    likes: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[int | None] = mapped_column(Integer)
    shares: Mapped[int | None] = mapped_column(Integer)
    net_followers: Mapped[int | None] = mapped_column(Integer)


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String, default="running")  # running | success | partial | failed
    trigger: Mapped[str] = mapped_column(String, default="manual")  # manual | schedule | catch-up | cli
    steps: Mapped[list] = mapped_column(JSON, default=list)


class Brief(Base):
    __tablename__ = "briefs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    run_id: Mapped[int | None] = mapped_column(Integer)
    ai_used: Mapped[bool] = mapped_column(Boolean, default=False)
    model: Mapped[str | None] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)  # {"brief": {...}, "facts": {...}}


class PlanItem(Base):
    __tablename__ = "plan_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brief_id: Mapped[int] = mapped_column(Integer, index=True)
    plan_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String, default="planned")  # planned | filmed | posted | skipped
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    script: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BrandLead(Base):
    """Tiny outreach CRM: who you pitched and where it stands."""
    __tablename__ = "brand_leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="idea")  # idea|pitched|replied|negotiating|won|lost
    vertical: Mapped[str | None] = mapped_column(String)
    contact: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(Text)
    pitch: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class CreatorWatch(Base):
    """Creators you decided to track as peers (or dismissed from suggestions). Adds to COMPETITOR_HANDLES."""
    __tablename__ = "creator_watch"
    handle: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, default="tracked")  # tracked | dismissed
    tier: Mapped[str] = mapped_column(String, default="local")  # local | international
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class OAuthToken(Base):
    """TikTok rotates refresh tokens on every refresh, so the latest one MUST be persisted."""
    __tablename__ = "oauth_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    access_token: Mapped[str] = mapped_column(Text, default="")
    refresh_token: Mapped[str] = mapped_column(Text, default="")
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    open_id: Mapped[str | None] = mapped_column(String)
    scope: Mapped[str | None] = mapped_column(String)


_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30} if _is_sqlite else {},
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # WAL lets the dashboard read while a run writes
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


_NEW_COLUMNS = [("creator_watch", "tier", "VARCHAR DEFAULT 'local'"), ("videos", "is_sponsored", "BOOLEAN DEFAULT 0"), ("videos", "mentions", "JSON")]


def migrate(eng=None) -> None:
    """create_all never alters existing tables, so add columns introduced after a user's DB was created."""
    eng = eng or engine
    insp = inspect(eng)
    with eng.begin() as c:
        for table, col, ddl in _NEW_COLUMNS:
            if table in insp.get_table_names() and col not in [x["name"] for x in insp.get_columns(table)]:
                c.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def init_db() -> None:
    Base.metadata.create_all(engine)
    migrate()
