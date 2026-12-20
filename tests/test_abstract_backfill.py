"""Isolated, offline tests for abstract-only imports, legal visibility and scheduled updates."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run_all_tests():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(GPI_DATA_DIR=tmp, AUTO_FETCH_HOURS="0", CN_FRONTIER_AUTO_WARMUP="0",
                          APP_PASSWORD="temporary-local-test-password")
        import httpx
        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.cn_frontier import abstract_job as job
        from app.services.cn_frontier.abstract_sources import (
            PRINT, JOURNALS, SCIENCE, EDITOR, TECH, parse_article, parse_crossref, parse_print_issue, Reader, PauseSource,
        )
        from app.services.cn_frontier.abstracts import apply_records, matches, rollback
        from app.services.cn_frontier.db import get_cn_frontier_db
        from app.services.cn_frontier.importer import persist_cn_records
        from app.services.frontier.routes import require_frontier_admin

        seed = json.loads(job.SAMPLE.read_text(encoding="utf8"))[0]
        old = dict(seed, doi="", abstract="", keywords=[], cnki_url="", data_tier="toc_catalog")
        title = "中文期刊出版流程中的协作研究"
        abstract = "本文使用半结构式访谈研究样本中学术期刊的编辑流程，比较多轮校对中的作者意见与编辑意见如何影响最终决策。"
        example = dict(title=title, journal_name=JOURNALS, authors=["测试作者"], pub_year=2026,
                       pages="181-192", issue="2", data_tier="toc_catalog")
        issue = "<a href='/article/doi/" + seed["doi"] + "'>" + seed["title"] + "</a>"
        assert list(parse_print_issue(issue).values()) == [seed["doi"]]
        detail = ('<meta name="citation_title" content="' + title + '">'
                  '<meta name="citation_author" content="测试作者">'
                  '<meta name="citation_issue" content="02">'
                  '<meta name="description" content="' + abstract + '">')
        assert parse_article(detail, JOURNALS, 2026, 2)["abstract"] == ""
        detail += '<meta name="dc.description" content="' + abstract + '">'
        assert parse_article(detail, JOURNALS, 2026, 2)["abstract"] == abstract
        for journal, body in [
            (SCIENCE, "<p><strong>摘要： </strong><div>" + abstract[:25] + "</div><div>" + abstract[25:] + "</div></p>"),
            (TECH, '<td class="J_zhaiyao"><b>摘要:</b>&nbsp;<span><p>' + abstract + '</p></span></td>'),
            (EDITOR, '<span id="Abstract">' + abstract + '</span>'),
        ]:
            assert parse_article(body, journal, 2026, 2)["abstract"] == abstract
        assert not parse_article('<td class="J_zhaiyao">' + abstract + '</td>', SCIENCE, 2026, 2)["abstract"]
        subtitle = dict(example, title=title + "——以医学期刊为例", authors_json='["测试作者"]', doi="")
        assert not matches(subtitle, example)
        assert matches(subtitle, dict(example, verified_print_issue=True))
        assert not matches(subtitle, dict(example, verified_print_issue=True, pages="181-191"))
        cr = dict(DOI=seed["doi"], ISSN=["1007-1938"], title=[seed["title"]],
                  published={"date-parts": [[2023]]}, abstract=abstract)
        target = dict(seed, issn="1007-1938")
        assert not parse_crossref(json.dumps({"message": cr}), target)
        cr["license"] = [{"URL": seed["license_url"], "content-version": "vor"}]
        assert parse_crossref(json.dumps({"message": cr}), target)["abstract"] == abstract

        async def restricted():
            for response, reason in [
                (httpx.Response(200, text="User-agent: *\nDisallow: /article"), "robots_denied"),
                (httpx.Response(302, headers={"Location": "https://other.example/list"}), "external_redirect"),
                (httpx.Response(302, headers={"Location": "/captcha/page"}), "verification"),
                (httpx.Response(403), "http_403"),
            ]:
                async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: response)) as c:
                    reader = Reader(c, PRINT)
                    try:
                        await reader.start()
                        await reader.get("/article/2023/6")
                        raise AssertionError("Should have paused")
                    except PauseSource as exc:
                        assert str(exc) == reason
        asyncio.run(restricted())

        async def test_reader():
            def publisher(req):
                if req.url.path == "/robots.txt":
                    return httpx.Response(200, text="<html><title>HTTP404 无法找到页面</title></html>")
                assert req.url.path == "/CN/Y2026/V45/I2/181"
                return httpx.Response(200, text=detail)
            async with httpx.AsyncClient(transport=httpx.MockTransport(publisher)) as client:
                reader = Reader(client, TECH)
                await reader.start()
                paper, url, reason = await reader.find(example)
                assert paper["abstract"] == abstract and not reason and not paper["license_url"]

        with patch("app.services.cn_frontier.abstract_sources.asyncio.sleep", new=AsyncMock()):
            asyncio.run(test_reader())

        def server(req):
            if req.url.path == "/robots.txt":
                return httpx.Response(404)
            assert req.url.path == "/CN/Y2026/V37/I2/181", req.url
            return httpx.Response(200, text=detail)

        base = "/api/cn-frontier/"
        admin = "/api/admin/cn-frontier/"
        with TestClient(app) as client:
            assert client.post(admin + "abstracts").status_code == 401
            assert client.get(admin + "abstracts").status_code == 401
            assert client.post(admin + "abstracts/rollback", params={"batch":"0"*32}).status_code == 401
            persist_cn_records([old, example], "test", "cnki_toc_seed", data_tier="toc_catalog")
            with get_cn_frontier_db() as db:
                row = db.execute("SELECT * FROM cn_works WHERE title=?", (seed["title"],)).fetchone()
                assert row and matches(row, seed)
                for conflict in ({"authors": ["其他作者"]}, {"issue": "7"}, {"pages": "90"},
                                 {"pub_year": 2024}, {"journal_name": JOURNALS}):
                    assert not matches(row, {**seed, **conflict})
                before = dict(row)
                db.execute("INSERT OR REPLACE INTO cn_analysis_cache VALUES ('test','{}','test')")
            state = job.claim()
            assert state and job.claim() is None
            with patch("app.services.cn_frontier.abstract_sources.asyncio.sleep", new=AsyncMock()):
                asyncio.run(job.run(state, transport=httpx.MockTransport(server)))
            assert not job.progress()["running"]
            assert job.progress()["total"] == 2, job.progress()
            assert job.progress()["public"] == 1
            assert not job._queue(PRINT) and not job._queue(JOURNALS)
            with get_cn_frontier_db() as db:
                assert not db.execute("SELECT 1 FROM cn_analysis_cache WHERE cache_key='test'").fetchone()
                assert db.execute("SELECT count(*) FROM cn_works").fetchone()[0] == 2
            def search(word):
                res = client.get(base + "works", params={"q":word})
                assert res.status_code == 200 and res.json()["total"] == 1, res.text[:160]
                return res.json()["items"][0]
            public = search("差错典型案例")
            assert public["abstract"] == seed["abstract"] and public["doi"] == seed["doi"]
            assert public["abstract_license"] == seed["license_url"] and public["id"] == before["id"]
            assert public["fund_level"] == "unknown" and len(public["keywords"]) == 4
            hidden = search("多轮校对")
            assert not hidden["abstract"] and hidden["abstract_public"] == 0
            assert "batches" not in client.get(base + "abstract-progress").json()
            assert apply_records([seed], "other") == {"occupied":1}
            with get_cn_frontier_db() as db:
                db.execute("UPDATE cn_works SET abstract='手工校正' WHERE title=?", (title,))
            assert rollback(state["batch"]) == {"restored":1, "skipped":1}
            assert not job._queue(PRINT)
            with get_cn_frontier_db() as db:
                assert before == dict(db.execute("SELECT * FROM cn_works WHERE id=?", (before["id"],)).fetchone())
                assert db.execute("SELECT abstract FROM cn_works WHERE title=?", (title,)).fetchone()[0] == "手工校正"
            app.dependency_overrides[require_frontier_admin] = lambda: {"role":"admin"}
            data = ("题名,期刊,年份,作者,期号,页码,摘要,链接\n" + seed["title"] +
                    ",出版与印刷,2023,李真,6,60-64," + abstract + ",https://example.org/private\n")
            res = client.post(admin + "import", files={"files": ("records.csv", data.encode("utf-8-sig"))},
                              data={"missing_abstracts_only":"true"})
            assert res.json()["updated"] == 1, res.text[:160]
            private = search("多轮校对")
            assert not private["abstract"] and not private["abstract_url"]
            batch = res.json()["results"][0]["batch"]
            res = client.post(admin + "abstracts/rollback", params={"batch":batch})
            assert res.json() == {"restored":1,"skipped":0}
            app.dependency_overrides.clear()
        print("PASS: Chinese abstract backfill, attribution, source restrictions, search, imports, rollback")


if __name__ == "__main__":
    run_all_tests()
