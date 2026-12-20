"""Regression tests for the 2026-12-20 full-site audit fixes."""

from __future__ import annotations

import asyncio
import csv
import io
import os
import re
import shutil
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def _seed_intl_audit_db() -> None:
    from app.services.frontier.db import get_frontier_db

    with get_frontier_db() as conn:
        j_row = conn.execute(
            "SELECT id, openalex_source_id, name FROM frontier_journals WHERE enabled = 1 AND layer = 'core_seed' ORDER BY id LIMIT 1"
        ).fetchone()
        assert j_row is not None, "Expected seeded core_seed journal"
        jid, src_id, jname = int(j_row[0]), str(j_row[1]), str(j_row[2])
        # 240 regular works from 2025 (citations 1..240) + 15 brand-new 2026 works (citations 0)
        rows = []
        for i in range(1, 241):
            rows.append((f"W2025_{i:04d}", f"10.1002/lp.2025.{i:04d}", f"Scholarly publishing study {i}", 2025, i))
        for i in range(1, 16):
            rows.append((f"W2026_{i:04d}", f"10.1002/lp.2026.{i:04d}", f"AI peer review workflow 2026 study {i}", 2026, 0))
        # Duplicate DOI pair (same normalized DOI, citations 14 vs 13)
        rows.append(("W_DUP_HIGH", "10.3390/publications11020028", "Revisiting open publishing governance", 2023, 14))
        rows.append(("W_DUP_LOW", "  10.3390/Publications11020028 ", "Revisiting open publishing governance", 2023, 13))
        # Pre-existing paratext misclassified as core_publishing
        rows.append(("W_PARA_JI", "10.1002/lp.ji", "Journal Information", 2024, 0))
        rows.append(("W_PARA_AW", "10.1002/lp.aw", "Award", 2024, 0))
        # Genuine research containing "Award" must NOT be dropped
        rows.append(("W_REAL_AW", "10.1002/lp.real", "Awarding peer reviewers in academic publishing: incentives and bias", 2024, 5))

        for wid, (oid, doi, title, yr, cites) in enumerate(rows, start=1):
            conn.execute(
                """
                INSERT INTO frontier_works
                (id, journal_id, source_id, openalex_id, doi, title, publication_year, journal_name, type, cited_by_count, is_oa, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'article', ?, 0, '2026-01-01', '2026-01-01')
                """,
                (wid, jid, src_id, oid, doi, title, yr, jname, cites),
            )
            conn.execute(
                """
                INSERT INTO frontier_scope_classifications
                (work_id, scope_class, rule_suggested_scope, confidence, rules_version, created_at, updated_at)
                VALUES (?, 'core_publishing', 'core_publishing', 0.9, 'test', '2026-01-01', '2026-01-01')
                """,
                (wid,),
            )


def _test_paper_search_pagination() -> None:
    from app.services import openalex_client

    captured_params = []

    class FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "meta": {"count": 75655},
                "results": [
                    {
                        "id": f"https://openalex.org/W_PAGE2_{i}",
                        "display_name": f"Peer review paper {i}",
                        "publication_year": 2025,
                        "type": "article",
                        "authorships": [],
                        "open_access": {"is_oa": False},
                        "primary_location": {"source": {"display_name": "Learned Publishing"}},
                    }
                    for i in range(16)
                ],
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None):
            captured_params.append(dict(params or {}))
            return FakeResp()

    with patch.object(openalex_client.httpx, "AsyncClient", FakeClient):
        res = asyncio.run(openalex_client.search_papers(q="peer review", page=2, per_page=16))

    assert captured_params, "Expected OpenAlex request"
    assert captured_params[0]["page"] == 2, captured_params[0]
    assert captured_params[0]["per-page"] == 16, captured_params[0]
    assert res["total"] == 75655 and res["page"] == 2 and res["per_page"] == 16, res
    assert res["max_pages"] == 10000 // 16, res
    assert len(res["results"]) == 16, len(res["results"])


def run_all_tests() -> None:
    test_data_root = PROJECT_ROOT / "data"
    test_data_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = test_data_root / "audit_fixes_test_run"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    os.environ["GPI_DATA_DIR"] = str(tmp_dir)
    os.environ["AUTO_FETCH_HOURS"] = "0"
    os.environ["FRONTIER_AUTO_SYNC_HOURS"] = "0"
    os.environ["APP_PASSWORD"] = "SuperStrongTestAdminPass!2026"
    os.environ.pop("SESSION_SECRET", None)

    try:
        from fastapi.testclient import TestClient
        from app.database import init_db
        from app.main import app
        from app.services.frontier.analytics import clear_analysis_cache
        from app.services.frontier.db import init_frontier_db
        from app.services.frontier.scope import classify_work

        init_db()
        init_frontier_db()
        _seed_intl_audit_db()
        clear_analysis_cache()

        # 1. Verify paratext title rules reject exact paratext but keep real research
        assert classify_work({"title": "Journal Information", "type": "article"}, "core_seed")["rule_suggested_scope"] == "likely_excluded"
        assert classify_work({"title": "Award", "type": "article"}, "core_seed")["rule_suggested_scope"] == "likely_excluded"
        assert classify_work({"title": "Author Guidelines", "type": "article"}, "core_seed")["rule_suggested_scope"] == "likely_excluded"
        real_aw = classify_work(
            {"title": "Awarding peer reviewers in academic publishing: incentives and bias", "type": "article"},
            "core_seed",
        )
        assert real_aw["rule_suggested_scope"] != "likely_excluded", real_aw

        with TestClient(app) as client:
            # 2. Overview counts reflect dedup (1 dup DOI collapsed) and paratext exclusion (2 rows)
            ov = client.get("/api/frontier/overview?scope_mode=filtered&from_year=2016&to_year=2026")
            assert ov.status_code == 200, ov.text
            ov_data = ov.json()
            expected_count = 240 + 15 + 1 + 1  # 257 (excludes W_DUP_LOW, W_PARA_JI, W_PARA_AW; keeps W_REAL_AW)
            assert ov_data["totals"]["works"] == expected_count, ov_data["totals"]
            assert ov_data["data_quality_audit"]["duplicate_dois_collapsed"] == 1, ov_data["data_quality_audit"]
            assert ov_data["data_quality_audit"]["paratext_excluded"] == 2, ov_data["data_quality_audit"]

            # 3. CSV vs BibTeX exact parity (>200 rows, includes all 15 2026 rows, canonical DOI winner only)
            csv_resp = client.get("/api/frontier/export/works.csv?scope_mode=filtered&from_year=2016&to_year=2026")
            bib_resp = client.get("/api/frontier/export/bibtex?scope_mode=filtered&from_year=2016&to_year=2026")
            assert csv_resp.status_code == 200 and bib_resp.status_code == 200
            csv_rows = list(csv.DictReader(io.StringIO(csv_resp.text.lstrip("\ufeff"))))
            csv_ids = [r["openalex_id"] for r in csv_rows]
            bib_ids = re.findall(r"@article\{[^_,]+_([^,]+),", bib_resp.text)
            assert len(csv_ids) == expected_count, len(csv_ids)
            assert csv_ids == bib_ids, f"CSV/BibTeX mismatch: csv={len(csv_ids)} bib={len(bib_ids)}"
            assert sum(1 for oid in bib_ids if oid.startswith("W2026_")) == 15
            assert "W_DUP_HIGH" in bib_ids and "W_DUP_LOW" not in bib_ids
            assert "W_PARA_JI" not in bib_ids and "W_PARA_AW" not in bib_ids and "W_REAL_AW" in bib_ids

            # Reference mode retains raw rows without silent deletion
            ref_ov = client.get("/api/frontier/overview?scope_mode=reference&from_year=2016&to_year=2026")
            assert ref_ov.status_code == 200
            assert ref_ov.json()["totals"]["works"] == 260, ref_ov.json()["totals"]

            # 4. Paper search route accepts page parameter and forwards it properly
            with patch("app.main.search_papers", new=AsyncMock(return_value={"total": 100, "page": 2, "per_page": 16, "max_pages": 7, "results": [], "query_meta": {}})) as mock_sp:
                sr = client.get("/api/papers/search?q=peer+review&page=2&per_page=16")
                assert sr.status_code == 200, sr.text
                assert mock_sp.call_args.kwargs["page"] == 2

        # 5. OpenAlex client unit check for page alignment (no target_count+12 skip!)
        _test_paper_search_pagination()

        print("[PASS] All 2026-12-20 audit regression tests passed!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
