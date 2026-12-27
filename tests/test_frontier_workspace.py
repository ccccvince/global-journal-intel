import csv
import gzip
import io
import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_all_tests() -> None:
    test_data_root = PROJECT_ROOT / "data"
    test_data_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = test_data_root / "frontier_test_run"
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
        from openpyxl import load_workbook
        from app.database import init_db
        from app.main import app
        from app.services.auth_service import create_signed_token
        from app.services.frontier.analytics import _annualized_growth, clear_analysis_cache
        from app.services.frontier.db import get_frontier_db, init_frontier_db
        from app.services.frontier.geography import extract_study_countries
        from app.services.frontier.scope import classify_methods, classify_theories, classify_topics, classify_work, persist_work_classification
        from app.services.frontier.sync import _aggregate_outflow_works, _extract_apc_usd

        init_db()
        init_frontier_db()

        # 1. Verify Bug #2 fix: apc_paid dict extraction
        assert _extract_apc_usd({"apc_paid": {"value": 2500, "currency": "USD", "value_usd": 2500}}) == 2500.0
        assert _extract_apc_usd({"apc_list": {"value_usd": 1800}}) == 1800.0
        assert _extract_apc_usd({}) is None

        # 1b. Cross-batch citing works must be deduplicated globally by OpenAlex work ID.
        dup_works = [
            {"id": "https://openalex.org/W100", "primary_topic": {"field": {"display_name": "Social Sciences"}, "subfield": {"display_name": "Education"}}},
            {"id": "https://openalex.org/W100", "primary_topic": {"field": {"display_name": "Social Sciences"}, "subfield": {"display_name": "Education"}}},
            {"id": "https://openalex.org/W101", "primary_topic": {"field": {"display_name": "Computer Science"}, "subfield": {"display_name": "Artificial Intelligence"}}},
        ]
        f_totals, ss_totals, unique_count = _aggregate_outflow_works(dup_works)
        assert unique_count == 2 and f_totals == {"Social Sciences": 1, "Computer Science": 1}, (f_totals, unique_count)
        assert ss_totals == {"Education": 1}, ss_totals

        # 2. Verify Bug #8 fix: annualized growth rate does not produce fake -75% on steady output
        assert _annualized_growth(4, 2, 6, 3) == 0.0
        assert _annualized_growth(8, 2, 6, 3) == 1.0

        # 3. Verify v0.4.0 disciplinary boundary gates & no-abstract L2 recovery
        sci_false_pos = classify_work(
            {
                "title": "Citation distribution of physics journals in 2024",
                "abstract": "We analyze power-law citation distribution across physics journals.",
                "type": "article",
            },
            "adjacent_filtered",
        )
        assert sci_false_pos["rule_suggested_scope"] == "likely_excluded", sci_false_pos

        placeholder = classify_work({"title": "Title Pending 11239", "abstract": "", "type": "article"}, "core_seed")
        assert placeholder["rule_suggested_scope"] == "likely_excluded", placeholder

        lib_only = classify_work(
            {"title": "The pivotal relationship between librarians and postgraduate researchers: a case study", "abstract": "", "type": "article"},
            "adjacent_filtered",
        )
        assert lib_only["rule_suggested_scope"] == "likely_excluded", lib_only

        grant_pr = classify_work(
            {"title": "Individual perception of bias in grant peer review", "abstract": "", "type": "article"},
            "adjacent_filtered",
        )
        assert grant_pr["rule_suggested_scope"] == "likely_excluded", grant_pr

        # Recovered L2 publishing practice papers even WITHOUT abstracts!
        ese_pr = classify_work(
            {"title": "Structured peer review: implementation and checklist development", "abstract": "", "type": "article"},
            "adjacent_filtered",
        )
        assert ese_pr["rule_suggested_scope"] == "core_candidate", ese_pr

        jlsc_edu = classify_work(
            {"title": "Diversifying the Publishing Academy: Increasing Access to Scholarly Publishing Education", "abstract": "", "type": "article"},
            "adjacent_filtered",
        )
        assert jlsc_edu["rule_suggested_scope"] == "core_candidate", jlsc_edu

        topics_noise = classify_topics({"title": "Capacity building and spreading knowledge", "abstract": "Doing well without publishing terms"})
        topic_codes = {t[0] for t in topics_noise}
        assert "T05" not in topic_codes and "T15" not in topic_codes and "T22" not in topic_codes, topic_codes

        # 4. Verify study-object country extraction & false-positive guard (Indiana != India)
        sc_indiana = extract_study_countries("University press publishing in Indiana", "")
        assert not any(x["country_code"] == "IN" for x in sc_indiana), sc_indiana
        sc_kenya = extract_study_countries("Diamond open access journals in Kenya and Sub-Saharan Africa", "")
        sc_codes = {x["country_code"] for x in sc_kenya}
        assert "KE" in sc_codes and "REG_AFRICA" in sc_codes, sc_kenya

        # 5. Verify theories & research methods detection
        th = classify_theories({"title": "Bourdieu field theory and platformization in scholarly publishing", "abstract": "Epistemic injustice and bibliodiversity"})
        th_codes = {x["theory_code"] for x in th}
        assert {"TH01", "TH02", "TH05", "TH10"}.issubset(th_codes), th_codes
        m_hits = classify_methods({"title": "A bibliometric analysis and survey of journal editors", "abstract": "Using Scopus dataset and interviews"})
        m_codes = {m[0] for m in m_hits}
        assert {"M01", "M02", "M03"}.issubset(m_codes), m_hits

        # 6. Seed realistic multi-country / North-South / Knowledge Flow fixture works
        now = "2026-12-09 00:00:00 UTC"
        with get_frontier_db() as conn:
            lp = conn.execute("SELECT id FROM frontier_journals WHERE issn = '0953-1513'").fetchone()[0]
            sc = conn.execute("SELECT id FROM frontier_journals WHERE issn = '0138-9130'").fetchone()[0]
            re_id = conn.execute("SELECT id FROM frontier_journals WHERE issn = '0958-2029'").fetchone()[0]
            bh = conn.execute("SELECT id FROM frontier_journals WHERE issn = '1098-7371'").fetchone()[0]

            fixtures = [
                # (oid, title, abs, year, jid, sid, pub_grp, oa, apc, cites, authors[(oid,name,country,pos,corr)])
                (
                    "W1",
                    "Peer review and generative AI disclosure in scholarly journals in China",
                    "A case study of journal management, peer review, and Bourdieu field theory in academic publishing.",
                    2024, lp, "S29676049", "big5_commercial", "hybrid", 2800.0, 30,
                    [("A_CN1", "Li Wei", "CN", "first", 1), ("A_GB1", "Jane O'Brien", "GB", "last", 0)],
                ),
                (
                    "W2",
                    "Diamond open access university press journals in Kenya and Sub-Saharan Africa",
                    "Examining bibliodiversity, epistemic injustice, and open access publishing models in Africa.",
                    2025, lp, "S29676049", "university_press", "diamond", 0.0, 20,
                    [("A_GB1", "Jane O'Brien", "GB", "first", 1)],  # Parachute research: north_only studying Kenya!
                ),
                (
                    "W3",
                    "Local publishing platforms and diamond open access in Kenya",
                    "Knowledge commons and multilingual publishing practice by local African university presses.",
                    2025, lp, "S29676049", "society_nonprofit", "diamond", 0.0, 15,
                    [("A_KE1", "Amina Otieno", "KE", "first", 1)],  # south_only studying Kenya!
                ),
                (
                    "W4",
                    "Generative AI and scholarly publishing workflows in US university presses",
                    "Platformization and copyright licensing across three US academic publishers.",
                    2023, sc, "S148561398", "big5_commercial", "gold", 3100.0, 50,
                    # 3 US authors on 1 paper -> must count as 1 US paper, NOT 3!
                    [("A_US1", "John Smith", "US", "first", 1), ("A_US2", "Mary Jones", "US", "middle", 0), ("A_US3", "Alex Lee", "US", "last", 0)],
                ),
                (
                    "W5",
                    "A bibliometric analysis of digital humanities",
                    "Citation indicators, h-index and university rankings.",
                    2023, sc, "S148561398", "big5_commercial", "closed", None, 100,
                    [("A_US1", "John Smith", "US", "first", 1)],
                ),
                (
                    "W6",
                    "Journal evaluation and research assessment",
                    "Journal ranking, impact factor and research performance.",
                    2025, re_id, "S16793705", "university_press", "hybrid", 2200.0, 12,
                    [("A_CN1", "Li Wei", "CN", "first", 1)],
                ),
                (
                    "W7",
                    "Nineteenth century book history and print culture",
                    "Historical study of booksellers and book distribution channels.",
                    2022, bh, "S149807985", "university_press", "closed", None, 8,
                    [("A_GB1", "Jane O'Brien", "GB", "first", 1)],
                ),
            ]

            work_ids = {}
            author_ids = {}
            for oid, title, abstract, year, jid, sid, pub_grp, oa_st, apc, cites, auths in fixtures:
                cur = conn.execute(
                    """
                    INSERT INTO frontier_works
                        (openalex_id, doi, title, abstract, publication_year, publication_date, type, source_id,
                         journal_id, journal_name, publisher_name, publisher_group, language, is_oa, oa_status, apc_usd,
                         cited_by_count, local_citation_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'article', ?, ?, 'Test Journal', ?, ?, 'en', ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (oid, f"10.1000/{oid}", title, abstract, year, f"{year}-06-01", sid, jid, f"Publisher {pub_grp}", pub_grp, 0 if oa_st == "closed" else 1, oa_st, apc, cites, now, now),
                )
                wid = int(cur.lastrowid)
                work_ids[oid] = wid
                layer = "core_seed" if jid in (lp, bh) else "adjacent_filtered"
                persist_work_classification(conn, wid, {"title": title, "abstract": abstract, "type": "article"}, layer)
                # Re-run persist_work_classification to ensure no duplicate orientations (Bug #6 fix)
                persist_work_classification(conn, wid, {"title": title, "abstract": abstract, "type": "article"}, layer)
                ori_cnt = conn.execute("SELECT COUNT(*) FROM frontier_research_orientations WHERE work_id = ?", (wid,)).fetchone()[0]
                assert ori_cnt == 1, f"Duplicate orientation rows for {oid}: {ori_cnt}"

                for a_oid, a_name, a_cc, a_pos, a_corr in auths:
                    if a_oid not in author_ids:
                        author_ids[a_oid] = int(
                            conn.execute(
                                "INSERT INTO frontier_authors (openalex_author_id, display_name, works_count, cited_by_count) VALUES (?, ?, 5, 100)",
                                (a_oid, a_name),
                            ).lastrowid
                        )
                    conn.execute(
                        """
                        INSERT INTO frontier_work_authors
                            (work_id, author_id, raw_author_name, author_position, is_corresponding, institution_name, institution_country_code)
                        VALUES (?, ?, ?, ?, ?, 'Test Univ', ?)
                        """,
                        (wid, author_ids[a_oid], a_name, a_pos, a_corr, a_cc),
                    )

            # Force W6 into borderline for override test
            conn.execute(
                "UPDATE frontier_scope_classifications SET rule_suggested_scope = 'borderline', scope_class = 'borderline' WHERE work_id = ?",
                (work_ids["W6"],),
            )

            # Local citation edges + external seminal work + outflow stats
            conn.execute(
                "INSERT INTO frontier_citation_edges (citing_work_id, cited_openalex_id, cited_work_id, created_at) VALUES (?, 'W1', ?, ?)",
                (work_ids["W2"], work_ids["W1"], now),
            )
            conn.execute(
                "INSERT INTO frontier_citation_edges (citing_work_id, cited_openalex_id, cited_work_id, created_at) VALUES (?, 'W1', ?, ?)",
                (work_ids["W3"], work_ids["W1"], now),
            )
            conn.execute("UPDATE frontier_works SET local_citation_count = 2 WHERE id = ?", (work_ids["W1"],))

            # External cited work cited by both W1 and W2
            for cid in (work_ids["W1"], work_ids["W2"]):
                conn.execute(
                    "INSERT INTO frontier_citation_edges (citing_work_id, cited_openalex_id, cited_work_id, created_at) VALUES (?, 'W_EXT_OLIGOPOLY', NULL, ?)",
                    (cid, now),
                )
            conn.execute(
                "INSERT INTO frontier_citation_edges (citing_work_id, cited_openalex_id, cited_work_id, created_at) VALUES (?, 'W_EXT_EDU', NULL, ?)",
                (work_ids["W1"], now),
            )
            conn.execute(
                """
                INSERT INTO frontier_external_works
                    (openalex_id, doi, title, publication_year, source_name, primary_field, primary_subfield, cited_by_count, authors_short, enriched_at)
                VALUES ('W_EXT_OLIGOPOLY', '10.1371/journal.pone.0127502', 'The Oligopoly of Academic Publishers in the Digital Era',
                        2015, 'PLoS ONE', 'Social Sciences', 'Library and Information Sciences', 1800, 'Larivière et al.', ?),
                       ('W_EXT_EDU', '10.1000/edu.sample', 'Open Pedagogy and Academic Book Adoption in Higher Education',
                        2020, 'Higher Education', 'Social Sciences', 'Education', 120, 'Smith et al.', ?)
                """,
                (now, now),
            )
            conn.execute(
                """
                INSERT INTO frontier_outflow_stats (snapshot_id, target_field, target_domain, granularity, parent_field, citing_works_count, sampled_source_works, created_at)
                VALUES (NULL, 'Social Sciences', 'Social Sciences', 'field', '', 900, 60, ?),
                       (NULL, 'Computer Science', 'Physical Sciences', 'field', '', 420, 60, ?),
                       (NULL, 'Library and Information Sciences', 'Social Sciences', 'subfield', 'Social Sciences', 680, 60, ?),
                       (NULL, 'Education', 'Social Sciences', 'subfield', 'Social Sciences', 160, 60, ?)
                """,
                (now, now, now, now),
            )

        clear_analysis_cache()
        from app.database import get_db

        with get_db() as uconn:
            owner_uid = int(
                uconn.execute(
                    "INSERT INTO users (email, password_hash, nickname, is_active, created_at) VALUES ('vinceyuan@gmail.com', 'hash', 'Vince', 1, ?)",
                    (now,),
                ).lastrowid
            )
            alice_uid = int(
                uconn.execute(
                    "INSERT INTO users (email, password_hash, nickname, is_active, created_at) VALUES ('alice@example.com', 'hash', 'Alice', 1, ?)",
                    (now,),
                ).lastrowid
            )

        admin_token = create_signed_token({"role": "admin"})
        admin_cookie = {"gji_admin_token": admin_token}
        owner_cookie = {"gji_user_token": create_signed_token({"role": "user", "uid": owner_uid, "email": "vinceyuan@gmail.com"})}
        alice_cookie = {"gji_user_token": create_signed_token({"role": "user", "uid": alice_uid, "email": "alice@example.com"})}

        with TestClient(app) as client:
            # Verify Frontier workspace is fully open to guests and regular users (Plus gate removed)
            assert client.get("/api/auth/me").json()["can_access_frontier"] is True
            assert client.get("/api/auth/me", cookies=alice_cookie).json()["can_access_frontier"] is True
            assert client.get("/api/auth/me", cookies=owner_cookie).json()["is_vip"] is True
            assert client.get("/api/auth/me", cookies=admin_cookie).json()["is_vip"] is True

            # Verify L1+L2-only active catalog (6 L1 + 10 L2 = 16 journals), verified ISSNs/titles, and validity_audit metadata
            meta_guest = client.get("/api/frontier/meta").json()
            assert meta_guest["vip_locked"] is False
            assert meta_guest["counts"]["enabled_journals"] == 16, meta_guest["counts"]
            assert len(meta_guest["journals"]) == 16
            assert {j["layer"] for j in meta_guest["journals"]} == {"core_seed", "adjacent_filtered"}
            intl_by_sid = {j["openalex_source_id"]: j for j in meta_guest["journals"]}
            assert len(intl_by_sid) == 16
            assert len({j["issn"] for j in meta_guest["journals"]}) == 16
            assert all(j.get("publisher") for j in meta_guest["journals"])
            assert intl_by_sid["S2739153651"]["issn"] == "2288-8063"
            assert intl_by_sid["S2739153651"]["eissn"] == "2288-7474"
            assert "2287-7835" in intl_by_sid["S2739153651"]["legacy_issns"]
            assert intl_by_sid["S2738164666"]["name"] == "Insights: the UKSG journal"
            assert meta_guest["validity_audit"]["coder_kappa"] == 0.842
            assert meta_guest["validity_audit"]["methods_audit"]["coverage_rate"] == 0.409

            # Verify drill-down, exports & AI deep-read are open to guests and regular users (200)
            for path in (
                "/api/frontier/works?scope_mode=filtered",
                "/api/frontier/export/works.csv",
                "/api/frontier/export/bibtex",
                "/api/frontier/export/prisma.csv",
            ):
                assert client.get(path).status_code == 200, f"Guest should get 200 on {path}"
                assert client.get(path, cookies=alice_cookie).status_code == 200, f"User should get 200 on {path}"
                assert client.get(path, cookies=owner_cookie).status_code == 200, f"Owner should get 200 on {path}"

            # Verify all 8 Frontier analytics endpoints return full unlocked data (vip_locked=False) for guests
            guest_ov = client.get("/api/frontier/overview?scope_mode=filtered").json()
            assert guest_ov["vip_locked"] is False
            assert len(guest_ov["annual"]) > 0 and len(guest_ov["domains"]) == 9 and len(guest_ov["methods"]) == 8
            assert len(guest_ov["prisma"]) == 5
            guest_j = client.get("/api/frontier/journals").json()
            assert guest_j["vip_locked"] is False and "citation_matrix" in guest_j
            guest_t = client.get("/api/frontier/topics").json()
            assert guest_t["vip_locked"] is False and "evolution" in guest_t and "bursts" in guest_t
            guest_a = client.get("/api/frontier/authors").json()
            assert guest_a["vip_locked"] is False and len(guest_a["coauthorship_graph"]["nodes"]) >= 1
            guest_ctry = client.get("/api/frontier/countries").json()
            assert guest_ctry["vip_locked"] is False and len(guest_ctry["map_countries"]) >= 1
            assert "mncs" in guest_ctry["top_countries"][0] and "mncs_outlier" in guest_ctry
            guest_flow = client.get("/api/frontier/knowledge-flow").json()
            assert guest_flow["vip_locked"] is False
            guest_ns = client.get("/api/frontier/north-south").json()
            assert guest_ns["vip_locked"] is False and len(guest_ns["oa_apc_annual"]) >= 1
            guest_cited = client.get("/api/frontier/highly-cited").json()
            assert guest_cited["vip_locked"] is False
            guest_methods = client.get("/api/frontier/methods").json()
            assert guest_methods["vip_locked"] is False and len(guest_methods["items"]) == 8
            assert all(x["layer"] in ("core_seed", "adjacent_filtered") for x in guest_methods["layer_comparison"])
            guest_pe = client.get("/api/frontier/publisher-economics").json()
            assert guest_pe["vip_locked"] is False
            assert guest_pe["summary"]["works"] == 5 and guest_pe["summary"]["publisher_count"] == 3
            assert guest_pe["capital_flows"]["summary"]["equity_count"] >= 1
            assert guest_pe["capital_flows"]["summary"]["debt_count"] >= 1
            assert any(item["enterprise"] == "McGraw Hill" for item in guest_pe["capital_flows"]["enterprises"])
            ipo_flow = next(f for f in guest_pe["capital_flows"]["flows"] if f["event_id"] == "mcgraw-hill-ipo")
            assert ipo_flow["is_equity"] is True and ipo_flow["completed"] is True
            assert ipo_flow["basis"] == "融资净额" and ipo_flow["amount"] == 385.697545
            assert all(r["total_amount_m"] >= 0 for r in guest_pe["capital_flows"]["amount_totals"])
            # Filtering must change totals and both exports together, independently of the corpus.
            capital = "/api/frontier/publisher-capital"
            assert client.get(capital).json() == guest_pe["capital_flows"]
            filters = dict(year=2025, market="美国", enterprise="McGraw Hill", currency="USD",
                           instrument="IPO", status="已完成", sector="教育出版", query="mcgraw")
            selected = client.get(capital, params=filters).json()
            assert selected["flows"] == [ipo_flow]
            assert selected["amount_totals"][0]["total_amount_m"] == 385.697545
            assert selected["summary"]["completed_transfer_count"] == 1
            mismatch = client.get(capital, params={**filters, "currency": "GBP"}).json()
            assert not mismatch["flows"] and not mismatch["amount_totals"] and not mismatch["graph"]["links"]
            raw = client.get(capital, params={**filters, "export": "csv"})
            records = list(csv.DictReader(io.StringIO(raw.content.decode("utf-8-sig"))))
            assert len(records) == 1 and records[0]["事件编号"] == ipo_flow["event_id"]
            raw = client.get(capital, params={**filters, "export": "xlsx"})
            book = load_workbook(io.BytesIO(raw.content), read_only=True)
            header, values = list(book.active.values)
            assert "方法与边界" in book.sheetnames
            assert len(header) == 26 and "对价形式" in header and "金额状态" in header
            assert dict(zip(header, values))["计入资本或控制权流向"] == "是"
            book.close()
            mixed = client.get(capital, params={"consideration_type": "mixed"}).json()
            assert {r["event_id"] for r in mixed["flows"]} == {
                "clarivate-proquest", "decision-resources-group-20200302", "the-learning-house-20181101",
            }
            not_applicable = client.get(capital, params={"amount_status": "not_applicable"}).json()
            assert {r["event_id"] for r in not_applicable["flows"]} == {
                "cspm-integration", "infra-cas-science-publishing-group-launch",
            }
            assert not_applicable["summary"]["undisclosed_amount_count"] == 0
            scoped = client.get(capital, params=dict(from_year=2019, to_year=2019, country="FR", theme="china-outbound")).json()
            assert any(r["event_id"] == "cspm-edp" for r in scoped["flows"])
            assert all(r["year"] == 2019 and "china-outbound" in r["themes"] for r in scoped["flows"])
            assert client.get(capital, params={"consideration_type": "invalid"}).status_code == 422
            assert client.get(capital, params={"amount_status": "invalid"}).status_code == 422
            assert client.get(capital, params=dict(from_year=2024, to_year=2021)).status_code == 400
            assert dict(zip(header, values))["金额（百万原币）"] == 385.697545
            unknown = client.get(capital, params={"query": "Atlantis Press"}).json()
            assert unknown["flows"][0]["amount"] is None and not unknown["amount_totals"]
            assert unknown["summary"]["disclosure_rate"] == 0
            filtered_works = client.get("/api/frontier/works", params={"publisher_name": "Publisher big5_commercial"}).json()
            assert filtered_works["total"] == 2, filtered_works

            # Verify guests can call /api/frontier/ai-ask (returns 200 with structured fallback when no API key)
            assert client.post("/api/frontier/ai-ask", json={"view": "methods", "question": "解读方法分布"}).status_code == 200
            assert client.post("/api/frontier/ai-ask", json={"view": "methods", "question": "解读方法分布"}, cookies=alice_cookie).status_code == 200

            # Verify /robots.txt & HTML SEO/open-access/L1+L2 checks
            robots = client.get("/robots.txt")
            assert robots.status_code == 200 and "Disallow: /admin" in robots.text
            home = client.get("/")
            assert home.status_code == 200 and 'id="panel-frontier"' in home.text and "frontier-view-north_south" in home.text
            assert 'data-frontier-view="methods"' in home.text and 'id="frontier-view-methods"' in home.text
            publisher_panel = home.text.split('id="panel-publisher_hub"', 1)[1].split('id="panel-frontier"', 1)[0]
            frontier_panel = home.text.split('id="panel-frontier"', 1)[1]
            assert 'data-frontier-view="publisher_economics"' not in home.text
            assert 'id="pub-sub-publisher_capital"' in publisher_panel and 'id="frontier-pe-flow-table"' in publisher_panel
            assert 'data-pub-sub="publisher_capital"' in publisher_panel
            assert "frontier-view-publisher_economics" not in frontier_panel
            assert "资本流向" in publisher_panel
            assert 'data-main-tab="frontier" class="main-nav-btn py-3.5' in home.text
            assert 'id="frontier-vip-banner"' not in home.text
            assert 'id="frontier-exclude-l3"' not in home.text and 'id="frontier-exclude-l4"' not in home.text and 'id="frontier-exclude-l5"' not in home.text
            assert 'id="frontier-validity-audit"' in home.text and 'id="frontier-mncs-note"' in home.text
            assert 'meta name="description"' in home.text and 'id="btn-back-to-top"' in home.text
            fjs = client.get("/static/frontier.js")
            assert fjs.status_code == 200 and "paper-zh-" in fjs.text and "paper-struct-" in fjs.text
            assert "renderAiIdleState" in fjs.text and 'runChartDeepRead(chartId, "")' not in fjs.text
            assert client.get("/static/echarts.min.js").status_code == 200
            wmap = client.get("/static/world.geojson")
            assert wmap.status_code == 200 and wmap.json()["type"] == "FeatureCollection"
            tw = client.get("/static/tailwind.min.css")
            assert tw.status_code == 200 and "grid-cols-5" in tw.text
            admin_home = client.get("/admin")
            assert admin_home.status_code == 200 and 'id="sec-frontier"' in admin_home.text and 'id="form-vip-grant"' in admin_home.text

            # Authenticate client as authorized owner vinceyuan@gmail.com for workspace assertions
            client.cookies.set("gji_user_token", owner_cookie["gji_user_token"])

            # Overview: Book History enabled by default (W1,W2,W3,W4,W7=5), and exclude_book_history=true -> 4!
            ov = client.get("/api/frontier/overview?scope_mode=filtered").json()
            assert ov["totals"]["works"] == 5, ov["totals"]
            assert len(ov["domains"]) == 9, ov["domains"]
            assert len(ov["methods"]) == 8 and len(ov["method_annual"]) >= 1
            ov_m04 = client.get("/api/frontier/overview?scope_mode=filtered&method_code=M04").json()
            assert ov_m04["totals"]["works"] >= 1, ov_m04["totals"]
            assert len(ov["domain_orientation_matrix"]["cells"]) == 36
            assert len(ov["orientation_annual"]) >= 1
            j_vip = client.get("/api/frontier/journals?scope_mode=filtered").json()
            assert "citation_matrix" in j_vip and "journals" in j_vip["citation_matrix"]
            t_vip = client.get("/api/frontier/topics?scope_mode=filtered").json()
            assert "evolution" in t_vip and "bursts" in t_vip
            a_vip = client.get("/api/frontier/authors?scope_mode=filtered").json()
            assert "coauthorship_graph" in a_vip and len(a_vip["coauthorship_graph"]["nodes"]) >= 1
            c_vip = client.get("/api/frontier/countries?scope_mode=filtered").json()
            assert len(c_vip["map_countries"]) >= 1 and "coauthorship_graph" in c_vip
            ns_vip = client.get("/api/frontier/north-south?scope_mode=filtered").json()
            assert len(ns_vip["oa_apc_annual"]) >= 1 and len(ns_vip["publisher_annual"]) >= 1
            m_vip = client.get("/api/frontier/methods?scope_mode=filtered").json()
            assert m_vip["vip_locked"] is False and len(m_vip["items"]) == 8
            assert m_vip["totals"]["tagged_works"] >= 1
            assert len(m_vip["domain_method_matrix"]["cells"]) == 72
            assert len(m_vip["country_methods"]) >= 1
            assert len(m_vip["country_method_matrix"]["cells"]) == len(m_vip["country_method_matrix"]["countries"]) * 8
            assert len(m_vip["group_comparison"]) >= 1 and len(m_vip["layer_comparison"]) >= 1

            # Per-chart research card & AI deep-read across all 8 explicit primary charts (owner/Plus unlocked)
            home_html = client.get("/").text
            assert 'id="frontier-ai-drawer"' in home_html
            assert 'role="dialog"' in home_html and 'aria-modal="true"' in home_html
            assert 'id="frontier-aid-generate"' in home_html and "生成 AI 深读" in home_html
            assert client.post("/api/frontier/ai-ask", json={"chart_id": "invalid_chart", "question": "test"}).status_code == 400
            for cid in (
                "overview_annual",
                "journals_quadrant",
                "countries_rca",
                "authors_graph",
                "cited_scatter",
                "flow_sankey",
                "ns_divergence",
                "methods_country",
            ):
                assert f'data-chart-id="{cid}"' in home_html, f"Missing explicit data-chart-id={cid} in index.html"
                r_ai = client.post("/api/frontier/ai-ask", json={"chart_id": cid})
                assert r_ai.status_code == 200, f"AI QA failed for {cid}: {r_ai.text}"
                body_ai = r_ai.json()
                assert body_ai["chart_id"] == cid and body_ai["answer_markdown"] and body_ai["slice_summary"]
                card = body_ai.get("card") or {}
                assert card.get("one_line_conclusion") and card.get("how_to_read") and card.get("limitation")
                assert "如何读这张图" in body_ai["answer_markdown"] and "口径与局限" in body_ai["answer_markdown"]

            # Slice-bound SQLite AI cache hit vs filter-change miss
            from app.services.frontier.ai_qa import _ai_cache_key, _ai_cache_set, check_ai_cache_hit, PRIMARY_CHARTS
            base_slice = {
                "scope_mode": "filtered", "from_year": 2016, "to_year": 2026, "types": ["article", "review"],
                "orientation": "", "domain_code": "", "method_code": "", "perspective": "", "counting": "",
                "geography_scheme": "china_separate", "metric": "", "sort_by": "",
                "ex_pub": False, "ex_bh": False, "ex_l3": False, "ex_l4": False, "ex_l5": False,
            }
            ck = _ai_cache_key("methods_country", PRIMARY_CHARTS["methods_country"]["default_question"], "deepseek-chat", base_slice)
            _ai_cache_set(ck, {"chart_id": "methods_country", "mode": "llm", "model": "本站 API (deepseek-chat)", "answer_markdown": "cached answer"})
            hit = check_ai_cache_hit(chart_id="methods_country", from_year=2016, to_year=2026)
            assert hit is not None and hit["cached"] is True and hit["answer_markdown"] == "cached answer"
            miss = check_ai_cache_hit(chart_id="methods_country", from_year=2021, to_year=2026)
            assert miss is None, "Cache must miss when slice filter changes!"
            ov_nobh = client.get("/api/frontier/overview?scope_mode=filtered&exclude_book_history=true").json()
            assert ov_nobh["totals"]["works"] == 4, ov_nobh["totals"]
            ov_d06 = client.get("/api/frontier/overview?scope_mode=filtered&domain_code=D06").json()
            assert ov_d06["totals"]["works"] >= 1, ov_d06["totals"]
            us_entry = next((c for c in ov["countries"] if c["country"] == "US"), None)
            assert us_entry is not None and us_entry["works"] == 1, ov["countries"]

            # PRISMA conservation check & side-effect-free GET (Bug #10)
            with get_frontier_db() as conn:
                snaps_before = conn.execute("SELECT COUNT(*) FROM frontier_snapshots").fetchone()[0]
            pr_res = client.get("/api/admin/frontier/prisma", cookies=admin_cookie)
            assert pr_res.status_code == 200
            for st in pr_res.json()["items"]:
                assert st["input_count"] == st["output_count"] + st["excluded_count"], st
            with get_frontier_db() as conn:
                snaps_after = conn.execute("SELECT COUNT(*) FROM frontier_snapshots").fetchone()[0]
            assert snaps_after == snaps_before, "GET /api/admin/frontier/prisma should not create snapshots"

            # Module 2: Journals & 28 Topics with quadrants
            assert len(client.get("/api/frontier/topics?scope_mode=filtered").json()["items"]) == 28
            j_res = client.get("/api/frontier/journals?scope_mode=filtered").json()["items"]
            assert j_res and all(j["raw_works"] >= j["core_works"] for j in j_res), j_res

            # Module 3: Countries (Producer Full vs Fractional + Subject + RCA + Self/External)
            c_prod = client.get("/api/frontier/countries?perspective=producer&counting=full").json()
            assert c_prod["rca_heatmap"]["cells"] and c_prod["coauthorship_pairs"]
            c_frac = client.get("/api/frontier/countries?perspective=producer&counting=fractional").json()
            cn_frac = next(c for c in c_frac["top_countries"] if c["code"] == "CN")
            assert cn_frac["works"] == 0.5, cn_frac  # W1 shared between CN & GB
            c_subj = client.get("/api/frontier/countries?perspective=subject").json()
            assert any(c["code"] == "KE" for c in c_subj["top_countries"]), c_subj["top_countries"]
            ke_se = next(r for r in c_subj["self_vs_external"] if r["code"] == "KE")
            assert ke_se["self_studied"] == 1 and ke_se["externally_studied"] == 1, ke_se

            # Module 4: Authors 3 sorts + author detail co-author network
            for s_mode in ("prolific", "local_impact", "bridging"):
                au = client.get(f"/api/frontier/authors?sort_by={s_mode}").json()["items"]
                assert au, s_mode
            au_det = client.get(f"/api/frontier/authors/{author_ids['A_GB1']}").json()
            assert au_det["coauthors"] and au_det["coauthors"][0]["display_name"] == "Li Wei", au_det

            # Module 5: Highly cited including External Seminal Works & scatter
            lcs = client.get("/api/frontier/highly-cited?metric=lcs").json()
            assert lcs["items"][0]["openalex_id"] == "W1" and lcs["scatter"], lcs
            ext_sem = client.get("/api/frontier/highly-cited?metric=external_seminal").json()
            assert ext_sem["items"][0]["openalex_id"] == "W_EXT_OLIGOPOLY" and ext_sem["items"][0]["cocite_count"] == 2, ext_sem

            # Module 6: Knowledge Flow (Refined Social Sciences Sankey + Theories + Diffusion Lag L2 2023 -> L1 2024 = +1 year)
            kf = client.get("/api/frontier/knowledge-flow").json()
            assert kf["social_mode"] == "refined"
            assert len(kf["sankey"]["links"]) >= 4, kf["sankey"]
            assert any("社科·图书情报学" in l["source"] for l in kf["sankey"]["links"]), kf["sankey"]
            assert any("社科·教育学" in l["source"] for l in kf["sankey"]["links"]), kf["sankey"]
            assert any("社科·教育学" in l["target"] for l in kf["sankey"]["links"]), kf["sankey"]
            ssb = kf["social_sciences_breakdown"]
            assert ssb["has_outflow_subfields"] is True and ssb["subfields_total"] >= 2, ssb
            kf_nolis = client.get("/api/frontier/knowledge-flow?social_mode=refined_no_lis").json()
            assert not any("图书情报学" in l["source"] or "图书情报学" in l["target"] for l in kf_nolis["sankey"]["links"]), kf_nolis["sankey"]
            assert any("社科·教育学" in l["source"] for l in kf_nolis["sankey"]["links"]), kf_nolis["sankey"]
            nolis_ssb = kf_nolis["social_sciences_breakdown"]
            assert nolis_ssb["lis_excluded"] is True and nolis_ssb["share_basis"] == "non_lis_social_sciences", nolis_ssb
            assert all(not sf["is_lis"] for sf in nolis_ssb["subfields"]), nolis_ssb
            assert abs(sum(sf["inflow_share"] for sf in nolis_ssb["subfields"]) - 1.0) < 0.02, nolis_ssb
            assert abs(sum(sf["outflow_share"] for sf in nolis_ssb["subfields"]) - 1.0) < 0.02, nolis_ssb
            kf_macro = client.get("/api/frontier/knowledge-flow?social_mode=macro").json()
            assert any("社会科学（合并）" in l["source"] for l in kf_macro["sankey"]["links"]), kf_macro["sankey"]
            assert any(t["theory_code"] == "TH01" for t in kf["theories"]), kf["theories"]
            gen_ai = next(d for d in kf["diffusion_lag"] if d["code"] == "C01")
            assert gen_ai["l2_first_year"] == 2023 and gen_ai["l1_first_year"] == 2024 and gen_ai["lag_years"] == 1, gen_ai

            # Module 7: Global South vs Global North (3 schemes, Parachute Research, Citation Matrix, M49)
            ns = client.get("/api/frontier/north-south?geography_scheme=china_separate").json()
            assert len(ns["groups"]) == 3, ns["groups"]
            assert ns["parachute_research"]["breakdown"]["north_only"] == 1, ns["parachute_research"]
            assert ns["parachute_research"]["breakdown"]["south_only"] == 1, ns["parachute_research"]
            assert ns["citation_matrix"] and ns["regional_slices"], ns
            ns_bin = client.get("/api/frontier/north-south?geography_scheme=unctad_binary").json()
            assert len(ns_bin["groups"]) == 2
            ns_wb = client.get("/api/frontier/north-south?geography_scheme=wb_income").json()
            assert len(ns_wb["groups"]) == 2

            # Exports: CSV, PRISMA CSV, BibTeX with author field
            assert client.get("/api/frontier/export/works.csv").status_code == 200
            assert client.get("/api/frontier/export/prisma.csv").status_code == 200
            bib = client.get("/api/frontier/export/bibtex")
            assert bib.status_code == 200 and "author = {" in bib.text, bib.text

            # Admin auth isolation (401 even for regular owner user without admin cookie!)
            for method, url, body in [
                ("GET", "/api/admin/frontier/status", None),
                ("POST", "/api/admin/frontier/sync", None),
                ("POST", "/api/admin/frontier/enrich-external", None),
                ("POST", "/api/admin/frontier/reclassify", None),
                ("GET", "/api/admin/frontier/borderline", None),
                ("POST", f"/api/admin/frontier/works/{work_ids['W6']}/scope", {"scope": "core_publishing", "reason": "test"}),
                ("GET", "/api/admin/frontier/backups", None),
                ("POST", "/api/admin/frontier/backups/run", None),
            ]:
                denied = client.request(method, url, json=body)
                assert denied.status_code == 401, f"Expected 401 on {method} {url}, got {denied.status_code}"

            # Human override + preservation across reclassify (Bug #6)
            ov_res = client.post(
                f"/api/admin/frontier/works/{work_ids['W6']}/scope",
                json={"scope": "core_publishing", "reason": "评价对象是期刊且服务办刊管理"},
                cookies=admin_cookie,
            )
            assert ov_res.status_code == 200
            rec_res = client.post("/api/admin/frontier/reclassify", cookies=admin_cookie)
            assert rec_res.status_code == 200 and rec_res.json()["reclassified"] == 7
            det6 = client.get(f"/api/frontier/works/{work_ids['W6']}").json()
            assert det6["effective_scope"] == "core_publishing" and det6["human_final_scope"] == "core_publishing", det6

            # Dual backup download
            bk = client.post("/api/admin/backups/run", cookies=admin_cookie)
            assert bk.status_code == 200 and bk.json()["frontier"]["filename"].startswith("frontier_")
            dl = client.get(f"/api/admin/frontier/backups/{bk.json()['frontier']['filename']}", cookies=admin_cookie)
            assert dl.status_code == 200 and gzip.decompress(dl.content)[:16] == b"SQLite format 3\x00"

        print("[PASS] All Phase 1 fixes + Phase 2 7-module analytics, exports, admin auth, override preservation & dual backups passed!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
