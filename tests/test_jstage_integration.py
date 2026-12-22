"""Regression tests for J-STAGE Japan database integration inside the International workspace."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

SAMPLE_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
  xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/"
  xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <result><status>0</status><message/></result>
  <opensearch:totalResults>2</opensearch:totalResults>
  <entry>
    <article_title>
      <en><![CDATA[The Status of the Publisher and Publishing Agreement in the Copyright Law]]></en>
      <ja><![CDATA[\xe8\x91\x97\xe4\xbd\x9c\xe6\xa8\xa9\xe6\xb3\x95\xe3\x81\xab\xe3\x81\x8a\xe3\x81\x91\xe3\x82\x8b\xe5\x87\xba\xe7\x89\x88\xe8\x80\x85\xe3\x81\xae\xe5\x9c\xb0\xe4\xbd\x8d\xe3\x81\xa8\xe5\x87\xba\xe7\x89\x88\xe5\xa5\x91\xe7\xb4\x84]]></ja>
    </article_title>
    <article_link>
      <en>https://www.jstage.jst.go.jp/article/jshuppan/47/0/47_103/_article</en>
      <ja>https://www.jstage.jst.go.jp/article/jshuppan/47/0/47_103/_article/-char/ja/</ja>
    </article_link>
    <author><en><name>Seiichi Higuchi</name></en><ja><name>Higuchi</name></ja></author>
    <cdjournal>jshuppan</cdjournal>
    <material_title><en>Journal of the Japan Society of Publishing Studies</en><ja>\xe5\x87\xba\xe7\x89\x88\xe7\xa0\x94\xe7\xa9\xb6</ja></material_title>
    <prism:issn>0385-3659</prism:issn>
    <prism:eIssn>2434-1398</prism:eIssn>
    <prism:volume>47</prism:volume>
    <prism:number>0</prism:number>
    <prism:startingPage>103</prism:startingPage>
    <prism:endingPage>108</prism:endingPage>
    <pubyear>2016</pubyear>
    <prism:doi>10.24756/jshuppan.47.0_103</prism:doi>
  </entry>
  <entry>
    <article_title><en>Table of Contents</en><ja>\xe7\x9b\xae\xe6\xac\xa1</ja></article_title>
    <article_link><en>https://www.jstage.jst.go.jp/article/jshuppan/47/0/47_toc/_article</en></article_link>
    <cdjournal>jshuppan</cdjournal>
    <pubyear>2016</pubyear>
  </entry>
</feed>"""


def run_all_tests() -> None:
    tmp_dir = PROJECT_ROOT / "data" / "jstage_test_run"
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
        from app.services.frontier.db import get_frontier_db, init_frontier_db
        from app.services.frontier.jstage import (
            JSTAGE_JOURNALS,
            _clean_text,
            classify_jstage_work,
            parse_jstage_atom_xml,
        )

        # 1. Verify no credentials or tokens exist in jstage module
        src = (PROJECT_ROOT / "app" / "services" / "frontier" / "jstage.py").read_text(encoding="utf-8")
        assert "chanderaskhar" not in src and "NjByQ2iJir" not in src and "authToken" not in src

        # 1b. Verify inline formatting tags and HTML entities are cleaned from J-STAGE titles
        assert _clean_text("<i>The Art and Science</i> of Book<br/>Publishing") == "The Art and Science of Book Publishing"
        assert _clean_text("INFOSTA News / Editor&apos;s Note") == "INFOSTA News / Editor's Note"
        assert _clean_text("x < y and y > z") == "x < y and y > z"

        # 2. Verify Atom XML parser + DTD/ENTITY rejection
        parsed = parse_jstage_atom_xml(SAMPLE_ATOM)
        assert parsed["total"] == 2 and len(parsed["items"]) == 2
        it = parsed["items"][0]
        assert it["doi"] == "10.24756/jshuppan.47.0_103"
        assert it["jstage_code"] == "jshuppan" and it["pub_year"] == 2016
        assert it["authors_en"] == "Seiichi Higuchi"

        try:
            parse_jstage_atom_xml(b'<!DOCTYPE foo [<!ENTITY xxe "bad">]><feed/>')
            raise AssertionError("Expected DTD/ENTITY rejection")
        except ValueError:
            pass

        # 3. Verify bilingual classifier
        c1 = classify_jstage_work("著作権法における出版者の地位と出版契約", it["title_en"], "publishing_core")
        assert c1["pub_relevant"] == 1 and c1["is_paratext"] == 0 and "D07" in c1["domains"], c1
        c2 = classify_jstage_work("目次", "Table of Contents", "publishing_core")
        assert c2["is_paratext"] == 1 and c2["pub_relevant"] == 0, c2
        c3 = classify_jstage_work("オープンアクセスと電子書籍の動向", "", "lis_scholarly")
        assert c3["pub_relevant"] == 1 and "D08" in c3["domains"], c3
        c4 = classify_jstage_work("公共図書館の空調設備について", "", "lis_scholarly")
        assert c4["pub_relevant"] == 0, c4
        c5 = classify_jstage_work("協会だより／編集後記", "INFOSTA News / Editor's Note", "lis_scholarly")
        assert c5["is_paratext"] == 1 and c5["pub_relevant"] == 0, c5

        # 4. Seed DB and test routes
        init_db()
        init_frontier_db()
        with get_frontier_db() as conn:
            conn.execute(
                """
                INSERT INTO jstage_works
                    (entry_key, jstage_code, title_ja, title_en, authors_ja, authors_en,
                     journal_name_ja, journal_name_en, issn, eissn, volume, number,
                     starting_page, ending_page, pub_year, doi, article_url_en, article_url_ja,
                     group_code, pub_relevant, is_paratext, domains_json, updated_at)
                VALUES (?, 'jshuppan', ?, ?, '樋口 清一', 'Seiichi Higuchi',
                        '出版研究', 'Journal of the Japan Society of Publishing Studies',
                        '0385-3659', '2434-1398', '47', '0', '103', '108', 2016,
                        '10.24756/jshuppan.47.0_103', ?, '', 'publishing_core', 1, 0, '["D07"]', '2026-12-22')
                """,
                (it["entry_key"], it["title_ja"], it["title_en"], it["article_url_en"]),
            )

        with TestClient(app) as client:
            ov = client.get("/api/frontier/jstage/overview?from_year=2016&to_year=2026")
            assert ov.status_code == 200, ov.text
            ov_d = ov.json()
            assert ov_d["totals"]["configured_journals"] == len(JSTAGE_JOURNALS) == 10
            assert ov_d["totals"]["works"] == 1 and ov_d["totals"]["doi_works"] == 1
            assert ov_d["items"][0]["doi"] == "10.24756/jshuppan.47.0_103"

            # Exports
            csv_r = client.get("/api/frontier/jstage/export/works.csv")
            bib_r = client.get("/api/frontier/jstage/export/bibtex")
            assert csv_r.status_code == 200 and "10.24756/jshuppan.47.0_103" in csv_r.text
            assert bib_r.status_code == 200 and "@article{jstage_jshuppan_" in bib_r.text

            # Live search route forwards safely
            with patch(
                "app.services.frontier.routes.search_jstage_live",
                new=AsyncMock(return_value={"total": 1, "capped_at_1000": False, "page": 1, "per_page": 20, "max_pages": 1, "items": [it]}),
            ):
                sr = client.get("/api/frontier/jstage/search?q=publishing")
                assert sr.status_code == 200 and sr.json()["total"] == 1

            # Admin endpoints reject guests (401)
            assert client.get("/api/admin/frontier/jstage-status").status_code == 401
            assert client.post("/api/admin/frontier/sync-jstage").status_code == 401

        # 5. Verify _warmup_jstage_if_empty imports cleanly and triggers sync when empty
        import asyncio
        import app.main as main_mod
        from app.services.frontier.jstage import reclean_and_reclassify_jstage_works

        with get_frontier_db() as conn:
            conn.execute(
                """
                INSERT INTO jstage_works
                    (entry_key, jstage_code, title_ja, title_en, group_code, pub_relevant, is_paratext, domains_json, updated_at)
                VALUES ('test:infosta', 'jkg', '協会だより／編集後記', 'INFOSTA News / Editor&apos;s Note',
                        'lis_scholarly', 1, 0, '["D02"]', '2026-12-22')
                """
            )
        assert reclean_and_reclassify_jstage_works() >= 1
        with get_frontier_db() as conn:
            row = conn.execute("SELECT title_en, pub_relevant, is_paratext FROM jstage_works WHERE entry_key = 'test:infosta'").fetchone()
            assert tuple(row) == ("INFOSTA News / Editor's Note", 0, 1), tuple(row)
            conn.execute("DELETE FROM jstage_works")
        mock_sync = AsyncMock(return_value={"status": "done"})
        with patch.object(main_mod, "_is_active_slot", return_value=True), \
             patch("asyncio.sleep", new=AsyncMock()), \
             patch("app.services.frontier.jstage.sync_jstage_corpus", new=mock_sync):
            asyncio.run(main_mod._warmup_jstage_if_empty())
        mock_sync.assert_awaited_once_with(from_year=2016, to_year=2026)

        print("[PASS] All J-STAGE Japan database integration tests passed!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
