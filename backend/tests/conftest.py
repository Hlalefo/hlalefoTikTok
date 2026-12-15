import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
_d = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{_d}/t.db", MY_TIKTOK_HANDLE="testme", DEMO_MODE="true", LLM_ENABLED="false",
                  APIFY_API_TOKEN="", TIKTOK_CLIENT_KEY="", COMPETITOR_HANDLES="peer_a,peer_b,peer_c", CATCH_UP_ON_STARTUP="false")
