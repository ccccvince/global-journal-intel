"""Offline regressions for reference refresh, outflow publication and OpenAlex paging."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def check_citations():
    from app import main
    from app.database import get_db

    with get_db() as conn:
        conn.executemany(
            "INSERT INTO saved_papers(user_id, id, title, referenced_works, refs_synced, saved_at) "
            "VALUES (1, ?, 'Sample', ?, 1, '2026-12-01')",
            [("W1", '["W2"]'), ("W2", "[]")],
        )
    replies = [
        httpx.ReadTimeout("offline"),
        httpx.Response(200, json={"results": [{"id": "W1"}, {"id": "W2", "referenced_works": []}]}),
        httpx.Response(200, json={"results": [{"id": "W1", "referenced_works": []}]}),
    ]
    with patch.object(main, "get_current_user", return_value={"id": 1}), patch.object(
        httpx.AsyncClient, "get", AsyncMock(side_effect=replies)
    ) as upstream:
        for force, edges, synced in [(True, 1, 0), (False, 1, 1), (False, 0, 2), (False, 0, 2)]:
            graph = await main.api_papers_citation_network(None, include_cocited=False, max_cocited=0, force_sync=force)
            assert (graph["stats"]["direct_edges"], graph["stats"]["synced_count"]) == (edges, synced)
        assert upstream.await_count == 3
        assert upstream.await_args.kwargs["params"]["filter"] == "openalex:W1"


async def check_paging():
    from app.services.frontier import sync
    from app.services.frontier.db import get_frontier_db

    with get_frontier_db() as conn:
        source = conn.execute("SELECT openalex_source_id FROM frontier_journals WHERE layer='comm_ssci_targeted'").fetchone()[0]
        core = conn.execute("SELECT openalex_source_id FROM frontier_journals WHERE layer='core_seed'").fetchone()[0]

    calls = []
    fail_on = None

    async def fetch(client, url, params):
        label = params["filter"].split("title_and_abstract.search:")[-1]
        start_id, total = {"first": (1000, 150), "second": (2000, 240)}.get(label, (3000, 600))
        size = params["per-page"]
        if "page" in params:
            start = (params["page"] - 1) * size
        else:
            start = 0 if params["cursor"] == "*" else int(params["cursor"].split("-")[-1])
        calls.append((label, start))
        if calls[-1] == fail_on:
            raise httpx.ReadTimeout("offline")
        stop = min(start + size, total)
        return httpx.Response(200, json={
            "meta": {"count": total, "next_cursor": f"offset-{stop}" if stop < total else None},
            "results": [
                {"id": f"W{start_id + i}", "title": "Peer review in scholarly publishing", "publication_year": 2024}
                for i in range(start, stop)
            ],
        })

    with patch.object(sync, "_get_with_retry", fetch), patch.object(sync, "L3_COMM_TARGETED_QUERIES", ["first", "second"]):
        for key in ["", "test-cursor"]:
            with patch.object(sync, "_get_openalex_api_key", return_value=key):
                fail_on = ("second", 200)
                try:
                    await sync._fetch_source(None, source, 5000, 1, resume=False)
                except httpx.ReadTimeout:
                    pass
                else:
                    raise AssertionError("Did not request the second page of the second query")
                fail_on = None
                calls.clear()
                result = await sync._fetch_source(None, source, 5000, 2)
                assert calls == [("second", 200)]
                assert result["fetched"] == 390
                with get_frontier_db() as conn:
                    ids = {r[0] for r in conn.execute("SELECT openalex_id FROM frontier_works WHERE source_id=?", (source,))}
                assert ids == {f"W{i}" for i in [*range(1000, 1150), *range(2000, 2240)]}

        with patch.object(sync, "_get_openalex_api_key", return_value=""):
            with get_frontier_db() as conn:
                conn.execute(
                    "UPDATE frontier_sync_checkpoints SET cursor='page:2', fetched=350, status='error' WHERE source_id=?",
                    (source,),
                )
            calls.clear()
            replay = await sync._fetch_source(None, source, 5000, 3)
            assert calls == [("first", 0), ("second", 0), ("second", 200)] and replay["fetched"] == 390
            result = await sync._fetch_source(None, core, 250, 4)
            assert result["fetched"] == 250
            with get_frontier_db() as conn:
                ids = {r[0] for r in conn.execute("SELECT openalex_id FROM frontier_works WHERE source_id=?", (core,))}
            assert ids == {f"W{i}" for i in range(3000, 3250)}


async def check_outflow():
    from app.services.frontier import sync
    from app.services.frontier.db import get_frontier_db

    with get_frontier_db() as conn:
        journal = dict(conn.execute("SELECT * FROM frontier_journals WHERE layer='core_seed' AND enabled=1").fetchone())
        for i in range(21):
            work = {"id": f"W{4000+i}", "title": "Journal peer review", "publication_year": 2024, "cited_by_count": 10}
            work_id = sync._upsert_work(conn, work, journal, "sample")
            conn.execute("UPDATE frontier_scope_classifications SET human_final_scope='core_publishing' WHERE work_id=?", (work_id,))
        conn.execute(
            "INSERT INTO frontier_outflow_stats(target_field,citing_works_count,sampled_source_works,created_at) "
            "VALUES ('Medicine',8,1,'2026-12-01')"
        )

    def published():
        with get_frontier_db() as conn:
            return [tuple(r) for r in conn.execute("SELECT target_field, citing_works_count, sampled_source_works FROM frontier_outflow_stats")]

    groups = httpx.Response(200, json={"results": [
        {"id": f"W{5000+i}", "primary_topic": {"field": {"display_name": "Education"}}} for i in range(4)
    ]})
    for replies in [[httpx.ReadTimeout("offline")], [groups, httpx.ReadTimeout("offline")], [httpx.Response(200, json={})], [httpx.Response(200, json={"results": None})]]:
        with patch.object(sync, "_get_with_retry", AsyncMock(side_effect=replies)):
            result = await sync.sample_knowledge_outflow()
        assert result["error"] and result["sampled_works"] == 0
        assert published() == [("Medicine", 8, 1)]
    with patch.object(sync, "_get_with_retry", AsyncMock(return_value=groups)):
        result = await sync.sample_knowledge_outflow()
    assert result == {"sampled_works": 21, "fields": 1, "unique_citing_works": 4, "social_sciences_subfields": 0}
    assert published() == [("Education", 4, 21)]


async def check_shared_sync_locks():
    from app.services import rss_fetcher
    from app.services.cn_frontier import sync as cn_sync
    from app.services.sync_locks import try_exclusive_file_lock

    rss_lock = None
    from app.database import DB_PATH
    rss_lock = DB_PATH.parent / "rss_fetch.lock"
    with try_exclusive_file_lock(rss_lock):
        with patch.object(rss_fetcher, "_run_rss_fetch_locked", new=AsyncMock()) as locked_run:
            result = await rss_fetcher.run_rss_fetch()
            assert result["status"] == "SKIPPED" and result["already_running"]
            locked_run.assert_not_awaited()
    with patch.object(rss_fetcher, "_run_rss_fetch_locked", new=AsyncMock(return_value={"status": "OK"})) as locked_run:
        assert (await rss_fetcher.run_rss_fetch())["status"] == "OK"
        locked_run.assert_awaited_once()

    from app.services.cn_frontier.db import CN_FRONTIER_DB_PATH
    with try_exclusive_file_lock(CN_FRONTIER_DB_PATH.parent / "cn_frontier_sync.lock"):
        with patch.object(cn_sync, "_sync_cn_frontier_locked", new=AsyncMock()) as locked_run:
            result = await cn_sync.sync_cn_frontier()
            assert result["already_running"] and result["lock_owner"] == "other_process"
            locked_run.assert_not_awaited()


async def check_sync_terminal_states():
    from app.services.cn_frontier import sync as cn_sync
    from app.services.cn_frontier.db import init_cn_frontier_db
    from app.services.frontier import sync as frontier_sync
    from app.services.frontier.db import get_frontier_db, init_frontier_db

    init_cn_frontier_db()
    init_frontier_db()

    with patch.object(cn_sync, "CN_JOURNALS", []):
        result = await cn_sync._sync_cn_frontier_locked("all", 2016, 2026, 600, 2020, 42, 320, 120)
        assert result["status"]["phase"] == "done"
        assert result["status"]["status"] == "OK"

    fake_journal = {"name": "Test Journal", "layer": "cn_l1_core", "openalex_source_id": "S123"}
    with patch.object(cn_sync, "CN_JOURNALS", [fake_journal]), patch.object(
        cn_sync, "_fetch_openalex_one_source", new=AsyncMock(side_effect=RuntimeError("offline"))
    ):
        result = await cn_sync._sync_cn_frontier_locked("openalex", 2016, 2026, 600, 2020, 42, 320, 120)
        assert result["status"]["phase"] == "partial"
        assert result["status"]["status"] == "PARTIAL"
        assert result["status"]["errors"]

    with get_frontier_db() as conn:
        source = conn.execute("SELECT openalex_source_id FROM frontier_journals WHERE layer='core_seed'").fetchone()[0]
        conn.execute(
            "INSERT INTO frontier_sync_checkpoints(source_id,query_key,cursor,fetched,status,last_run_at,error) VALUES(?,?,?,?,?,?,?)",
            (source, "works:other:2016-2026", "keep", 7, "done", "old", ""),
        )

    with patch.object(frontier_sync, "_fetch_source", new=AsyncMock(side_effect=RuntimeError("offline"))):
        result = await frontier_sync.sync_frontier(source_ids=[source], enrich_external=False)
    assert result["status"] == "PARTIAL"
    assert frontier_sync.get_sync_runtime_status()["phase"] == "partial"
    with get_frontier_db() as conn:
        rows = conn.execute(
            "SELECT query_key,status,cursor FROM frontier_sync_checkpoints WHERE source_id=? ORDER BY query_key",
            (source,),
        ).fetchall()
    by_key = {row["query_key"]: row for row in rows}
    assert by_key[f"works:{source}:2016-2026"]["status"] == "error"
    assert by_key["works:other:2016-2026"]["status"] == "done"
    assert by_key["works:other:2016-2026"]["cursor"] == "keep"


def run_all_tests():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
        "GPI_DATA_DIR": tmp, "AUTO_FETCH_HOURS": "0", "FRONTIER_AUTO_SYNC_HOURS": "0",
    }):
        from app.database import init_db
        from app.services.frontier.db import init_frontier_db
        from app.services.cn_frontier.db import init_cn_frontier_db

        init_db()
        init_frontier_db()
        init_cn_frontier_db()
        asyncio.run(check_citations())
        asyncio.run(check_paging())
        asyncio.run(check_outflow())
        asyncio.run(check_shared_sync_locks())
        asyncio.run(check_sync_terminal_states())
        print("[PASS] Citation retries, targeted pagination/resume, source limit, atomic outflow refresh, shared sync locks and terminal states")


if __name__ == "__main__":
    run_all_tests()
