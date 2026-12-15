# CreatorPulse AI

A local-first TikTok command center for a beauty / lifestyle / vlog / fashion creator: **daily analytics, niche intelligence, a 7‑day content plan with filming scripts, and brand‑deal tooling**. Python (FastAPI, pandas, SQLAlchemy) + Next.js/TypeScript/Tailwind/Recharts + optional local LLM (Ollama).

Open the dashboard after a busy day and everything is there: what is happening in plain English, what is working, what to film next, how you compare with peers, and how close you are to brand programmes.

## Quick start (works with zero keys)

```bash
# 1) backend
cd backend
python -m venv venv && source venv/bin/activate        # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                                    # set MY_TIKTOK_HANDLE; DEMO_MODE=true to explore
uvicorn app.main:app --port 8000

# 2) frontend (second terminal)
cd frontend && npm install && npm run dev               # http://localhost:3000
```
Click **Run agent now**. With `DEMO_MODE=true` you get a full synthetic dashboard immediately; it is deleted automatically the first time real data arrives.

Optional AI: install Ollama, `ollama pull llama3.1`. Without it you still get rule-based briefs and template plans (the UI says which you are seeing).

First run `python -m app.cli doctor`. Tests: `cd backend && pip install -r requirements-dev.txt && pytest` (24 tests). Frontend: `npm run lint && npm run build`.

## Finding creators in your niche

*Niche & peers → Discover creators.* Candidates come from (1) creators already surfacing in your hashtag scans (free, updates every run) and (2) a **Search TikTok** button that runs Apify's user-search mode by keyword (`searchQueries` + `searchSection: "/user"`, verified on Clockworks' actor pages; on demand only because it costs credits). They are ranked by reach ratio (typical views ÷ followers) × how often they appear, with a size band relative to you. **Track as peer** adds them to the daily scrape and the comparison table; **Not relevant** hides them. You can also add any `@handle` manually.

## Learning from international creators

Track creators as **Local peer** or **International benchmark** (Niche & peers → Discover). Tracking only reads public posts; it does **not** follow anyone on TikTok. Once you track 3+ international creators the app shows: a you / local / international comparison (posting rhythm, length, hashtags, caption length, original audio, sponsored share, pillar and hook mix), plain-English differences, a **brand partnership radar** (accounts @mentioned in sponsored/gifted posts, i.e. brands already working with creators like you) and a **study list** with a watch checklist. Sponsorship is detected from Apify's `isSponsored`/`isAd` fields plus tags like #paidpartnership/#gifted/#ad.

Limits, stated plainly: this measures *what and how often* they post, not lighting, editing, set design or storytelling (that is what the study list is for); mention-based brand detection can include non-brand accounts, so verify; and your own sponsored share is only as good as how you tag posts. I did not seed any named international creators: web results for "top luxury creators" were mostly celebrity ambassadors (not comparable) and listicles with unverifiable sales claims. Find real ones with *Search international creators* and judge them yourself.

## Where the data comes from (and why three sources)

| Source | Gives you | Notes |
|---|---|---|
| **Official TikTok Display API** | followers, following, likes, video count; per video: views, likes, comments, shares, duration, create time | Own account only. Needs an approved developer app. **No** saves, watch time, retention or audience. |
| **TikTok Studio export** (upload in *Data* tab) | avg watch time, full-watch %, traffic sources, audience, ~60 days history | Only you can see this. Desktop Studio → Analytics → download. Parser matches columns by meaning and reports what it understood. |
| **Apify scraping** (optional) | your saves, **peer creators**, **niche hashtags** | Hard per-run spend cap. See the terms note below. |

## Verification status (what I checked, how, and what is still open)

**Verified against primary documentation (read in full, Dec 2026)**
* TikTok Display API v2: `GET /v2/user/info/`, `POST /v2/video/list/` (body `{cursor, max_count ≤ 20}`, response `data.videos / cursor / has_more`, `error.code == "ok"`), field names, and the error table (`access_token_invalid` → refresh+retry, `scope_not_authorized`, `rate_limit_exceeded`…). developers.tiktok.com/docs/en/tiktok-api-v2-video-list, …-get-user-info, …-error-handling. The connector now implements exactly these.
* **Scope gotcha (from TikTok's "User Info APIs Scope Migration" bulletin):** follower/following/likes/video counts need `user.info.stats`; `user.info.basic` only returns open_id, union_id, avatar and display name. The connector degrades gracefully and tells you what to add.
* OAuth: access token 2 h, refresh token 180 days, refresh tokens rotate (saved to the DB each time).
* **TikTok One South Africa:** announcement published by Lifestyle & Tech (28 Sep 2026): Spark Opportunity ≥ 500 followers, Creative Challenge ≥ 1,000 followers (both need TikTok One sign-up in the app), plus **Creator Led Package** (invite from approved agencies). Also reported by TimesLive and Recharged. Each campaign sets its own requirements.
* **TikTok Studio Overview export format**, from a real export in a public GitHub repo (Za1o/tiktok-creator-analytics): columns `Date, Video Views, Profile Views, Likes, Comments, Shares`, UTF‑8 BOM, quoted values, **dates like "November 16" with no year**. The importer now handles all of that; run on that real file the daily totals matched the author's published totals exactly (63,938 views / 453 profile views / 1,036 likes / 4 comments / 164 shares). TikTok's Posts page abbreviates counts ("1M", "290K") and traffic ("Search 99.1%"); both are parsed.
* Apify (Clockworks) actor inputs/outputs incl. `profiles`, `hashtags`, `searchQueries` + `searchSection: "/user"` + `maxProfilesPerQuery`, `isSponsored`, `isAd`, `mentions`, `collectCount`: apify.com/clockworks pages. Free plan credit $5/month.
* Ollama structured outputs: docs.ollama.com/capabilities/structured-outputs (local models only).

**Cannot be verified from where this was built; so I made it checkable on YOUR machine**
* `python -m app.cli doctor` (or Data tab → *Run self-check*) tests your real TikTok token refresh, both TikTok endpoints, and asks **Apify itself** whether our scraper inputs are valid (`validate_input`: no scraping, no credits). It prints a plain fix for anything wrong.

**Still open (honest list)**
* The **per-video Studio "Content" export** (retention, watch time): I found no raw sample. Several sources agree on the metric names (total play time, average watch time, watched full video, new followers, reach, "Favorites"), the importer accepts all of them, and it reports what it understood, but exact headers are unconfirmed. Send me your file's header row if anything is missed.
* **Live scraping quality** (do the keyword searches return good beauty creators?) can only be judged by running it.
* **Heuristics are mine, not standards:** the readiness score weights and the breakout cut-offs (`BREAKOUT_X`, `BREAKOUT_REACH_X`, `MATURE_DAYS` are now configurable). I did not add engagement "benchmarks" because I couldn't source reliable ones.

## Terms, privacy, cost

* TikTok's Terms of Service restrict automated scraping without written approval (quoted by ConductAtlas from TikTok's terms; read the current terms yourself). Prefer the official API + Studio export for *your own* data; keep scraping for modest peer/niche research. Apify itself notes scraped data can include personal data and may fall under GDPR-style laws (South Africa's POPIA is similar in spirit): don't store more than you need.
* `APIFY_MAX_SPEND_USD_PER_RUN` caps cost per actor run (`max_total_charge_usd`).
* Server binds to localhost by default. **Never commit `.env`.**

## How the daily loop works

`uvicorn` starts an APScheduler job (default 06:00 `Africa/Johannesburg`). If your laptop was off, a **catch-up run happens on startup** when data is older than `STALE_AFTER_HOURS`. You can also run `python -m app.cli run` from cron/Task Scheduler. (GitHub Actions can't reach a local Ollama/SQLite, so the original workflow was dropped.)

Pipeline: ingest (official → Apify own/peers/hashtags) → purge demo → analyse → brief + plan. Each step is isolated; one failing source marks the run *partial* instead of killing it. Re-running the same day updates rows (no duplicates). Every view-count is also stored per day, so the app can show **velocity** (views/day) and follower trend.

## What the analytics do

Medians (not averages) per creator; **sample size and confidence on every finding**; videos < 3 days old are excluded from baselines; "vs your norm" = views ÷ your median of last 30 mature videos; breakouts = ≥ 2× the creator's own norm (or views ≥ 3× followers when no baseline); pillar/format/hook come from caption+hashtags only (spoken hooks need transcripts, a good next step).

## Next steps worth building

Transcript extraction (spoken hooks), Instagram Reels/YouTube Shorts ingest, vector memory so ideas never repeat, email reminders, comment sentiment on your own videos.
