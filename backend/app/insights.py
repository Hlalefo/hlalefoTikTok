"""Turn computed analytics into plain-English findings + a transparent brand-readiness score.

Rules never state a pattern without its sample size; patterns with n<5 are labelled low confidence.
"""
from __future__ import annotations

from .config import settings


def k(n) -> str:
    if n is None:
        return "–"
    n = float(n)
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if abs(n) >= 10_000:
        return f"{n / 1000:.0f}K"
    if abs(n) >= 1_000:
        return f"{n / 1000:.1f}K"
    return f"{n:.0f}"


def _I(id_, kind, title, detail, evidence, conf, action, priority):
    return {"id": id_, "kind": kind, "title": title, "detail": detail, "evidence": evidence,
            "confidence": conf, "action": action, "priority": priority}


def _best_worst(rows, min_n=3):
    ok = [r for r in rows if r["n"] >= min_n and r.get("lift")]
    if len(ok) < 2:
        return None, None
    return max(ok, key=lambda r: r["lift"]), min(ok, key=lambda r: r["lift"])


def build_insights(f: dict) -> list[dict]:
    out: list[dict] = []
    if f.get("empty"):
        return [_I("no-data", "info", "No data yet", "Run the agent (or turn on DEMO_MODE) to load your first snapshot.", "0 videos", "high",
                   "Click “Run agent now”.", 0)]
    kp, cad, fol = f["kpis"], f["cadence"], f["followers"]
    me_n = kp["videos_mature"]

    # 1 followers
    if fol.get("delta_7d") is not None:
        d7, d30 = fol["delta_7d"], fol.get("delta_30d")
        proj = ""
        if fol.get("days_to_next_milestone") and fol.get("avg_daily_gain"):
            proj = (f" At roughly {fol['avg_daily_gain']:.1f} followers/day you would pass {k(fol['next_milestone'])} in about "
                    f"{fol['days_to_next_milestone']} days. That is a straight-line projection, not a forecast.")
        kind = "win" if d7 > 0 else "warning"
        out.append(_I("followers", kind, f"{'+' if d7 >= 0 else ''}{d7} followers in 7 days" + (f", {'+' if d30 >= 0 else ''}{d30} in 30" if d30 is not None else ""),
                      f"You are at {k(fol['current'])} followers." + proj,
                      f"{fol.get('history_days', 0)} days of follower history",
                      "high" if fol.get("history_days", 0) >= 21 else "medium" if fol.get("history_days", 0) >= 7 else "low",
                      "Keep posting; growth compounds when a breakout video lands." if d7 > 0 else "Growth is flat: review the hook/duration findings below.", 3))

    # 2 cadence
    tgt = settings.POSTS_PER_WEEK_TARGET
    pw = cad.get("per_week_28d") or 0
    if pw >= tgt:
        out.append(_I("cadence", "win", f"Consistent posting: {pw:g} posts/week", f"You are meeting your target of {tgt}/week over the last 4 weeks.",
                      f"{cad['posts_30d']} posts in 30 days", "high", "Protect this rhythm; batch-film to stay ahead.", 6))
    else:
        out.append(_I("cadence", "warning", f"Posting {pw:g}/week vs target {tgt}",
                      "Brands scanning a profile look for a steady, recent feed, and the algorithm has more chances to find a winner with more posts.",
                      f"{cad['posts_30d']} posts in 30 days; {cad.get('days_since_last')} days since last post", "high",
                      f"Batch-film 2 sessions a week to reach {tgt} posts.", 1))
    if (cad.get("days_since_last") or 0) >= 4:
        out.append(_I("gap", "warning", f"{cad['days_since_last']:.0f} days since your last post", "Long gaps break momentum.", f"last post {cad['days_since_last']:.0f} days ago; longest gap in 30 days {cad.get('longest_gap_30d')} days", "high",
                      "Post today, even something simple from the plan.", 0))

    bd = f["breakdown"]
    # 3 duration
    best, worst = _best_worst(bd["duration"])
    if best and best["lift"] >= 1.2:
        out.append(_I("duration", "win", f"{best['key']} videos work best for you",
                      f"Median {k(best['median_views'])} views, {best['lift']:.1f}× your overall median" + (f"; weakest is {worst['key']} at {worst['lift']:.1f}×." if worst and worst['key'] != best['key'] else "."),
                      f"{best['n']} videos in the best bucket", best["confidence"],
                      f"Default to {best['key']} for your next 5 posts, then re-check.", 2))
    # 4 pillar
    best, worst = _best_worst(bd["pillar"])
    if best and best["lift"] >= 1.2:
        out.append(_I("pillar-best", "win", f"{best['key']} is your strongest pillar",
                      f"{best['lift']:.1f}× your median views (median {k(best['median_views'])}).", f"{best['n']} videos", best["confidence"],
                      f"Make {best['key']} 40–50% of the week and use it to showcase brand-ready work.", 2))
    if worst and worst["lift"] <= 0.8 and worst["key"] != (best or {}).get("key"):
        out.append(_I("pillar-worst", "opportunity", f"{worst['key']} underperforms",
                      f"{worst['lift']:.1f}× your median. Test a new angle or fold it into your strongest pillar before dropping it.",
                      f"{worst['n']} videos", worst["confidence"], f"Try one {worst['key']} video using a hook that has worked elsewhere.", 5))
    # 5 time
    bb, bw = _best_worst(bd["block"])
    if bb and bb["lift"] >= 1.2:
        out.append(_I("time", "opportunity", f"{bb['key']} posts do best",
                      f"{bb['lift']:.1f}× your median views vs {bw['key']} at {bw['lift']:.1f}×." if bw else f"{bb['lift']:.1f}× your median.",
                      f"{bb['n']} posts (times in {f['timezone']})", bb["confidence"], f"Schedule the next posts in the {bb['key']} window.", 4))
    # 6 hooks
    hb, hw = _best_worst([r for r in bd["hook"] if r["key"] not in ("Statement", "No caption hook")])
    if hb and hb["lift"] >= 1.2:
        out.append(_I("hook", "opportunity", f"“{hb['key']}” caption hooks over-perform",
                      f"{hb['lift']:.1f}× your median views. (Caption-based: spoken hooks are not visible to a scrape.)", f"{hb['n']} videos", hb["confidence"],
                      f"Open your next 3 captions/on-screen text with a {hb['key']} pattern.", 4))
    # 7 hashtags
    tags = f.get("hashtags") or []
    good = [t for t in tags if not t["generic"] and t["lift"] and t["lift"] >= 1.3 and t["n"] >= 3][:3]
    if good:
        out.append(_I("tags", "opportunity", "Hashtags tied to better reach: " + ", ".join("#" + t["tag"] for t in good),
                      "These appear on videos with higher-than-median views. Correlation, not proof that the tag caused it.",
                      "; ".join(f"#{t['tag']} {t['lift']:.1f}× (n={t['n']})" for t in good), "medium", "Keep using them where they fit the content honestly.", 7))
    gen = [t for t in tags if t["generic"] and t["lift"] is not None and t["lift"] <= 1.0 and t["n"] >= 4]
    if gen:
        out.append(_I("tags-generic", "info", "Generic tags are not helping you",
                      "Videos using " + ", ".join("#" + t["tag"] for t in gen) + " do not beat your median. Niche tags give clearer signals.",
                      "; ".join(f"#{t['tag']} {t['lift']:.1f}× (n={t['n']})" for t in gen), "medium", "Swap generic tags for 2–3 specific niche tags.", 8))
    # 8 retention
    st = f.get("studio")
    if st:
        ratio = st.get("median_avg_watch_ratio")
        det = f"Median full-video watch rate {st['median_full_watch_pct']:.0f}%" if st.get("median_full_watch_pct") is not None else ""
        if ratio is not None:
            det += f"; viewers watch about {ratio * 100:.0f}% of the average video length"
        if st.get("median_for_you_pct") is not None:
            det += f"; ~{st['median_for_you_pct']:.0f}% of views come from For You (mostly new viewers)"
        low = ratio is not None and ratio < 0.4
        out.append(_I("retention", "warning" if low else "info", "Retention is the lever" if low else "Retention snapshot",
                      det + ".", f"{st['n']} videos with Studio data", "high" if st["n"] >= 12 else "medium" if st["n"] >= 5 else "low",
                      "Cut the first 2 seconds of setup and show the payoff early." if low else "Compare best vs worst retention videos in the Analytics tab.", 3))
    else:
        out.append(_I("studio-missing", "info", "Add your TikTok Studio export to unlock retention",
                      "Average watch time, full-watch rate, traffic sources and audience are only visible inside TikTok Studio, not via scraping.",
                      "no Studio data imported", "high", "Desktop TikTok Studio → Analytics → download data → upload in the Data tab.", 9))
    # 9 own breakouts
    bx = settings.BREAKOUT_X
    br = [v for v in f["videos"] if v.get("outlier_x") and v["outlier_x"] >= bx]
    if br:
        from collections import Counter
        top = Counter(v["pillar"] for v in br).most_common(1)[0]
        out.append(_I("own-breakouts", "win", f"{len(br)} of your videos broke out (≥{bx:g}× your norm)",
                      f"Most common pillar among them: {top[0]} ({top[1]}). Reverse-engineer the best one and remake it with a new angle.",
                      f"best: {max(v['outlier_x'] for v in br):.1f}× median", "high" if me_n >= 12 else "medium", "Open the Videos table, sort by ‘vs your norm’.", 3))
    # 10 peers
    peers = [p for p in f.get("peers", []) if not p["is_me"] and p.get("reach_ratio")]
    me_row = next((p for p in f.get("peers", []) if p["is_me"]), None)
    if len(peers) >= 2 and me_row and me_row.get("reach_ratio"):
        import statistics
        pm = statistics.median(p["reach_ratio"] for p in peers)
        rel = me_row["reach_ratio"] / pm if pm else None
        if rel:
            kind = "win" if rel >= 1 else "opportunity"
            out.append(_I("peer-reach", kind, f"Your reach per follower is {rel:.1f}× the peer median",
                          f"A typical post of yours reaches {me_row['reach_ratio'] * 100:.0f}% of your follower count vs {pm * 100:.0f}% for tracked peers.",
                          f"{len(peers)} peers tracked", "medium", "If below 1×, study the peers' top posts in the Niche tab." if rel < 1 else "Use this in pitches: reach beyond your follower count.", 5))
    elif not [p for p in f.get("peers", []) if not p["is_me"]] and not f.get("demo"):
        out.append(_I("no-peers", "info", "Add real peer creators", "No peers are tracked yet, so nothing can be benchmarked.",
                      "0 peers", "high", "Open Niche & peers → Discover and track 8–15 creators.", 9))
    # 11 niche patterns vs you
    pats = (f.get("patterns") or {}).get("patterns", {})
    my_share = {r["key"]: r["n"] / max(1, sum(x["n"] for x in bd["pillar"])) for r in bd["pillar"]}
    for r in (pats.get("pillar") or [])[:1]:
        if r["lift"] >= 1.3 and my_share.get(r["key"], 0) < 0.2:
            out.append(_I("niche-pillar", "opportunity", f"Niche breakouts over-index on {r['key']}",
                          f"{r['key']} is {r['breakout_share']:.0f}% of breakout videos vs {r['overall_share']:.0f}% of all scanned videos, but only {my_share.get(r['key'], 0) * 100:.0f}% of your posts.",
                          f"{r['n']} breakout videos analysed", "medium" if r["n"] >= 5 else "low", f"Test two {r['key']} videos this week.", 4))
    # 11b international gap
    asp = f.get("aspiration") or {}
    if asp.get("enough") and asp.get("differences"):
        top = asp["differences"][:3]
        gi = asp["groups"]["international"]
        out.append(_I("intl-gap", "opportunity", "How international creators differ from you",
                      "; ".join(d["text"] for d in top) + ".", f"{gi['videos']} videos from {gi['creators']} international creator(s)",
                      "high" if gi["videos"] >= 40 and gi["creators"] >= 3 else "medium" if gi["videos"] >= 20 else "low",
                      "Pick ONE difference to test for two weeks; do not copy all at once. Watch the study list in Niche & peers.", 4))
    elif asp.get("have_international"):
        out.append(_I("intl-thin", "info", "International benchmark data is still thin", "Track 3+ international creators so differences are not just one person's style.",
                      f"{asp['groups']['international']['videos']} videos", "high", "Use Search international creators in Niche & peers.", 9))
    # 12 sample size / data quality
    if me_n < 10:
        out.append(_I("low-sample", "info", f"Only {me_n} mature videos analysed", "Patterns below are hints, not conclusions, until you have ~12+ videos per comparison.",
                      f"{me_n} videos older than 3 days", "high", "Let data accumulate; the agent re-runs daily.", 10))
    if not f.get("has_saves"):
        out.append(_I("no-saves", "info", "Saves are not in your data yet", "The official API does not return saves. A scraper run or your Studio export adds them (saves are a strong signal for product content).",
                      "saves unavailable", "high", "Enable Apify or import a Studio export.", 10))
    return sorted(out, key=lambda i: i["priority"])


def readiness(f: dict) -> dict:
    fol = (f.get("followers") or {}).get("current") or 0
    gates = [
        {"name": "TikTok One · Spark Opportunity", "needs": f"{settings.TIKTOK_ONE_SPARK_MIN_FOLLOWERS} followers + TikTok One sign-up",
         "met": fol >= settings.TIKTOK_ONE_SPARK_MIN_FOLLOWERS, "current": fol, "target": settings.TIKTOK_ONE_SPARK_MIN_FOLLOWERS},
        {"name": "TikTok One · Creative Challenge", "needs": f"{settings.TIKTOK_ONE_CHALLENGE_MIN_FOLLOWERS} followers + TikTok One sign-up",
         "met": fol >= settings.TIKTOK_ONE_CHALLENGE_MIN_FOLLOWERS, "current": fol, "target": settings.TIKTOK_ONE_CHALLENGE_MIN_FOLLOWERS},
    ]
    gates.append({"name": "TikTok One · Creator Led Package", "needs": "Individual invitation from an approved creator-marketing agency (no follower minimum was stated)",
                  "met": None, "kind": "info", "current": fol, "target": None})
    if f.get("empty"):
        return {"score": None, "components": [], "gates": gates, "caveat": READINESS_CAVEAT, "gates_source": GATES_SOURCE}
    cad, kp = f["cadence"], f["kpis"]
    comps = []
    # consistency (25)
    pw = cad.get("per_week_28d") or 0
    s = min(1.0, pw / max(1, settings.POSTS_PER_WEEK_TARGET)) * 25
    if (cad.get("longest_gap_30d") or 0) > 10:
        s *= 0.8
    comps.append({"name": "Posting consistency", "score": round(s, 1), "max": 25, "detail": f"{pw:g} posts/week vs target {settings.POSTS_PER_WEEK_TARGET}; longest gap {cad.get('longest_gap_30d')} days"})
    # engagement (25)
    peers = [p for p in f.get("peers", []) if not p["is_me"] and p.get("median_er")]
    my_er = kp.get("median_er_last10")
    if peers and my_er:
        import statistics
        ratio = my_er / statistics.median(p["median_er"] for p in peers)
        s, d = min(1.25, ratio) / 1.25 * 25, f"your median ER {my_er:.1f}% = {ratio:.1f}× the peer median"
    else:
        s, d = 12.5, "no peer benchmark yet, so this is a neutral 12.5/25"
    comps.append({"name": "Engagement vs peers", "score": round(s, 1), "max": 25, "detail": d})
    # reach efficiency (20)
    mv = kp.get("median_views_last10")
    rr = (mv / fol) if (mv and fol) else None
    comps.append({"name": "Reach beyond followers", "score": round(min(1.0, (rr or 0) / 1.0) * 20, 1), "max": 20,
                  "detail": f"median post reaches {rr * 100:.0f}% of your follower count" if rr is not None else "needs followers + views"})
    # niche clarity (15)
    vids = [v for v in f["videos"][:20] if v["pillar"] != "Other"]
    if vids:
        from collections import Counter
        top2 = sum(c for _, c in Counter(v["pillar"] for v in vids).most_common(2)) / len(vids)
        s, d = min(1.0, top2 / 0.7) * 15, f"{top2 * 100:.0f}% of recent posts sit in your top 2 pillars (70%+ reads as a clear niche)"
    else:
        s, d = 7.5, "not enough classified posts"
    comps.append({"name": "Niche clarity", "score": round(s, 1), "max": 15, "detail": d})
    # growth (15)
    pct = (f.get("followers") or {}).get("pct_30d")
    comps.append({"name": "Follower growth (30d)", "score": round(min(1.0, max(0.0, (pct or 0) / 10)) * 15 if pct is not None else 7.5, 1), "max": 15,
                  "detail": f"{pct:+.1f}% in 30 days (10%+ scores full marks)" if pct is not None else "needs 30 days of history; neutral 7.5/15"})
    total = round(sum(c["score"] for c in comps))
    return {"score": total, "components": comps, "gates": gates, "caveat": READINESS_CAVEAT, "gates_source": GATES_SOURCE}


GATES_SOURCE = ("TikTok One South Africa announcement, as published by Lifestyle & Tech on 28 Sep 2026 (also reported by TimesLive and Recharged). "
                "Each campaign adds its own requirements; confirm in TikTok Studio → Creator Marketplace.")
READINESS_CAVEAT = ("This is a transparent heuristic built from your own data, not a TikTok or industry-standard score. "
                    "Brands decide on fit, audience and content quality; use it to track direction, not as a verdict.")


def media_kit(f: dict) -> dict:
    if f.get("empty"):
        return {}
    kp = f["kpis"]
    top_pillar = next((r["key"] for r in f["breakdown"]["pillar"] if r["n"] >= 2), None)
    return {
        "handle": settings.me, "followers": f["followers"].get("current"), "median_views": kp.get("median_views_last10"),
        "median_er": kp.get("median_er_last10"), "posts_per_week": f["cadence"].get("per_week_28d"),
        "views_28d": kp.get("views_28d_total"), "top_pillar": top_pillar, "city": settings.CREATOR_CITY,
        "best_video": kp.get("best_30d"), "studio_for_you_pct": (f.get("studio") or {}).get("median_for_you_pct"),
        "full_watch_pct": (f.get("studio") or {}).get("median_full_watch_pct"),
    }
