"""Automated test suite for the Chinese Domestic Publishing Studies Frontier Workspace (CN-L1~CN-L4)."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook


def _make_sample_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["题名", "作者", "单位", "文献来源", "发表时间", "关键词", "摘要", "基金", "被引", "下载"])
    ws.append([
        "生成式人工智能赋能学术期刊同行评议的治理框架",
        "王明; 张华",
        "武汉大学信息管理学院; 南京大学出版研究院",
        "出版科学",
        "2025-03-10",
        "AIGC; 同行评议; 学术期刊; 出版伦理",
        "基于文献计量与案例分析研究生成式人工智能在学术期刊同行评议中的应用。",
        "国家社会科学基金重点项目(24AXW001)",
        28,
        920,
    ])
    ws.append([
        "数字教材出版平台融合发展路径与数据要素确权",
        "李雷; 王明",
        "北京印刷学院新闻出版学院; 高等教育出版社",
        "数字出版研究",
        "2024-09-15",
        "数字教材; 融合出版; 数据要素; 版权治理",
        "探讨数字出版普刊一线实践中的数字教材与版权治理机制。",
        "教育部人文社会科学研究规划基金项目",
        15,
        610,
    ])
    ws.append([
        "开放获取转换协议对学术出版生态的影响研究",
        "陈静",
        "中国科学院文献情报中心",
        "图书情报工作",
        "2024-06-01",
        "开放获取; 转换协议; 学术出版; 期刊评价",
        "分析图书馆与出版商签订开放获取转换协议的定价模式与出版影响。",
        "国家自然科学基金面上项目",
        32,
        850,
    ])
    ws.append([
        "公共图书馆少儿阅读空间改造与馆员服务优化",
        "赵敏",
        "广东省立中山图书馆",
        "图书情报工作",
        "2024-05-01",
        "公共图书馆; 馆员服务; 空间改造",
        "探讨公共图书馆物理空间布局与馆员日常流通借阅服务。",
        "",
        4,
        120,
    ])
    ws.append([
        "网络文学IP微短剧改编与数字出版跨媒介生产",
        "周涛; 孙丽",
        "中国传媒大学; 复旦大学新闻学院",
        "现代传播(中国传媒大学学报)",
        "2025-01-20",
        "网络文学; 微短剧; 数字出版; 全版权",
        "分析网络文学平台与出版集团协同开发微短剧的产业链与版权机制。",
        "国家社会科学基金一般项目",
        19,
        740,
    ])
    ws.append([
        "城市形象电视综艺节目叙事创新与广告植入研究",
        "吴迪",
        "浙江传媒学院",
        "现代传播",
        "2024-11-01",
        "电视综艺; 广告创意; 品牌公关",
        "研究地方卫视综艺节目与广告营销的受众反馈。",
        "",
        2,
        95,
    ])
    ws.append([
        "2025年本刊征稿启事",
        "编辑部",
        "出版科学编辑部",
        "出版科学",
        "2025-01-01",
        "征稿",
        "欢迎广大作者投稿。",
        "",
        0,
        30,
    ])
    ws.append([
        "女性主义视野下谈电影《血观音》中的男性凝视",
        "测试作者A",
        "（武汉大学新闻与传播学院",
        "新闻研究导刊",
        "2021-06-01",
        "血观音; 电影; 男性凝视; 〖HS",
        "探讨电影《血观音》的女性主义叙事与影像美学。",
        "",
        1,
        80,
    ])
    ws.append([
        "从《读库》的发展模式看传统书刊的创新",
        "测试作者B",
        "中国科学院",
        "青年记者",
        "2020-08-01",
        "读库; 传统书刊; 创新",
        "分析《读库》在内容策划与读者社群方面的传统书刊创新经验。",
        "",
        5,
        240,
    ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SAMPLE_REFWORKS = """RT Journal Article
T1 主题出版高质量发展与国际传播能力建设
A1 刘洋
A1 陈静
AD 中国新闻出版研究院; 商务印书馆
JF 中国出版
YR 2023
K1 主题出版; 国际传播; 出版走出去; 版权贸易
AB 本文通过政策文本分析探讨中国主题出版走出去的国际传播策略。
DO 10.3969/j.issn.1002-4166.2023.01.001
"""

SAMPLE_CSSCI = """【来源篇名】民国时期商务印书馆古籍整理与书籍史考察
【来源作者】郑强/王明
【机构名称】北京大学信息管理系/中华书局
【期刊】编辑学刊
【年代卷期】2022, (4)
【关键词】古籍/出版史/商务印书馆/书籍史
【基金项目】国家社会科学基金青年项目
"""


def run_all_tests() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["GPI_DATA_DIR"] = tmpdir
        os.environ["APP_PASSWORD"] = "test-admin-secret-999"
        os.environ["AUTO_FETCH_HOURS"] = "0"
        os.environ["CN_FRONTIER_AUTO_WARMUP"] = "0"

        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.auth_service import create_signed_token
        from app.services.cn_frontier import db as cn_db

        cn_db.CN_FRONTIER_DB_PATH = Path(tmpdir) / "cn_frontier.db"
        admin_cookie = {"gji_admin_token": create_signed_token({"role": "admin"})}

        with TestClient(app) as client:
            # 1. Guest can access CN meta & 50 built-in 4-layer journals; admin endpoints reject guests (401)
            meta0 = client.get("/api/cn-frontier/meta").json()
            assert meta0["counts"]["enabled_journals"] == 50, meta0["counts"]
            assert meta0["layer_journal_counts"]["cn_l1_core"] == 10
            assert meta0["layer_journal_counts"]["cn_l2_general"] == 14
            assert meta0["layer_journal_counts"]["cn_l3_lis"] == 13
            assert meta0["layer_journal_counts"]["cn_l4_comm"] == 13
            assert meta0["index_tier_journal_counts"]["cssci"] == 31, meta0["index_tier_journal_counts"]
            assert meta0["index_tier_journal_counts"]["pkucore"] == 32, meta0["index_tier_journal_counts"]
            assert meta0["index_tier_journal_counts"]["pkucore_only"] == 4, meta0["index_tier_journal_counts"]
            assert meta0["index_tier_journal_counts"]["general"] == 15, meta0["index_tier_journal_counts"]
            j_by_name = {j["name"]: j for j in meta0["journals"]}
            assert len(j_by_name) == 50
            # Catalog integrity: unique ISSNs, unique non-empty OpenAlex IDs, and split org roles populated
            issns = [j["issn"] for j in meta0["journals"] if j.get("issn")]
            assert len(issns) == 50 and len(set(issns)) == 50
            oa_ids = [j["openalex_source_id"] for j in meta0["journals"] if j.get("openalex_source_id")]
            assert len(oa_ids) == len(set(oa_ids))
            assert all(j.get("sponsor") and j.get("publisher") for j in meta0["journals"])
            # Verified v2.5.0 missing journal #50: 《中国出版史研究》
            assert j_by_name["中国出版史研究"]["issn"] == "2095-8889"
            assert j_by_name["中国出版史研究"]["cn_number"] == "10-1176/G2"
            assert j_by_name["中国出版史研究"]["layer"] == "cn_l2_general"
            assert j_by_name["中国出版史研究"]["core_tier"] == "AMI扩展"
            assert j_by_name["中国出版史研究"]["sponsor"] == "《中国出版传媒商报》社有限公司"
            assert j_by_name["中国出版史研究"]["openalex_source_id"] == ""
            # Verified v2.5.0 core_tier fixes
            assert j_by_name["出版与印刷"]["core_tier"] == "CSSCI扩/AMI扩展/CACJ核心"
            assert j_by_name["出版与印刷"]["index_tier"] == "pkucore_only"
            assert j_by_name["全球传媒学刊"]["core_tier"] == "CSSCI"
            assert j_by_name["传媒观察"]["core_tier"] == "CSSCI"
            assert j_by_name["中国记者"]["core_tier"] == "AMI扩展/非当前核心"
            assert j_by_name["中国记者"]["index_tier"] == "general"
            assert j_by_name["文献与数据学报"]["core_tier"] == "AMI新刊核心"
            assert j_by_name["文献与数据学报"]["index_tier"] == "general"
            assert j_by_name["编辑学刊"]["index_tier"] == "general"
            # Verified v2.5.0 split sponsor/publisher corrections
            assert j_by_name["中国数字出版"]["sponsor"] == "中国音像与数字出版协会"
            assert j_by_name["数字出版研究"]["sponsor"] == "北京卓众出版有限公司"
            assert j_by_name["新阅读"]["sponsor"] == "中国新闻出版研究院"
            assert "中国出版科学研究所" not in j_by_name["出版参考"]["sponsor"]
            assert "中国出版协会" in j_by_name["出版参考"]["sponsor"]
            assert "中国传媒大学出版社" in j_by_name["现代出版"]["sponsor"]
            assert "高等教育出版社" in j_by_name["中国编辑"]["sponsor"]
            assert j_by_name["全球传媒学刊"]["issn"] == "2095-9516"
            assert j_by_name["传播与版权"]["issn"] == "2096-8078"
            assert j_by_name["编辑学刊"]["issn"] == "1007-3884"
            assert j_by_name["文献与数据学报"]["issn"] == "2096-6695"
            assert "大学出版" not in j_by_name
            assert client.get("/api/admin/cn-frontier/batches").status_code == 401
            assert client.post("/api/admin/cn-frontier/reclassify").status_code == 401
            assert client.post("/api/admin/cn-frontier/sync").status_code == 401
            assert client.get("/api/admin/cn-frontier/sync-status").status_code == 401
            assert client.get("/api/admin/cn-frontier/sync-status", cookies=admin_cookie).status_code == 200
            assert "sync_status" in meta0

            # 2. Download Excel template
            tpl = client.get("/api/admin/cn-frontier/template.xlsx", cookies=admin_cookie)
            assert tpl.status_code == 200 and len(tpl.content) > 2000

            # 3. Upload multi-format bundle (xlsx + zip containing RefWorks & CSSCI txt)
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr("cnki_refworks.txt", SAMPLE_REFWORKS.encode("utf-8"))
                zf.writestr("cssci_export.txt", SAMPLE_CSSCI.encode("utf-8"))

            res_imp = client.post(
                "/api/admin/cn-frontier/import",
                cookies=admin_cookie,
                files=[
                    ("files", ("cnki_sample.xlsx", _make_sample_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
                    ("files", ("cnki_bundle.zip", zbuf.getvalue(), "application/zip")),
                ],
                data={"default_layer": "", "note": "test-batch"},
            )
            assert res_imp.status_code == 200, res_imp.text
            imp = res_imp.json()
            assert imp["total_parsed"] == 11 and imp["inserted"] == 11, imp

            # Re-uploading same xlsx deduplicates cleanly (0 new inserts, 9 updates)
            res_dup = client.post(
                "/api/admin/cn-frontier/import",
                cookies=admin_cookie,
                files=[("files", ("cnki_sample.xlsx", _make_sample_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
                data={"default_layer": "", "note": "dedup-check"},
            )
            assert res_dup.status_code == 200
            assert res_dup.json()["inserted"] == 0 and res_dup.json()["updated"] == 9, res_dup.json()

            # 4. Verify paper-level boundary classification (including exact reviewer cases!):
            # 11 total: 1 noise ("征稿启事"), 1 L3 pure library excluded, 1 L4 pure TV/ad excluded,
            # 1 Hybrid L2 movie ("血观音" in 新闻研究导刊) properly excluded to reference,
            # AND 1 L4 publishing paper ("读库" in 青年记者) properly RECALLED into core_publishing => 7 core_publishing!
            ov = client.get("/api/cn-frontier/overview?scope_mode=filtered&from_year=2020&to_year=2026").json()
            assert ov["totals"]["works"] == 7, ov["totals"]
            assert len(ov["prisma"]) == 5 and ov["prisma"][-1]["output_count"] == 7
            assert len(ov["diagnostics"]) == 4 and "metadata_coverage" in ov
            purity = {p["layer"]: p for p in ov["layer_purity"]}
            assert purity["cn_l1_core"]["included"] == 2 and purity["cn_l1_core"]["raw_count"] == 3  # 1 noise filtered
            assert purity["cn_l2_general"]["included"] == 2 and purity["cn_l2_general"]["raw_count"] == 3  # 血观音 properly filtered!
            assert purity["cn_l3_lis"]["included"] == 1 and purity["cn_l3_lis"]["raw_count"] == 2  # 1 pure library excluded
            assert purity["cn_l4_comm"]["included"] == 2 and purity["cn_l4_comm"]["raw_count"] == 3  # 读库 rescued, TV excluded!

            # Verify open Journalism & Communication search sees 《血观音》, while publishing core excludes it and recalls 《读库》!
            assert client.get("/api/cn-frontier/works?scope_mode=filtered&q=血观音&from_year=2020&to_year=2026").json()["total"] == 0
            comm_hit = client.get("/api/cn-frontier/works?scope_mode=comm_reference&q=血观音&from_year=2020&to_year=2026").json()
            assert comm_hit["total"] == 1 and comm_hit["items"][0]["first_institution"] == "武汉大学", comm_hit
            assert "〖HS" not in str(comm_hit["items"][0]["keywords"])
            duku_hit = client.get("/api/cn-frontier/works?scope_mode=filtered&q=读库&from_year=2020&to_year=2026").json()
            assert duku_hit["total"] == 1 and duku_hit["items"][0]["inst_type"] == "research_inst", duku_hit

            # Verify scope modes & exclusion toggles
            ov_pub = client.get("/api/cn-frontier/overview?scope_mode=publishing_only&from_year=2020&to_year=2026").json()
            assert ov_pub["totals"]["works"] == 4
            ov_core = client.get("/api/cn-frontier/overview?scope_mode=core_only&from_year=2020&to_year=2026").json()
            assert ov_core["totals"]["works"] == 2
            ov_no_gen = client.get("/api/cn-frontier/overview?scope_mode=filtered&exclude_general=true&from_year=2020&to_year=2026").json()
            assert ov_no_gen["totals"]["works"] == 5

            # 5. Journals, topics, concepts & co-word network (unclassified keywords NOT defaulted to CD01!)
            jt = client.get("/api/cn-frontier/journals-topics?from_year=2020&to_year=2026").json()
            assert len(jt["journals"]) == 7 and len(jt["concepts"]) == 12
            assert len(jt["keyword_coword"]["nodes"]) >= 5 and len(jt["keyword_coword"]["links"]) >= 5

            # 5b. NEW Disciplinary Positioning & Quality Matrix endpoints
            pos = client.get("/api/cn-frontier/positioning?from_year=2020&to_year=2026").json()
            assert pos["dual_indicators"]["comm_core_13"]["comm_pub"] == 2
            assert pos["dual_indicators"]["comm_core_13"]["comm_total"] == 3
            assert any("读库" in x["title"] for x in pos["boundary_examples"]["rescued_cross_journal"]), pos["boundary_examples"]
            assert any("血观音" in x["title"] for x in pos["boundary_examples"]["filtered_out_hybrid"]), pos["boundary_examples"]

            qm = client.get("/api/cn-frontier/quality-matrix?from_year=2020&to_year=2026").json()
            assert qm["enabled_journals"] == 50 and len(qm["journals"]) == 50 and len(qm["years"]) == 7
            qm_by_j = {j["name"]: j for j in qm["journals"]}
            assert qm_by_j["中国出版史研究"]["founded_year"] == 2015
            assert qm_by_j["中国数字出版"]["founded_year"] == 2023
            assert qm_by_j["数字出版研究"]["founded_year"] == 2022
            assert qm_by_j["文献与数据学报"]["founded_year"] == 2019
            assert qm_by_j["传媒论坛"]["founded_year"] == 2018
            assert qm_by_j["图书馆论坛"]["has_oa_portal"] is True
            assert qm_by_j["图书与情报"]["has_oa_portal"] is True
            assert qm_by_j["文献与数据学报"]["has_oa_portal"] is True
            assert qm_by_j["新闻记者"]["has_openalex"] is True
            assert qm_by_j["全球传媒学刊"]["has_openalex"] is True
            assert "中国社会科学院" in j_by_name["文献与数据学报"]["sponsor"]
            assert "社会科学文献出版社" in j_by_name["文献与数据学报"]["publisher"]

            # 6. Provinces, institutions & co-authorship graph (中国科学院 must be research_inst, NOT university!)
            ri = client.get("/api/cn-frontier/regions-insts?from_year=2020&to_year=2026").json()
            provs = {p["province"] for p in ri["provinces"]}
            assert "湖北" in provs and "北京" in provs, provs
            cas_rows = [i for i in ri["institutions"] if i["name"] == "中国科学院"]
            assert cas_rows and cas_rows[0]["inst_type"] == "research_inst", cas_rows
            assert len(ri["inst_coauth_graph"]["links"]) >= 2

            # 7. Authors, 3-tier CSSCI/北核/普刊 co-authorship comparison, funds/cited/theories & VERIFIED P0 Sino-Foreign comparison
            au = client.get("/api/cn-frontier/authors?from_year=2020&to_year=2026").json()
            assert any(a["name"] == "王明" and a["works"] == 3 for a in au["items"]), au["items"]
            # Global index_tier slicing (CSSCI vs 仅北核/C扩 vs 普刊)
            ov_c = client.get("/api/cn-frontier/overview?scope_mode=filtered&index_tier=cssci&from_year=2020&to_year=2026").json()
            ov_p = client.get("/api/cn-frontier/overview?scope_mode=filtered&index_tier=pkucore_only&from_year=2020&to_year=2026").json()
            ov_g = client.get("/api/cn-frontier/overview?scope_mode=filtered&index_tier=general&from_year=2020&to_year=2026").json()
            assert ov_c["totals"]["works"] == 4 and ov_p["totals"]["works"] == 1 and ov_g["totals"]["works"] == 2, (ov_c["totals"], ov_p["totals"], ov_g["totals"])
            tco_ex = client.get("/api/cn-frontier/tier-coauth?compare_mode=exclusive&from_year=2020&to_year=2026").json()
            assert len(tco_ex["tiers"]) == 3 and [t["tier_key"] for t in tco_ex["tiers"]] == ["cssci", "pkucore_only", "general"]
            assert any(b["name"] == "王明" for b in tco_ex["bridge_scholars"]), tco_ex["bridge_scholars"]
            assert len(tco_ex["insights"]) >= 2
            tco_in = client.get("/api/cn-frontier/tier-coauth?compare_mode=inclusive&from_year=2020&to_year=2026").json()
            assert [t["tier_key"] for t in tco_in["tiers"]] == ["cssci", "pkucore", "general"]
            assert tco_in["tiers"][1]["works"] == 5  # 4 CSSCI/北核 dual-core + 1 青年记者(北核/C扩)
            fc = client.get("/api/cn-frontier/funds-cited?from_year=2020&to_year=2026").json()
            assert fc["total_works"] == 7 and len(fc["theories"]) == 10 and len(fc["methods"]) == 8
            cmp_res = client.get("/api/cn-frontier/compare-intl?from_year=2020&to_year=2026").json()
            assert cmp_res["cn_total_works"] == 7 and len(cmp_res["items"]) == 16 and len(cmp_res["orientation_compare"]) == 4
            by_b = {x["bucket"]: x for x in cmp_res["items"]}
            assert by_b["peer_review"]["intl_topic_codes"] == ["T02", "T03"], by_b["peer_review"]
            assert by_b["ai_workflow"]["intl_topic_codes"] == ["T09", "T10"], by_b["ai_workflow"]
            assert by_b["cross_media"]["comparability"] == "unmapped" and by_b["cross_media"]["intl_works"] is None, by_b["cross_media"]

            # 8. Open works drill-down & CSV / BibTeX exports
            w_res = client.get("/api/cn-frontier/works?from_year=2020&to_year=2026&keyword=AIGC").json()
            assert w_res["total"] == 1 and "同行评议" in w_res["items"][0]["title"]
            csv_r = client.get("/api/cn-frontier/export/works.csv?from_year=2020&to_year=2026")
            assert csv_r.status_code == 200 and "生成式人工智能" in csv_r.text and "论文相关性" in csv_r.text and "评价层级" in csv_r.text
            bib_r = client.get("/api/cn-frontier/export/bibtex?from_year=2020&to_year=2026")
            assert bib_r.status_code == 200 and "@article{cn_pub_" in bib_r.text

            # 8b. Verify dual-layer data_mode filtering & same-title-different-author TOC preservation
            from app.services.cn_frontier.importer import persist_cn_records
            toc_res = persist_cn_records(
                [
                    {"title": "人工智能时代科技期刊预防学术不端行为的策略研究", "journal_name": "传播与版权", "pub_year": 2025, "authors": ["刘倩倩"], "issue": "2", "pages": "17-19", "column_name": "编辑出版", "data_tier": "toc_catalog"},
                    {"title": "人工智能时代科技期刊预防学术不端行为的策略研究", "journal_name": "传播与版权", "pub_year": 2025, "authors": ["王玥兮", "周婵"], "issue": "10", "pages": "34-36", "column_name": "编辑出版", "data_tier": "toc_catalog"},
                ],
                filename="toc_test.csv",
                source_format="cnki_toc_seed",
                data_tier="toc_catalog",
            )
            assert toc_res["inserted"] == 2, toc_res
            assert client.get("/api/cn-frontier/overview?scope_mode=filtered&data_mode=full_meta&from_year=2020&to_year=2026").json()["totals"]["works"] == 7
            assert client.get("/api/cn-frontier/overview?scope_mode=filtered&data_mode=all&from_year=2020&to_year=2026").json()["totals"]["works"] == 9
            # Verify fund_level separates 'unfunded' (checked detail w/o grant) from 'unknown' (no abstract / TOC catalog)
            fc2 = client.get("/api/cn-frontier/funds-cited?scope_mode=filtered&from_year=2020&to_year=2026").json()
            assert fc2["metadata_coverage"]["fund_covered"] == 5, fc2["metadata_coverage"]
            assert fc2["metadata_coverage"]["fund_identifiable"] == 7, fc2["metadata_coverage"]
            assert fc2["metadata_coverage"]["fund_unknown"] == 2, fc2["metadata_coverage"]  # 2 toc_test records without abstracts/fund
            assert client.get("/api/cn-frontier/works?scope_mode=filtered&fund_level=funded&from_year=2020&to_year=2026").json()["total"] == 5
            assert client.get("/api/cn-frontier/works?scope_mode=filtered&fund_level=unfunded&from_year=2020&to_year=2026").json()["total"] == 2
            assert client.get("/api/cn-frontier/works?scope_mode=filtered&fund_level=unknown&from_year=2020&to_year=2026").json()["total"] == 2

            # 9. Admin add custom journal + reclassify + delete batch rollback
            add_j = client.post(
                "/api/admin/cn-frontier/journals",
                cookies=admin_cookie,
                json={"name": "新锐出版观察", "layer": "cn_l2_general", "core_tier": "普刊", "note": "测试自定义普刊"},
            )
            assert add_j.status_code == 200
            recls = client.post("/api/admin/cn-frontier/reclassify", cookies=admin_cookie)
            cit_empty = client.get("/api/cn-frontier/citations?from_year=2020&to_year=2026")
            assert cit_empty.status_code == 200 and "coverage" in cit_empty.json() and "layer_matrix" in cit_empty.json()
            res_cit_adm = client.post("/api/admin/cn-frontier/resolve-citations", cookies=admin_cookie)
            assert res_cit_adm.status_code == 200 and "resolved" in res_cit_adm.json()
            kg_api = client.get("/api/cn-frontier/kg/ego?entity_type=concept&entity_value=AIGC&from_year=2020&to_year=2026")
            assert kg_api.status_code == 200 and kg_api.json()["center"]["total_works"] >= 1, kg_api.json()
            kg_sug = client.get("/api/cn-frontier/kg/suggest?q=出版科学")
            assert kg_sug.status_code == 200 and any(x["entity_type"] == "journal" and x["entity_value"] == "出版科学" for x in kg_sug.json()["items"]), kg_sug.json()
            assert recls.status_code == 200 and recls.json()["processed"] == 13

            # 10. Frontend HTML & JS assets check
            home = client.get("/")
            assert home.status_code == 200 and 'id="frontier-workspace-cn"' in home.text and 'id="cn-diagnostic-board"' in home.text and 'id="cn-quality-heatmap"' in home.text and 'id="cn-frontier-index-tier"' in home.text and 'id="cn-tier-coauth-grid"' in home.text
            assert 'id="cn-fund-cov-note"' in home.text and 'value="unknown"' in home.text
            assert "出版学研究工作区" in home.text and "全球出版学研究工作区" not in home.text
            assert "国际出版学研究工作区" in home.text and "中国出版学研究工作区（CN-L1～L4 · 50 刊）" in home.text and 'id="frontier-view-jstage"' in home.text
            assert client.get("/static/cn_frontier.js").status_code == 200
            adm = client.get("/admin")
            assert adm.status_code == 200 and 'id="sec-cn-frontier"' in adm.text and 'id="form-cn-import"' in adm.text and 'id="btn-cn-auto-sync"' in adm.text

        # 11. Unit tests for OpenAlex mapper, Magtech & Founder HTML parsers, and non-destructive merge
        from app.services.cn_frontier.sync import (
            map_openalex_work_to_cn_record,
            parse_ajcass_article,
            parse_ajcass_index,
            parse_ajcass_issue,
            parse_founder_article,
            parse_founder_index,
            parse_founder_issue,
            parse_magtech_article,
            parse_magtech_index,
            parse_magtech_issue,
        )
        from app.services.cn_frontier.importer import persist_cn_records

        oa_rec = map_openalex_work_to_cn_record(
            {
                "id": "https://openalex.org/W999",
                "display_name": "人工智能时代学术期刊同行评议重构研究",
                "publication_year": 2021,
                "publication_date": "2021-06-15",
                "cited_by_count": 17,
                "authorships": [
                    {
                        "raw_author_name": "张敏",
                        "raw_affiliation_strings": [],
                        "institutions": [{"display_name": "Wuhan University"}],
                    }
                ],
                "keywords": [{"display_name": "research"}, {"display_name": "peer review"}],
                "abstract_inverted_index": {"Artificial": [0], "intelligence": [1]},
                "doi": "https://doi.org/10.1234/test.2021.01",
            },
            "出版科学",
        )
        assert oa_rec is not None
        assert oa_rec["institutions"] == ["武汉大学"], oa_rec
        assert oa_rec["keywords"] == ["peer review"], oa_rec["keywords"]
        assert oa_rec["citations"] == 17

        m_idx = parse_magtech_index(
            '<table><tr><th>2025 Vol.44</th><td><a href="../volumn/volumn_4637.shtml">No.12</a></td></tr>'
            '<tr><th>2018 Vol.37</th><td><a href="../volumn/volumn_1000.shtml">No.1</a></td></tr></table>',
            "http://kjycb.tsinghuajournals.com/CN/article/showOldVolumn.do",
            2020,
            2026,
        )
        assert len(m_idx) == 1 and m_idx[0][0] == 2025 and m_idx[0][1].endswith("/CN/volumn/volumn_4637.shtml"), m_idx

        m_iss = parse_magtech_issue(
            '<table><tr><td><a href="http://kjycb.tsinghuajournals.com/CN/Y2025/V44/I12/6" class="txt_biaoti">AI时代高等教育数字教材系统性建设模型探析</a></td></tr>'
            '<tr><td><span style="color:#666;">庄红权</span></td></tr></table>',
            "http://kjycb.tsinghuajournals.com/CN/volumn/volumn_4637.shtml",
            "科技与出版",
            2025,
        )
        assert len(m_iss) == 1 and m_iss[0]["authors"] == ["庄红权"], m_iss

        m_art = parse_magtech_article(
            '<html><head><meta name="citation_title" xml:lang="cn" content="AI时代高等教育数字教材系统性建设模型探析" />'
            '<meta name="citation_authors" xml:lang="cn" content="庄红权" />'
            '<meta name="DC.Keywords" xml:lang="cn" content="生成式人工智能,数字教材,教育出版" />'
            '<meta name="citation_date" content="2025-12-10" /></head><body>'
            '<span class="J_author_dizhi">清华大学出版社，100084，北京</span>'
            '<p><strong>摘要：</strong>本文探讨生成式人工智能赋能数字教材出版建设的系统模型与治理路径。</p>'
            '<div>基金项目：国家社会科学基金重点项目(25AXW009)</div></body></html>',
            m_iss[0],
        )
        assert "清华大学出版社" in m_art["institutions"][0] and "数字教材" in m_art["keywords"]
        assert "国家社会科学基金" in m_art["fund_raw"] and len(m_art["abstract"]) > 15

        f_idx = parse_founder_index(
            '<a href="issue_list.aspx?year_id=2026&quarter_id=1">第1期</a><a href="issue_list.aspx?year_id=2017&quarter_id=1">旧期</a>',
            "http://bjxb.cessp.org.cn/ch/reader/issue_browser.aspx",
            2020,
            2026,
        )
        assert len(f_idx) == 1 and f_idx[0][0] == 2026, f_idx

        f_iss = parse_founder_issue(
            '<tr><td><a href="view_abstract.aspx?file_no=20260102&flag=1"><b>科技期刊集群化建设引导政策研究</b></a></td></tr>'
            '<tr><td></td><td>倪轶,周杨</td></tr>'
            '<tr><td></td><td>[<a href="create_pdf.aspx"><b>下载 PDF</b>(270K)(491)</a>]</td></tr>',
            "http://bjxb.cessp.org.cn/ch/reader/issue_list.aspx?year_id=2026&quarter_id=1",
            "编辑学报",
            2026,
        )
        assert len(f_iss) == 1 and f_iss[0]["downloads"] == 491, f_iss

        f_art = parse_founder_article(
            '<html><head><meta name="DC.Identifier" content="10.16811/j.cnki.1001-4314.2026.01.001" /><meta name="citation_date" content="20260310" /></head>'
            '<body><span id="FileTitle">科技期刊集群化建设引导政策研究</span>'
            '<span id="KeyWord">科技期刊  集群化  政策研究</span>'
            '<span id="Abstract">集群化建设是推动科技期刊业高质量发展的关键举措，本文探讨相关引导政策。</span>'
            '<span id="FundProject">国家社科基金青年项目(25CXW008)</span>'
            '<span id="Author"><table><tr><td><b>作者</b></td><td><b>单位</b></td></tr>'
            '<tr><td>倪轶</td><td>中国新闻出版研究院,100073</td></tr></table></span></body></html>',
            f_iss[0],
        )
        assert f_art["institutions"] == ["中国新闻出版研究院"] and f_art["pub_date"] == "2026-03-10" and "集群化" in f_art["keywords"]

        # Magtech v4 embedded JSON (dc.description + affList_cn + fundList_cn) & CASS AJCASS parser tests
        m4_art = parse_magtech_article(
            '<html><head><meta name="dc.description" content="<p class=&quot;MsoNormal&quot;>\n<span>本文探讨中国特色预印本可信交流空间的构建策略与开放科学治理机制。</span></p>"/>'
            '<meta name="dc.identifier" content="doi:10.12154/j.qbzlgz.2026.06.001"/></head><body>'
            '<div data-json="{&quot;affList_cn&quot;:[&quot;（1.华中师范大学信息管理学院武汉430079；2.中国科学技术信息研究所北京100038）&quot;],'
            '&quot;fundList_cn&quot;:[&quot;*本文系国家社会科学基金一般项目研究成果之一。&quot;],&quot;keywordList_cn&quot;:[&quot;预印本&quot;,&quot;开放科学&quot;]}"></div></body></html>',
            {"title": "中国特色预印本可信交流空间构建策略研究", "journal_name": "情报资料工作", "pub_year": 2026, "authors": ["曾建勋"], "institutions": [], "keywords": [], "abstract": "", "fund_raw": "", "doi": ""},
        )
        assert "预印本可信交流空间" in m4_art["abstract"]
        assert m4_art["institutions"] == ["华中师范大学信息管理学院", "中国科学技术信息研究所"], m4_art["institutions"]
        assert "国家社会科学基金" in m4_art["fund_raw"] and m4_art["doi"] == "10.12154/j.qbzlgz.2026.06.001"
        assert m4_art["fund_checked"] is True

        # Classic Magtech J_content fund cell appearing AFTER nav tab "参考文献" + Bootstrap pull-left multi-grant block
        m_jc = parse_magtech_article(
            '<html><body><ul><li><a href="#tab3">参考文献</a></li></ul>'
            '<b>摘要:</b><span class="J_zhaiyao"><p id="C1">这是出版文创与数字化传播研究的长篇摘要内容文本测试。</span>'
            '<table><tr><td class="J_content"><STRONG>基金资助:</STRONG>教育部人文社会科学研究青年基金项目(25YJC860020)</td></tr></table></body></html>',
            {"title": "测试科技与出版基金", "journal_name": "科技与出版", "pub_year": 2025, "authors": [], "institutions": [], "keywords": [], "abstract": "", "fund_raw": "", "doi": ""},
        )
        assert "教育部人文社会科学研究青年基金项目" in m_jc["fund_raw"] and "出版文创" in m_jc["abstract"], m_jc

        m_pl = parse_magtech_article(
            '<html><body><code>基金资助:</code><div class="pull-left"><span>本文系福建省社科基金项目</span>“走出去”(FJ2024)；<span>国家社科基金一般项目</span>(25BXW01)</div></body></html>',
            {"title": "测试出版科学多基金", "journal_name": "出版科学", "pub_year": 2026, "authors": [], "institutions": [], "keywords": [], "abstract": "", "fund_raw": "", "doi": ""},
        )
        assert "国家社科基金一般项目" in m_pl["fund_raw"] and "FJ2024" in m_pl["fund_raw"], m_pl

        a_idx = parse_ajcass_index(
            '<a href="/Magazine/GetIssueContentList?year=2026&amp;issue=3">第3期</a><a href="/Magazine/GetIssueContentList?year=2018&amp;issue=1">旧</a>',
            "http://wxysjxb.ajcass.com/",
            2019,
            2026,
        )
        assert len(a_idx) == 1 and a_idx[0][0] == 2026, a_idx
        a_iss = parse_ajcass_issue(
            '<div class="article"><p><a href="/Magazine/Show?id=12345">芬兰出版论坛运行机制研究 <span class="hod pop">魏啸天1</span></a></p>'
            '<p>2026 Vol.3:114-128 [PDF 900 KB](42)</p></div>',
            "http://wxysjxb.ajcass.com/Magazine/GetIssueContentList?year=2026&issue=3",
            "文献与数据学报",
            2026,
        )
        assert len(a_iss) == 1 and a_iss[0]["title"] == "芬兰出版论坛运行机制研究" and a_iss[0]["downloads"] == 42, a_iss
        a_art = parse_ajcass_article(
            '<table><tr><td>摘要：</td><td>本文研究芬兰出版论坛在学术出版评价体系中的运行机制与治理经验。</td></tr>'
            '<tr><td>作者：</td><td>魏啸天1 褚建勋2</td></tr>'
            '<tr><td>作者单位：</td><td>（1.中国科学技术大学，合肥 230026）</td></tr>'
            '<tr><td>关键词：</td><td>芬兰 出版论坛 科研评价</td></tr>'
            '<tr><td>DOI：</td><td>10.31193/SSAP.J.ISSN.2096-6695.2026.03.09</td></tr></table>',
            a_iss[0],
        )
        assert a_art["authors"] == ["魏啸天", "褚建勋"] and a_art["institutions"] == ["中国科学技术大学"] and "出版论坛" in a_art["keywords"], a_art

        # Verify non-destructive merge: OpenAlex citations (17) + Official OA Chinese keywords & abstract both preserved!
        persist_cn_records([oa_rec], filename="oa_step1", source_format="openalex_cn")
        oa_enriched = dict(oa_rec, citations=0, keywords=["人工智能", "同行评议"], abstract="这是更丰富的中文摘要内容，聚焦人工智能时代的学术期刊审稿机制。")
        persist_cn_records([oa_enriched], filename="oa_step2", source_format="official_oa")
        with cn_db.get_cn_frontier_db() as conn:
            merged = conn.execute("SELECT citations, keywords_json, abstract, province FROM cn_works WHERE title = ?", (oa_rec["title"],)).fetchone()
            assert merged["citations"] == 17, dict(merged)
            assert "同行评议" in merged["keywords_json"] and "中文摘要" in merged["abstract"] and merged["province"] == "湖北", dict(merged)

        # Verify v2.7 TOC enrichment does NOT duplicate open_hist space-split / OCR authors & heals broken authors while preserving fund/abstract
        from app.services.cn_frontier.importer import BACKFILL_2006_2026_V27_SEED_PATH
        import csv as _csv, gzip as _gzip

        split_full_meta = {
            "title": "谈图书馆采编业务外包测试",
            "journal_name": "图书情报工作",
            "pub_year": 2006,
            "authors": ["程", "焕", "文\ue00b"],
            "institutions": ["中山大学资讯管理系"],
            "keywords": ["采编外包"],
            "abstract": "探讨高校图书馆采编业务外包的可行性与质量控制规范机制。",
            "fund_raw": "国家社会科学基金项目(05BTQ010)",
            "citations": 12,
            "doi": "10.0000/test-toc-merge",
            "issue": "",
            "pages": "",
            "column_name": "",
            "data_tier": "full_meta",
        }
        ocr_full_meta = {
            "title": "利用计量分析评估领域研究实力测试",
            "journal_name": "图书情报工作",
            "pub_year": 2006,
            "authors": ["花方"],
            "institutions": ["清华大学图书馆"],
            "keywords": ["科学计量"],
            "abstract": "利用文献计量指标分析特定学科领域的研究实力与机构分布特征。",
            "fund_raw": "",
            "citations": 8,
            "doi": "10.0000/test-ocr-merge",
            "issue": "",
            "pages": "",
            "column_name": "",
            "data_tier": "full_meta",
        }
        persist_cn_records([split_full_meta], filename="oa_hist_test", source_format="openalex_cn")
        persist_cn_records([ocr_full_meta], filename="official_oa_test", source_format="official_oa")
        persist_cn_records(
            [
                {
                    "title": "谈图书馆采编业务外包测试",
                    "journal_name": "图书情报工作",
                    "pub_year": 2006,
                    "authors": ["程焕文"],
                    "institutions": [],
                    "keywords": [],
                    "abstract": "",
                    "fund_raw": "",
                    "issue": "1",
                    "pages": "6-9",
                    "column_name": "专题研究",
                    "data_tier": "toc_catalog",
                },
                {
                    "title": "利用计量分析评估领域研究实力测试",
                    "journal_name": "图书情报工作",
                    "pub_year": 2006,
                    "authors": ["花芳"],
                    "institutions": [],
                    "keywords": [],
                    "abstract": "",
                    "fund_raw": "",
                    "issue": "4",
                    "pages": "82-85",
                    "column_name": "情报研究",
                    "data_tier": "toc_catalog",
                },
                {
                    "title": "2006至2026年新增未知基金测试篇",
                    "journal_name": "情报学报",
                    "pub_year": 2024,
                    "authors": ["李测试"],
                    "institutions": [],
                    "keywords": [],
                    "abstract": "",
                    "fund_raw": "",
                    "issue": "8",
                    "pages": "889-898",
                    "column_name": "情报理论与方法",
                    "data_tier": "toc_catalog",
                },
            ],
            filename="toc_v27_test",
            source_format="cnki_toc_seed",
            data_tier="toc_catalog",
        )
        with cn_db.get_cn_frontier_db() as conn:
            c1 = conn.execute("SELECT COUNT(*), MAX(authors_json), MAX(issue), MAX(fund_level), MAX(abstract) FROM cn_works WHERE title = ?", ("谈图书馆采编业务外包测试",)).fetchone()
            assert c1[0] == 1 and c1[1] == '["程焕文"]' and c1[2] == "1" and c1[3] == "nssfc" and "可行性" in c1[4], tuple(c1)
            c2 = conn.execute("SELECT COUNT(*), MAX(issue), MAX(fund_checked), MAX(fund_level) FROM cn_works WHERE title = ?", ("利用计量分析评估领域研究实力测试",)).fetchone()
            assert c2[0] == 1 and c2[1] == "4" and c2[2] == 1 and c2[3] == "unfunded", tuple(c2)
            c3 = conn.execute("SELECT COUNT(*), MAX(data_tier), MAX(fund_checked), MAX(fund_level) FROM cn_works WHERE title = ?", ("2006至2026年新增未知基金测试篇",)).fetchone()
            assert c3[0] == 1 and c3[1] == "toc_catalog" and c3[2] == 0 and c3[3] == "unknown", tuple(c3)

        assert BACKFILL_2006_2026_V27_SEED_PATH.is_file(), f"Missing seed file: {BACKFILL_2006_2026_V27_SEED_PATH}"
        with _gzip.open(BACKFILL_2006_2026_V27_SEED_PATH, "rt", encoding="utf-8", newline="") as sf:
            s_reader = _csv.DictReader(sf)
            sample_rows = [next(s_reader) for _ in range(5)]
            assert all(r["题名"] and r["期刊"] and r["年份"] and r["作者"] for r in sample_rows), sample_rows

        # Verify v2.7.1 deduplicate_and_rekey_cn_works merges pre-existing HTML/NFKC/retraction/cross-year duplicates safely while keeping distinct-author twins
        from app.services.cn_frontier.importer import deduplicate_and_rekey_cn_works

        with cn_db.get_cn_frontier_db() as conn:
            jid_kjc = conn.execute("SELECT id FROM cn_journals WHERE name = '科技与出版'").fetchone()["id"]
            jid_tsq = conn.execute("SELECT id FROM cn_journals WHERE name = '图书与情报'").fetchone()["id"]
            jid_gt = conn.execute("SELECT id FROM cn_journals WHERE name = '国家图书馆学刊'").fetchone()["id"]
            jid_qb = conn.execute("SELECT id FROM cn_journals WHERE name = '情报学报'").fetchone()["id"]
            # Insert raw legacy uncleaned duplicate rows directly in SQLite (simulating pre-v2.7.1 DB state)
            legacy_rows = [
                # 1) Truncated HTML <sup><xref ref-type= + trailing * + cross-year 2024 vs 2023 #12 (3 copies -> 1 winner in 2023 #12 preserving abstract & fund)
                ("kjc_html_2024", "习近平文化思想引领高质量发展<sup><xref ref-type=", jid_kjc, "科技与出版", "cn_l1_core", "CSSCI/北核", 2024, "2024", '["韩云波"]', '["西南大学"]', "西南大学", "重庆", "university", '["文化思想"]', "这是官方详情页采集的中文摘要文本。", "国家社会科学基金重点项目(24AXW009)", 1, "nssfc", 0, 0, "10.16510/test.1", "https://portal/1", "", "", "", "full_meta"),
                ("kjc_star_2024", "习近平文化思想引领高质量发展 *", jid_kjc, "科技与出版", "cn_l1_core", "CSSCI/北核", 2024, "2024", '["韩云波"]', "[]", "", "", "other", "[]", "", "", 0, "unknown", 5, 100, "", "", "", "", "", "full_meta"),
                ("kjc_toc_2023", "习近平文化思想引领高质量发展", jid_kjc, "科技与出版", "cn_l1_core", "CSSCI/北核", 2023, "2023-12", '["韩云波"]', "[]", "", "", "other", "[]", "", "", 0, "unknown", 0, 0, "", "", "12", "5-12", "专稿", "toc_catalog"),
                # 2) <bold> tag same-year twin
                ("qb_bold_2023", "基于<bold>BERT</bold>的文献检索实验", jid_qb, "情报学报", "cn_l3_lis", "CSSCI/北核", 2023, "2023", '["周潇"]', '["南京大学"]', "南京大学", "江苏", "university", '["BERT"]', "这是情报学报完整摘要内容测试。", "国家自科基金(72104001)", 1, "nsfc", 3, 50, "", "", "", "", "", "full_meta"),
                ("qb_clean_2023", "基于 BERT 的文献检索实验", jid_qb, "情报学报", "cn_l3_lis", "CSSCI/北核", 2023, "2023-11", '["周潇"]', "[]", "", "", "other", "[]", "", "", 0, "unknown", 0, 0, "", "", "11", "110-120", "情报技术", "toc_catalog"),
                # 3) NFKC fullwidth vs halfwidth
                ("gt_fw_2018", "国际标准（ ＩＳＯ ２１１２７：２０１４ ）测试", jid_gt, "国家图书馆学刊", "cn_l3_lis", "CSSCI/北核", 2018, "2018", '["毛雅君"]', '["国家图书馆"]', "国家图书馆", "北京", "research_inst", '["ISO"]', "本体标准比较分析摘要测试内容。", "", 1, "unfunded", 2, 10, "", "", "", "", "", "full_meta"),
                ("gt_hw_2018", "国际标准(ISO 21127:2014)测试", jid_gt, "国家图书馆学刊", "cn_l3_lis", "CSSCI/北核", 2018, "2018-03", '["毛雅君"]', "[]", "", "", "other", "[]", "", "", 0, "unknown", 0, 0, "", "", "3", "33-40", "标准研究", "toc_catalog"),
                # 4) Cross-year reversed print year (2019 #3 vs oa 2018 '') -> 2019 #3 wins!
                ("tsq_oa_2018", "跨年在线首发倒置测试长标题论文", jid_tsq, "图书与情报", "cn_l3_lis", "CSSCI/北核", 2018, "2018", '["侯 冬"]', '["西北民族大学"]', "西北民族大学", "甘肃", "university", '["数字人文"]', "跨年合并时保留完整摘要的测试文本。", "", 1, "unfunded", 4, 20, "", "", "", "", "", "full_meta"),
                ("tsq_toc_2019", "跨年在线首发倒置测试长标题论文", jid_tsq, "图书与情报", "cn_l3_lis", "CSSCI/北核", 2019, "2019-03", '["侯冬"]', "[]", "", "", "other", "[]", "", "", 0, "unknown", 0, 0, "", "", "3", "80-88", "文献研究", "toc_catalog"),
                # 5) Standalone dirty <bold> row without twin -> cleaned in place without deleting
                ("qb_solo_2022", "单条无重复<bold>Altmetrics</bold>清理测试", jid_qb, "情报学报", "cn_l3_lis", "CSSCI/北核", 2022, "2022", '["向菲"]', "[]", "", "", "other", "[]", "完整摘要长度超过十五个汉字的单独记录测试。", "", 1, "unfunded", 0, 0, "", "", "", "", "", "full_meta"),
            ]
            for row_t in legacy_rows:
                conn.execute(
                    """
                    INSERT INTO cn_works (
                        dedup_key, title, journal_id, journal_name, layer, core_tier, pub_year, pub_date,
                        authors_json, institutions_json, first_institution, province, inst_type, keywords_json,
                        abstract, fund_raw, fund_checked, fund_level, citations, downloads, doi, cnki_url,
                        issue, pages, column_name, data_tier, doc_type, pub_relevance, article_type,
                        research_object, research_orientation, disciplines_json, theories_json, scope_class,
                        scope_reason, human_final_scope, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'article', 'direct', 'empirical', 'journal', 'empirical_publishing_system', '[]', '[]', 'core_publishing', 'test', '', '2026-01-01', '2026-01-01')
                    """,
                    row_t,
                )

        dedup_res = deduplicate_and_rekey_cn_works()
        assert not dedup_res.get("skipped") and dedup_res["merged_groups"] == 4 and dedup_res["deleted_rows"] == 5 and dedup_res["cleaned_titles"] >= 1, dedup_res
        dedup_again = deduplicate_and_rekey_cn_works()
        assert dedup_again.get("skipped") and dedup_again.get("reason") == "already_applied", dedup_again

        with cn_db.get_cn_frontier_db() as conn:
            r1 = conn.execute("SELECT COUNT(*), MAX(pub_year), MAX(issue), MAX(fund_level), MAX(citations), MAX(title) FROM cn_works WHERE title LIKE '习近平文化思想%'").fetchone()
            assert tuple(r1) == (1, 2023, "12", "nssfc", 5, "习近平文化思想引领高质量发展"), tuple(r1)
            r2 = conn.execute("SELECT COUNT(*), MAX(title), MAX(issue), MAX(fund_level) FROM cn_works WHERE title LIKE '%BERT%检索实验%'").fetchone()
            assert r2[0] == 1 and "<" not in r2[1] and "BERT" in r2[1] and r2[2] == "11" and r2[3] == "nsfc", tuple(r2)
            r3 = conn.execute("SELECT COUNT(*), MAX(issue), MAX(fund_level) FROM cn_works WHERE title LIKE '国际标准%ISO 21127%'").fetchone()
            assert tuple(r3) == (1, "3", "unfunded"), tuple(r3)
            r4 = conn.execute("SELECT COUNT(*), MAX(pub_year), MAX(issue), MAX(authors_json), MAX(fund_level) FROM cn_works WHERE title = '跨年在线首发倒置测试长标题论文'").fetchone()
            assert tuple(r4) == (1, 2019, "3", '["侯冬"]', "unfunded"), tuple(r4)
            r5 = conn.execute("SELECT COUNT(*), MAX(title) FROM cn_works WHERE title LIKE '%Altmetrics%清理测试'").fetchone()
            assert tuple(r5) == (1, "单条无重复Altmetrics清理测试"), tuple(r5)
            # Genuine distinct-author twins from earlier still preserved!
            r_twins = conn.execute("SELECT COUNT(*) FROM cn_works WHERE title = '人工智能时代科技期刊预防学术不端行为的策略研究'").fetchone()[0]
            assert r_twins == 2, r_twins

        # v2.8.0 Cross-Citation Network tests (GB/T 7714, Magtech, APA, CSSCI 【参考文献】, dedup edge migration & analytics)
        from app.services.cn_frontier.analytics import get_cn_cross_citations
        from app.services.cn_frontier.citations import parse_cn_reference_line, parse_magtech_references
        from app.services.cn_frontier.importer import parse_uploaded_file, resolve_cn_citation_links

        ref_j = parse_cn_reference_line("［1］王明，张华\ue010生成式人工智能赋能学术期刊同行评议的治理框架［J］.出版科学，2025(3)：12\ue01119.")
        assert ref_j and ref_j["cited_journal_name"] == "出版科学" and ref_j["cited_layer"] == "cn_l1_core" and ref_j["cited_year"] == 2025, ref_j
        ref_apa = parse_cn_reference_line("[2] 白红义, 陈炜漫( 2024 ). “在线骚扰”:一个理解新闻业-公众关系的新面向. 《当代传播》 ,(1),45-53.")
        assert ref_apa and ref_apa["cited_journal_name"] == "当代传播" and ref_apa["cited_layer"] == "cn_l4_comm" and ref_apa["cited_year"] == 2024, ref_apa
        ref_ext = parse_cn_reference_line("[3] Waltman L. Citation analysis in Scientometrics[J]. Scientometrics, 2023, 128(4): 100-112.")
        assert ref_ext and ref_ext["cited_layer"] == "" and ref_ext["external_discipline"] == "出版与编辑国际外刊", ref_ext
        ref_jas = parse_cn_reference_line("[4] Smith J. Information retrieval study[J]. Journal of the Association for Information Science and Technology, 2023, 74(1): 1-10.")
        assert ref_jas and ref_jas["external_discipline"] == "图书情报与科学计量", ref_jas
        ref_tf = parse_cn_reference_line("[5] Lee K. Digital media communication adoption[J]. Technological Forecasting and Social Change, 2024, 198: 122.")
        assert ref_tf and ref_tf["external_discipline"] == "经济与管理学", ref_tf
        ref_nat = parse_cn_reference_line("[6] Coley C. AI synthesis[J]. Science, 2019, 365(6453): 1.")
        assert ref_nat and ref_nat["external_discipline"] == "综合科学国际顶刊", ref_nat
        ref_bk = parse_cn_reference_line("[7] 某编委会. 《中国科技期刊发展蓝皮书(2024)》[M]. 北京: 北京师范大学出版杜, 2024.")
        assert ref_bk and not ref_bk["cited_title"].startswith("《") and ref_bk["cited_journal_name"] == "北京师范大学出版社", ref_bk

        import json as _json
        from app.services.cn_frontier.importer import OA_REFS_V28_SEED_PATH
        assert OA_REFS_V28_SEED_PATH.is_file(), f"Missing v2.8 seed: {OA_REFS_V28_SEED_PATH}"
        with _gzip.open(OA_REFS_V28_SEED_PATH, "rt", encoding="utf-8") as vf:
            v_samples = [_json.loads(next(vf)) for _ in range(10)]
            assert all(x.get("journal_name") and x.get("title") and x.get("refs") for x in v_samples), v_samples[:2]

        mag_refs = parse_magtech_references(
            '<tr><td><span class="magtech_ref_source">[1] 陈静.开放获取转换协议对学术出版生态的影响研究[J].<span class="sourceStyle">图书情报工作</span>,2024(6):22-30.</span></td></tr>'
            '<tr><td><span class="magtech_ref_source">[2] 迈克尔·波特.国家竞争优势[M].北京:华夏出版社,1990:2.</span></td></tr>'
        )
        assert len(mag_refs) == 2 and mag_refs[0]["cited_layer"] == "cn_l3_lis" and mag_refs[1]["ref_type"] == "book", mag_refs

        cssci_sample = (
            "【来源篇名】科技期刊交叉引文实证研究测试\n"
            "【来源作者】赵强\n"
            "【机构名称】北京大学出版研究院\n"
            "【期刊】科技与出版\n"
            "【年代卷期】2025,(04)\n"
            "【关键词】引文网络; 学术出版\n"
            "【摘要】本文通过 CSSCI 参考文献探讨科技与出版与图书情报及国际出版期刊的跨学科引文流动。\n"
            "【参考文献】\n"
            "1.王明,张华.生成式人工智能赋能学术期刊同行评议的治理框架[J].出版科学,2025,(3):12-19.\n"
            "2.陈静.开放获取转换协议对学术出版生态的影响研究[J].图书情报工作,2024,(6):10-20.\n"
            "3.Waltman L. Peer review innovation[J]. Scientometrics,2023,128(2):100-110.\n"
            "4.布迪厄.实践感[M].南京:译林出版社,2003:15.\n"
        )
        fmt_cs, cs_recs = parse_uploaded_file("cssci_cit_test.txt", cssci_sample.encode("utf-8"))
        assert fmt_cs == "cssci_txt" and len(cs_recs) == 1 and len(cs_recs[0]["references"]) == 4, cs_recs
        cit_pers = persist_cn_records(cs_recs, filename="cssci_cit_test.txt", source_format=fmt_cs)
        assert cit_pers["inserted"] == 1, cit_pers

        with cn_db.get_cn_frontier_db() as conn:
            linked_now = conn.execute("SELECT COUNT(*) FROM cn_citation_edges WHERE cited_work_id IS NOT NULL").fetchone()[0]
            assert linked_now >= 2, linked_now
        cit_res = resolve_cn_citation_links()
        assert cit_res["checked"] >= 0, cit_res
        persist_cn_records(
            [{
                "title": "生成式人工智能赋能学术期刊同行评议的治理框架",
                "journal_name": "出版科学",
                "pub_year": 2025,
                "authors": ["王明", "张华"],
                "references": [ref_apa],
                "data_tier": "full_meta",
            }],
            filename="cit_merge_test",
            source_format="manual",
        )
        with cn_db.get_cn_frontier_db() as conn:
            kjc_id = conn.execute("SELECT id FROM cn_works WHERE title = '科技期刊交叉引文实证研究测试'").fetchone()["id"]
            conn.execute(
                """
                INSERT INTO cn_works (
                    dedup_key, title, journal_id, journal_name, layer, core_tier, pub_year, pub_date,
                    authors_json, institutions_json, first_institution, province, inst_type, keywords_json,
                    abstract, fund_raw, fund_checked, fund_level, citations, downloads, doi, cnki_url,
                    issue, pages, column_name, data_tier, doc_type, pub_relevance, article_type,
                    research_object, research_orientation, disciplines_json, theories_json, scope_class,
                    scope_reason, human_final_scope, created_at, updated_at
                )
                SELECT 'dup_kjc_twin', '科技期刊交叉引文实证研究测试*', journal_id, journal_name, layer, core_tier, pub_year, pub_date,
                       authors_json, '[]', '', '', 'other', '[]', '', '', 0, 'unknown', 0, 0, '', '', issue, pages, '', 'toc_catalog',
                       doc_type, pub_relevance, article_type, research_object, research_orientation, disciplines_json, theories_json,
                       scope_class, scope_reason, human_final_scope, created_at, updated_at
                FROM cn_works WHERE id = ?
                """,
                (kjc_id,),
            )
            conn.execute("DELETE FROM cn_meta WHERE key = 'dedup_rekey_v271_done'")
        dedup_cit = deduplicate_and_rekey_cn_works(force=True)
        assert dedup_cit["merged_groups"] == 1, dedup_cit

        cit_stats = get_cn_cross_citations(scope_mode="filtered", from_year=2016, to_year=2026)
        assert cit_stats["coverage"]["parsed_works"] >= 2, cit_stats["coverage"]
        assert cit_stats["coverage"]["total_edges"] >= 5, cit_stats["coverage"]
        assert cit_stats["coverage"]["internal_50_edges"] >= 3, cit_stats["coverage"]
        assert cit_stats["coverage"]["linked_local_works"] >= 2, cit_stats["coverage"]
        assert any(x["journal_name"] == "出版科学" for x in cit_stats["top_local_works"]), cit_stats["top_local_works"]
        assert any(x["discipline"] == "出版与编辑国际外刊" for x in cit_stats["external_disciplines"]), cit_stats["external_disciplines"]
        assert len(cit_stats["graph"]["links"]) >= 2 and len(cit_stats["top_books"]) >= 1, cit_stats

        # v2.9.0 5D Ego Knowledge Graph tests (multi-entity re-centering, cross-links, cited knowledge base & suggest)
        from app.services.cn_frontier.kg import get_cn_kg_ego, suggest_cn_kg_entities

        kg_c = get_cn_kg_ego(entity_type="concept", entity_value="AIGC", scope_mode="filtered", from_year=2016, to_year=2026)
        assert kg_c["center"]["total_works"] >= 1 and len(kg_c["nodes"]) >= 5, kg_c["center"]
        kg_j = get_cn_kg_ego(entity_type="journal", entity_value="科技与出版", scope_mode="filtered", from_year=2016, to_year=2026)
        assert kg_j["center"]["entity_type"] == "journal" and kg_j["center"]["total_works"] >= 1, kg_j["center"]
        assert kg_j["dimensions"]["cited_ref"] >= 2 and kg_j["dimensions"]["journal"] >= 1, kg_j["dimensions"]
        assert any(l["edge_kind"] == "cross" for l in kg_j["links"]), kg_j["links"]
        kg_a = get_cn_kg_ego(entity_type="author", entity_value="赵强", scope_mode="filtered", from_year=2016, to_year=2026)
        assert kg_a["center"]["total_works"] == 1 and kg_a["dimensions"]["journal"] >= 1 and kg_a["dimensions"]["cited_ref"] >= 2, kg_a
        kg_t = get_cn_kg_ego(entity_type="theory", entity_value="TH01", scope_mode="filtered", from_year=2016, to_year=2026)
        assert kg_t["center"]["entity_value"] == "TH01" and "把关" in kg_t["center"]["label"], kg_t["center"]
        kg_m = get_cn_kg_ego(entity_type="method", entity_value="CM01", scope_mode="filtered", from_year=2016, to_year=2026)
        assert kg_m["center"]["entity_value"] == "CM01" and len(kg_m["annual_trend"]) >= 1, kg_m["center"]
        sug_all = suggest_cn_kg_entities(q="科技与出版")
        assert any(x["entity_type"] == "journal" and x["entity_value"] == "科技与出版" for x in sug_all["items"]), sug_all
        sug_empty = suggest_cn_kg_entities(q="")
        assert len(sug_empty["items"]) >= 8, sug_empty

        # v2.10.0 Multi-Perspective Knowledge Graphs (recent_hot_works + 4 standalone graphs)
        assert len(kg_c.get("recent_hot_works", [])) >= 1 and kg_c["center"]["recent_works"] >= 1, kg_c
        from app.services.cn_frontier.kg_views import (
            get_cn_kg_hotspots,
            get_cn_kg_inst_universe,
            get_cn_kg_institutions,
            get_cn_kg_methods,
            get_cn_kg_publishing,
        )
        kg_hot = get_cn_kg_hotspots(scope_mode="filtered", from_year=2016, to_year=2026, recent_years=2)
        assert kg_hot["window"]["recent_total"] >= 1 and len(kg_hot["nodes"]) >= 2, kg_hot["window"]
        assert len(kg_hot["recent_works_latest"]) >= 1 and len(kg_hot["annual_evolution"]["years"]) >= 1, kg_hot
        kg_inst_t = get_cn_kg_institutions(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="topic", max_insts=60, offset=0)
        assert kg_inst_t["coverage"]["inst_covered"] >= 1 and kg_inst_t["coverage"]["total_matching_insts"] >= 1 and len(kg_inst_t["nodes"]) >= 2, kg_inst_t["coverage"]
        kg_inst_p2 = get_cn_kg_institutions(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="topic", max_insts=50, offset=1)
        assert kg_inst_p2["coverage"]["offset"] >= 0 and len(kg_inst_p2["ranking"]) >= 1, kg_inst_p2["coverage"]
        kg_inst_c = get_cn_kg_institutions(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="collab")
        assert len(kg_inst_c["nodes"]) >= 2 and len(kg_inst_c["type_breakdown"]) >= 1, kg_inst_c
        kg_univ = get_cn_kg_inst_universe(scope_mode="filtered", from_year=2016, to_year=2026, inst_type="university")
        assert kg_univ["summary"]["total_insts"] >= 1 and len(kg_univ["treemap"]) >= 1 and len(kg_univ["items"]) == kg_univ["summary"]["total_insts"], kg_univ["summary"]
        assert client.get("/api/cn-frontier/kg/institutions/universe?from_year=2016&to_year=2026&inst_type=university").status_code == 200
        csv_u = client.get("/api/cn-frontier/kg/institutions/export.csv?from_year=2016&to_year=2026&inst_type=university")
        assert csv_u.status_code == 200 and "高校名称" in csv_u.content.decode("utf-8-sig"), csv_u.status_code
        kg_pub_f = get_cn_kg_publishing(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="flow")
        assert len(kg_pub_f["nodes"]) >= 3 and len(kg_pub_f["links"]) >= 2 and len(kg_pub_f["layer_domain_matrix"]["layers"]) >= 1, kg_pub_f
        kg_pub_s = get_cn_kg_publishing(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="similarity")
        assert len(kg_pub_s["nodes"]) >= 2 and len(kg_pub_s["ranking"]) >= 2, kg_pub_s
        kg_meth_tt = get_cn_kg_methods(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="theory_topic")
        assert kg_meth_tt["coverage"]["method_covered"] >= 1 and len(kg_meth_tt["nodes"]) >= 2, kg_meth_tt["coverage"]
        kg_meth_j = get_cn_kg_methods(scope_mode="filtered", from_year=2016, to_year=2026, sub_mode="journal")
        assert len(kg_meth_j["nodes"]) >= 2 and len(kg_meth_j["annual_method_shares"]["years"]) >= 1, kg_meth_j

        # HTTP route smoke checks for the 4 new standalone KG endpoints
        for path in (
            "/api/cn-frontier/kg/hotspots?from_year=2016&to_year=2026&recent_years=2",
            "/api/cn-frontier/kg/institutions?from_year=2016&to_year=2026&sub_mode=topic",
            "/api/cn-frontier/kg/publishing?from_year=2016&to_year=2026&sub_mode=flow",
            "/api/cn-frontier/kg/methods?from_year=2016&to_year=2026&sub_mode=theory_topic",
        ):
            resp = client.get(path)
            assert resp.status_code == 200, (path, resp.status_code, resp.text)

        print("[PASS] All Chinese Domestic Frontier (CN-L1~CN-L4) importer, sync parsers, non-destructive merge, v2.7/v2.7.1 dedup & rekey, v2.8 cross-citation network, v2.9/v2.10 multi-perspective KG, analytics, exports & admin tests passed!")


if __name__ == "__main__":
    run_all_tests()
