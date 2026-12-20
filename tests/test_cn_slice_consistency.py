"""Regression checks for CN graph drill-downs, filters and complete exports."""

import csv
import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run_all_tests():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(GPI_DATA_DIR=tmp, AUTO_FETCH_HOURS="0", CN_FRONTIER_AUTO_WARMUP="0",
                          APP_PASSWORD="temporary-local-test-password")
        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.cn_frontier.db import get_cn_frontier_db
        from app.services.cn_frontier.importer import persist_cn_records

        with TestClient(app) as client:
            def get(path, **params):
                res = client.get("/api/cn-frontier/" + path, params=params)
                assert res.status_code == 200, (path, res.status_code, res.text[:200])
                return res

            rows = [
                {"title": title, "journal_name": "中国出版", "authors": [au],
                 "institutions": [inst], "pub_year": year}
                for title, au, inst, year in (
                    ("ChatGPT与数字出版", "甲某", "武汉大学", 2026),
                    ("大语言模型与图书出版", "乙某", "武汉大学", 2025),
                    ("学术期刊的发展", "丙某", "南京大学", 2025),
                    ("年份未明的题录", "丁某", "北京大学", 0),
                    ("期刊主题征文启事", "编辑部", "南京大学", 2025),
                )
            ]
            paper = dict(title="数智赋能的创新生态系统构成及运行机制研究", journal_name="情报理论与实践",
                         authors=["储节旺", "吴蓉", "李振延"])
            rows.extend([
                dict(paper, pub_year=2005, cnki_url="http://www.itapress.cn/CN/10.16353/j.cnki.1000-7490.2023.03.001"),
                dict(paper, pub_year=2023, issue="3", pages="1-8"),
            ])
            persist_cn_records(rows, "test", "xlsx")
            with get_cn_frontier_db() as conn:
                conn.execute("UPDATE cn_work_institutions SET institution_name='1）武汉大学' "
                             "WHERE work_id=(SELECT id FROM cn_works WHERE title='ChatGPT与数字出版')")
            assert get("works", from_year=2005, scope_mode="all_raw", q=paper["title"]).json()["total"] == 1
            assert get("works", from_year=2018, to_year=2018).json()["total"] == 0
            assert get("works", scope_mode="core_only").json()["total"] == 3
            assert get("works", scope_mode="all_raw", pub_relevance="excluded", exact_year=2025).json()["total"] == 1
            center = get("kg/ego", entity_value="AIGC").json()["center"]
            assert center["total_works"] == 2
            ranking = get("kg/institutions", inst_type="university").json()["ranking"]
            assert ranking[0]["institution"] == "武汉大学" and ranking[0]["works"] == 2
            assert get("regions-insts").json()["institutions"][0]["works"] == 2
            for query, count in [
                (center["drill_params"], 2), ({"institution": "武汉大学", "affiliation_type": "university"}, 2),
                ({"author_name": "乙某"}, 1), ({"author_name": "甲某", **center["drill_params"]}, 1),
                ({"topic_code": "missing"}, 0), ({"province": "湖北"}, 2),
            ]:
                works = get("works", **query).json()
                assert works["total"] == count, (query, works["total"])
                data = get("export/works.csv", **query).content.decode("utf-8-sig")
                titles = [r["题名"] for r in csv.DictReader(io.StringIO(data))]
                assert titles == [w["title"] for w in works["items"]], (query, titles)
                bib = get("export/bibtex", **query).text
                assert bib.count("@article{") == count and all(t in bib for t in titles)
            for concept in get("journals-topics").json()["concepts"]:
                if concept["works"]:
                    assert get("works", tracked_concept=concept["code"]).json()["total"] == concept["works"]
            for path in ("journals-topics", "regions-insts", "kg/ego", "compare-intl"):
                result = get(path, article_type="empirical").json()
                assert result.get("total_works", result.get("cn_total_works", result.get("center", {}).get("slice_total"))) == 0
            # Cross both the previous silent 55k cap and the on-disk spool threshold.
            with get_cn_frontier_db() as conn:
                conn.execute("""
                    WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM seq WHERE i < 55001)
                    INSERT INTO cn_works(dedup_key,title,journal_name,pub_year,created_at,updated_at)
                    SELECT 'bulk-'||i,'导出上限回归测试'||i,'中国出版',2022,'','' FROM seq
                """)
            args = {"exact_year": 2022, "scope_mode": "all_raw"}
            assert get("works", **args).json()["total"] == 55001
            assert get("export/works.csv", **args).content.count(b"\r\n") == 55002
            assert get("export/bibtex", **args).content.count(b"@article{") == 55001
            print("[PASS] CN graph, author, province, corrected year, filters and 55,001-row CSV/BibTeX")


if __name__ == "__main__":
    run_all_tests()
