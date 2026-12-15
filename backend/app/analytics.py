"""Deterministic analytics. No LLM here: every number on the dashboard comes from this file."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from .classify import GENERIC_TAGS, classify_format, classify_hook, classify_pillar, duration_bucket
from .config import settings
from .db import Creator, CreatorWatch, ProfileSnapshot, StudioDaily, StudioVideoStat, Video, VideoMetric, utcnow

TZ = ZoneInfo(settings.TIMEZONE)
MATURE_DAYS = settings.MATURE_DAYS  # a video younger than this is still collecting views, so it is excluded from baselines
MILESTONES = [500, 1_000, 2_500, 5_000, 10_000, 25_000, 50_000, 100_000]
BLOCKS = [(6, 11, "Morning 6-11"), (11, 15, "Midday 11-15"), (15, 18, "Afternoon 15-18"), (18, 22, "Evening 18-22")]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# ───────────────────────── helpers ─────────────────────────
def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp, datetime)):
        return None if pd.isna(o) else o.isoformat()
    if isinstance(o, date):
        return o.isoformat()
    if o is pd.NaT or o is pd.NA:
        return None
    return o


def med(s) -> float | None:
    s = pd.to_numeric(pd.Series(s), errors="coerce").dropna()
    return float(s.median()) if len(s) else None


def confidence(n: int) -> str:
    return "high" if n >= 12 else "medium" if n >= 5 else "low"


def block_of(hour: int) -> str:
    for lo, hi, label in BLOCKS:
        if lo <= hour < hi:
            return label
    return "Late night 22-6"


# ───────────────────────── frames ─────────────────────────
def tier_map(db: Session) -> dict[str, str]:
    """handle -> 'local' | 'international' for every tracked peer (env + the Track button)."""
    t = {h: "local" for h in settings.peers}
    for h in settings.INTERNATIONAL_HANDLES:
        t[h.strip().lstrip("@").lower()] = "international"
    for w in db.scalars(select(CreatorWatch).where(CreatorWatch.status == "tracked")).all():
        t[w.handle] = w.tier or "local"
    return t

def latest_followers(db: Session) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    rows = db.scalars(select(ProfileSnapshot).order_by(ProfileSnapshot.day)).all()
    for r in rows:
        if r.followers is not None:
            out[r.handle] = r.followers
    return out


def build_video_frame(db: Session, now: datetime | None = None) -> pd.DataFrame:
    now = now or utcnow()
    vids = db.scalars(select(Video)).all()
    if not vids:
        return pd.DataFrame()
    metrics: dict[str, list[VideoMetric]] = {}
    for m in db.scalars(select(VideoMetric).order_by(VideoMetric.day)).all():
        metrics.setdefault(m.video_id, []).append(m)
    studio = {s.video_id: s for s in db.scalars(select(StudioVideoStat)).all()}
    followers = latest_followers(db)

    rows = []
    for v in vids:
        ms = metrics.get(v.video_id, [])
        if not ms:
            continue
        last = ms[-1]
        prev = next((m for m in reversed(ms[:-1]) if (last.day - m.day).days >= 1), None)
        # carry the latest known saves forward (the official API has none, scrapers/Studio do)
        saves = next((m.saves for m in reversed(ms) if m.saves is not None), None)
        s = studio.get(v.video_id)
        rows.append({
            "video_id": v.video_id, "handle": v.handle, "origin": v.origin, "caption": v.caption or "",
            "hashtags": v.hashtags or [], "duration_s": v.duration_s, "posted_at": v.posted_at,
            "music_name": v.music_name, "music_original": v.music_original, "is_slideshow": v.is_slideshow,
            "is_pinned": v.is_pinned, "url": v.url, "cover_url": v.cover_url, "source": v.source,
            "is_sponsored": bool(v.is_sponsored), "mentions": v.mentions or [],
            "views": last.views, "likes": last.likes, "comments": last.comments, "shares": last.shares,
            "saves": saves, "metric_day": last.day,
            "views_prev": prev.views if prev else None,
            "days_between": (last.day - prev.day).days if prev else None,
            "avg_watch_s": s.avg_watch_s if s else None, "full_watch_pct": s.full_watch_pct if s else None,
            "new_followers": s.new_followers if s else None,
            "traffic_for_you": (s.traffic or {}).get("for_you") if s else None,
            "creator_followers": followers.get(v.handle),
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    tiers = tier_map(db)
    df["tier"] = [("me" if o == "me" else tiers.get(h, "local") if o == "peer" else "niche") for o, h in zip(df["origin"], df["handle"])]
    df["posted_at"] = pd.to_datetime(df["posted_at"])
    df["age_days"] = (pd.Timestamp(now) - df["posted_at"]).dt.total_seconds() / 86400
    local = df["posted_at"].dt.tz_localize("UTC").dt.tz_convert(TZ)
    df["posted_local"] = local
    df["hour"] = local.dt.hour
    df["dow"] = local.dt.day_of_week
    df["block"] = df["hour"].map(lambda h: block_of(int(h)) if pd.notna(h) else None)
    v = df["views"].replace(0, np.nan)
    saves0 = df["saves"].fillna(0)
    df["er"] = (df["likes"] + df["comments"] + df["shares"] + saves0) / v * 100
    df["er_includes_saves"] = df["saves"].notna()
    df["like_rate"] = df["likes"] / v * 100
    df["comment_rate"] = df["comments"] / v * 100
    df["share_rate"] = df["shares"] / v * 100
    df["save_rate"] = df["saves"] / v * 100
    df["pillar"] = [classify_pillar(c, h) for c, h in zip(df["caption"], df["hashtags"])]
    df["format"] = [classify_format(c, h) for c, h in zip(df["caption"], df["hashtags"])]
    df["hook"] = df["caption"].map(classify_hook)
    df["dur_bucket"] = df["duration_s"].map(duration_bucket)
    df["n_tags"] = df["hashtags"].map(len)
    df["caption_words"] = df["caption"].map(lambda c: len(str(c).split()))
    df["mature"] = df["age_days"] >= MATURE_DAYS
    df["avg_watch_ratio"] = df["avg_watch_s"] / df["duration_s"].replace(0, np.nan)
    df["velocity"] = np.where(df["views_prev"].notna() & (df["days_between"] > 0),
                              (df["views"] - df["views_prev"]) / df["days_between"].replace(0, np.nan), np.nan)
    df["reach_ratio"] = df["views"] / df["creator_followers"].replace(0, np.nan)
    # outlier multiplier = views / creator's own median over their last 30 mature videos
    df["baseline"] = np.nan
    for h, g in df[df["mature"] & (df["views"] > 0)].groupby("handle"):
        recent = g.sort_values("posted_at").tail(30)
        if len(recent) >= 5:
            df.loc[g.index, "baseline"] = float(recent["views"].median())
    df["outlier_x"] = df["views"] / df["baseline"]
    # a "breakout" is >=2x the creator's own norm; if there is no baseline (single hashtag hit) use reach vs followers
    df["breakout"] = (df["mature"] & ((df["outlier_x"] >= settings.BREAKOUT_X) | (df["baseline"].isna() & (df["reach_ratio"] >= settings.BREAKOUT_REACH_X)))).fillna(False)
    return df


def _group(df: pd.DataFrame, col: str, overall: float | None, min_n: int = 1) -> list[dict]:
    out = []
    g = df[df["mature"] & (df["views"] > 0)]
    for key, sub in g.groupby(col):
        if key in (None, "unknown") or len(sub) < min_n:
            continue
        mv = med(sub["views"])
        out.append({
            "key": key, "n": int(len(sub)), "median_views": mv, "median_er": med(sub["er"]),
            "median_save_rate": med(sub["save_rate"]), "median_share_rate": med(sub["share_rate"]),
            "lift": (mv / overall) if (mv and overall) else None, "confidence": confidence(len(sub)),
        })
    return sorted(out, key=lambda r: (r["median_views"] or 0), reverse=True)


# ───────────────────────── account-level ─────────────────────────
def follower_series(db: Session, handle: str) -> dict:
    rows = db.scalars(select(ProfileSnapshot).where(ProfileSnapshot.handle == handle).order_by(ProfileSnapshot.day)).all()
    pts = [{"day": r.day.isoformat(), "followers": r.followers} for r in rows if r.followers is not None]
    res: dict = {"series": pts, "current": pts[-1]["followers"] if pts else None}
    if not pts:
        return res

    def at_or_before(days_ago: int):
        target = date.fromisoformat(pts[-1]["day"]) - timedelta(days=days_ago)
        cands = [p for p in pts if date.fromisoformat(p["day"]) <= target]
        return cands[-1] if cands else None

    for d in (7, 30):
        base = at_or_before(d)
        res[f"delta_{d}d"] = (pts[-1]["followers"] - base["followers"]) if base else None
        res[f"pct_{d}d"] = ((pts[-1]["followers"] - base["followers"]) / base["followers"] * 100) if base and base["followers"] else None
    # projection: average daily gain over up to the last 21 days, only with >=7 days of history
    span_days = (date.fromisoformat(pts[-1]["day"]) - date.fromisoformat(pts[0]["day"])).days
    res["history_days"] = span_days
    if span_days >= 7:
        base = at_or_before(min(21, span_days)) or pts[0]
        days = max(1, (date.fromisoformat(pts[-1]["day"]) - date.fromisoformat(base["day"])).days)
        daily = (pts[-1]["followers"] - base["followers"]) / days
        res["avg_daily_gain"] = daily
        nxt = next((m for m in MILESTONES if m > pts[-1]["followers"]), None)
        res["next_milestone"] = nxt
        res["days_to_next_milestone"] = math.ceil((nxt - pts[-1]["followers"]) / daily) if nxt and daily > 0.05 else None
    return res


def cadence(me: pd.DataFrame, now: datetime | None = None) -> dict:
    now = now or utcnow()
    if me.empty:
        return {"posts_7d": 0, "posts_30d": 0, "per_week_28d": 0, "days_since_last": None, "weekly": [], "longest_gap_30d": None}
    ts = me["posted_at"].sort_values()
    age = lambda d: int((ts >= pd.Timestamp(now - timedelta(days=d))).sum())  # noqa: E731
    recent = ts[ts >= pd.Timestamp(now - timedelta(days=30))]
    gaps = recent.diff().dropna().dt.total_seconds() / 86400
    since_last = (pd.Timestamp(now) - ts.iloc[-1]).total_seconds() / 86400
    longest = float(max([gaps.max() if len(gaps) else 0, since_last]))
    weeks = []
    for w in range(11, -1, -1):
        end = now - timedelta(days=7 * w)
        start = end - timedelta(days=7)
        weeks.append({"week_start": start.date().isoformat(), "posts": int(((ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end))).sum())})
    return {"posts_7d": age(7), "posts_14d": age(14), "posts_30d": age(30), "per_week_28d": round(age(28) / 4, 2),
            "days_since_last": round(since_last, 1), "weekly": weeks, "longest_gap_30d": round(longest, 1)}


def time_heatmap(me: pd.DataFrame, overall: float | None) -> list[dict]:
    g = me[me["mature"] & (me["views"] > 0)]
    cells = []
    for (dow, block), sub in g.groupby(["dow", "block"]):
        mv = med(sub["views"])
        cells.append({"dow": int(dow), "day": DAYS[int(dow)], "block": block, "n": int(len(sub)), "median_views": mv,
                      "lift": (mv / overall) if (mv and overall) else None})
    return cells


def hashtag_lift(df: pd.DataFrame, overall: float | None, min_n: int = 3) -> list[dict]:
    g = df[df["mature"] & (df["views"] > 0)][["hashtags", "views", "er"]].explode("hashtags").dropna(subset=["hashtags"])
    out = []
    for tag, sub in g.groupby("hashtags"):
        if len(sub) < min_n:
            continue
        mv = med(sub["views"])
        out.append({"tag": tag, "n": int(len(sub)), "median_views": mv, "median_er": med(sub["er"]),
                    "lift": (mv / overall) if (mv and overall) else None, "generic": tag in GENERIC_TAGS})
    return sorted(out, key=lambda r: (r["lift"] or 0), reverse=True)


def sound_breakdown(df: pd.DataFrame, overall: float | None) -> dict:
    g = df[df["mature"] & (df["views"] > 0)]
    res = {"original": None, "other": None, "top": []}
    for label, mask in (("original", g["music_original"] == True), ("other", g["music_original"] == False)):  # noqa: E712
        sub = g[mask]
        if len(sub):
            mv = med(sub["views"])
            res[label] = {"n": int(len(sub)), "median_views": mv, "lift": (mv / overall) if (mv and overall) else None}
    for name, sub in g.groupby("music_name"):
        if name and len(sub) >= 2:
            res["top"].append({"sound": name, "n": int(len(sub)), "median_views": med(sub["views"])})
    res["top"].sort(key=lambda r: r["median_views"] or 0, reverse=True)
    res["top"] = res["top"][:8]
    return res


def video_rows(df: pd.DataFrame, limit: int = 300) -> list[dict]:
    cols = ["video_id", "handle", "caption", "url", "posted_at", "duration_s", "views", "likes", "comments", "shares",
            "saves", "er", "save_rate", "share_rate", "outlier_x", "velocity", "pillar", "format", "hook", "dur_bucket",
            "hashtags", "music_name", "age_days", "mature", "avg_watch_s", "full_watch_pct", "avg_watch_ratio",
            "traffic_for_you", "new_followers", "breakout", "reach_ratio", "creator_followers", "origin"]
    d = df.sort_values("posted_at", ascending=False).head(limit)[cols]
    return jsonable(d.to_dict(orient="records"))


# ───────────────────────── niche & peers ─────────────────────────
def peers_table(db: Session, df: pd.DataFrame, now: datetime | None = None) -> list[dict]:
    now = now or utcnow()
    rows = []
    creators = {c.handle: c for c in db.scalars(select(Creator)).all()}
    handles = [settings.me] + [h for h in df["handle"].unique() if h != settings.me and df[(df["handle"] == h)]["origin"].eq("peer").any()]
    for h in handles:
        sub = df[df["handle"] == h]
        if sub.empty:
            continue
        mature = sub[sub["mature"] & (sub["views"] > 0)]
        snaps = db.scalars(select(ProfileSnapshot).where(ProfileSnapshot.handle == h).order_by(ProfileSnapshot.day)).all()
        snaps = [s for s in snaps if s.followers is not None]
        f_now = snaps[-1].followers if snaps else None
        growth = None
        if len(snaps) >= 2 and snaps[0].followers:
            days = max(1, (snaps[-1].day - snaps[0].day).days)
            growth = (snaps[-1].followers - snaps[0].followers) / snaps[0].followers * 100 / days * 7  # % per week
        ts = sub["posted_at"]
        n28 = int((ts >= pd.Timestamp(now - timedelta(days=28))).sum())
        pill = mature["pillar"].value_counts()
        best = mature.sort_values("views", ascending=False).head(1)
        mv = med(mature["views"])
        rows.append({
            "handle": h, "tier": str(sub["tier"].iloc[0]), "is_me": h == settings.me, "nickname": getattr(creators.get(h), "nickname", None),
            "followers": f_now, "growth_pct_per_week": growth, "videos_scanned": int(len(sub)),
            "median_views": mv, "median_er": med(mature["er"]),
            "reach_ratio": (mv / f_now) if (mv and f_now) else None,
            "posts_per_week": round(n28 / 4, 2) if len(sub) else None,
            "top_pillar": pill.index[0] if len(pill) else None,
            "best_video_url": best["url"].iloc[0] if len(best) else None,
            "best_video_views": int(best["views"].iloc[0]) if len(best) else None,
        })
    return sorted(rows, key=lambda r: (r["is_me"] is False, -(r["followers"] or 0)))


def breakouts(df: pd.DataFrame, limit: int = 14) -> list[dict]:
    g = df[(df["origin"] != "me") & df["breakout"]].copy()
    if g.empty:
        return []
    g["score"] = g["outlier_x"].fillna(g["reach_ratio"] / 3 * 2)
    g = g.sort_values("score", ascending=False).head(limit)
    cols = ["video_id", "handle", "caption", "url", "views", "er", "save_rate", "share_rate", "outlier_x", "reach_ratio",
            "pillar", "format", "hook", "dur_bucket", "duration_s", "hour", "music_name", "hashtags", "origin", "creator_followers"]
    return jsonable(g[cols].to_dict(orient="records"))


def winning_patterns(df: pd.DataFrame) -> dict:
    """What do breakout videos in the niche share? lift = P(attribute | breakout) / P(attribute | all mature videos)."""
    pool = df[(df["origin"] != "me") & df["mature"] & (df["views"] > 0)]
    br = pool[pool["breakout"]]
    res: dict = {"n_breakouts": int(len(br)), "n_pool": int(len(pool)), "patterns": {}}
    if len(br) < 3 or len(pool) < 10:
        return res
    for col in ("pillar", "hook", "format", "dur_bucket", "block"):
        items = []
        for key, c_all in pool[col].value_counts().items():
            if key in (None, "Other", "unknown", "No caption hook"):
                continue
            c_br = int((br[col] == key).sum())
            p_all, p_br = c_all / len(pool), c_br / len(br)
            if c_br >= 2:
                items.append({"key": key, "breakout_share": p_br * 100, "overall_share": p_all * 100, "lift": p_br / p_all, "n": c_br})
        res["patterns"][col] = sorted(items, key=lambda r: r["lift"], reverse=True)[:5]
    return res


def niche_hashtags(df: pd.DataFrame, limit: int = 15) -> list[dict]:
    pool = df[(df["origin"] != "me") & df["mature"] & (df["views"] > 0)]
    overall = med(pool["views"])
    return [r for r in hashtag_lift(pool, overall, min_n=3) if not r["generic"]][:limit]


# ───────────────────────── aspiration: international vs local vs you ─────────────────────────
def _share(series: pd.Series, top: int = 3, skip=("Other", "unknown", "Statement", "No caption hook")) -> list[dict]:
    vc = series[~series.isin(skip)].value_counts(normalize=True).head(top)
    return [{"key": k_, "share": float(v) * 100} for k_, v in vc.items()]


def _group_profile(g: pd.DataFrame, now: datetime) -> dict:
    if g.empty:
        return {}
    per_creator = []
    for h, sub in g.groupby("handle"):
        per_creator.append(int((sub["posted_at"] >= pd.Timestamp(now - timedelta(days=28))).sum()) / 4)
    m = g[g["mature"] & (g["views"] > 0)]
    return {
        "creators": int(g["handle"].nunique()), "videos": int(len(g)),
        "posts_per_week": float(np.median(per_creator)) if per_creator else None,
        "median_duration_s": med(g["duration_s"]),
        "share_under_30s": float((g["duration_s"].dropna() < 30).mean() * 100) if g["duration_s"].notna().any() else None,
        "median_hashtags": med(g["n_tags"]), "median_caption_words": med(g["caption_words"]),
        "original_sound_share": float(g["music_original"].dropna().astype(float).mean() * 100) if g["music_original"].notna().any() else None,
        "sponsored_share": float(g["is_sponsored"].mean() * 100),
        "median_er": med(m["er"]), "median_save_rate": med(m["save_rate"]),
        "pillars": _share(g["pillar"]), "hooks": _share(g["hook"]), "formats": _share(g["format"]),
    }


METRIC_LABELS = [("posts_per_week", "Posts per week", "{:.1f}"), ("median_duration_s", "Typical length (s)", "{:.0f}"),
                 ("share_under_30s", "Videos under 30s (%)", "{:.0f}"), ("median_hashtags", "Hashtags per post", "{:.0f}"),
                 ("median_caption_words", "Caption length (words)", "{:.0f}"), ("original_sound_share", "Original audio (%)", "{:.0f}"),
                 ("sponsored_share", "Sponsored / gifted posts (%)", "{:.0f}"), ("median_er", "Engagement rate (%)", "{:.1f}")]


def aspiration(df: pd.DataFrame, now: datetime) -> dict:
    me = df[df["tier"] == "me"]
    loc = df[df["tier"] == "local"]
    intl = df[df["tier"] == "international"]
    res: dict = {"have_international": bool(len(intl)), "groups": {}, "rows": [], "differences": [], "brand_radar": [], "creators": [], "study_list": [],
                 "caveat": ("These numbers describe WHAT they post and how often. They cannot see lighting, set design, editing rhythm, colour grading or "
                            "storytelling. That part you learn by watching the study list below with the checklist.")}
    if intl.empty:
        return res
    gm, gl, gi = _group_profile(me, now), _group_profile(loc, now), _group_profile(intl, now)
    res["groups"] = {"me": gm, "local": gl, "international": gi}
    for key, label, fmt in METRIC_LABELS:
        res["rows"].append({"metric": label, "me": gm.get(key), "local": gl.get(key), "international": gi.get(key), "fmt": fmt})
    enough = gi["videos"] >= 10 and gi["creators"] >= 1 and gm
    if enough:
        notes = {"posts_per_week": ("post {a} times a week vs your {b}", "{:.1f}"), "median_duration_s": ("keep videos around {a}s vs your {b}s", "{:.0f}"),
                 "median_hashtags": ("use {a} hashtags per post vs your {b}", "{:.0f}"), "median_caption_words": ("write {a}-word captions vs your {b}", "{:.0f}"),
                 "sponsored_share": ("mark {a}% of their posts as sponsored/gifted vs {b}% of yours", "{:.0f}"), "share_under_30s": ("make {a}% of their videos under 30s vs {b}% of yours", "{:.0f}"),
                 "original_sound_share": ("use original audio on {a}% of posts vs {b}% of yours", "{:.0f}")}
        for key, (tpl, f) in notes.items():
            a, b = gi.get(key), gm.get(key)
            if a is None or b is None:
                continue
            base = max(abs(b), 1e-9)
            rel = (a - b) / base if key not in ("sponsored_share",) else (a - b) / 100
            thresh = 0.25 if key != "sponsored_share" else 0.15
            if abs(rel) >= thresh:
                res["differences"].append({"metric": key, "text": "International creators " + tpl.format(a=f.format(a), b=f.format(b)), "direction": "more" if a > b else "less",
                                           "size": abs(rel)})
        mine = {r["key"]: r["share"] for r in gm.get("pillars", [])}
        for r in gi.get("pillars", []):
            gap = r["share"] - mine.get(r["key"], 0)
            if gap >= 15:
                res["differences"].append({"metric": "pillar", "text": f"{r['key']} is {r['share']:.0f}% of their posts vs {mine.get(r['key'], 0):.0f}% of yours", "direction": "more", "size": gap / 100})
        res["differences"].sort(key=lambda d: d["size"], reverse=True)
    res["enough"] = bool(enough)
    # per-creator + brand radar (accounts mentioned in sponsored posts by local+international creators)
    tracked_handles = set(df.loc[df["tier"].isin(["local", "international"]), "handle"])
    pool = df[df["tier"].isin(["local", "international"]) & df["is_sponsored"]]
    radar: dict = {}
    for _, r in pool.iterrows():
        for m in r["mentions"]:
            if m == r["handle"] or m in tracked_handles:
                continue
            e = radar.setdefault(m, {"account": m, "posts": 0, "creators": set(), "url": r["url"]})
            e["posts"] += 1
            e["creators"].add(r["handle"])
    res["brand_radar"] = sorted(({**e, "creators": sorted(e["creators"])} for e in radar.values()), key=lambda e: (len(e["creators"]), e["posts"]), reverse=True)[:12]
    for h, sub in intl.groupby("handle"):
        mention_counts: dict = {}
        for _, r in sub[sub["is_sponsored"]].iterrows():
            for m in r["mentions"]:
                if m != h:
                    mention_counts[m] = mention_counts.get(m, 0) + 1
        res["creators"].append({"handle": h, "followers": int(sub["creator_followers"].dropna().iloc[0]) if sub["creator_followers"].notna().any() else None,
                                "videos": int(len(sub)), "posts_per_week": int((sub["posted_at"] >= pd.Timestamp(now - timedelta(days=28))).sum()) / 4,
                                "sponsored_share": float(sub["is_sponsored"].mean() * 100),
                                "brands": sorted(mention_counts, key=lambda k_: -mention_counts[k_])[:4]})
    study = intl[intl["mature"] & (intl["views"] > 0)].copy()
    study["score"] = study["outlier_x"].fillna(study["reach_ratio"] / 3 * 2).fillna(0)
    for _, r in study.sort_values(["score", "views"], ascending=False).head(6).iterrows():
        res["study_list"].append({"handle": r["handle"], "url": r["url"], "caption": r["caption"][:140], "views": int(r["views"]), "duration_s": r["duration_s"],
                                  "pillar": r["pillar"], "format": r["format"], "sponsored": bool(r["is_sponsored"]), "x": r["outlier_x"]})
    res["checklist"] = ["First frame: what is in shot, and is the product or face clear within 1 second?", "Light: direction, softness, and colour of the light on skin and product",
                        "Background and set: how many objects, what colours, is it consistent across videos?", "Cuts: roughly how many cuts per 10 seconds, and what do they cut on?",
                        "Text on screen: font, size, position, how long it stays", "Audio: voice only, trending sound, or music? How loud is the voice?",
                        "Product handling: how do they hold, open and show it (hands, nails, slow motion)?", "Ending: how does it close, and does it make you want to save or follow?",
                        "Brand fit: how is the sponsored message woven into the story vs bolted on?"]
    return res


# ───────────────────────── master ─────────────────────────
def compute_all(db: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    df = build_video_frame(db, now)
    fs = follower_series(db, settings.me)
    out: dict = {"generated_at": now.isoformat(), "followers": fs, "timezone": settings.TIMEZONE,
                 "thresholds": {"breakout_x": settings.BREAKOUT_X, "reach_x": settings.BREAKOUT_REACH_X, "mature_days": settings.MATURE_DAYS}}
    if df.empty:
        out.update({"empty": True, "videos": [], "cadence": cadence(pd.DataFrame(), now)})
        return jsonable(out)
    me = df[df["origin"] == "me"].copy()
    mature_me = me[me["mature"] & (me["views"] > 0)]
    overall = med(mature_me["views"])
    last10 = mature_me.sort_values("posted_at").tail(10)
    prev10 = mature_me.sort_values("posted_at").iloc[-20:-10] if len(mature_me) > 10 else mature_me.iloc[0:0]
    recent28 = me[me["posted_at"] >= pd.Timestamp(now - timedelta(days=28))]
    best30 = me[me["posted_at"] >= pd.Timestamp(now - timedelta(days=30))].sort_values("views", ascending=False).head(1)
    studio_rows = me[me["full_watch_pct"].notna() | me["avg_watch_s"].notna()]

    out["kpis"] = {
        "median_views_last10": med(last10["views"]), "median_views_prev10": med(prev10["views"]),
        "median_er_last10": med(last10["er"]), "median_er_prev10": med(prev10["er"]),
        "median_save_rate_last10": med(last10["save_rate"]),
        "views_28d_total": int(recent28["views"].sum()), "likes_28d_total": int(recent28["likes"].sum()),
        "videos_total": int(len(me)), "videos_mature": int(len(mature_me)),
        "best_30d": jsonable(best30[["caption", "url", "views"]].to_dict(orient="records")[0]) if len(best30) else None,
        "new_followers_from_studio": int(me["new_followers"].fillna(0).sum()) if me["new_followers"].notna().any() else None,
    }
    out["cadence"] = cadence(me, now)
    out["performance"] = jsonable(
        mature_me.sort_values("posted_at").tail(40).assign(day=lambda d: d["posted_at"].dt.strftime("%d %b"))[
            ["video_id", "day", "caption", "views", "er", "save_rate", "outlier_x", "baseline", "pillar"]].to_dict(orient="records"))
    out["breakdown"] = {
        "duration": _group(me, "dur_bucket", overall), "pillar": _group(me, "pillar", overall),
        "format": _group(me, "format", overall), "hook": _group(me, "hook", overall),
        "block": _group(me, "block", overall),
    }
    out["heatmap"] = time_heatmap(me, overall)
    out["hashtags"] = hashtag_lift(me, overall)[:20]
    out["sounds"] = sound_breakdown(me, overall)
    out["videos"] = video_rows(me)
    out["velocity"] = jsonable(
        me[me["velocity"].notna() & (me["age_days"] < 21)].sort_values("velocity", ascending=False).head(8)[
            ["video_id", "caption", "url", "views", "velocity", "age_days"]].to_dict(orient="records"))
    out["has_saves"] = bool(me["saves"].notna().any())
    out["has_studio"] = bool(len(studio_rows))
    out["studio"] = _studio_summary(me, mature_me)
    out["peers"] = peers_table(db, df, now)
    out["breakouts"] = breakouts(df)
    out["patterns"] = winning_patterns(df)
    out["niche_hashtags"] = niche_hashtags(df)
    out["aspiration"] = aspiration(df, now)
    out["niche_counts"] = {"peer_videos": int((df["origin"] == "peer").sum()), "niche_videos": int((df["origin"] == "niche").sum())}
    out["studio_daily"] = [{"day": r.day.isoformat(), "views": r.views, "profile_views": r.profile_views, "net_followers": r.net_followers}
                           for r in db.scalars(select(StudioDaily).order_by(StudioDaily.day)).all()]
    out["overall_median_views"] = overall
    out["data_sources"] = sorted(set(me["source"].tolist()))
    out["demo"] = bool((df["source"] == "demo").any())
    return jsonable(out)


def _studio_summary(me: pd.DataFrame, mature_me: pd.DataFrame) -> dict | None:
    s = mature_me[mature_me["full_watch_pct"].notna() | mature_me["avg_watch_s"].notna()]
    if s.empty:
        return None
    top = s.sort_values("full_watch_pct", ascending=False).head(3)
    low = s.sort_values("full_watch_pct", ascending=True).head(3)
    corr = None
    if s["full_watch_pct"].notna().sum() >= 6 and s["views"].nunique() > 2:
        corr = float(s["full_watch_pct"].rank().corr(s["views"].rank()))  # Spearman = Pearson on ranks (no scipy needed)
    return {
        "n": int(len(s)), "median_full_watch_pct": med(s["full_watch_pct"]), "median_avg_watch_s": med(s["avg_watch_s"]),
        "median_avg_watch_ratio": med(s["avg_watch_ratio"]), "median_for_you_pct": med(s["traffic_for_you"]),
        "full_watch_vs_views_spearman": corr,
        "best_retention": jsonable(top[["caption", "url", "full_watch_pct", "avg_watch_s", "duration_s"]].to_dict(orient="records")),
        "worst_retention": jsonable(low[["caption", "url", "full_watch_pct", "avg_watch_s", "duration_s"]].to_dict(orient="records")),
    }
