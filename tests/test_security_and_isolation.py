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
    tmp_dir = tempfile.mkdtemp(prefix="gji_sec_test_")
    os.environ["GPI_DATA_DIR"] = tmp_dir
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
            print("[PASS] All 19 admin editorial/management endpoints reject guests & regular users (401)")

            # 3. AI & translation endpoints require login (401 for guest)
            for url, body in [
                ("/api/ai/analyze", {"question": "test"}),
                ("/api/review/generate", {"topic": "digital publishing"}),
                ("/api/papers/analyze", {"item_key": "k1", "title": "Test"}),
                ("/api/translate/text", {"text": "Open access"}),
            ]:
                r = client.post(url, json=body)
                assert r.status_code == 401, f"Guest should get 401 on {url}, got {r.status_code}"
            print("[PASS] All 4 AI/translation endpoints require authentication (401 for guests)")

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

            # 8. Foreground vs Admin HTML separation check
            fg_html = client.get("/").text
            for forbidden in ["btn-quick-fetch", "btn-open-seg-modal", "btn-open-fin-modal", "pdf-upload-form", "rss-add-form", "modal-intel", "modal-seg", "modal-fin"]:
                assert forbidden not in fg_html, f"Admin control {forbidden} leaked into foreground index.html!"
            adm_html = client.get("/admin").text
            for required in ["adm-form-intel", "adm-pdf-form", "adm-form-fin", "adm-form-seg", "adm-rss-add-form", "btn-run-backup"]:
                assert required in adm_html, f"Admin control {required} missing from admin.html!"
            print("[PASS] Foreground read-only separation & Admin editorial console HTML verified")

        print("ALL SECURITY, ISOLATION, AND BACKUP TESTS PASSED!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
