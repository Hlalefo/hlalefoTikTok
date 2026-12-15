"""Synthetic data so the app is fully usable before any API keys exist (and for portfolio screenshots).

Everything is tagged source='demo', the UI shows a banner, and purge_demo() deletes it the moment real data lands.
Patterns are baked in on purpose so the analytics have something to discover; they are NOT real TikTok statistics.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..classify import classify_pillar
from ..config import settings
from ..db import Creator, CreatorWatch, ProfileSnapshot, StudioVideoStat, Video, VideoMetric, utcnow
from ..store import upsert_creator, upsert_metric, upsert_profile_snapshot, upsert_video

PILLAR_MULT = {"Fragrance": 1.7, "Makeup": 1.25, "Skincare": 1.1, "Fashion": 0.95, "Vlog": 0.7, "Lifestyle": 0.85}
TEMPLATES = {
    "Fragrance": ["POV: you smell expensive on a budget #fragrancetok #perfume #scentlayering",
                  "3 scents that get compliments every single time #perfumetok #fragrance #fyp",
                  "Wear test: is this perfume worth the hype? #fragrancereview #perfume"],
    "Makeup": ["GRWM soft glam for a Friday night #grwm #makeup #softglam",
               "Why does nobody talk about this concealer? #makeup #review",
               "5 minute everyday makeup routine #makeuptutorial #grwm"],
    "Skincare": ["My honest SPF review after 30 days #skincare #spf #review",
                 "Stop doing this to your skin barrier #skincareroutine #tips",
                 "Night skincare routine that cleared my skin #skincare #routine"],
    "Fashion": ["How I style one pair of heels 3 ways #ootd #fashion #styling",
                "Zara haul try on #haul #fashion #zara",
                "Fit check for a rooftop dinner #fitcheck #ootd"],
    "Vlog": ["Day in my life as a developer and creator #dayinmylife #vlog",
             "Weekend reset vlog #vlog #softlife",
             "Come with me to run errands #vlog #diml"],
    "Lifestyle": ["My Sunday reset routine #lifestyle #selfcare #aesthetic",
                  "Soft life morning routine #morningroutine #softlife"],
}
SOUNDS = [("original sound", True), ("Soft Girl Era - trending", False), ("Golden Hour edit", False), ("Late Night Drive", False)]


def _make_video(rng, handle, i, now, followers, pillar_w, boost=1.0):
    pillars = list(pillar_w)
    pillar = rng.choices(pillars, weights=[pillar_w[p] for p in pillars])[0]
    caption = rng.choice(TEMPLATES[pillar])
    tags = [t.strip("#") for t in caption.split() if t.startswith("#")]
    duration = rng.choice([9, 14, 18, 22, 26, 29, 35, 44, 58, 75, 95])
    age_days = rng.uniform(0.3, 88)
    posted = now - timedelta(days=age_days)
    local_hour = rng.choice([7, 9, 12, 13, 16, 18, 19, 20, 21, 22])
    posted = posted.replace(hour=(local_hour - 2) % 24)  # SAST = UTC+2
    dur_mult = 1.4 if 15 <= duration < 30 else 1.0 if 30 <= duration < 60 else 0.9 if duration < 15 else 0.7
    time_mult = 1.3 if local_hour in (18, 19, 20, 21) else 0.85 if local_hour in (7, 9) else 1.0
    hook_mult = 1.2 if ("?" in caption or caption.lower().startswith("pov")) else 1.0
    base = followers * 0.35 * PILLAR_MULT[pillar] * dur_mult * time_mult * hook_mult * boost
    views = max(40, int(rng.lognormvariate(0, 0.75) * base))
    if rng.random() < 0.06:  # occasional breakout
        views *= rng.randint(4, 12)
    maturity = min(1.0, 0.25 + age_days / 6)  # young videos have not collected all their views yet
    views = int(views * maturity)
    like_r = rng.uniform(0.05, 0.13) * (1.15 if pillar in ("Fragrance", "Makeup") else 1)
    likes = int(views * like_r)
    return {
        "video_id": "9" + str(int(hashlib.md5(f"{handle}-{i}".encode()).hexdigest()[:14], 16)).zfill(17)[:17], "handle": handle, "caption": caption, "hashtags": tags,
        "duration_s": duration, "posted_at": posted, "music_name": rng.choice(SOUNDS)[0],
        "music_original": rng.random() < 0.55, "is_slideshow": rng.random() < 0.08,
        "url": f"https://www.tiktok.com/@{handle}/video/demo{i}", "language": "en",
        "_views": views, "_likes": likes, "_comments": int(views * rng.uniform(0.002, 0.012)),
        "_shares": int(views * rng.uniform(0.004, 0.02) * (1.5 if pillar == "Fragrance" else 1)),
        "_saves": int(views * rng.uniform(0.006, 0.03) * (1.6 if pillar in ("Skincare", "Fragrance") else 1)),
        "_age": age_days, "_pillar": pillar,
    }


def seed_demo(db: Session, seed: int = 7) -> dict:
    rng = random.Random(seed)
    now = utcnow()
    me = settings.me
    upsert_creator(db, me, is_me=True, source="demo", nickname="You (demo)")
    n_me = 0
    # ----- me: ~90 days, ~4 posts/week, followers 620 -> ~940
    start_f, end_f = 620, 940
    for d in range(60, -1, -1):
        f = int(start_f + (end_f - start_f) * ((60 - d) / 60) ** 1.15 + rng.randint(-3, 3))
        upsert_profile_snapshot(db, me, (now - timedelta(days=d)).date(), source="demo", followers=f,
                                following=180, hearts=f * 9, video_count=40 + (60 - d) // 2)
    weights = {"Fragrance": 2, "Makeup": 2, "Skincare": 2, "Fashion": 2, "Vlog": 2, "Lifestyle": 1}
    mine = []
    for i in range(46):
        v = _make_video(rng, me, i, now, followers=800, pillar_w=weights)
        mine.append(v)
    for v in mine:
        upsert_video(db, {k: val for k, val in v.items() if not k.startswith("_")}, origin="me", source="demo")
        db.flush()
        final = (v["_views"], v["_likes"], v["_comments"], v["_shares"], v["_saves"])
        # growth snapshots for recent videos so "velocity" has data
        if v["_age"] < 12:
            for back, frac in ((4, 0.5), (2, 0.75), (1, 0.88)):
                if v["_age"] > back:
                    upsert_metric(db, v["video_id"], (now - timedelta(days=back)).date(), source="demo",
                                  views=int(final[0] * frac), likes=int(final[1] * frac), comments=int(final[2] * frac),
                                  shares=int(final[3] * frac), saves=int(final[4] * frac))
        upsert_metric(db, v["video_id"], now.date(), source="demo", views=final[0], likes=final[1],
                      comments=final[2], shares=final[3], saves=final[4])
        # studio-style retention data
        if v["_age"] > 1:
            dur = v["duration_s"]
            short_bonus = 1.2 if dur < 30 else 0.85 if dur > 60 else 1.0
            s = db.get(StudioVideoStat, v["video_id"]) or StudioVideoStat(video_id=v["video_id"])
            db.add(s)
            s.avg_watch_s = round(dur * min(0.95, rng.uniform(0.28, 0.62) * short_bonus), 1)
            s.full_watch_pct = round(min(80, rng.uniform(9, 33) * short_bonus), 1)
            fy = rng.uniform(78, 96)
            s.traffic = {"for_you": round(fy, 1), "profile": round((100 - fy) * 0.4, 1), "following": round((100 - fy) * 0.35, 1),
                         "search": round((100 - fy) * 0.15, 1), "sound": round((100 - fy) * 0.1, 1)}
            s.new_followers = int(v["_views"] * rng.uniform(0.0008, 0.004))
        n_me += 1
    # ----- peers
    peer_names = settings.peers or ["demo_glow_nia", "demo_scent_by_lebo", "demo_closet_thandi", "demo_softlife_amy"]
    peer_followers = [14_000, 38_000, 9_500, 61_000, 22_000, 27_000]
    for k, h in enumerate(peer_names[:6]):
        f = peer_followers[k % len(peer_followers)]
        upsert_creator(db, h, is_me=False, source="demo", nickname=h)
        for back in (14, 7, 0):
            upsert_profile_snapshot(db, h, (now - timedelta(days=back)).date(), source="demo",
                                    followers=int(f * (1 - 0.004 * back / 7)), following=300, hearts=f * 12, video_count=200)
        pw = {"Fragrance": 1, "Makeup": 1, "Skincare": 1, "Fashion": 1, "Vlog": 1, "Lifestyle": 1}
        for i in range(22):
            v = _make_video(rng, h, 1000 * (k + 1) + i, now, followers=f, pillar_w=pw, boost=1.3)
            upsert_video(db, {kk: val for kk, val in v.items() if not kk.startswith("_")}, origin="peer", source="demo")
            db.flush()
            upsert_metric(db, v["video_id"], now.date(), source="demo", views=v["_views"], likes=v["_likes"],
                          comments=v["_comments"], shares=v["_shares"], saves=v["_saves"])
    # ----- international aspirational creators (fewer posts, fewer hashtags, more sponsored posts with brand mentions)
    for k, (h, f, brands) in enumerate([("demo_intl_maison_amelie", 1_200_000, ["demo_parfumerie", "demo_skin_house"]),
                                         ("demo_intl_soleil_studio", 420_000, ["demo_atelier_shoes", "demo_parfumerie"])]):
        upsert_creator(db, h, is_me=False, source="demo", nickname=h)
        db.merge(CreatorWatch(handle=h, status="tracked", tier="international"))
        for back in (14, 7, 0):
            upsert_profile_snapshot(db, h, (now - timedelta(days=back)).date(), source="demo", followers=int(f * (1 - 0.002 * back / 7)), following=120, hearts=f * 20, video_count=600)
        for i in range(24):
            v = _make_video(rng, h, 9000 + 100 * k + i, now, followers=f, pillar_w={"Fragrance": 3, "Fashion": 2, "Skincare": 2, "Makeup": 1, "Lifestyle": 1}, boost=0.55)
            v["duration_s"] = rng.choice([12, 16, 19, 22, 26, 31])
            tags = v["hashtags"][:2]
            sponsored = rng.random() < 0.3
            if sponsored:
                tags = tags + ["paidpartnership"]
            v["hashtags"] = tags
            v["caption"] = " ".join(w for w in v["caption"].split() if not w.startswith("#")) + " " + " ".join("#" + t for t in tags)
            v["posted_at"] = now - timedelta(days=rng.uniform(1, 85) * 1.0 + (i % 3) * 2.2)
            vd = {kk: val for kk, val in v.items() if not kk.startswith("_")}
            vd["is_sponsored"] = sponsored
            vd["mentions"] = [rng.choice(brands)] if sponsored else []
            upsert_video(db, vd, origin="peer", source="demo")
            db.flush()
            upsert_metric(db, v["video_id"], now.date(), source="demo", views=v["_views"], likes=v["_likes"], comments=v["_comments"], shares=v["_shares"], saves=v["_saves"])
    # ----- niche hashtag videos from strangers
    for i in range(40):
        h = f"demo_niche_{i % 12}"
        upsert_creator(db, h, is_me=False, source="demo", bio="Beauty & lifestyle creator (demo)")
        nf = rng.choice([3000, 8000, 20000, 90000])
        upsert_profile_snapshot(db, h, now.date(), source="demo", followers=nf, following=250, hearts=nf * 8, video_count=120)
        v = _make_video(rng, h, 5000 + i, now, followers=nf,
                        pillar_w={"Fragrance": 2, "Makeup": 2, "Skincare": 2, "Fashion": 2, "Vlog": 1, "Lifestyle": 1}, boost=1.5)
        upsert_video(db, {kk: val for kk, val in v.items() if not kk.startswith("_")}, origin="niche", source="demo")
        db.flush()
        upsert_metric(db, v["video_id"], now.date(), source="demo", views=v["_views"], likes=v["_likes"],
                      comments=v["_comments"], shares=v["_shares"], saves=v["_saves"])
    db.commit()
    return {"my_videos": n_me, "peers": len(peer_names[:6])}


def has_real_data(db: Session) -> bool:
    return db.scalar(select(Video.video_id).where(Video.source != "demo").limit(1)) is not None


def has_demo_data(db: Session) -> bool:
    return db.scalar(select(Video.video_id).where(Video.source == "demo").limit(1)) is not None


def purge_demo(db: Session) -> None:
    demo_ids = [r for r in db.scalars(select(Video.video_id).where(Video.source == "demo")).all()]
    if demo_ids:
        db.execute(delete(StudioVideoStat).where(StudioVideoStat.video_id.in_(demo_ids)))
        db.execute(delete(VideoMetric).where(VideoMetric.video_id.in_(demo_ids)))
        db.execute(delete(Video).where(Video.video_id.in_(demo_ids)))
    db.execute(delete(VideoMetric).where(VideoMetric.source == "demo"))
    db.execute(delete(ProfileSnapshot).where(ProfileSnapshot.source == "demo"))
    db.execute(delete(Creator).where(Creator.source == "demo"))
    db.execute(delete(CreatorWatch).where(CreatorWatch.handle.like("demo_%")))
    db.commit()
