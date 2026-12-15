"""AI features: daily brief, 7-day content plan, filming script, brand pitch.

Rules baked into every prompt:
  * Use ONLY numbers present in FACTS. Never invent statistics, brand names, prices or quotes.
  * Plain language. The reader is a busy creator, not an analyst.
Every function has a deterministic fallback, so output never depends on Ollama being online.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from . import llm
from .config import settings
from .insights import k

SYSTEM = ("You are a blunt, kind TikTok growth strategist for a South African beauty, fragrance, fashion, lifestyle and vlog creator "
          "who is also a software engineer. Use ONLY numbers that appear in FACTS; if a number is not there, do not state one. "
          "Never invent brands, prices, quotes or statistics. Write short plain sentences. Prefer actions that work with a phone and window light.")

PILLAR_ORDER_DEFAULT = ["Fragrance", "Skincare", "Makeup", "Fashion", "Vlog", "Lifestyle"]


# ───────────────────────── schemas ─────────────────────────
class Priority(BaseModel):
    title: str
    why: str = Field(description="One sentence citing a number from FACTS")
    how: str = Field(description="One concrete action for this week")


class DailyBrief(BaseModel):
    headline: str = Field(description="One sentence: the single most important thing today")
    plain_summary: str = Field(description="3-5 short sentences explaining what is happening on the account, no jargon")
    whats_working: list[str] = Field(max_length=4)
    whats_not_working: list[str] = Field(max_length=4)
    priorities: list[Priority] = Field(min_length=3, max_length=3)
    brand_angle: str = Field(description="How to position the account for brand partnerships, based on real strengths")


class PlanIdea(BaseModel):
    pillar: str
    format: str = Field(description="e.g. GRWM, wear test, routine, outfit styling, vlog")
    duration_target_s: int = Field(ge=8, le=75)
    hook: str = Field(description="Exact first line, spoken and as on-screen text")
    concept: str = Field(description="2-3 sentences: what the video is")
    shot_list: list[str] = Field(min_length=3, max_length=7, description="Short shot descriptions in order")
    on_screen_text: str
    caption: str
    hashtags: list[str] = Field(max_length=6)
    sound_note: str = Field(description="Original voiceover or a trending sound; no specific song claims")
    brand_angle: str = Field(description="What kind of brand could sponsor this and why")
    why_this_works: str = Field(description="Cite the pattern from FACTS this is based on")
    filming_minutes: int = Field(ge=5, le=120)
    difficulty: Literal["easy", "medium", "hard"]


class WeekPlan(BaseModel):
    ideas: list[PlanIdea]


class Beat(BaseModel):
    t_start: int
    t_end: int
    visual: str
    voiceover: str
    on_screen_text: str


class Script(BaseModel):
    title: str
    total_seconds: int
    beats: list[Beat] = Field(min_length=3, max_length=8)
    caption: str
    hashtags: list[str]
    cta: str
    lighting_and_framing: list[str]
    mistakes_to_avoid: list[str]


class Pitch(BaseModel):
    subject_line: str
    email_body: str
    creative_concept: str
    deliverables: list[str]
    follow_up: str = Field(description="A short follow-up to send after 5-7 days")


# ───────────────────────── facts for prompts ─────────────────────────
def compact_facts(f: dict, insights: list[dict], readiness: dict | None = None) -> dict:
    if f.get("empty"):
        return {"empty": True}
    top = lambda rows, n=4: [  # noqa: E731
        {key: r.get(key) for key in ("key", "tag", "n", "median_views", "lift", "median_er", "confidence")} for r in rows[:n]]
    return {
        "creator": {"handle": settings.me, "city": settings.CREATOR_CITY},
        "followers": {x: f["followers"].get(x) for x in ("current", "delta_7d", "delta_30d", "avg_daily_gain", "next_milestone", "days_to_next_milestone")},
        "kpis": f["kpis"], "cadence": {x: f["cadence"].get(x) for x in ("posts_7d", "posts_30d", "per_week_28d", "days_since_last")},
        "target_posts_per_week": settings.POSTS_PER_WEEK_TARGET,
        "best_by": {"duration": top(f["breakdown"]["duration"]), "pillar": top(f["breakdown"]["pillar"]),
                    "hook": top(f["breakdown"]["hook"]), "time_block": top(f["breakdown"]["block"]), "hashtags": top(f.get("hashtags", []), 5)},
        "retention": {x: (f.get("studio") or {}).get(x) for x in ("median_full_watch_pct", "median_avg_watch_ratio", "median_for_you_pct")} if f.get("studio") else None,
        "niche_breakout_patterns": {c: [{"key": r["key"], "lift": round(r["lift"], 2), "n": r["n"]} for r in rows[:3]]
                                    for c, rows in (f.get("patterns", {}).get("patterns", {}) or {}).items()},
        "niche_hashtags": [t["tag"] for t in f.get("niche_hashtags", [])[:6]],
        "peer_count": len([p for p in f.get("peers", []) if not p["is_me"]]),
        "insights": [{"id": i["id"], "title": i["title"], "detail": i["detail"], "evidence": i["evidence"], "confidence": i["confidence"]} for i in insights[:10]],
        "readiness_score": (readiness or {}).get("score"), "sample_note": f"{f['kpis']['videos_mature']} mature own videos analysed",
    }


# ───────────────────────── daily brief ─────────────────────────
def make_brief(facts: dict, insights: list[dict]) -> tuple[dict, bool]:
    """Returns (brief_dict, ai_used)."""
    if facts.get("empty"):
        return fallback_brief(facts, insights), False
    prompt = f"FACTS (JSON):\n{json.dumps(facts, default=str)}\n\nWrite today's brief for the creator."
    try:
        b = llm.structured(prompt, DailyBrief, system=SYSTEM, temperature=0.35)
        return b.model_dump(), True
    except llm.LLMUnavailable:
        return fallback_brief(facts, insights), False


def fallback_brief(facts: dict, insights: list[dict]) -> dict:
    if facts.get("empty"):
        return {"headline": "No data yet", "plain_summary": "Run the agent to load your first snapshot.", "whats_working": [],
                "whats_not_working": [], "priorities": [], "brand_angle": ""}
    wins = [i for i in insights if i["kind"] == "win"]
    gaps = [i for i in insights if i["kind"] in ("warning", "opportunity")]
    fol = facts["followers"]
    kp = facts["kpis"]
    parts = []
    if fol.get("current") is not None:
        parts.append(f"You have {k(fol['current'])} followers" + (f" ({'+' if fol['delta_7d'] >= 0 else ''}{fol['delta_7d']} this week)." if fol.get("delta_7d") is not None else "."))
    if kp.get("median_views_last10"):
        trend = ""
        if kp.get("median_views_prev10"):
            ch = (kp["median_views_last10"] / kp["median_views_prev10"] - 1) * 100
            trend = f", {'up' if ch >= 0 else 'down'} {abs(ch):.0f}% on your previous 10"
        parts.append(f"A typical recent video gets about {k(kp['median_views_last10'])} views{trend}.")
    parts.append(f"You posted {facts['cadence']['posts_30d']} times in the last 30 days against a target of {facts['target_posts_per_week']} a week.")
    if wins:
        parts.append(wins[0]["title"] + ".")
    prios = [{"title": i["title"], "why": i["evidence"] or i["detail"], "how": i["action"]} for i in (gaps + wins)[:3]]
    while len(prios) < 3:
        prios.append({"title": "Keep collecting data", "why": "More videos make every pattern more reliable.", "how": "Post consistently and re-run the agent daily."})
    top_p = next((r for r in facts["best_by"]["pillar"] if r.get("n", 0) >= 2), None)
    angle = (f"Lead with {top_p['key']} content: it is your best-performing pillar so far. Show 2–3 finished, well-lit examples in your pitch."
             if top_p else "Pick one pillar to lead with and show 2–3 finished, well-lit examples in your pitch.")
    return {"headline": (insights[0]["title"] if insights else "Keep going"), "plain_summary": " ".join(parts),
            "whats_working": [i["title"] for i in wins[:4]], "whats_not_working": [i["title"] for i in gaps[:4]],
            "priorities": prios, "brand_angle": angle}


# ───────────────────────── weekly plan ─────────────────────────
TEMPLATES = {
    "Fragrance": [("Scent wear test", 24, "POV: you finally found a scent that gets compliments", ["Bottle close-up in window light", "Spray in slow motion", "Walk-and-turn outfit shot", "Reaction line to camera"]),
                  ("Scent layering combo", 28, "Two scents from my shelf that smell like a million", ["Both bottles side by side", "Spray order on wrists", "Smell reaction", "Notes on screen"])],
    "Skincare": [("Honest routine", 28, "The only 3 steps I'd keep if my skincare shelf disappeared", ["Products lined up", "Texture swatch macro", "Application close-up", "Result in daylight"]),
                 ("Mistake to avoid", 22, "Stop doing this to your skin barrier", ["Talking-head hook", "Common mistake demo", "Better alternative", "Final glow shot"])],
    "Makeup": [("Quick GRWM", 29, "Get ready with me for a Friday night in 5 minutes", ["Bare face hook", "Base step", "Eyes + lips", "Final reveal turn"]),
               ("Product honest review", 26, "Is this concealer actually worth it?", ["Product swatch", "Application", "8-hour check", "Verdict to camera"])],
    "Fashion": [("One item, three looks", 27, "One pair of heels styled 3 ways", ["Item on its own", "Look 1 transition", "Look 2 transition", "Look 3 + verdict"]),
                ("Outfit of the week", 22, "Fit check for a Saturday brunch", ["Mirror/door-frame full look", "Detail close-ups", "Walking shot", "Where each piece is from"])],
    "Vlog": [("Day in my life", 45, "Day in my life as a developer who also creates", ["Morning light shot", "Desk/work moment", "Creator moment", "Evening wind-down"]),
             ("Weekend reset", 40, "My Sunday reset that makes the week easier", ["Tidy-up montage", "Routine", "Meal/coffee", "Plan for the week"])],
    "Lifestyle": [("Soft-life routine", 30, "My slow morning routine in 30 seconds", ["Window light wake-up", "Tea/coffee pour", "Skincare/outfit", "Leaving the house"])],
}
HOOK_PREFIX = {"POV": "POV: ", "Question": "", "Numbered list": "", "Contrarian / Warning": "", "Recommendation": ""}
BLOCK_TIME = {"Morning 6-11": "08:30", "Midday 11-15": "12:30", "Afternoon 15-18": "16:30", "Evening 18-22": "19:00", "Late night 22-6": "22:30"}


def _best_block(f: dict) -> str:
    rows = [r for r in (f.get("breakdown", {}).get("block") or []) if r["n"] >= 3 and (r.get("lift") or 0) >= 1.0]
    return rows[0]["key"] if rows else "Evening 18-22"


def _pillar_order(f: dict) -> list[str]:
    ranked = [r["key"] for r in (f.get("breakdown", {}).get("pillar") or []) if r["n"] >= 3 and r["key"] in TEMPLATES]
    niche = [r["key"] for r in (f.get("patterns", {}).get("patterns", {}).get("pillar") or []) if r["key"] in TEMPLATES]
    order: list[str] = []
    for p in ranked + niche + PILLAR_ORDER_DEFAULT:
        if p not in order:
            order.append(p)
    return order


def schedule(f: dict, n: int, now: datetime | None = None) -> list[tuple[date, str]]:
    tz = ZoneInfo(settings.TIMEZONE)
    local = (now or datetime.now(tz)).astimezone(tz) if (now and now.tzinfo) else datetime.now(tz)
    start = local.date() if local.hour < 16 else local.date() + timedelta(days=1)
    n = max(1, min(7, n))
    offsets = [round(i * 6 / max(1, n - 1)) if n > 1 else 0 for i in range(n)]
    t = BLOCK_TIME.get(_best_block(f), "19:00")
    return [(start + timedelta(days=o), t) for o in offsets]


def make_plan(f: dict, facts: dict, now: datetime | None = None) -> tuple[list[dict], bool]:
    n = settings.POSTS_PER_WEEK_TARGET
    slots = schedule(f, n, now)
    ideas: list[dict] | None = None
    used_ai = False
    if not f.get("empty"):
        prompt = (f"FACTS (JSON):\n{json.dumps(facts, default=str)}\n\nCreate exactly {n} video ideas for the next 7 days. "
                  f"Pillars must be among: Fragrance, Skincare, Makeup, Fashion, Vlog, Lifestyle. Use at least 3 different pillars. "
                  f"Make {max(1, n - 1)} ideas lean on the best-performing pillar/duration/hook in FACTS and make 1 a clearly-labelled experiment "
                  f"based on niche_breakout_patterns. Each idea must be fully filmable on a phone with window light; keep durations 15-45s unless it is a vlog.")
        try:
            plan = llm.structured(prompt, WeekPlan, system=SYSTEM, temperature=0.6)
            ideas = [i.model_dump() for i in plan.ideas][:n]
            used_ai = len(ideas) >= 1
        except llm.LLMUnavailable:
            ideas = None
    if not ideas:
        ideas = fallback_ideas(f, n)
    for i, idea in enumerate(ideas):
        d, t = slots[min(i, len(slots) - 1)]
        idea["post_time"] = t
        idea["plan_date"] = d.isoformat()
    return ideas, used_ai


def fallback_ideas(f: dict, n: int) -> list[dict]:
    order = _pillar_order(f)
    best_dur = next((r["key"] for r in (f.get("breakdown", {}).get("duration") or []) if r["n"] >= 3), None)
    best_hook = next((r["key"] for r in (f.get("breakdown", {}).get("hook") or []) if r["n"] >= 3 and r["key"] not in ("Statement", "No caption hook")), None)
    tags = [t["tag"] for t in (f.get("hashtags") or []) if not t["generic"]][:3] or [x for x in settings.hashtags[:3]]
    ideas, used = [], {}
    for i in range(n):
        pillar = order[i % len(order)] if i < len(order) else order[i % len(order)]
        tpls = TEMPLATES[pillar]
        title, dur, hook, shots = tpls[used.get(pillar, 0) % len(tpls)]
        used[pillar] = used.get(pillar, 0) + 1
        exp = (i == n - 1 and n > 1)
        ideas.append({
            "pillar": pillar, "format": title, "duration_target_s": dur, "hook": hook,
            "concept": f"{title}: show the real product/outfit, one clear takeaway, and an honest verdict.",
            "shot_list": shots, "on_screen_text": hook, "caption": f"{hook} #{tags[0]}" if tags else hook,
            "hashtags": tags, "sound_note": "Original voiceover over a quiet trending bed; keep your voice clear.",
            "brand_angle": f"Natural fit for {pillar.lower()} brands that want honest, well-lit demos.",
            "why_this_works": (f"Template idea. Your data favours {best_dur or 'short'} videos" + (f" and “{best_hook}” hooks." if best_hook else ".")) if not exp else "Experiment slot: tests a pillar you post less, so you learn something new.",
            "filming_minutes": 25, "difficulty": "easy",
            "experiment": exp,
        })
    return ideas


# ───────────────────────── script ─────────────────────────
def make_script(idea: dict, facts: dict) -> tuple[dict, bool]:
    prompt = (f"FACTS (JSON):\n{json.dumps(facts, default=str)}\n\nIDEA:\n{json.dumps(idea, default=str)}\n\n"
              f"Write a second-by-second filming script for this idea. Total ≈ {idea.get('duration_target_s', 25)} seconds. "
              f"Beat 1 must be the hook within the first 2 seconds. Include lighting/framing advice for a phone and window light.")
    try:
        s = llm.structured(prompt, Script, system=SYSTEM, temperature=0.5)
        return s.model_dump(), True
    except llm.LLMUnavailable:
        return fallback_script(idea), False


def fallback_script(idea: dict) -> dict:
    total = int(idea.get("duration_target_s") or 25)
    shots = idea.get("shot_list") or ["Hook", "Context", "Demo", "Payoff"]
    n = max(3, min(6, len(shots)))
    cuts = [0] + [round(total * (i + 1) / n) for i in range(n)]
    beats = []
    for i in range(n):
        beats.append({"t_start": cuts[i], "t_end": max(cuts[i] + 1, cuts[i + 1]), "visual": shots[i] if i < len(shots) else "B-roll",
                      "voiceover": idea.get("hook", "") if i == 0 else ("Give your honest verdict in one sentence." if i == n - 1 else "Explain this step in one short line."),
                      "on_screen_text": idea.get("on_screen_text", "") if i == 0 else ""})
    return {"title": idea.get("format", "Video"), "total_seconds": total, "beats": beats, "caption": idea.get("caption", ""),
            "hashtags": idea.get("hashtags", []), "cta": "Save this for later and tell me what to review next.",
            "lighting_and_framing": ["Face a large window; keep the light in front or at 45°.", "Vertical 9:16, phone at eye level, wipe the lens.", "Film the hook last if you rehearse it better after the rest."],
            "mistakes_to_avoid": ["Slow intros: show the product or result in the first 2 seconds.", "Back-lit shots against a window.", "Over-long videos: stop when the point is made."]}


# ───────────────────────── pitch ─────────────────────────
def make_pitch(brand: str, vertical: str, deliverables: str, notes: str, kit: dict) -> tuple[dict, bool]:
    prompt = (f"MEDIA KIT (the only stats you may cite): {json.dumps(kit, default=str)}\n"
              f"BRAND: {brand}\nVERTICAL: {vertical}\nDELIVERABLES: {deliverables}\nNOTES FROM CREATOR: {notes or 'none'}\n\n"
              f"Write a short, warm, specific outreach email (under 150 words) pitching this creator. Cite only 2-3 stats from the media kit, "
              f"propose one concrete video concept, and never mention a rate or invent past collaborations.")
    try:
        p = llm.structured(prompt, Pitch, system=SYSTEM, temperature=0.5)
        return p.model_dump(), True
    except llm.LLMUnavailable:
        return fallback_pitch(brand, vertical, deliverables, kit), False


def fallback_pitch(brand: str, vertical: str, deliverables: str, kit: dict) -> dict:
    stats = []
    if kit.get("median_views"):
        stats.append(f"a typical recent video reaches about {k(kit['median_views'])} views")
    if kit.get("median_er"):
        stats.append(f"a {kit['median_er']:.1f}% median engagement rate")
    if kit.get("followers"):
        stats.append(f"{k(kit['followers'])} followers")
    stat_line = ("Right now " + ", ".join(stats) + ".") if stats else ""
    where = f" from {kit['city']}" if kit.get("city") else ""
    handle = kit.get("handle", "")
    return {
        "subject_line": f"{vertical} content idea for {brand} (@{handle})",
        "email_body": (f"Hi {brand} team,\n\nI'm @{handle}, a {vertical.lower()} creator{where} who makes honest, well-lit demos you can actually shop from. "
                       f"{stat_line}\n\nI'd love to create {deliverables or 'a dedicated TikTok'} for {brand}, a short, natural video built around how I'd really use the product. "
                       f"Happy to send a rough storyboard before anything is filmed.\n\nWould you be open to a quick chat or a product to test?\n\nThank you,\n@{handle}"),
        "creative_concept": f"A 25-second honest first-impressions video: product close-up, real application/wear, one clear verdict. Filmed in natural window light.",
        "deliverables": [deliverables or "1 TikTok video", "Raw clips on request", "Usage/Spark Ads authorisation discussed separately"],
        "follow_up": f"Hi {brand} team, just following up on my note last week. Happy to share a one-page storyboard if useful.",
    }
