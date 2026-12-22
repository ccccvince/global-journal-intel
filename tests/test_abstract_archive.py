"""Offline regression checks for print citations, archived issue links and one-time retries."""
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
                          CN_ABSTRACT_INTERVAL_HOURS="0", APP_PASSWORD="temporary-local-test-password")
        import httpx
        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.cn_frontier import abstract_job as job
        from app.services.cn_frontier.abstract_feeds import PORTALS, ARCHIVE, portal_page, OA_JOURNALS
        from app.services.cn_frontier.abstract_sources import (
            EDITOR, TECH, HOSTS, Reader, parse_article, _tech_archive,
        )
        from app.services.cn_frontier.db import get_cn_frontier_db
        from app.services.cn_frontier.importer import persist_cn_records

        title = "学术出版机构的编辑决策过程研究"
        abstract = "为了考察不同类型出版社在审读工作中的差异，本文分析了十家出版机构的选题与编辑工作案例，探究编辑人员的职业发展路径。"
        editor = (f'<meta name="citation_title" content="{title}">'
                  '<meta name="citation_author" content="测试作者">'
                  '<meta name="citation_journal_title" content="编辑学报">'
                  '<meta name="citation_volume" content="27">'
                  '<meta name="citation_issue" content="6">'
                  '<meta name="citation_date" content="20170221">'
                  '<meta name="citation_firstpage" content="519">'
                  '<meta name="citation_lastpage" content="521">'
                  f'<span id="ReferenceText">测试作者.{title}.编辑学报,2015,27(6):519-521</span>'
                  f'<span id="Abstract">{abstract}</span>')
        assert parse_article(editor, EDITOR, 2015, 6)["pub_year"] == 2015
        for field in ("27(6)", "519-521", title + ".编辑学报", "ReferenceText"):
            bad = editor.replace(field, "其他")
            assert parse_article(bad, EDITOR, 2015, 6)["pub_year"] == 2017
        assert not parse_article(editor.replace("20170221", "20190221"), EDITOR, 2015, 6)
        assert not parse_article(editor, EDITOR, 2017, 6)

        archive = ('<th>2020 Vol.39</th><td><a href="../volumn/volumn_19.shtml">No.9</a></td>'
                   '<tr><td><a href="../volumn/volumn_23.shtml"> No.03</a></td></tr>'
                   '<th>2019 Vol.38</th><td><a href="../volumn/volumn_20.shtml">No.3</a></td>'
                   '<a href="https://other.example/volumn/volumn_11.shtml">No.10</a>')
        assert _tech_archive(archive) == {(2020, 9): ("19","9"), (2020,3): ("23","03"), (2019,3): ("20","3")}
        path = "/CN/Y2020/V39/I03/104"
        issue = f'<a href="{HOSTS[TECH]}{path}">论文</a><a href="https://other.example{path}5">其他</a>'
        tech = (f'<meta name="citation_title" content="{title}">'
                '<meta name="citation_author" content="测试作者">'
                '<meta name="citation_journal_title" content="科技与出版">'
                '<meta name="citation_issue" content="03">'
                '<meta name="citation_date" content="2020-04-22">'
                f'<meta name="dc.description" content="{abstract}">')
        requests = []

        def serve(req):
            requests.append(req.url.path)
            return httpx.Response(200, text={
                "/CN/article/showOldVolumn.do": archive, "/CN/volumn/volumn_23.shtml": issue,
                path: tech, "/CN/Y2022/V41/I6/4": "<title>HTTP500 内部服务器出错</title>",
            }[req.url.path])

        async def check_links():
            async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as c:
                reader = Reader(c, TECH)
                paper, url, reason = await reader.find(dict(pub_year=2020, issue="3", pages="104-108"))
                assert paper["abstract"] == abstract and url == HOSTS[TECH] + path and not reason
                assert (await reader.find(dict(pub_year=2020, issue="3", pages="1045")))[2] == "not_in_issue"
                assert (await reader.find(dict(pub_year=2022, issue="6", pages="4")))[2] == "article_error"
                assert requests == ["/CN/article/showOldVolumn.do", "/CN/volumn/volumn_23.shtml", path, "/CN/Y2022/V41/I6/4"]

        with patch("app.services.cn_frontier.abstract_sources.asyncio.sleep", new=AsyncMock()):
            asyncio.run(check_links())
        assert len(OA_JOURNALS) == 6
        for name in ["中国数字出版", "出版参考", "编辑学刊", "新闻与写作"]:
            origin = PORTALS[name]
            link = origin + ARCHIVE + "/paper/" + "1"*32
            body = (f'<title>{name}</title><div class="paperBox"><h3><a href="{link}">{title}</a></h3>'
                    f'<span>测试作者;</span><p>{abstract}</p><div class="paperInfo">'
                    '<span class="publish-info">2026年01期</span></div></div>')
            rec = portal_page(body, name, 2026, 1)[0]
            assert rec["cnki_url"] == link and rec["journal_name"] == name and rec["abstract"] == abstract

        with TestClient(app):
            papers = [dict(title=title, journal_name=name, authors=["测试作者"], pub_year=y, issue="3",
                           pages="104-108", data_tier="toc_catalog") for name,y in
                      [(EDITOR,2015), (EDITOR,2018), (TECH,2020), (TECH,2019), (TECH,2017)]]
            persist_cn_records(papers, "test", "cnki_toc_seed", data_tier="toc_catalog")
            with get_cn_frontier_db() as conn:
                ids = {r["pub_year"]:r["id"] for r in conn.execute("SELECT id,pub_year FROM cn_works")}
                conn.executemany("INSERT INTO cn_abstract_attempts VALUES(?,?,?,253402300799)", [
                    (ids[2015],EDITOR,"mismatch"), (ids[2018],EDITOR,"mismatch"), (ids[2020],TECH,"no_title"),
                    (ids[2019],TECH,"no_abstract"), (ids[2017],"*","rollback")])
            state = job.claim()
            assert [r["id"] for r in job._queue(EDITOR)] == [ids[2015]]
            assert [r["id"] for r in job._queue(TECH)] == [ids[2020]]
            with get_cn_frontier_db() as conn:
                conn.execute("UPDATE cn_abstract_attempts SET retry_at=253402300799 WHERE work_id=?", (ids[2015],))
            state["running"] = False
            assert job._checkpoint(state) and job.claim()
            assert not job._queue(EDITOR)
        print("PASS: print years, padded issue paths, new portals, selective one-time retry")


if __name__ == "__main__":
    run_all_tests()
