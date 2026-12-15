"""Rule-based labelling of videos: content pillar, hook style, duration bucket.

Everything here works from CAPTION + HASHTAGS only (that is all a profile scrape returns).
It cannot hear the spoken hook; the UI says so.
"""
from __future__ import annotations

import re

PILLARS: dict[str, list[str]] = {
    "Skincare": ["skincare", "skin care", "serum", "moisturi", "spf", "sunscreen", "cleanser", "acne", "glass skin",
                 "retinol", "toner", "barrier", "pimple", "hyperpigment", "skin routine", "cerave", "the ordinary"],
    "Makeup": ["makeup", "make up", "mua", "foundation", "concealer", "lipstick", "lip gloss", "lipgloss", "blush",
               "mascara", "eyeshadow", "contour", "highlighter", "brows", "beauty haul", "softglam", "glam"],
    "Fragrance": ["fragrance", "perfume", "cologne", "scent", "fragrancetok", "perfumetok", "parfum", "edp", "edt",
                  "smell good", "smelling good", "layering"],
    "Fashion": ["fashion", "ootd", "outfit", "style", "styling", "thrift", "zara", "aldo", "heels", "sneakers",
                "loafers", "lookbook", "fit check", "fitcheck", "streetwear", "wardrobe", "shein", "haul try"],
    "Hair": ["hair", "braids", "wig", "curls", "wash day", "washday", "hairstyle", "lace front"],
    "Lifestyle": ["lifestyle", "soft life", "softlife", "that girl", "self care", "selfcare", "aesthetic", "routine",
                  "morning routine", "night routine", "reset", "wellness", "apartment", "home", "cafe", "café"],
    "Vlog": ["vlog", "day in my life", "dayinmylife", "diml", "weekend", "get ready", "grwm", "story time",
             "storytime", "come with me", "spend the day", "week in my life"],
}
# GRWM often is skincare+makeup+outfit at once; keep it visible as a format tag instead of forcing a pillar.
FORMATS: dict[str, list[str]] = {
    "GRWM": ["grwm", "get ready with me"],
    "Haul / Try-on": ["haul", "try on", "tryon", "try-on", "unboxing", "pr package"],
    "Review": ["review", "honest", "worth it", "worth the hype", "dupe", "tested", "wear test", "weartest"],
    "Routine": ["routine", "step by step", "steps"],
    "Tutorial": ["tutorial", "how to", "how-to", "tips", "hack"],
    "Storytime / Vlog": ["storytime", "story time", "vlog", "day in my life", "dayinmylife", "diml"],
    "Transition / Aesthetic": ["transition", "aesthetic", "asmr", "cinematic"],
}

_HOOKS: list[tuple[str, re.Pattern]] = [
    ("POV", re.compile(r"^\s*(pov|me when|when you|that moment when)\b", re.I)),
    ("Question", re.compile(r"^\s*(why|what|how|who|do you|are you|did you|have you|can you|is it|should)\b|\?", re.I)),
    ("Numbered list", re.compile(r"^\s*(\d+|three|five|top \d+)\s+(things|ways|tips|products|steps|reasons|mistakes|must)", re.I)),
    ("How-to / Tutorial", re.compile(r"^\s*(how to|learn how|easy way|the secret|hack)\b", re.I)),
    ("Contrarian / Warning", re.compile(r"^\s*(stop|don'?t|never|quit|please stop|you'?re doing|mistake)\b", re.I)),
    ("Story / Confession", re.compile(r"^\s*(story ?time|confession|so (i|my)|i (just|finally|tried|bought|found)|let me tell)\b", re.I)),
    ("Get ready / Routine", re.compile(r"^\s*(grwm|get ready|my (morning|night|skincare|everyday)|come with me|day in)\b", re.I)),
    ("Recommendation", re.compile(r"^\s*(you need|must[- ]have|best|obsessed|favou?rite|my (holy grail|go-?to)|rate|ranking)\b", re.I)),
]

DURATION_BUCKETS = [(0, 15, "0-15s"), (15, 30, "15-30s"), (30, 60, "30-60s"), (60, 10_000, "60s+")]


def _text(caption: str, hashtags: list[str]) -> str:
    return (caption or "").lower() + " " + " ".join(f"#{h}" for h in (hashtags or []))


def classify_pillar(caption: str, hashtags: list[str]) -> str:
    t = _text(caption, hashtags)
    scores = {p: sum(1 for k in kws if k in t) for p, kws in PILLARS.items()}
    best = max(scores, key=lambda p: scores[p])
    return best if scores[best] > 0 else "Other"


def classify_format(caption: str, hashtags: list[str]) -> str:
    t = _text(caption, hashtags)
    for name, kws in FORMATS.items():
        if any(k in t for k in kws):
            return name
    return "Other"


def strip_hashtags(caption: str) -> str:
    return re.sub(r"#\w+", "", caption or "").strip()


def classify_hook(caption: str) -> str:
    first = strip_hashtags(caption)[:140]
    if not first:
        return "No caption hook"
    for name, rx in _HOOKS:
        if rx.search(first):
            return name
    return "Statement"


def duration_bucket(seconds: int | float | None) -> str:
    if seconds is None or seconds != seconds:
        return "unknown"
    for lo, hi, label in DURATION_BUCKETS:
        if lo <= seconds < hi:
            return label
    return "unknown"


GENERIC_TAGS = {"fyp", "foryou", "foryoupage", "fy", "viral", "trending", "tiktok", "xyzbca", "explore", "fypage"}
