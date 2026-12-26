import gzip
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_all_tests() -> None:
    test_data_root = PROJECT_ROOT / "data"
    test_data_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = test_data_root / "security_test_run"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    os.environ["GPI_DATA_DIR"] = str(tmp_dir)
    os.environ["AUTO_FETCH_HOURS"] = "0"
    os.environ["APP_PASSWORD"] = "SuperStrongTestAdminPass!2026"
    os.environ.pop("SESSION_SECRET", None)

    try:
        from fastapi.testclient import TestClient
        from app.database import DB_PATH, get_db, init_db
        from app.main import app
        from app.services.auth_service import (
            _get_secret_key,
            create_signed_token,
            hash_password,
            verify_admin_password,
        )

        # 1. Seed DB + test users
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, nickname, role, is_active, created_at) VALUES (1, 'alice@example.com', ?, 'alice', 'user', 1, '2026-12-01 00:00:00')",
                (hash_password("alicepass123"),),
            )
            conn.execute(
                "INSERT INTO users (id, email, password_hash, nickname, role, is_active, created_at) VALUES (2, '842156@qq.com', ?, '842156', 'user', 1, '2026-12-02 00:00:00')",
                (hash_password("ownerpass123"),),
            )

        # Verify independent SESSION_SECRET != APP_PASSWORD
        secret = _get_secret_key()
        assert secret and secret != os.environ["APP_PASSWORD"], "SESSION_SECRET must not equal APP_PASSWORD"
        assert verify_admin_password("SuperStrongTestAdminPass!2026")
        assert not verify_admin_password("admin123")

        tok_alice = create_signed_token({"uid": 1, "email": "alice@example.com", "role": "user"})
        tok_owner = create_signed_token({"uid": 2, "email": "842156@qq.com", "role": "user"})

        with TestClient(app) as client:
            # 2. All admin-only write/editorial routes must reject both guests AND regular users with 401
            admin_probes = [
                ("POST", "/api/segments", {"publisher_id": "elsevier", "raw_name": "x", "standard_category": "y"}),
                ("POST", "/api/intelligence", {"publisher_id": "elsevier", "title": "x", "summary": "y"}),
                ("PATCH", "/api/intelligence/1", {"verified": 0}),
                ("DELETE", "/api/intelligence/1", None),
                ("GET", "/api/rss", None),
                ("POST", "/api/rss", {"name": "x", "url": "https://example.com/rss"}),
                ("DELETE", "/api/rss/1", None),
                ("POST", "/api/rss/fetch", None),
                ("GET", "/api/fetch-logs", None),
                ("GET", "/api/documents", None),
                ("GET", "/api/documents/1/pages", None),
                ("GET", "/api/documents/1/download-cleaned", None),
                ("DELETE", "/api/documents/1", None),
                ("POST", "/api/financials", {"publisher_id": "elsevier", "fiscal_year": "FY2025", "segment_name": "x", "revenue_usd_m": 10}),
                ("DELETE", "/api/financials/1", None),
                ("POST", "/api/short-drama/profiles", {"publisher_id": "gd_people_press", "group_type": "TRAD_PRESS", "stage": "PILOT"}),
                ("DELETE", "/api/short-drama/profiles/gd_people_press", None),
                ("POST", "/api/verticals/WEB_FICTION/profiles", {"publisher_id": "fanqie_novel", "group_type": "DIGITAL_BENCHMARK", "stage": "SCALED"}),
                ("DELETE", "/api/verticals/WEB_FICTION/profiles/fanqie_novel", None),
                ("POST", "/api/verticals/GAMING/profiles", {"publisher_id": "chinese_media", "group_type": "STATE_GROUP", "stage": "SCALED"}),
                ("DELETE", "/api/verticals/GAMING/profiles/chinese_media", None),
                ("POST", "/api/journals/curated", {"name": "Fake J", "index_type": "ESCI", "discipline": "PUBLISHING"}),
                ("DELETE", "/api/journals/curated/1", None),
                ("GET", "/api/admin/backups", None),
                ("POST", "/api/admin/backups/run", None),
            ]
            for method, url, body in admin_probes:
                r_guest = client.request(method, url, json=body)
                assert r_guest.status_code == 401, f"Guest should get 401 on {method} {url}, got {r_guest.status_code}"
                r_user = client.request(method, url, json=body, cookies={"gji_user_token": tok_alice})
                assert r_user.status_code == 401, f"User should get 401 on {method} {url}, got {r_user.status_code}"
            print("[PASS] All 21 admin editorial/management endpoints reject guests & regular users (401)")

            # 3. AI & translation endpoints require login (401 for guest)
            for url, body in [
                ("/api/ai/analyze", {"question": "test"}),
                ("/api/review/generate", {"topic": "digital publishing"}),
                ("/api/papers/analyze", {"item_key": "k1", "title": "Test"}),
                ("/api/translate/text", {"text": "Open access"}),
                ("/api/intelligence/1/article/translate", {"start_idx": 0, "batch_size": 4}),
            ]:
                r = client.post(url, json=body)
                assert r.status_code == 401, f"Guest should get 401 on {url}, got {r.status_code}"
            print("[PASS] All 5 AI/translation endpoints require authentication (401 for guests)")

            # 4. 6-digit email verification code burns after 5 wrong guesses
            now_ts = int(time.time())
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO email_codes (email, code, purpose, expires_at, used, attempts, created_at) VALUES (?, ?, 'code', ?, 0, 0, ?)",
                    ("brute@example.com", "654321", now_ts + 600, now_ts),
                )
            for attempt in range(1, 5):
                r = client.post("/api/auth/login", json={"email": "brute@example.com", "code": "000000"})
                assert r.status_code == 400, f"Attempt {attempt} expected 400, got {r.status_code}"
            r5 = client.post("/api/auth/login", json={"email": "brute@example.com", "code": "000000"})
            assert r5.status_code == 429, f"Attempt 5 expected 429 burn, got {r5.status_code}"
            # Even the REAL code must now fail because it was burned!
            r_real = client.post("/api/auth/login", json={"email": "brute@example.com", "code": "654321"})
            assert r_real.status_code == 400, f"Burned code should fail with 400, got {r_real.status_code}"
            print("[PASS] Email verification code brute-force protection burns code after 5 wrong guesses")

            # 5. Admin login lockout after 5 wrong attempts (isolated per IP) + HTTPS Secure cookie check
            attacker_hdr = {"X-Forwarded-For": "198.51.100.77"}
            for i in range(4):
                r = client.post("/api/admin/login", json={"password": "wrong"}, headers=attacker_hdr)
                assert r.status_code == 401
            r_lock = client.post("/api/admin/login", json={"password": "wrong"}, headers=attacker_hdr)
            assert r_lock.status_code == 429
            r_still_locked = client.post(
                "/api/admin/login",
                json={"password": "SuperStrongTestAdminPass!2026"},
                headers=attacker_hdr,
            )
            assert r_still_locked.status_code == 429, "Locked IP must remain locked even with correct password"

            # Valid admin login from legit IP over HTTPS sets Secure + HttpOnly cookie
            legit_hdr = {"X-Forwarded-For": "203.0.113.10", "X-Forwarded-Proto": "https"}
            r_adm = client.post(
                "/api/admin/login",
                json={"password": "SuperStrongTestAdminPass!2026"},
                headers=legit_hdr,
            )
            assert r_adm.status_code == 200
            set_cookie = r_adm.headers.get("set-cookie", "")
            assert "HttpOnly" in set_cookie and "Secure" in set_cookie, f"Missing Secure/HttpOnly: {set_cookie}"
            admin_cookie = {"gji_admin_token": r_adm.cookies.get("gji_admin_token")}
            print("[PASS] Admin lockout (5 fails -> 429) and HTTPS Secure+HttpOnly cookies verified")

            # 6. Admin editorial workflow + per-user intelligence starring isolation
            first_pub_id = client.get("/api/publishers").json()[0]["id"]
            r_create = client.post(
                "/api/intelligence",
                json={"publisher_id": first_pub_id, "title": "Admin Test Intel", "summary": "Test summary", "category": "OA"},
                cookies=admin_cookie,
            )
            assert r_create.status_code == 200, r_create.text
            intel_id = r_create.json()["id"]

            # Guest cannot star
            assert client.post(f"/api/intelligence/{intel_id}/star", json={"starred": 1}).status_code == 401
            # Owner stars intel_id
            r_st = client.post(f"/api/intelligence/{intel_id}/star", json={"starred": 1}, cookies={"gji_user_token": tok_owner})
            assert r_st.status_code == 200 and r_st.json()["starred"] == 1
            # Owner sees starred=1, Alice sees starred=0, Guest sees starred=0
            owner_items = [x for x in client.get("/api/intelligence?starred=1", cookies={"gji_user_token": tok_owner}).json() if x["id"] == intel_id]
            alice_items = [x for x in client.get("/api/intelligence?starred=1", cookies={"gji_user_token": tok_alice}).json() if x["id"] == intel_id]
            guest_items = [x for x in client.get("/api/intelligence?starred=1").json() if x["id"] == intel_id]
            assert len(owner_items) == 1 and len(alice_items) == 0 and len(guest_items) == 0
            assert client.get("/api/overview", cookies={"gji_user_token": tok_alice}).json()["counts"]["starred"] == 0
            assert client.get("/api/overview", cookies={"gji_user_token": tok_owner}).json()["counts"]["starred"] >= 1
            # Clean up created intelligence as admin
            assert client.delete(f"/api/intelligence/{intel_id}", cookies=admin_cookie).status_code == 200
            print("[PASS] Per-user intelligence starring isolated across Owner / Alice / Guest")

            # 7. SQLite Hot Backup + Download + Path Traversal Block
            r_bk = client.post("/api/admin/backups/run", cookies=admin_cookie)
            assert r_bk.status_code == 200, r_bk.text
            bk_name = r_bk.json()["filename"]
            r_list = client.get("/api/admin/backups", cookies=admin_cookie)
            assert any(b["filename"] == bk_name for b in r_list.json()["backups"])
            r_dl = client.get(f"/api/admin/backups/{bk_name}", cookies=admin_cookie)
            assert r_dl.status_code == 200 and len(r_dl.content) > 500
            # Verify downloaded gzip decompresses to a valid SQLite database
            raw_db = gzip.decompress(r_dl.content)
            assert raw_db[:16] == b"SQLite format 3\x00"
            assert client.get("/api/admin/backups/not_valid.db.gz", cookies=admin_cookie).status_code == 400
            print(f"[PASS] SQLite hot online backup verified ({bk_name}, {r_bk.json()['size_kb']} KB)")

            # 8. China Publishing & Short-Drama Matrix APIs + Admin CRUD + Non-resurrection on re-seed
            sd_all = client.get("/api/short-drama/profiles")
            assert sd_all.status_code == 200, sd_all.text
            sd_data = sd_all.json()
            assert sd_data["summary"]["total"] == 14, f"Expected 14 seeded short-drama profiles, got {sd_data['summary']}"
            assert sd_data["summary"]["trad_count"] == 9
            assert sd_data["summary"]["private_book_count"] == 2
            assert sd_data["summary"]["digital_benchmark_count"] == 3
            assert sd_data["summary"]["china_publishers_total"] >= 16

            sd_trad = client.get("/api/short-drama/profiles?group_type=TRAD_ALL").json()
            assert len(sd_trad["profiles"]) == 9
            sd_scaled = client.get("/api/short-drama/profiles?stage=SCALED").json()
            assert len(sd_scaled["profiles"]) == 3
            sd_q = client.get("/api/short-drama/profiles?q=厌朱墙").json()
            assert len(sd_q["profiles"]) == 1 and sd_q["profiles"][0]["publisher_id"] == "gd_people_press"

            cn_intel = client.get("/api/intelligence?region=CN").json()
            assert len(cn_intel) >= 10, f"Expected >= 10 CN intelligence items, got {len(cn_intel)}"
            assert all("China" in (it.get("publisher_country") or "") for it in cn_intel)
            cn_sd = client.get("/api/intelligence?region=CN&category=SHORT_DRAMA").json()
            assert len(cn_sd) == 9, f"Expected 9 SHORT_DRAMA CN items, got {len(cn_sd)}"

            # Admin upsert & delete short-drama profile + ensure re-seeding does NOT resurrect deleted row
            r_sd_up = client.post(
                "/api/short-drama/profiles",
                json={
                    "publisher_id": "cnki",
                    "group_type": "STATE_GROUP",
                    "stage": "WATCHING",
                    "entry_mode": "学术语料合规观望",
                    "representative_works": "暂无短剧计划",
                },
                cookies=admin_cookie,
            )
            assert r_sd_up.status_code == 200, r_sd_up.text
            assert client.get("/api/short-drama/profiles").json()["summary"]["total"] == 15
            assert client.delete("/api/short-drama/profiles/cnki", cookies=admin_cookie).status_code == 200
            assert client.get("/api/short-drama/profiles").json()["summary"]["total"] == 14

            # Delete one seeded profile as admin, re-run seed_database(), confirm it stays deleted
            assert client.delete("/api/short-drama/profiles/duzhe_media", cookies=admin_cookie).status_code == 200
            from app.seed_data import seed_database
            seed_database()
            assert client.get("/api/short-drama/profiles").json()["summary"]["total"] == 13

            # Verify WEB_FICTION & GAMING verticals (12 profiles + 5 seeded intel each)
            wf = client.get("/api/verticals/WEB_FICTION/profiles").json()
            assert wf["summary"]["total"] == 12 and wf["summary"]["digital_benchmark_count"] == 6, wf["summary"]
            gm = client.get("/api/verticals/GAMING/profiles").json()
            assert gm["summary"]["total"] == 12 and gm["summary"]["trad_count"] == 6 and gm["summary"]["game_benchmark_count"] == 4, gm["summary"]
            assert len(client.get("/api/intelligence?region=CN&category=WEB_FICTION").json()) == 5
            assert len(client.get("/api/intelligence?region=CN&category=GAMING").json()) == 5
            print("[PASS] Short-Drama (14), Web-Fiction (12) & Gaming (12) vertical matrices, CN filter, admin CRUD & idempotent seeding verified")

            # 8.5 Media sources directory + source_q filter + Chinese classifier accuracy
            ms = client.get("/api/media-sources").json()
            assert ms["cn_count"] >= 7 and ms["global_count"] >= 11, f"Unexpected media counts: {ms}"
            assert ms["sources"][0]["name"] == "中国出版传媒商报", f"Expected 商报 first, got {ms['sources'][0]}"
            src_filtered = client.get("/api/intelligence?source_q=掌阅科技|广东人民出版社").json()
            assert len(src_filtered) >= 2
            from app.services.classifier import classify_text
            pubs_all = client.get("/api/publishers").json()
            p1, c1, _ = classify_text("广东人民出版社联合出品微短剧《厌朱墙》登热榜", "", pubs_all, fallback_publisher_id="china_pub_industry")
            assert p1 == "gd_people_press" and c1 == "SHORT_DRAMA", f"Got {p1}, {c1}"
            p2, c2, _ = classify_text("国家新闻出版署发布出版业“十五五”融合发展规划", "", pubs_all, fallback_publisher_id="china_pub_industry")
            assert p2 == "china_pub_industry" and c2 == "MA_REORG", f"Got {p2}, {c2}"
            p3, c3, _ = classify_text("国内多家出版社推进人工智能大模型与数字出版融合", "", pubs_all, fallback_publisher_id="china_pub_industry")
            assert p3 == "china_pub_industry" and c3 == "AI", f"Got {p3}, {c3}"

            # 8.6 Article reader endpoint + SSRF URL safety + HTML extractor
            from app.services.article_reader import extract_clean_article, is_safe_public_url
            assert not is_safe_public_url("http://127.0.0.1:8000/api/health")
            assert not is_safe_public_url("http://169.254.169.254/latest/meta-data/")
            assert not is_safe_public_url("file:///etc/passwd")
            sample_html = """<html><head><title>测试报道</title></head><body>
                <nav><a href="/">首页</a><a href="/a">栏目</a></nav>
                <article><p>中国出版传媒商报讯 近日多家国有出版集团推进精品微短剧与书剧联动，取得显著成效。</p>
                <p>业内专家指出，传统出版社应立足优质版权资源与合规优势，探索轻资产合作与AI漫剧降本路径。</p></article>
                <footer>版权所有 ICP备12345号</footer></body></html>"""
            t_art, p_art = extract_clean_article(sample_html)
            assert t_art == "测试报道" and len(p_art) == 2 and "ICP备" not in " ".join(p_art)
            assert client.get("/api/intelligence/999999/article").status_code == 404
            assert client.post("/api/intelligence/999999/article/translate", json={"start_idx": 0}, cookies=admin_cookie).status_code == 404
            from app.services.article_reader import _is_mostly_english
            assert _is_mostly_english("The Questions That Defined Scholarly Communication", ["This reflects an important shift in open access."])
            assert not _is_mostly_english("中国出版传媒商报讯 多家出版社布局微短剧", ["传统国有大社正通过联合出品破冰精品微短剧。"])
            print("[PASS] Media sources directory (中国出版传媒商报 + 17 media), source_q filter, CJK classifier & article reader verified")

            # 9. Foreground vs Admin HTML separation check
            fg_html = client.get("/").text
            for forbidden in ["btn-quick-fetch", "btn-open-seg-modal", "btn-open-fin-modal", "pdf-upload-form", "rss-add-form", "modal-intel", "modal-seg", "modal-fin", "adm-form-sd"]:
                assert forbidden not in fg_html, f"Admin control {forbidden} leaked into foreground index.html!"
            assert "pub-sub-china_drama" in fg_html and 'data-pub-sub="china_drama"' in fg_html
            assert 'data-pub-sub="web_fiction"' in fg_html and 'data-pub-sub="gaming"' in fg_html
            assert "reader-tr-bar" in fg_html and "btn-reader-translate" in fg_html
            adm_html = client.get("/admin").text
            for required in ["adm-form-intel", "adm-form-sd", "adm-pdf-form", "adm-form-fin", "adm-form-seg", "adm-rss-add-form", "btn-run-backup"]:
                assert required in adm_html, f"Admin control {required} missing from admin.html!"
            print("[PASS] Foreground read-only separation & Admin editorial console HTML verified")

            # 10. Security audit hardening verification (HTTPS redirect, headers, SSRF, limit, docs, externalized secret)
            r_redir = client.get(
                "http://qikanpublishing.bond/",
                headers={"CF-Visitor": '{"scheme":"http"}', "X-Forwarded-Proto": "http", "CF-Ray": "test-ray"},
                follow_redirects=False,
            )
            assert r_redir.status_code == 301 and r_redir.headers.get("location", "").startswith("https://qikanpublishing.bond/"), r_redir.headers

            r_https = client.get(
                "http://qikanpublishing.bond/",
                headers={"X-Forwarded-Proto": "http", "CF-Visitor": '{"scheme":"https"}', "CF-Ray": "test-ray"},
                follow_redirects=False,
            )
            assert r_https.status_code == 200, f"CF-Visitor https must NOT redirect: {r_https.status_code}"
            assert r_https.headers.get("x-content-type-options") == "nosniff"
            assert r_https.headers.get("x-frame-options") == "DENY"
            csp = r_https.headers.get("content-security-policy") or ""
            assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp and "form-action 'self'" in csp, csp
            assert "max-age=31536000" in (r_https.headers.get("strict-transport-security") or "")
            assert r_https.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
            assert "camera=()" in (r_https.headers.get("permissions-policy") or "")

            assert client.get("/docs").status_code == 404
            assert client.get("/redoc").status_code == 404
            assert client.get("/openapi.json").status_code == 404
            r_sectxt = client.get("/.well-known/security.txt")
            assert r_sectxt.status_code == 200 and "Contact:" in r_sectxt.text
            r_sectxt_alias = client.get("/security.txt")
            assert r_sectxt_alias.status_code == 200 and "Contact:" in r_sectxt_alias.text

            r_pub_health = client.get("/api/health", headers={"CF-Ray": "ext-probe", "CF-Connecting-IP": "1.2.3.4"}).json()
            assert r_pub_health["status"] == "ok" and "git_sha" not in r_pub_health and "slot" not in r_pub_health
            r_int_health = client.get("/api/health").json()
            assert r_int_health["status"] == "ok" and "git_sha" in r_int_health and "slot" in r_int_health

            # Custom LLM & DeepL SSRF rejection across all 4 endpoints
            bad_urls = [
                "http://127.0.0.1:8000/v1",
                "http://169.254.169.254/latest/meta-data",
                "https://10.0.0.1/v1",
                "https://localhost/v1",
                "https://api.deepseek.com:8443/v1",
                "https://user:pass@api.deepseek.com/v1",
            ]
            alice_cookie = {"gji_user_token": tok_alice}
            for bad_u in bad_urls:
                assert client.post(
                    "/api/translate/text",
                    json={"text": "hello", "translate_mode": "custom_llm", "custom_base_url": bad_u, "custom_api_key": "sk-x"},
                    cookies=alice_cookie,
                ).status_code == 400, f"SSRF bypass on /api/translate/text for {bad_u}"
                assert client.post(
                    "/api/papers/analyze",
                    json={"item_key": "W1", "title": "t", "translate_mode": "custom_deepl", "custom_deepl_endpoint": bad_u, "custom_deepl_key": "k"},
                    cookies=alice_cookie,
                ).status_code == 400, f"SSRF bypass on /api/papers/analyze for {bad_u}"
                assert client.post(
                    "/api/intelligence/1/article/translate",
                    json={"start_idx": 0, "translate_mode": "custom_llm", "custom_base_url": bad_u, "custom_api_key": "sk-x"},
                    cookies=alice_cookie,
                ).status_code == 400, f"SSRF bypass on /api/intelligence/1/article/translate for {bad_u}"
                assert client.post(
                    "/api/review/generate",
                    json={"topic": "OA", "api_mode": "custom", "custom_base_url": bad_u, "custom_api_key": "sk-x"},
                    cookies=alice_cookie,
                ).status_code == 400, f"SSRF bypass on /api/review/generate for {bad_u}"

            # SQLite LIMIT -1 blocked & guest force=true blocked
            assert client.get("/api/intelligence?limit=-1").status_code == 422
            assert client.get("/api/intelligence?limit=0").status_code == 422
            assert client.get("/api/intelligence/1/article?force=true").status_code == 401

            # Verify session_secret is NOT inside SQLite or SQLite backup
            with get_db() as conn:
                sec_row = conn.execute("SELECT value FROM app_settings WHERE key = 'session_secret'").fetchone()
                assert sec_row is None, "session_secret must not be stored in SQLite!"
            sec_bk = client.post("/api/admin/backups/run", cookies=admin_cookie).json()
            sec_bk_path = Path(tmp_dir) / "backups" / sec_bk["filename"]
            sec_raw = Path(tmp_dir) / "sec_check.db"
            with gzip.open(sec_bk_path, "rb") as f_in, open(sec_raw, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
            c_sec = sqlite3.connect(sec_raw)
            assert c_sec.execute("SELECT COUNT(*) FROM app_settings WHERE key = 'session_secret'").fetchone()[0] == 0
            assert c_sec.execute("SELECT COUNT(*) FROM email_codes WHERE used = 1").fetchone()[0] == 0
            c_sec.close()

            # Frontend XSS sanitizer check
            app_js_src = client.get("/static/app.js").text
            assert "&#39;" in app_js_src and "function safeHttpUrl(" in app_js_src
            admin_html = client.get("/admin").text
            assert "${escAdmin(item.query)}" in admin_html, "Hot search queries must be escaped before innerHTML rendering"
            assert "${item.query}" not in admin_html, "Raw hot search query rendering is forbidden"
            assert "${escAdmin(l.message)}" in admin_html, "Fetch log messages must be escaped"
            assert "${l.message}" not in admin_html, "Raw fetch log rendering is forbidden"
            assert "部分失败（数据已更新）" in admin_html, "Partial sync state must not be shown as complete"
            cn_frontier_js = client.get("/static/cn_frontier.js").text
            assert "syncSt.status === \"PARTIAL\"" in cn_frontier_js
            assert "最近同步部分失败" in cn_frontier_js

            # Pinned public backend peer verification (httpcore AnyIOStream uses 'server_addr', not 'peername')
            import asyncio
            from app.services.safe_http import UnsafeURLError, _PinnedPublicBackend

            class _FakeStream:
                def __init__(self, server_addr):
                    self._addr = server_addr
                    self.closed = False
                def get_extra_info(self, key):
                    return self._addr if key == "server_addr" else None
                async def aclose(self):
                    self.closed = True

            class _FakeBackend:
                def __init__(self, addr):
                    self._addr = addr
                async def connect_tcp(self, **kwargs):
                    return _FakeStream(self._addr)

            async def _check_pinned_backend():
                pub_backend = _PinnedPublicBackend(_FakeBackend(("93.184.216.34", 443)))
                s_ok = await pub_backend.connect_tcp("93.184.216.34", 443)
                assert not s_ok.closed
                priv_backend = _PinnedPublicBackend(_FakeBackend(("127.0.0.1", 443)))
                try:
                    await priv_backend.connect_tcp("93.184.216.34", 443)
                    raise AssertionError("Private peer IP must be rejected")
                except UnsafeURLError:
                    pass

            asyncio.run(_check_pinned_backend())
            print("[PASS] Security audit hardening verified (HTTPS redirect, headers, SSRF, pinned peer IP, limit, force, secret externalization, XSS)")

        print("ALL SECURITY, ISOLATION, AND BACKUP TESTS PASSED!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
