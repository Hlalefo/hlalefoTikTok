"""Central settings. Every knob lives in backend/.env (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _to_list(v):
    """Accept a JSON list, a comma separated string, or a real list."""
    if v is None or v == "":
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    s = str(v).strip()
    if s.startswith("["):
        import json
        return [str(x).strip() for x in json.loads(s)]
    return [x.strip() for x in s.split(",") if x.strip()]


def clean_handle(h: str) -> str:
    return h.strip().lstrip("@").lower()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # identity
    MY_TIKTOK_HANDLE: str = "your_handle"
    COMPETITOR_HANDLES: Annotated[list[str], NoDecode] = []
    NICHE_HASHTAGS: Annotated[list[str], NoDecode] = ["grwm", "skincareroutine", "fragrancetok", "ootd", "dayinmylife"]
    # keywords used by the "Search TikTok for creators" button (costs Apify credits, so it is on-demand only)
    DISCOVERY_QUERIES: Annotated[list[str], NoDecode] = ["skincare routine", "fragrance review", "grwm", "south african beauty", "outfit of the day"]
    DISCOVERY_PROFILES_PER_QUERY: int = 15
    # International creators to benchmark against (the "what do they do differently" analysis). Add exact handles you trust.
    INTERNATIONAL_HANDLES: Annotated[list[str], NoDecode] = []
    # Search phrases (not claims) for finding international creators in the aspirational lane.
    INTERNATIONAL_QUERIES: Annotated[list[str], NoDecode] = ["luxury fragrance review", "quiet luxury outfit", "clean girl skincare routine",
                                                             "get ready with me luxury", "designer perfume collection", "editorial makeup"]
    CREATOR_CITY: str = ""
    TIMEZONE: str = "Africa/Johannesburg"

    # sources
    DEMO_MODE: bool = False
    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""
    TIKTOK_REFRESH_TOKEN: str = ""
    APIFY_API_TOKEN: str = ""
    APIFY_ACTOR: str = "clockworks/tiktok-scraper"
    APIFY_MAX_SPEND_USD_PER_RUN: float = 1.0
    OWN_POSTS_TO_SCRAPE: int = 100
    PEER_POSTS_TO_SCRAPE: int = 20
    HASHTAG_POSTS_TO_SCRAPE: int = 20
    SCRAPE_PEERS: bool = True
    SCRAPE_NICHE_HASHTAGS: bool = True

    # ai
    LLM_ENABLED: bool = True
    OLLAMA_MODEL: str = "llama3.1"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_TIMEOUT_SECONDS: int = 180

    # loop
    DAILY_RUN_HOUR: int = 6
    CATCH_UP_ON_STARTUP: bool = True
    STALE_AFTER_HOURS: int = 20
    POSTS_PER_WEEK_TARGET: int = 4

    # Analysis thresholds (heuristics I chose, not industry standards). Tune them.
    BREAKOUT_X: float = 2.0          # a video is a breakout at >= this multiple of its creator's own median views
    BREAKOUT_REACH_X: float = 3.0    # ...or, with no baseline, views >= this multiple of the creator's followers
    MATURE_DAYS: float = 3.0         # videos younger than this are excluded from baselines

    # TikTok One follower minimums as reported for South Africa at launch (Sept/Oct 2026).
    # These can change: always confirm inside TikTok Studio > Creator Marketplace.
    TIKTOK_ONE_SPARK_MIN_FOLLOWERS: int = 500
    TIKTOK_ONE_CHALLENGE_MIN_FOLLOWERS: int = 1000

    # storage / server
    DATABASE_URL: str = "sqlite:///./creator_pulse.db"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("COMPETITOR_HANDLES", "NICHE_HASHTAGS", "CORS_ORIGINS", "DISCOVERY_QUERIES", "INTERNATIONAL_HANDLES", "INTERNATIONAL_QUERIES", mode="before")
    @classmethod
    def _lists(cls, v):
        return _to_list(v)

    # ---- derived ----
    @property
    def me(self) -> str:
        return clean_handle(self.MY_TIKTOK_HANDLE)

    @property
    def peers(self) -> list[str]:
        # drop the placeholder handles that shipped in the original template
        junk = {"beauty_creator_1", "lifestyle_vlog_2", "fashion_creator_3", "real_creator_1",
                "real_creator_2", "real_creator_3", "competitor_beauty_1", "competitor_vlog_2",
                "competitor_fashion_3", "fashion_vlog_3", "fragrance_creator_2"}
        out = []
        for h in self.COMPETITOR_HANDLES:
            h = clean_handle(h)
            if h and h != self.me and h not in junk and h not in out:
                out.append(h)
        return out

    @property
    def hashtags(self) -> list[str]:
        return [h.strip().lstrip("#").lower() for h in self.NICHE_HASHTAGS if h.strip()]

    @property
    def official_api_configured(self) -> bool:
        return bool(self.TIKTOK_CLIENT_KEY and self.TIKTOK_CLIENT_SECRET)

    @property
    def apify_configured(self) -> bool:
        return bool(self.APIFY_API_TOKEN)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
