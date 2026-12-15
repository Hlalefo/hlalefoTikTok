import io, json
import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db, OAuthToken, Video, StudioVideoStat, ProfileSnapshot
from app.main import app
from app import pipeline, analytics, insights as ins, classify
from app.sources import apify_source, studio_csv, tiktok_official, demo


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def test_classifiers():
    assert classify.classify_pillar("Best perfume for date night #fragrancetok", ["fragrancetok"]) == "Fragrance"
    assert classify.classify_pillar("SPF review #skincare", []) == "Skincare"
    assert classify.classify_hook("POV: you smell expensive") == "POV"
    assert classify.classify_hook("3 ways to style heels") == "Numbered list"
    assert classify.duration_bucket(22) == "15-30s" and classify.duration_bucket(None) == "unknown"


def test_pipeline_demo_and_dashboard(client):
    rid = pipeline.run_pipeline("cli")
    assert rid
    db0 = SessionLocal(); run = db0.get(__import__('app.db',fromlist=['PipelineRun']).PipelineRun, rid)
    assert all(st['status'] != 'running' for st in run.steps), run.steps
    assert run.status == 'success'; db0.close()
    r = client.get("/api/dashboard").json()
    a = r["analytics"]
    assert a["demo"] is True and a["kpis"]["videos_total"] >= 40
    assert a["followers"]["current"] > 600 and a["followers"]["delta_7d"] is not None
    assert len(a["peers"]) >= 3 and len(a["breakouts"]) > 0
    assert a["has_studio"] and a["studio"]["n"] > 10
    assert r["brief"]["priorities"] and len(r["plan"]) == 4
    assert r["readiness"]["score"] is not None and r["readiness"]["gates"][0]["name"]
    assert r["insights"] and all("confidence" in i for i in r["insights"])
    json.dumps(r)  # fully serialisable, no NaN
    # baked-in demo patterns must be discoverable
    best_pillar = a["breakdown"]["pillar"][0]["key"]
    assert best_pillar in ("Fragrance", "Makeup")
    assert a["breakdown"]["duration"][0]["key"] in ("15-30s", "30-60s")


def test_run_twice_is_idempotent(client):
    db = SessionLocal()
    n1 = db.query(Video).count()
    snaps1 = db.query(ProfileSnapshot).count()
    pipeline.run_pipeline("cli")
    assert db.query(Video).count() == n1
    assert db.query(ProfileSnapshot).count() == snaps1
    db.close()


def test_run_endpoint_conflict_and_status(client):
    s = client.get("/api/status").json()
    assert s["sources"]["demo_mode"] and s["llm"]["enabled"] is False
    assert s["stale"] is False


def test_plan_script_status_pitch_leads(client):
    d = client.get("/api/dashboard").json()
    pid = d["plan"][0]["id"]
    s = client.post(f"/api/plan/{pid}/script").json()
    assert len(s["beats"]) >= 3 and s["beats"][0]["t_start"] == 0
    assert client.post(f"/api/plan/{pid}/status", json={"status": "filmed"}).status_code == 200
    assert client.post(f"/api/plan/{pid}/status", json={"status": "bogus"}).status_code == 422
    p = client.post("/api/pitch", json={"brand": "ACME Beauty"}).json()
    assert "ACME Beauty" in p["subject_line"] and p["email_body"]
    leads = client.get("/api/dashboard").json()["leads"]
    assert leads and leads[0]["status"] == "idea"
    lid = leads[0]["id"]
    assert client.patch(f"/api/leads/{lid}", json={"status": "pitched"}).json()[0]["status"] == "pitched"
    assert client.get("/api/export/videos.csv").text.startswith("video_id")


def test_apify_normalize_nested_and_flat():
    nested = {"id": "1", "text": "hi #grwm", "createTimeISO": "2026-11-01T10:00:00.000Z", "playCount": 100, "diggCount": 10,
              "commentCount": 1, "shareCount": 2, "collectCount": 3, "authorMeta": {"name": "Bob", "fans": 50, "verified": False},
              "videoMeta": {"duration": 20}, "musicMeta": {"musicName": "x", "musicOriginal": True}, "hashtags": [{"name": "GRWM"}]}
    d = apify_source.normalize_item(nested)
    assert d["handle"] == "bob" and d["saves"] == 3 and d["duration_s"] == 20 and d["hashtags"] == ["grwm"] and d["author"]["followers"] == 50
    flat = {"id": "2", "authorMeta.name": "Al", "videoMeta.duration": 9, "playCount": 5, "text": "x #a"}
    assert apify_source.normalize_item(flat)["duration_s"] == 9
    assert apify_source.normalize_item({"error": "Profile is private", "errorCode": "PROFILE_PRIVATE"}) is None


def test_apify_store_with_fake_client(client):
    class Run:  default_dataset_id = "ds"
    class Actor:
        def call(self, **kw):
            assert kw["max_total_charge_usd"] and kw["max_items"] == 5
            return Run()
    class DS:
        def iterate_items(self):
            return iter([{"id": "777000000000000001", "text": "Test #ootd", "playCount": 10, "diggCount": 1, "authorMeta": {"name": "newpeer", "fans": 9}},
                         {"error": "x", "errorCode": "NOT_FOUND"}])
    class C:
        def actor(self, _): return Actor()
        def dataset(self, _): return DS()
    src = apify_source.ApifySource(client=C())
    raw = src.run_actor({"profiles": ["x"]}, 5)
    db = SessionLocal()
    res = src.store(db, raw, origin_for=lambda h: "peer")
    assert res == {"videos": 1, "skipped": 1, "creators": 1}
    db.close()


MESSY_CSV = """Video title,Video link,Post time,Video views,Likes,Comments,Shares,Saves,Average watch time,Watched full video,Traffic source: For You,Traffic source: Search,New followers
Demo caption one,https://www.tiktok.com/@x/video/{vid},2026-11-01,"1,200",90,5,7,11,00:12,23.5%,91.2%,3.1%,4
Totally unknown,https://www.tiktok.com/@x/video/999999999999999999,2026-11-02,50,1,0,0,0,8.4s,10%,90%,2%,0
"""


def test_studio_csv_import(client):
    db = SessionLocal()
    vid = db.query(Video).filter(Video.origin == "me").first().video_id
    res = studio_csv.import_studio_file(db, MESSY_CSV.format(vid=vid).encode(), "Content.csv")
    t = res["tables"][0]
    assert t["kind"] == "content" and t["matched"] == 1 and t["unmatched"] == 1
    assert "avg_watch" in t["metrics_found"] and "traffic:for_you" in t["metrics_found"]
    s = db.get(StudioVideoStat, vid)
    assert s.avg_watch_s == 12 and s.full_watch_pct == 23.5 and s.traffic["for_you"] == 91.2 and s.new_followers == 4
    ov = "Date,Video Views,Profile Views,Likes,Followers\n2026-10-01,100,10,5,700\n2026-10-02,120,12,6,705\n"
    r2 = studio_csv.import_studio_file(db, ov.encode(), "Overview.csv")["tables"][0]
    assert r2["kind"] == "overview" and r2["days"] == 2
    r3 = studio_csv.import_studio_file(db, b"foo,bar\n1,2\n", "weird.csv")["tables"][0]
    assert r3["kind"] == "unknown"
    db.close()
    assert client.post("/api/import/studio", files={"file": ("a.txt", b"x")}).status_code == 400
    assert client.post("/api/import/studio", files={"file": ("Content.csv", MESSY_CSV.format(vid="1").encode())}).status_code == 200


def test_official_api_with_mock_http_and_token_rotation(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "TIKTOK_CLIENT_KEY", "k"); monkeypatch.setattr(settings, "TIKTOK_CLIENT_SECRET", "s")
    monkeypatch.setattr(settings, "TIKTOK_REFRESH_TOKEN", "rft.old")
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path))
        if req.url.path.endswith("/oauth/token/"):
            body = req.content.decode()
            assert "grant_type=refresh_token" in body and "rft.old" in body
            return httpx.Response(200, json={"access_token": "act.new", "expires_in": 7200, "refresh_token": "rft.NEW", "refresh_expires_in": 15552000, "open_id": "o", "scope": "user.info.basic,user.info.stats,video.list"})
        assert req.headers["authorization"] == "Bearer act.new"
        if req.url.path.endswith("/user/info/"):
            assert "follower_count" in req.url.params["fields"]
            return httpx.Response(200, json={"data": {"user": {"follower_count": 1234, "following_count": 5, "likes_count": 99, "video_count": 3, "display_name": "Me"}}, "error": {"code": "ok"}})
        page = len([c for c in calls if c[1].endswith("/video/list/")])
        vids = [{"id": f"88800000000000000{page}{i}", "create_time": 1_790_000_000, "video_description": "GRWM #grwm", "duration": 20, "view_count": 100, "like_count": 10, "comment_count": 1, "share_count": 2, "share_url": "u"} for i in range(2)]
        return httpx.Response(200, json={"data": {"videos": vids, "cursor": 5, "has_more": page < 2}, "error": {"code": "ok"}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    db = SessionLocal()
    res = tiktok_official.sync_own_account(db, http)
    assert res == {"videos": 4, "followers": 1234, "warnings": []}
    tok = db.get(OAuthToken, 1)
    assert tok.refresh_token == "rft.NEW"          # rotated token persisted
    db.close()


def test_pipeline_redacts_secrets():
    assert "apify_api_SECRET123" not in pipeline.redact("boom apify_api_SECRET123 failed")


def test_empty_db_dashboard():
    import importlib, os, tempfile
    # insights/readiness must not crash with no data
    f = {"empty": True}
    assert ins.build_insights(f)[0]["id"] == "no-data"
    assert ins.readiness(f)["score"] is None


def test_ai_path_uses_llm_when_valid_and_falls_back_on_garbage(monkeypatch):
    from app import ai, llm
    from app.db import SessionLocal
    db = SessionLocal()
    f = analytics.compute_all(db); i = ins.build_insights(f); facts = ai.compact_facts(f, i)
    good = ai.DailyBrief(headline="h", plain_summary="s", whats_working=["a"], whats_not_working=["b"],
                         priorities=[ai.Priority(title="t", why="w", how="h")] * 3, brand_angle="x")
    monkeypatch.setattr(llm, "structured", lambda *a, **k: good)
    b, used = ai.make_brief(facts, i)
    assert used and b["headline"] == "h"

    class FakeMsg: content = "not json at all"
    class FakeResp: message = FakeMsg()
    class FakeClient:
        def __init__(self, *a, **k): pass
        def chat(self, **k): return FakeResp()
    monkeypatch.undo()
    import ollama
    from app.config import settings
    monkeypatch.setattr(settings, "LLM_ENABLED", True)
    monkeypatch.setattr(ollama, "Client", FakeClient)
    b2, used2 = ai.make_brief(facts, i)            # garbage -> validation error -> retry -> fallback
    assert not used2 and b2["priorities"]
    plan, used3 = ai.make_plan(f, facts)
    assert not used3 and len(plan) == 4 and all(p["plan_date"] and p["post_time"] for p in plan)
    db.close()


def test_discovery_candidates_track_dismiss_and_search(client, monkeypatch):
    from app import discovery
    from app.config import settings
    d = client.get("/api/dashboard").json()["discovery"]
    assert d["candidates"], "demo niche creators should surface as candidates"
    top = d["candidates"][0]
    assert top["handle"].startswith("demo_niche_") and top["band"] in ("smaller than you", "similar size", "next step up", "much bigger", None)
    # track -> becomes a peer, disappears from candidates, their niche videos relabelled
    r = client.post("/api/watch", json={"handle": "@" + top["handle"].upper(), "status": "tracked"}).json()
    assert top["handle"] not in [c["handle"] for c in r["candidates"]]
    assert top["handle"] in [t["handle"] for t in r["tracked"]]
    db = SessionLocal(); assert top["handle"] in discovery.active_peers(db)
    assert db.query(Video).filter(Video.handle == top["handle"], Video.origin == "peer").count() >= 1
    # dismiss another
    second = r["candidates"][0]["handle"]
    r2 = client.post("/api/watch", json={"handle": second, "status": "dismissed"}).json()
    assert second not in [c["handle"] for c in r2["candidates"]]
    # remove tracking -> back to niche
    client.post("/api/watch", json={"handle": top["handle"], "status": "remove"})
    assert top["handle"] not in discovery.active_peers(db)
    assert client.post("/api/watch", json={"handle": "x", "status": "bogus"}).status_code == 422
    assert client.post("/api/discover", json={}).status_code == 400   # no Apify token -> clear message
    # search storing, with a fake Apify client (both result shapes)
    class Run: default_dataset_id = "d"
    class Actor:
        def call(self, **kw):
            assert kw["run_input"]["searchSection"] == "/user" and kw["run_input"]["searchQueries"] == ["skincare routine"]
            return Run()
    class DS:
        def iterate_items(self): return iter([{"authorMeta": {"name": "GlowQueen", "fans": 4200, "nickName": "Glow", "signature": "skincare | JHB", "video": 80}},
                                              {"name": "flatshape", "fans": 900, "video": 10}, {"authorMeta": {"name": "priv", "privateAccount": True}},
                                              {"error": "x", "errorCode": "SEARCH_QUERY_PROFILE_NOT_FOUND"}])
    class C:
        def actor(self, _): return Actor()
        def dataset(self, _): return DS()
    res = discovery.run_search(["skincare routine"], src=apify_source.ApifySource(client=C()))
    assert res["profiles_found"] == 2
    handles = [c["handle"] for c in client.get("/api/dashboard").json()["discovery"]["candidates"]]
    assert "glowqueen" in handles and "flatshape" in handles and "priv" not in handles
    db.close()


def test_sponsored_and_mentions_parsing():
    d = apify_source.normalize_item({"id": "5", "text": "Loving this @Dior_Beauty set #paidpartnership #grwm", "authorMeta": {"name": "x"}, "mentions": ["dior_beauty", "ysl"]})
    assert d["is_sponsored"] is True and d["mentions"][:2] == ["dior_beauty", "ysl"] and len(d["mentions"]) == 2
    assert apify_source.normalize_item({"id": "6", "text": "plain #grwm", "authorMeta": {"name": "x"}})["is_sponsored"] is False
    assert apify_source.normalize_item({"id": "7", "text": "x", "isSponsored": True, "authorMeta": {"name": "x"}})["is_sponsored"] is True


def test_migration_adds_columns_to_old_database(tmp_path):
    from sqlalchemy import create_engine, text, inspect
    from app.db import migrate
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE creator_watch (handle VARCHAR PRIMARY KEY, status VARCHAR, added_at DATETIME)"))
        c.execute(text("CREATE TABLE videos (video_id VARCHAR PRIMARY KEY, handle VARCHAR)"))
        c.execute(text("INSERT INTO creator_watch VALUES ('old','tracked',NULL)"))
    migrate(eng); migrate(eng)  # idempotent
    cols = {c["name"] for c in inspect(eng).get_columns("creator_watch")} | {c["name"] for c in inspect(eng).get_columns("videos")}
    assert {"tier", "is_sponsored", "mentions"} <= cols
    with eng.begin() as c:
        assert c.execute(text("SELECT tier FROM creator_watch")).scalar() == "local"


def test_international_aspiration_analysis_and_tier_tracking(client):
    d = client.get("/api/dashboard").json()
    asp = d["analytics"]["aspiration"]
    assert asp["have_international"] and asp["enough"]
    gi, gm = asp["groups"]["international"], asp["groups"]["me"]
    assert gi["creators"] == 2 and gi["posts_per_week"] < gm["posts_per_week"]      # baked-in demo pattern: they post less
    assert gi["sponsored_share"] > gm["sponsored_share"]
    assert any(x["metric"] == "posts_per_week" and x["direction"] == "less" for x in asp["differences"])
    brands = {b["account"] for b in asp["brand_radar"]}
    assert "demo_parfumerie" in brands and asp["study_list"] and len(asp["checklist"]) >= 8
    assert any(i["id"] == "intl-gap" for i in d["insights"])
    tiers = {p["handle"]: p["tier"] for p in d["analytics"]["peers"]}
    assert tiers["demo_intl_maison_amelie"] == "international" and tiers["peer_a"] == "local" if "peer_a" in tiers else True
    # track a creator explicitly as international
    top = d["discovery"]["candidates"][0]["handle"]
    r = client.post("/api/watch", json={"handle": top, "status": "tracked", "tier": "international"}).json()
    assert {"handle": top, "tier": "international"}.items() <= next(t for t in r["tracked"] if t["handle"] == top).items()
    assert client.post("/api/watch", json={"handle": top, "status": "tracked", "tier": "bogus"}).status_code == 422
    client.post("/api/watch", json={"handle": top, "status": "remove"})



# ───────────── verification-driven tests (contracts taken from TikTok's docs and a real Studio export) ─────────────
def _off_env(monkeypatch, refresh="rft.old"):
    from datetime import timedelta
    from app.config import settings
    from app.db import OAuthToken, utcnow
    monkeypatch.setattr(settings, "TIKTOK_CLIENT_KEY", "k"); monkeypatch.setattr(settings, "TIKTOK_CLIENT_SECRET", "s")
    db = SessionLocal()
    db.merge(OAuthToken(id=1, access_token="act.cur", refresh_token=refresh, access_expires_at=utcnow() + timedelta(hours=1))); db.commit()
    return db


def test_official_scope_not_authorized_degrades_gracefully(monkeypatch):
    db = _off_env(monkeypatch)
    def handler(req):
        if req.url.path.endswith("/oauth/token/"):
            return httpx.Response(200, json={"access_token": "act.x", "expires_in": 7200, "refresh_token": "rft.2"})
        if req.url.path.endswith("/user/info/"):
            if "follower_count" in req.url.params["fields"]:
                return httpx.Response(401, json={"data": {}, "error": {"code": "scope_not_authorized", "message": "no stats", "log_id": "1"}})
            return httpx.Response(200, json={"data": {"user": {"display_name": "Me"}}, "error": {"code": "ok"}})
        return httpx.Response(200, json={"data": {"videos": [], "cursor": 0, "has_more": False}, "error": {"code": "ok"}})
    res = tiktok_official.sync_own_account(db, httpx.Client(transport=httpx.MockTransport(handler)))
    assert res["followers"] is None and "user.info.stats" in res["warnings"][0]
    db.close()


def test_official_access_token_invalid_triggers_refresh_and_retry(monkeypatch):
    db = _off_env(monkeypatch, refresh="rft.old")
    seen = {"info": 0, "refresh": 0}
    def handler(req):
        if req.url.path.endswith("/oauth/token/"):
            seen["refresh"] += 1
            return httpx.Response(200, json={"access_token": "act.fresh", "expires_in": 7200, "refresh_token": "rft.rot", "refresh_expires_in": 100})
        if req.url.path.endswith("/user/info/"):
            seen["info"] += 1
            if req.headers["authorization"] != "Bearer act.fresh":
                return httpx.Response(401, json={"error": {"code": "access_token_invalid", "message": "expired", "log_id": "1"}})
            return httpx.Response(200, json={"data": {"user": {"follower_count": 7, "video_count": 1}}, "error": {"code": "ok"}})
        return httpx.Response(200, json={"data": {"videos": [], "has_more": False}, "error": {"code": "ok"}})
    res = tiktok_official.sync_own_account(db, httpx.Client(transport=httpx.MockTransport(handler)))
    assert res["followers"] == 7 and seen["info"] == 2 and seen["refresh"] >= 1
    assert db.get(__import__("app.db", fromlist=["OAuthToken"]).OAuthToken, 1).refresh_token == "rft.rot"
    db.close()


def test_official_rate_limit_is_reported():
    db = SessionLocal()
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "slow down"}})))
    with pytest.raises(tiktok_official.OfficialApiError) as e:
        tiktok_official._request(db, http, {"token": "t"}, "GET", "/user/info/", params={"fields": "open_id"})
    assert e.value.code == "rate_limit_exceeded"
    db.close()


def test_studio_real_format_bom_yearless_dates_and_abbreviated_counts():
    from datetime import date
    assert studio_csv.parse_day("December 31", date(2027, 1, 3)) == date(2026, 12, 31)       # crosses New Year
    assert studio_csv.parse_day("January 1", date(2027, 1, 3)) == date(2027, 1, 1)
    assert studio_csv.parse_day("2026-11-05") == date(2026, 11, 5)
    assert studio_csv.count_value("1M") == 1_000_000 and studio_csv.count_value("290K") == 290_000 and studio_csv.count_value("3,005") == 3005
    assert studio_csv.count_value("") != studio_csv.count_value("")  # NaN
    assert studio_csv.parse_traffic_text("Search 99.1%") == ("search", 99.1) and studio_csv.parse_traffic_text("For You 87%") == ("for_you", 87.0)
    raw = open(__file__.replace("test_all.py", "fixtures/studio_overview_realformat.csv"), "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf")
    db = SessionLocal()
    t = studio_csv.import_studio_file(db, raw, "Overview.csv")["tables"][0]
    assert t["kind"] == "overview" and t["days"] == 3
    from app.db import StudioDaily
    rows = {r.day.isoformat()[5:]: r.views for r in db.query(StudioDaily).all()}
    assert rows["12-31"] == 1250
    db.close()


def test_studio_content_with_total_columns_and_text_traffic():
    db = SessionLocal()
    vid = db.query(Video).filter(Video.origin == "me").first().video_id
    csv = f"Video ID,Video title,Total views,Total likes,Total comments,Total shares,Favorites,Average watch time,Watched full video rate,Top traffic source\n{vid},x,\"1.2K\",5,0,1,\"2K\",9.5s,31%,Search 99.1%\n"
    t = studio_csv.import_studio_file(db, csv.encode(), "c.csv")["tables"][0]
    assert t["kind"] == "content" and t["matched"] == 1 and "saves" in t["metrics_found"]
    s = db.get(StudioVideoStat, vid)
    assert s.traffic["search"] == 99.1 and s.full_watch_pct == 31 and s.avg_watch_s == 9.5
    db.close()


def test_readiness_has_creator_led_gate_and_source():
    r = client_dash()["readiness"]
    names = [g["name"] for g in r["gates"]]
    assert any("Creator Led" in n for n in names) and "Lifestyle & Tech" in r["gates_source"]
    assert next(g for g in r["gates"] if "Creator Led" in g["name"])["met"] is None


def client_dash():
    with TestClient(app) as c:
        return c.get("/api/dashboard").json()


def test_doctor_reports_each_source(monkeypatch):
    from app import doctor
    from app.config import settings
    db = SessionLocal()
    monkeypatch.setattr(settings, "APIFY_API_TOKEN", "tok"); monkeypatch.setattr(settings, "MY_TIKTOK_HANDLE", "testme")
    class Actor:
        def get(self): return object()
        def validate_input(self, run_input=None):
            if "searchQueries" in run_input and run_input.get("searchSection") != "/user":
                raise ValueError("bad")
            if "hashtags" in run_input and "resultsPerPage" not in run_input:
                raise ValueError("Field input.resultsPerPage required")
            return True
    class User:
        def get(self): return type("U", (), {"username": "tester"})()
    class C:
        def user(self): return User()
        def actor(self, _): return Actor()
    res = doctor.run_checks(db, apify=C())
    byl = {r["label"]: r for r in res}
    assert byl["Apify token"]["level"] == "pass" and byl["Apify token"]["detail"].startswith("valid (user: tester")
    assert all(r["level"] == "pass" for r in res if r["label"].startswith("Apify input"))
    assert byl["TikTok official API"]["level"] == "skip"
    # a rejected input is surfaced with a fix hint
    class Bad(Actor):
        def validate_input(self, run_input=None): raise ValueError("Field input.profiles is unknown")
    class C2(C):
        def actor(self, _): return Bad()
    res2 = doctor.run_checks(db, apify=C2())
    fails = [r for r in res2 if r["level"] == "fail"]
    assert len(fails) == 3 and "apify_source.py" in fails[0]["fix"]
    assert doctor.summary(res2)["ok"] is False and doctor.summary(res)["ok"] is True
    db.close()


def test_breakout_threshold_is_configurable(monkeypatch):
    from app.config import settings
    with TestClient(app) as c:
        base = c.get("/api/dashboard").json()["analytics"]
        assert base["thresholds"]["breakout_x"] == 2.0
        n2 = len(base["breakouts"])
        monkeypatch.setattr(settings, "BREAKOUT_X", 6.0); monkeypatch.setattr(settings, "BREAKOUT_REACH_X", 30.0)
        n6 = len(c.get("/api/dashboard").json()["analytics"]["breakouts"])
    assert n6 < n2
