"""Run as a separate process, like the other integration tests in this directory."""
import json
import os
import secrets
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run_all_tests():
    with tempfile.TemporaryDirectory() as tmp:
        password = secrets.token_urlsafe(24)
        os.environ.update(GPI_DATA_DIR=tmp, AUTO_FETCH_HOURS="0", APP_PASSWORD=password)

        from fastapi.testclient import TestClient
        from app.main import app
        from app.database import get_db
        from app.services import economics
        from app.services.classifier import classify_text
        from app.services.frontier.scope import classify_topics

        assert classify_text("编辑推荐好书", "", [])[1] == "OTHER"
        assert classify_text("Wiley acquires publisher", "open access", [])[1] == "MA_REORG"
        assert "T10" in {t[0] for t in classify_topics({"title": "training‑data"})}

        with TestClient(app) as client:
            api = "/api/economics"
            admin = "/api/admin/economics"

            def rows():
                result = client.get(api)
                assert result.status_code == 200
                return result.json()["events"]

            def submit(event, version=0, withdrawn=False):
                return client.post(admin, json=dict(event=event, version=version, withdrawn=withdrawn))

            original = rows()
            assert len(original) == len(economics.DATA["events"]) == len(economics.SEEDS)
            assert economics.SEEDS["mcgraw-hill-ipo"]["kind"] == "IPO"
            assert economics.SEEDS["mcgraw-hill-ipo"]["basis"] == "融资净额"
            item = dict(economics.SEEDS["wiley-emerald"], amount=410)
            assert client.get(admin).status_code == 401
            assert submit(item, 1).status_code == 401
            assert client.post("/api/admin/login", json={"password": password}).is_success
            assert submit(item).status_code == 409
            assert submit(dict(item, id="duplicate")).status_code == 409
            for invalid in (dict(currency=""), dict(amount=-1), dict(status="拟议"),
                            dict(url="javascript:alert(1)"), dict(basis="未披露"),
                            dict(amount_status="undisclosed"), dict(kind="回购", investment_type="minority"),
                            dict(kind="投资", investment_type="not_applicable"),
                            dict(kind="剥离", basis="剥离对价", divestiture_type="not_applicable")):
                assert submit(dict(item, **invalid), 1).status_code == 422
            assert submit(item, 1).json() == {"version": 2}
            assert submit(dict(item, id="bad-ipo", kind="IPO", basis="授信额度"), 0).status_code == 422
            assert submit(dict(item, id="bad-buyback", kind="回购", basis="融资净额"), 0).status_code == 422
            assert submit(dict(item, id="bad-merger", kind="合并", basis="收入"), 0).status_code == 422
            assert submit(item, 1).status_code == 409
            assert [e["amount"] for e in rows() if e["id"] == item["id"]] == [410]
            assert submit(item, 2, True).is_success
            assert len(rows()) == len(original) - 1
            assert any(e["withdrawn"] for e in client.get(admin).json()["events"])
            assert submit(item, 3).is_success
            assert submit(dict(item, id="new-entry", target="新案例")).json() == {"version": 1}

            # Legacy revisions gain only missing fields from the identity-matched
            # seed; an explicitly revised consideration is never overwritten.
            legacy = dict(item)
            for field in ("consideration_type", "investment_type", "divestiture_type", "amount_status"):
                legacy.pop(field, None)
            revised = dict(legacy, consideration_type="stock")
            with get_db() as conn:
                conn.execute("INSERT INTO economics_revisions (event_id,version,payload,withdrawn,updated) VALUES (?,?,?,0,?)",
                             (item["id"], 50, json.dumps(legacy), "2026-01-01T00:00:00+00:00"))
                conn.execute("INSERT INTO economics_revisions (event_id,version,payload,withdrawn,updated) VALUES (?,?,?,0,?)",
                             (item["id"], 51, json.dumps(revised), "2026-01-02T00:00:00+00:00"))
            current = next(e for e in rows() if e["id"] == item["id"])
            assert current["amount_status"] == "disclosed"
            assert current["consideration_type"] == "stock"
            assert current["investment_type"] == "unknown"
            changed = dict(revised, target="修订后的标的", kind="剥离", basis="剥离对价")
            for field in ("consideration_type", "investment_type", "divestiture_type", "amount_status"):
                changed.pop(field, None)
            with get_db() as conn:
                conn.execute("INSERT INTO economics_revisions (event_id,version,payload,withdrawn,updated) VALUES (?,?,?,0,?)",
                             (item["id"], 52, json.dumps(changed), "2026-01-03T00:00:00+00:00"))
            current = next(e for e in rows() if e["id"] == item["id"])
            assert current["amount_status"] == "disclosed"
            assert current["consideration_type"] == "unknown"
            assert current["investment_type"] == "not_applicable"
            assert current["divestiture_type"] == "unknown"

            with get_db() as conn:
                publisher = conn.execute("SELECT id FROM publishers LIMIT 1").fetchone()[0]
                conn.executemany("""
                    INSERT INTO intelligence_items
                    (publisher_id, title, summary, category, event_date, created_at, source_type)
                    VALUES (?, ?, '', 'OTHER', '2099-01-01', '2099-01-01', ?)
                """, [(publisher, "出版收购测试", "RSS"), (publisher, "出版收购测试！", "RSS"),
                      (publisher, "出版收购测试二", "MANUAL")])
            hits = client.get(api + "/leads").json()
            assert sum("出版收购测试" in row["title"] for row in hits) == 1
            assert len(rows()) == len(original) + 1

            year = date.today().year
            with economics.get_cn_frontier_db() as conn:
                conn.execute("""
                    INSERT INTO cn_works (dedup_key,title,journal_name,pub_year,created_at,updated_at)
                    VALUES ('demo','人工智能版权与开放获取收费研究','学刊',?,'','')
                """, (year,))
            with economics.get_frontier_db() as conn:
                for key, scope in (("a", "core_candidate"), ("b", "borderline")):
                    work_id = conn.execute("""
                        INSERT INTO frontier_works (openalex_id,title,publication_year,created_at,updated_at)
                        VALUES (?, 'AI copyright and article processing charges', ?, '', '')
                    """, (key, year - 1)).lastrowid
                    conn.execute("""
                        INSERT INTO frontier_scope_classifications
                        (work_id,rule_suggested_scope,rules_version,created_at,updated_at)
                        VALUES (?,?,'test','','')
                    """, (work_id, scope))
            trends = client.get(api + "/research").json()
            assert trends["years"] == list(range(year - 4, year + 1))
            for side, index in (("cn", -1), ("intl", -2)):
                group = trends[side]
                assert group["totals"][index] == 1, group
                for topic in ("price", "rights"):
                    assert group["counts"][topic][index] == 1
                    assert len(group["papers"][topic]) == 1
            from app.main import _is_active_slot
            old_slot = os.environ.get("GPI_SLOT")
            old_router_state = os.environ.get("GPI_ROUTER_STATE_FILE")
            try:
                os.environ["GPI_SLOT"] = "publisher-blue"
                os.environ["GPI_ROUTER_STATE_FILE"] = str(Path(tmp) / "missing-router.inc")
                assert _is_active_slot() is False
                Path(os.environ["GPI_ROUTER_STATE_FILE"]).write_text('set $active_backend "publisher-green";\n')
                assert _is_active_slot() is False
                os.environ["GPI_SLOT"] = "publisher-green"
                assert _is_active_slot() is True
            finally:
                for key, value in (("GPI_SLOT", old_slot), ("GPI_ROUTER_STATE_FILE", old_router_state)):
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
        print("Publishing economics tests passed")


if __name__ == "__main__":
    run_all_tests()
