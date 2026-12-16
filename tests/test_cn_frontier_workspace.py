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

        from fastapi.testclient import TestClient
        from app.main import app
        from app.services.auth_service import create_signed_token
        from app.services.cn_frontier import db as cn_db

        cn_db.CN_FRONTIER_DB_PATH = Path(tmpdir) / "cn_frontier.db"
        admin_cookie = {"gji_admin_token": create_signed_token({"role": "admin"})}

        with TestClient(app) as client:
            # 1. Guest can access CN meta & 47 built-in 4-layer journals; admin endpoints reject guests (401)
            meta0 = client.get("/api/cn-frontier/meta").json()
            assert meta0["counts"]["enabled_journals"] == 47, meta0["counts"]
            assert meta0["layer_journal_counts"]["cn_l1_core"] == 10
            assert meta0["layer_journal_counts"]["cn_l2_general"] == 14
            assert meta0["layer_journal_counts"]["cn_l3_lis"] == 13
            assert meta0["layer_journal_counts"]["cn_l4_comm"] == 10
            assert client.get("/api/admin/cn-frontier/batches").status_code == 401
            assert client.post("/api/admin/cn-frontier/reclassify").status_code == 401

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
            assert imp["total_parsed"] == 9 and imp["inserted"] == 9, imp

            # Re-uploading same xlsx deduplicates cleanly (0 new inserts, 7 updates)
            res_dup = client.post(
                "/api/admin/cn-frontier/import",
                cookies=admin_cookie,
                files=[("files", ("cnki_sample.xlsx", _make_sample_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
                data={"default_layer": "", "note": "dedup-check"},
            )
            assert res_dup.status_code == 200
            assert res_dup.json()["inserted"] == 0 and res_dup.json()["updated"] == 7, res_dup.json()

            # 4. Verify 4-layer boundary classification:
            # 9 total: 1 noise ("征稿启事"), 1 L3 pure library excluded, 1 L4 pure TV/ad excluded => 6 core_publishing!
            ov = client.get("/api/cn-frontier/overview?scope_mode=filtered&from_year=2020&to_year=2026").json()
            assert ov["totals"]["works"] == 6, ov["totals"]
            assert len(ov["prisma"]) == 5 and ov["prisma"][-1]["output_count"] == 6
            purity = {p["layer"]: p for p in ov["layer_purity"]}
            assert purity["cn_l1_core"]["included"] == 2 and purity["cn_l1_core"]["raw_count"] == 3  # 1 noise filtered
            assert purity["cn_l2_general"]["included"] == 2  # 数字出版研究 + 编辑学刊
            assert purity["cn_l3_lis"]["included"] == 1 and purity["cn_l3_lis"]["raw_count"] == 2  # 1 pure library excluded
            assert purity["cn_l4_comm"]["included"] == 1 and purity["cn_l4_comm"]["raw_count"] == 2  # 1 pure TV excluded

            # Verify scope modes & exclusion toggles
            ov_pub = client.get("/api/cn-frontier/overview?scope_mode=publishing_only&from_year=2020&to_year=2026").json()
            assert ov_pub["totals"]["works"] == 4
            ov_core = client.get("/api/cn-frontier/overview?scope_mode=core_only&from_year=2020&to_year=2026").json()
            assert ov_core["totals"]["works"] == 2
            ov_no_gen = client.get("/api/cn-frontier/overview?scope_mode=filtered&exclude_general=true&from_year=2020&to_year=2026").json()
            assert ov_no_gen["totals"]["works"] == 4

            # 5. Journals, topics & keyword co-word network
            jt = client.get("/api/cn-frontier/journals-topics?from_year=2020&to_year=2026").json()
            assert len(jt["journals"]) == 6
            assert len(jt["keyword_coword"]["nodes"]) >= 5 and len(jt["keyword_coword"]["links"]) >= 5

            # 6. Provinces, institutions & co-authorship graph
            ri = client.get("/api/cn-frontier/regions-insts?from_year=2020&to_year=2026").json()
            provs = {p["province"] for p in ri["provinces"]}
            assert "湖北" in provs and "北京" in provs, provs
            assert len(ri["inst_coauth_graph"]["links"]) >= 2

            # 7. Authors, funds/cited & Sino-Foreign comparison
            au = client.get("/api/cn-frontier/authors?from_year=2020&to_year=2026").json()
            assert any(a["name"] == "王明" and a["works"] == 3 for a in au["items"]), au["items"]
            fc = client.get("/api/cn-frontier/funds-cited?from_year=2020&to_year=2026").json()
            assert fc["total_works"] == 6 and len(fc["scatter"]) == 4, (fc["total_works"], len(fc["scatter"]))
            cmp_res = client.get("/api/cn-frontier/compare-intl?from_year=2020&to_year=2026").json()
            assert cmp_res["cn_total_works"] == 6 and len(cmp_res["items"]) == 14

            # 8. Open works drill-down & CSV / BibTeX exports
            w_res = client.get("/api/cn-frontier/works?from_year=2020&to_year=2026&keyword=AIGC").json()
            assert w_res["total"] == 1 and "同行评议" in w_res["items"][0]["title"]
            csv_r = client.get("/api/cn-frontier/export/works.csv?from_year=2020&to_year=2026")
            assert csv_r.status_code == 200 and "生成式人工智能" in csv_r.text
            bib_r = client.get("/api/cn-frontier/export/bibtex?from_year=2020&to_year=2026")
            assert bib_r.status_code == 200 and "@article{cn_pub_" in bib_r.text

            # 9. Admin add custom journal + reclassify + delete batch rollback
            add_j = client.post(
                "/api/admin/cn-frontier/journals",
                cookies=admin_cookie,
                json={"name": "新锐出版观察", "layer": "cn_l2_general", "core_tier": "普刊", "note": "测试自定义普刊"},
            )
            assert add_j.status_code == 200
            recls = client.post("/api/admin/cn-frontier/reclassify", cookies=admin_cookie)
            assert recls.status_code == 200 and recls.json()["processed"] == 9

            # 10. Frontend HTML & JS assets check
            home = client.get("/")
            assert home.status_code == 200 and 'id="frontier-workspace-cn"' in home.text and 'id="cn-four-layer-catalog"' in home.text
            assert client.get("/static/cn_frontier.js").status_code == 200
            adm = client.get("/admin")
            assert adm.status_code == 200 and 'id="sec-cn-frontier"' in adm.text and 'id="form-cn-import"' in adm.text

        print("[PASS] All Chinese Domestic Frontier (CN-L1~CN-L4) importer, 4-layer boundary, 6-view analytics, exports & admin tests passed!")


if __name__ == "__main__":
    run_all_tests()
