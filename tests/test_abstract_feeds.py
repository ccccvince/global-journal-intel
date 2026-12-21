"""Offline fixtures for whole-issue and daily journal metadata updates."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run_all_tests():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(GPI_DATA_DIR=tmp, AUTO_FETCH_HOURS="0", CN_FRONTIER_AUTO_WARMUP="0",
                          APP_PASSWORD="temporary-local-test-password")
        import httpx
        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.cn_frontier import abstract_job as job
        from app.services.cn_frontier.abstract_feeds import (
            ARCHIVE, FRIEND, OPENALEX, PORTALS, PauseSource, openalex_record, published_records, portal_page,
        )
        from app.services.cn_frontier.abstract_sources import Reader
        from app.services.cn_frontier.abstracts import rollback
        from app.services.cn_frontier.db import get_cn_frontier_db
        from app.services.cn_frontier.importer import persist_cn_records

        journal = "中国编辑"
        origin = PORTALS[journal]
        year_id, issue_id = "a" * 36, "b" * 36
        header = "<title>中国编辑</title>"
        index = header + f"guokanTurnPageList('2026', '09', '{year_id}','{issue_id}')"
        nxt = (f"{origin}{ARCHIVE}/paperPage_list?pageNum=2&yearId={year_id}&issueId={issue_id}"
               "&year=2026&issue=09")
        text = "本研究根据期刊编辑的访谈材料分析学术论文选题与出版流程，比较审读方式对作者修改行为和编辑决策的影响。"
        titles = ["学术期刊出版与审读方式研究", "学术期刊出版中的编辑决策研究", "图书出版选题与审读方式研究",
                  "出版单位编辑人才培养方式研究", "出版学期刊稿件处理模式研究", "数字出版中的人工智能应用研究"]
        base = dict(journal_name=journal, authors=["测试作者"], pub_year=2026, issue="9", data_tier="toc_catalog")
        rows = [dict(base, title=t, pages=str(i+1)) for i, t in enumerate(titles)]
        rows[2]["journal_name"] = FRIEND
        rows[3]["journal_name"] = "中国出版"
        rows[4]["authors"] = ["另一作者"]
        rows[5]["journal_name"] = "出版发行研究"

        def block(i):
            return (f'<div class="paperBox"><h3><a href="{origin}{ARCHIVE}/paper/{i:032d}">{titles[i]}</a>'
                    f'</h3><span>测试作者;</span><p>{text}</p><div class="paperInfo">'
                    '<span class="publish-info">2026 年 09 期</span></div></div>')

        page = header + block(0) + f'<a href="{nxt}" class="nextBtn tabpage">下一页</a>'
        assert not portal_page(page.replace(text, "<正>" + text), journal, 2026, 9)[0]["abstract"]
        for wrong in (page.replace("中国编辑", "其他期刊"), page.replace("09 期", "10 期"),
                      page.replace(origin, "https://other.example")):
            try:
                portal_page(wrong, journal, 2026, 9)
                raise AssertionError("unverified issue")
            except PauseSource:
                pass
        feed = ('编辑之友 1003-6687<li style="width:100%;"><h3><a href="/abs/202609.00031">'
                + titles[2] + '</a></h3><p><em>DOI：10.13786/j.cnki.cn14-1066/g2.2026.09.003</em></p>'
                '<a href="/user/search.htm?field=author&value=测试作者">测试作者</a>'
                '<p><a>摘要：</a>' + text + '</p><span>状态</span>：已在期刊出版<br></li>')
        assert len(published_records(feed)) == 1
        assert not published_records(feed.replace("已在期刊出版", "预印本"))
        assert not published_records(feed.replace("10.13786/j.cnki.cn14-1066/g2", "10.12451"))
        work = dict(display_name=titles[3], publication_year=2026, id="https://openalex.org/W123",
                    primary_location={"source": {"id":"https://openalex.org/S4306541502", "issn":["1002-4166"]}},
                    authorships=[{"raw_author_name":"测试作者"}], biblio={"issue":"9","first_page":"4"},
                    abstract_inverted_index={text:[0]})
        assert openalex_record(work)["journal_name"] == "中国出版"
        assert not openalex_record(dict(work, id="https://other.example/W123"))
        assert not openalex_record(dict(work, primary_location={"source":{"id":"S4306541502","issn":["bad"]}}))

        requests = []

        def server(req):
            requests.append(str(req.url))
            if req.url.host == "cbfx.cbpt.cnki.net":
                return httpx.Response(502)
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nCrawl-delay: 120\n")
            if req.url.path == ARCHIVE + "/index":
                return httpx.Response(200, text=index)
            if req.url.path == ARCHIVE + "/guokan_list":
                assert req.url.params["issue"] == "09"
                return httpx.Response(200, text=page)
            if str(req.url) == nxt:
                return httpx.Response(200, text=header + block(1) + block(4))
            if req.url.host == "zsyyb.cn":
                return httpx.Response(200, text=feed)
            if req.url.host == "api.openalex.org":
                return httpx.Response(200, json={"results":[work], "meta":{"count":1}})
            raise AssertionError(str(req.url))

        async def unsafe_next():
            async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as client:
                reader = Reader(client, journal)
                await reader.start()
                assert reader.delay == 120
                try:
                    await reader.find(rows[0])
                    raise AssertionError("unverified pagination")
                except PauseSource as exc:
                    assert str(exc) == "unrecognized_issue"

        with TestClient(app) as client, patch("app.services.cn_frontier.abstract_sources.asyncio.sleep", new=AsyncMock()):
            persist_cn_records(rows, "test", "cnki_toc_seed", data_tier="toc_catalog")
            state = job.claim()
            asyncio.run(job.run(state, transport=httpx.MockTransport(server)))
            progress = job.progress()
            assert progress["by_journal"] == {journal:2, FRIEND:1, "中国出版":1}, progress
            assert progress["public"] == 0 and requests.count(nxt) == 1
            assert progress["sources"]["出版发行研究"]["failures"] == 1
            assert progress["sources"][journal]["mismatch"] == 1
            for name in (FRIEND, OPENALEX):
                assert progress["sources"][name]["retry_at"] and not progress["sources"][name]["error"]
            results = client.get("/api/cn-frontier/works", params={"scope_mode":"all_raw","q":"作者修改行为"}).json()
            assert results["total"] == 4
            assert all(not w["abstract"] and w["abstract_url"] for w in results["items"])
            assert rollback(state["batch"]) == {"restored":4,"skipped":0}
            assert not job._feed_candidates(FRIEND, published_records(feed))
            assert not job._queue(journal)
            with get_cn_frontier_db() as conn:
                assert conn.execute("SELECT count(*) FROM cn_works").fetchone()[0] == len(rows)
            page = page.replace(nxt, "https://other.example/next")
            asyncio.run(unsafe_next())
            assert not any("other.example" in url for url in requests)
        print("PASS: issue pagination, published records, OpenAlex, private indexing, rollback and retry")


if __name__ == "__main__":
    run_all_tests()
