"""Ego-centric 5-Dimension Heterogeneous Academic Knowledge Graph (v2.9.0) for the CN Frontier Workspace.

Unifies Concept/Topic, Theory, Method, Scholar, Institution, Journal, and Classic Cited References
into a single interactive re-centerable ("换心漫游") knowledge graph powered directly by indexed
SQLite junction tables and TEMP-table slicing for low-RAM e2-micro execution.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .analytics import _base_from, _cache_get, _cache_set, _filters
from .config import (
    CN_CONCEPTS,
    CN_JOURNALS,
    CN_LAYERS,
    CN_LAYER_ORDER,
    CN_METHODS,
    CN_METHOD_LABELS,
    CN_THEORIES,
    CN_THEORY_LABELS,
    CN_TOPICS,
)
from .db import get_cn_frontier_db
from .importer import normalize_journal_name

KG_ENTITY_TYPES: Dict[str, Dict[str, str]] = {
    "concept": {"label": "概念与议题", "short": "概念", "color": "#002147"},
    "theory": {"label": "理论框架", "short": "理论", "color": "#5b3e7a"},
    "method": {"label": "研究方法", "short": "方法", "color": "#0f766e"},
    "author": {"label": "核心学者", "short": "学者", "color": "#b45309"},
    "institution": {"label": "核心机构", "short": "机构", "color": "#1d4ed8"},
    "journal": {"label": "载文期刊", "short": "期刊", "color": "#be123c"},
    "cited_ref": {"label": "知识底座(高被引)", "short": "经典底座", "color": "#475569"},
}

_TOPIC_BY_CODE: Dict[str, Tuple[str, List[str]]] = {c: (n, kws) for c, n, _, kws in CN_TOPICS}
_CONCEPT_BY_CODE: Dict[str, Tuple[str, List[str]]] = {c: (n, kws) for c, n, kws in CN_CONCEPTS}
_CONCEPT_BY_LABEL: Dict[str, Tuple[str, List[str]]] = {n: (c, kws) for c, n, kws in CN_CONCEPTS}
_JOURNAL_BY_NAME: Dict[str, Dict[str, Any]] = {j["name"]: j for j in CN_JOURNALS}

_KW_STOPWORDS = {
    "研究", "对策", "策略", "分析", "思考", "探索", "路径", "实践", "影响", "发展",
    "模式", "体系", "问题", "特征", "机理", "视角", "应用", "创新", "中国", "我国",
    "高校", "现状", "趋势", "比较", "评价", "管理", "建设", "服务", "机制", "治理",
    "优化", "转型", "赋能", "融合", "构建", "设计", "调查", "启示", "案例", "高质量发展",
    "数字化", "智能化", "新时代", "基于", "面向",
}

_NOISE_AUTHORS = {
    "编辑部", "本刊编辑部", "本刊讯", "本刊记者", "本刊特约评论员", "特约评论员",
    "佚名", "匿名", "记者", "特约记者", "编辑", "无", "课题组",
}
_BAD_KW_RE = re.compile(r"[<>={}\[\]|\\]|https?://|&[a-z]+;|\b(?:div|span|br|nbsp|font|style|script)\b", re.I)
_BAD_AUTHOR_RE = re.compile(r"(?:大学|学院|出版社|编辑部|研究院|研究所|图书馆|杂志社|湖北|北京|上海|广东|江苏|浙江|四川|中国)")


def _is_clean_kw(kw: str) -> bool:
    if not kw or len(kw) < 2 or len(kw) > 36 or kw in _KW_STOPWORDS:
        return False
    if _BAD_KW_RE.search(kw):
        return False
    if re.fullmatch(r"[\d\W_]+", kw):
        return False
    return True


def _is_clean_author(name: str) -> bool:
    if not name or len(name) < 2 or len(name) > 24 or name in _NOISE_AUTHORS:
        return False
    if _BAD_KW_RE.search(name):
        return False
    if re.search(r"[\u4e00-\u9fa5]", name) and (len(name) > 6 or _BAD_AUTHOR_RE.search(name)):
        return False
    return True

KG_DEFAULT_SEEDS: List[Dict[str, str]] = [
    {"entity_type": "concept", "entity_value": "AIGC", "label": "AIGC / 生成式AI"},
    {"entity_type": "concept", "entity_value": "融合出版", "label": "融合出版"},
    {"entity_type": "concept", "entity_value": "同行评议", "label": "同行评议"},
    {"entity_type": "concept", "entity_value": "开放获取", "label": "开放获取"},
    {"entity_type": "concept", "entity_value": "主题出版", "label": "主题出版"},
    {"entity_type": "concept", "entity_value": "网络文学", "label": "网络文学"},
    {"entity_type": "concept", "entity_value": "预印本", "label": "预印本"},
    {"entity_type": "concept", "entity_value": "全民阅读", "label": "全民阅读"},
    {"entity_type": "journal", "entity_value": "出版科学", "label": "《出版科学》"},
    {"entity_type": "journal", "entity_value": "科技与出版", "label": "《科技与出版》"},
    {"entity_type": "journal", "entity_value": "编辑学报", "label": "《编辑学报》"},
    {"entity_type": "journal", "entity_value": "国际新闻界", "label": "《国际新闻界》"},
    {"entity_type": "institution", "entity_value": "武汉大学", "label": "武汉大学"},
    {"entity_type": "institution", "entity_value": "南京大学", "label": "南京大学"},
    {"entity_type": "theory", "entity_value": "TH01", "label": "把关理论与编辑把关"},
    {"entity_type": "method", "entity_value": "CM01", "label": "文献计量与知识图谱"},
]


def _norm_kw_key(s: str) -> str:
    return re.sub(r"[\s\-_/·]+", "", (s or "").strip().lower())


def _resolve_center_filter(
    entity_type: str,
    entity_value: str,
) -> Tuple[str, List[Any], Dict[str, Any]]:
    """Build SQL predicate, params, and display metadata for the requested ego center entity."""
    et = (entity_type or "concept").strip().lower()
    val = (entity_value or "").strip()
    if et not in ("concept", "theory", "method", "author", "institution", "journal"):
        et = "concept"
    if not val:
        et = "concept"
        val = "AIGC"

    if et == "theory":
        code = val.upper()
        if code not in CN_THEORY_LABELS:
            # Allow passing Chinese theory label too
            for c, lbl in CN_THEORY_LABELS.items():
                if val == lbl or val in lbl:
                    code = c
                    break
        lbl = CN_THEORY_LABELS.get(code, val)
        return (
            "EXISTS (SELECT 1 FROM cn_work_theories wth WHERE wth.work_id = w.id AND wth.theory_code = ?)",
            [code],
            {
                "id": f"theory:{code}",
                "entity_type": "theory",
                "entity_value": code,
                "label": lbl,
                "subtitle": f"理论框架 · {code}",
                "drill_base": {"theory_code": code},
            },
        )

    if et == "method":
        code = val.upper()
        if code not in CN_METHOD_LABELS:
            for c, lbl in CN_METHOD_LABELS.items():
                if val == lbl or val in lbl:
                    code = c
                    break
        lbl = CN_METHOD_LABELS.get(code, val)
        return (
            "EXISTS (SELECT 1 FROM cn_work_methods wm WHERE wm.work_id = w.id AND wm.method_code = ?)",
            [code],
            {
                "id": f"method:{code}",
                "entity_type": "method",
                "entity_value": code,
                "label": lbl,
                "subtitle": f"研究方法 · {code}",
                "drill_base": {"method_code": code},
            },
        )

    if et == "author":
        return (
            "EXISTS (SELECT 1 FROM cn_work_authors wa WHERE wa.work_id = w.id AND wa.author_name = ?)",
            [val],
            {
                "id": f"author:{val}",
                "entity_type": "author",
                "entity_value": val,
                "label": val,
                "subtitle": "核心学者",
                "drill_base": {"author_name": val},
            },
        )

    if et == "institution":
        return (
            "EXISTS (SELECT 1 FROM cn_work_institutions wi WHERE wi.work_id = w.id AND wi.institution_name = ?)",
            [val],
            {
                "id": f"institution:{val}",
                "entity_type": "institution",
                "entity_value": val,
                "label": val,
                "subtitle": "研究/出版机构",
                "drill_base": {"institution": val},
            },
        )

    if et == "journal":
        jn = normalize_journal_name(val) or val
        jmeta = _JOURNAL_BY_NAME.get(jn) or {}
        lcode = CN_LAYERS.get(jmeta.get("layer") or "", {}).get("code", "")
        tier = jmeta.get("core_tier") or ""
        sub = " · ".join(x for x in ("载文期刊", lcode, tier) if x)
        return (
            "w.journal_name = ?",
            [jn],
            {
                "id": f"journal:{jn}",
                "entity_type": "journal",
                "entity_value": jn,
                "label": f"《{jn}》",
                "raw_label": jn,
                "subtitle": sub,
                "drill_base": {"q": jn},
            },
        )

    # concept: support topic code CT01..CT18, concept code CC01..CC12, or keyword/title match
    uval = val.upper()
    if uval in _TOPIC_BY_CODE:
        tname, _ = _TOPIC_BY_CODE[uval]
        return (
            "EXISTS (SELECT 1 FROM cn_work_topics wt WHERE wt.work_id = w.id AND wt.topic_code = ?)",
            [uval],
            {
                "id": f"concept:{uval}",
                "entity_type": "concept",
                "entity_value": uval,
                "label": tname,
                "subtitle": f"前沿议题 · {uval}",
                "drill_base": {"topic_code": uval},
            },
        )

    if uval in _CONCEPT_BY_CODE or val in _CONCEPT_BY_LABEL:
        ccode, cname, kws = (
            (uval, _CONCEPT_BY_CODE[uval][0], _CONCEPT_BY_CODE[uval][1])
            if uval in _CONCEPT_BY_CODE
            else (_CONCEPT_BY_LABEL[val][0], val, _CONCEPT_BY_LABEL[val][1])
        )
        kw_ph = ",".join("?" for _ in kws)
        like_clauses = " OR ".join("w.title LIKE ?" for _ in kws)
        sql = f"(EXISTS (SELECT 1 FROM cn_work_keywords wk WHERE wk.work_id = w.id AND wk.keyword IN ({kw_ph})) OR {like_clauses})"
        return (
            sql,
            list(kws) + [f"%{k}%" for k in kws],
            {
                "id": f"concept:{cname}",
                "entity_type": "concept",
                "entity_value": cname,
                "label": cname,
                "subtitle": f"本土核心概念 · {ccode}",
                "drill_base": {"q": " ".join(kws[:4])},
            },
        )

    # General keyword / free concept (matches exact keyword OR title substring so 2006-2026 TOC rows participate too)
    if val.upper() == "AIGC":
        terms = ["AIGC", "生成式人工智能", "大模型", "大语言模型", "ChatGPT", "DeepSeek"]
        kw_ph = ",".join("?" for _ in terms)
        like_clauses = " OR ".join("w.title LIKE ?" for _ in terms)
        sql = f"(EXISTS (SELECT 1 FROM cn_work_keywords wk WHERE wk.work_id = w.id AND wk.keyword IN ({kw_ph})) OR {like_clauses})"
        return (
            sql,
            terms + [f"%{t}%" for t in terms],
            {
                "id": "concept:AIGC",
                "entity_type": "concept",
                "entity_value": "AIGC",
                "label": "AIGC / 生成式AI",
                "subtitle": "概念与议题（含大模型/生成式AI同义词簇）",
                "drill_base": {"q": "AIGC 大模型 生成式人工智能"},
            },
        )

    sql = "(EXISTS (SELECT 1 FROM cn_work_keywords wk WHERE wk.work_id = w.id AND wk.keyword = ?) OR w.title LIKE ?)"
    return (
        sql,
        [val, f"%{val}%"],
        {
            "id": f"concept:{val}",
            "entity_type": "concept",
            "entity_value": val,
            "label": val,
            "subtitle": "概念与主题词（关键词 + 题名联合匹配）",
            "drill_base": {"q": val},
        },
    )


def _merge_drill(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in extra.items():
        if v is None or v == "":
            continue
        if k == "q" and out.get("q") and out["q"] != v:
            out["q"] = f"{out['q']} {v}"
            out["q_mode"] = "and"
        else:
            out[k] = v
    return out


def get_cn_kg_ego(
    entity_type: str = "concept",
    entity_value: str = "AIGC",
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    max_per_dim: int = 6,
) -> Dict[str, Any]:
    """Build a 5-dimension ego-centric heterogeneous knowledge graph centered on any CN academic entity."""
    max_k = max(4, min(12, int(max_per_dim or 6)))
    et_norm = (entity_type or "concept").strip().lower()
    ev_norm = (entity_value or "AIGC").strip()

    key = (
        f"kg_ego_v2|{et_norm}|{ev_norm}|{scope_mode}|{from_year}|{to_year}|"
        f"{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{data_mode}|{index_tier}|{max_k}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, base_params = _filters(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        exclude_general=exclude_general,
        exclude_lis=exclude_lis,
        exclude_comm=exclude_comm,
        data_mode=data_mode,
        index_tier=index_tier,
    )
    center_sql, center_params, center_meta = _resolve_center_filter(et_norm, ev_norm)
    # If center is journal, also resolve exact journal_id for clean drill_base
    with get_cn_frontier_db() as conn:
        if center_meta["entity_type"] == "journal":
            jrow = conn.execute("SELECT id FROM cn_journals WHERE name = ?", (center_meta["entity_value"],)).fetchone()
            if jrow:
                center_meta["drill_base"] = {"journal_id": int(jrow["id"])}

        slice_total = int(conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", base_params).fetchone()[0] or 0)

        conn.execute("DROP TABLE IF EXISTS temp._kg_works")
        conn.execute("CREATE TEMP TABLE _kg_works (id INTEGER PRIMARY KEY)")
        try:
            conn.execute(
                f"INSERT INTO temp._kg_works (id) SELECT w.id {_base_from()} WHERE {where} AND ({center_sql})",
                base_params + center_params,
            )

            stats_row = conn.execute(
                """
                SELECT COUNT(*) AS total_works,
                       SUM(CASE WHEN w.references_parsed = 1 THEN 1 ELSE 0 END) AS parsed_cit_works,
                       SUM(w.citations) AS citations_sum,
                       AVG(CASE WHEN w.pub_year > 0 THEN w.pub_year END) AS avg_year
                FROM cn_works w
                JOIN temp._kg_works kw ON kw.id = w.id
                """
            ).fetchone()
            center_works = int((stats_row["total_works"] if stats_row else 0) or 0)
            parsed_cit_works = int((stats_row["parsed_cit_works"] if stats_row else 0) or 0)
            citations_sum = int((stats_row["citations_sum"] if stats_row else 0) or 0)
            avg_year = round(float(stats_row["avg_year"]), 1) if (stats_row and stats_row["avg_year"]) else 0.0

            # Annual trend & layer distribution
            ann_rows = conn.execute(
                """
                SELECT w.pub_year AS year, COUNT(*) AS works
                FROM cn_works w JOIN temp._kg_works kw ON kw.id = w.id
                WHERE w.pub_year > 0
                GROUP BY w.pub_year ORDER BY w.pub_year
                """
            ).fetchall()
            layer_rows = conn.execute(
                """
                SELECT w.layer, COUNT(*) AS works
                FROM cn_works w JOIN temp._kg_works kw ON kw.id = w.id
                GROUP BY w.layer
                """
            ).fetchall()
            layer_map = {r["layer"]: int(r["works"] or 0) for r in layer_rows}

            # 1. Co-occurring concepts (keywords)
            kw_rows = conn.execute(
                """
                SELECT k.keyword, COUNT(*) AS cnt
                FROM cn_work_keywords k
                JOIN temp._kg_works kw ON kw.id = k.work_id
                GROUP BY k.keyword
                ORDER BY cnt DESC LIMIT 60
                """
            ).fetchall()

            # 2. Theories
            th_rows = conn.execute(
                """
                SELECT t.theory_code, COUNT(*) AS cnt
                FROM cn_work_theories t
                JOIN temp._kg_works kw ON kw.id = t.work_id
                GROUP BY t.theory_code
                ORDER BY cnt DESC LIMIT ?
                """,
                (max_k + 2,),
            ).fetchall()

            # 3. Methods
            md_rows = conn.execute(
                """
                SELECT m.method_code, COUNT(*) AS cnt
                FROM cn_work_methods m
                JOIN temp._kg_works kw ON kw.id = m.work_id
                GROUP BY m.method_code
                ORDER BY cnt DESC LIMIT ?
                """,
                (max_k + 2,),
            ).fetchall()

            # 4. Core scholars
            au_rows = conn.execute(
                """
                SELECT a.author_name, COUNT(*) AS cnt
                FROM cn_work_authors a
                JOIN temp._kg_works kw ON kw.id = a.work_id
                GROUP BY a.author_name
                ORDER BY cnt DESC LIMIT ?
                """,
                (max_k + 12,),
            ).fetchall()

            # 5. Core institutions
            in_rows = conn.execute(
                """
                SELECT i.institution_name, MAX(i.province) AS province, MAX(i.inst_type) AS inst_type, COUNT(*) AS cnt
                FROM cn_work_institutions i
                JOIN temp._kg_works kw ON kw.id = i.work_id
                GROUP BY i.institution_name
                ORDER BY cnt DESC LIMIT ?
                """,
                (max_k + 8,),
            ).fetchall()

            # 6. Core journals (or cross-cited partner journals when center itself is a journal!)
            if center_meta["entity_type"] == "journal":
                jn_rows = conn.execute(
                    """
                    SELECT j2.id AS journal_id, partner AS journal_name, COALESCE(j2.layer, '') AS layer, SUM(c) AS cnt
                    FROM (
                        SELECT e.cited_journal_name AS partner, COUNT(*) AS c
                        FROM cn_citation_edges e
                        JOIN temp._kg_works kw ON kw.id = e.citing_work_id
                        WHERE e.cited_layer != '' AND e.cited_journal_name != ?
                        GROUP BY e.cited_journal_name
                        UNION ALL
                        SELECT e.citing_journal_name AS partner, COUNT(*) AS c
                        FROM cn_citation_edges e
                        WHERE e.cited_journal_name = ? AND e.citing_journal_name != ?
                        GROUP BY e.citing_journal_name
                    ) u
                    LEFT JOIN cn_journals j2 ON j2.name = u.partner
                    WHERE u.partner != ''
                    GROUP BY u.partner
                    ORDER BY cnt DESC LIMIT ?
                    """,
                    (center_meta["entity_value"], center_meta["entity_value"], center_meta["entity_value"], max_k),
                ).fetchall()
            else:
                jn_rows = conn.execute(
                    """
                    SELECT w.journal_id, w.journal_name, w.layer, COUNT(*) AS cnt
                    FROM cn_works w
                    JOIN temp._kg_works kw ON kw.id = w.id
                    GROUP BY w.journal_id, w.journal_name, w.layer
                    ORDER BY cnt DESC LIMIT ?
                    """,
                    (max_k + 4,),
                ).fetchall()

            # 7. Knowledge base: top cited works / classic references from cn_citation_edges
            ref_rows = conn.execute(
                """
                SELECT e.cited_norm_title,
                       MAX(e.cited_work_id) AS cited_work_id,
                       MIN(e.cited_title) AS title,
                       MIN(e.cited_authors) AS authors,
                       MIN(e.cited_journal_name) AS journal_name,
                       MAX(e.cited_year) AS cited_year,
                       MIN(e.ref_type) AS ref_type,
                       MIN(e.cited_layer) AS cited_layer,
                       COUNT(DISTINCT e.citing_work_id) AS cites
                FROM cn_citation_edges e
                JOIN temp._kg_works kw ON kw.id = e.citing_work_id
                WHERE e.cited_norm_title != '' AND LENGTH(e.cited_title) >= 4
                GROUP BY e.cited_norm_title
                ORDER BY cites DESC, cited_year DESC
                LIMIT ?
                """,
                (max_k,),
            ).fetchall()

            # Representative works in center slice (both classic high-cited AND recent publication hotspots)
            sample_rows = conn.execute(
                """
                SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.authors_json,
                       w.first_institution, w.citations, w.downloads, w.references_count, w.data_tier
                FROM cn_works w
                JOIN temp._kg_works kw ON kw.id = w.id
                ORDER BY (CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) DESC,
                         w.citations DESC, w.references_count DESC, w.pub_year DESC
                LIMIT 12
                """
            ).fetchall()
            recent_start = max(from_year, to_year - 1)
            recent_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM cn_works w JOIN temp._kg_works kw ON kw.id = w.id WHERE w.pub_year BETWEEN ? AND ?",
                    (recent_start, to_year),
                ).fetchone()[0] or 0
            )
            recent_hot_rows = conn.execute(
                """
                SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.authors_json,
                       w.first_institution, w.citations, w.downloads, w.references_count, w.data_tier
                FROM cn_works w
                JOIN temp._kg_works kw ON kw.id = w.id
                ORDER BY w.pub_year DESC, (CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) DESC,
                         w.downloads DESC, w.references_count DESC, w.id DESC
                LIMIT 12
                """
            ).fetchall()

            # Filter & construct satellite nodes cleanly
            center_id = center_meta["id"]
            center_norm_val = _norm_kw_key(center_meta["entity_value"])
            center_norm_lbl = _norm_kw_key(center_meta["label"])
            drill_base = center_meta["drill_base"]

            nodes: List[Dict[str, Any]] = [
                {
                    "id": center_id,
                    "entity_type": center_meta["entity_type"],
                    "entity_value": center_meta["entity_value"],
                    "label": center_meta["label"],
                    "subtitle": center_meta["subtitle"],
                    "is_center": True,
                    "co_works": center_works,
                    "share": 1.0,
                    "can_recenter": False,
                    "drill_params": drill_base,
                    "meta": {},
                }
            ]
            links: List[Dict[str, Any]] = []
            dim_counts: Dict[str, int] = {k: 0 for k in KG_ENTITY_TYPES}

            # Selected keys for secondary inter-ring cross-links
            sel_concepts: List[str] = []
            sel_theories: List[str] = []
            sel_methods: List[str] = []
            sel_authors: List[str] = []
            sel_insts: List[str] = []
            sel_journals: List[str] = []
            sel_ref_keys: List[Tuple[str, str]] = []  # (node_id, cited_norm_title)

            # A) Concepts
            seen_kw_norm = {center_norm_val, center_norm_lbl}
            for r in kw_rows:
                kw = (r["keyword"] or "").strip()
                nk = _norm_kw_key(kw)
                if not _is_clean_kw(kw) or nk in seen_kw_norm:
                    continue
                seen_kw_norm.add(nk)
                cnt = int(r["cnt"] or 0)
                nid = f"concept:{kw}"
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "concept",
                        "entity_value": kw,
                        "label": kw,
                        "subtitle": "关联概念/高频词",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": _merge_drill(drill_base, {"keyword": kw}),
                        "meta": {},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "共现议题", "edge_kind": "primary"})
                sel_concepts.append(kw)
                dim_counts["concept"] += 1
                if len(sel_concepts) >= max_k:
                    break

            # B) Theories
            for r in th_rows:
                code = r["theory_code"]
                if center_meta["entity_type"] == "theory" and code == center_meta["entity_value"]:
                    continue
                lbl = CN_THEORY_LABELS.get(code, code)
                cnt = int(r["cnt"] or 0)
                nid = f"theory:{code}"
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "theory",
                        "entity_value": code,
                        "label": lbl,
                        "subtitle": f"理论框架 · {code}",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": _merge_drill(drill_base, {"theory_code": code}),
                        "meta": {"code": code},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "理论支撑", "edge_kind": "primary"})
                sel_theories.append(code)
                dim_counts["theory"] += 1
                if len(sel_theories) >= max(4, max_k - 1):
                    break

            # C) Methods
            for r in md_rows:
                code = r["method_code"]
                if center_meta["entity_type"] == "method" and code == center_meta["entity_value"]:
                    continue
                lbl = CN_METHOD_LABELS.get(code, code)
                cnt = int(r["cnt"] or 0)
                nid = f"method:{code}"
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "method",
                        "entity_value": code,
                        "label": lbl,
                        "subtitle": f"研究方法 · {code}",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": _merge_drill(drill_base, {"method_code": code}),
                        "meta": {"code": code},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "采用方法", "edge_kind": "primary"})
                sel_methods.append(code)
                dim_counts["method"] += 1
                if len(sel_methods) >= max(4, max_k - 1):
                    break

            # D) Scholars
            for r in au_rows:
                aname = (r["author_name"] or "").strip()
                if not _is_clean_author(aname):
                    continue
                if center_meta["entity_type"] == "author" and aname == center_meta["entity_value"]:
                    continue
                cnt = int(r["cnt"] or 0)
                nid = f"author:{aname}"
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "author",
                        "entity_value": aname,
                        "label": aname,
                        "subtitle": "高产/核心学者",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": _merge_drill(drill_base, {"author_name": aname}),
                        "meta": {},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "核心学者", "edge_kind": "primary"})
                sel_authors.append(aname)
                dim_counts["author"] += 1
                if len(sel_authors) >= max_k:
                    break

            # E) Institutions
            for r in in_rows:
                iname = (r["institution_name"] or "").strip()
                if not iname or len(iname) < 2:
                    continue
                if center_meta["entity_type"] == "institution" and iname == center_meta["entity_value"]:
                    continue
                cnt = int(r["cnt"] or 0)
                nid = f"institution:{iname}"
                prov = r["province"] or ""
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "institution",
                        "entity_value": iname,
                        "label": iname,
                        "subtitle": f"核心机构{(' · ' + prov) if prov else ''}",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": _merge_drill(drill_base, {"institution": iname}),
                        "meta": {"province": prov, "inst_type": r["inst_type"] or "other"},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "产出机构", "edge_kind": "primary"})
                sel_insts.append(iname)
                dim_counts["institution"] += 1
                if len(sel_insts) >= max_k:
                    break

            # F) Journals
            is_j_center = center_meta["entity_type"] == "journal"
            for r in jn_rows:
                jname = (r["journal_name"] or "").strip()
                if not jname:
                    continue
                if is_j_center and jname == center_meta["entity_value"]:
                    continue
                cnt = int(r["cnt"] or 0)
                nid = f"journal:{jname}"
                lcode = CN_LAYERS.get(r["layer"] or "", {}).get("code", "")
                jid_val = int(r["journal_id"]) if r["journal_id"] else None
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "journal",
                        "entity_value": jname,
                        "label": f"《{jname}》",
                        "subtitle": f"{'高频互引刊' if is_j_center else '载文期刊'} · {lcode}",
                        "is_center": False,
                        "co_works": cnt,
                        "share": round(cnt / max(center_works, 1), 4),
                        "can_recenter": True,
                        "drill_params": ({"journal_id": jid_val} if is_j_center and jid_val else _merge_drill(drill_base, {"journal_id": jid_val} if jid_val else {"q": jname})),
                        "meta": {"layer": r["layer"], "layer_code": lcode, "journal_id": jid_val},
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cnt, "relation": "高频互引期刊" if is_j_center else "载文渠道", "edge_kind": "primary"})
                sel_journals.append(jname)
                dim_counts["journal"] += 1
                if len(sel_journals) >= max_k:
                    break

            # G) Classic Cited References (Knowledge Base)
            for idx, r in enumerate(ref_rows, 1):
                cites = int(r["cites"] or 0)
                if cites < 1:
                    continue
                nt = r["cited_norm_title"]
                title = (r["title"] or "").strip()
                short_title = title if len(title) <= 22 else (title[:21] + "…")
                nid = f"cited_ref:{idx}:{nt[:20]}"
                yr = int(r["cited_year"] or 0)
                r_j = (r["journal_name"] or "").strip()
                r_type = r["ref_type"] or "journal"
                sub_parts = ["专著" if r_type == "book" else "高被引文献"]
                if r_j:
                    sub_parts.append(r_j)
                if yr:
                    sub_parts.append(str(yr))
                nodes.append(
                    {
                        "id": nid,
                        "entity_type": "cited_ref",
                        "entity_value": title,
                        "label": short_title,
                        "subtitle": " · ".join(sub_parts),
                        "is_center": False,
                        "co_works": cites,
                        "share": round(cites / max(parsed_cit_works, 1), 4) if parsed_cit_works else 0.0,
                        "can_recenter": False,
                        "drill_params": {"q": title[:40]},
                        "meta": {
                            "full_title": title,
                            "authors": r["authors"] or "",
                            "journal_name": r_j,
                            "year": yr,
                            "ref_type": r_type,
                            "cited_work_id": r["cited_work_id"],
                        },
                    }
                )
                links.append({"source": center_id, "target": nid, "weight": cites, "relation": "知识底座引用", "edge_kind": "primary"})
                sel_ref_keys.append((nid, nt))
                dim_counts["cited_ref"] += 1

            # Secondary inter-ring heterogeneous cross-links (strictly among displayed satellite nodes)
            cross_links: List[Dict[str, Any]] = []
            seen_cross: set[Tuple[str, str]] = set()

            def _add_cross(src: str, dst: str, weight: int, rel: str) -> None:
                if src == dst or (src, dst) in seen_cross or (dst, src) in seen_cross:
                    return
                seen_cross.add((src, dst))
                cross_links.append({"source": src, "target": dst, "weight": weight, "relation": rel, "edge_kind": "cross"})

            if sel_authors and sel_insts:
                ph_a = ",".join("?" for _ in sel_authors)
                ph_i = ",".join("?" for _ in sel_insts)
                ai_rows = conn.execute(
                    f"""
                    SELECT a.author_name, i.institution_name, COUNT(DISTINCT a.work_id) AS cnt
                    FROM cn_work_authors a
                    JOIN temp._kg_works kw ON kw.id = a.work_id
                    JOIN cn_work_institutions i ON i.work_id = a.work_id
                    WHERE a.author_name IN ({ph_a}) AND i.institution_name IN ({ph_i})
                    GROUP BY a.author_name, i.institution_name
                    ORDER BY cnt DESC
                    """,
                    sel_authors + sel_insts,
                ).fetchall()
                per_a: Counter = Counter()
                for r in ai_rows:
                    if per_a[r["author_name"]] < 2:
                        _add_cross(f"author:{r['author_name']}", f"institution:{r['institution_name']}", int(r["cnt"]), "隶属/署名机构")
                        per_a[r["author_name"]] += 1

            if sel_authors and sel_journals:
                ph_a = ",".join("?" for _ in sel_authors)
                ph_j = ",".join("?" for _ in sel_journals)
                aj_rows = conn.execute(
                    f"""
                    SELECT a.author_name, w.journal_name, COUNT(DISTINCT a.work_id) AS cnt
                    FROM cn_work_authors a
                    JOIN temp._kg_works kw ON kw.id = a.work_id
                    JOIN cn_works w ON w.id = a.work_id
                    WHERE a.author_name IN ({ph_a}) AND w.journal_name IN ({ph_j})
                    GROUP BY a.author_name, w.journal_name
                    ORDER BY cnt DESC
                    """,
                    sel_authors + sel_journals,
                ).fetchall()
                per_aj: Counter = Counter()
                for r in aj_rows:
                    if per_aj[r["author_name"]] < 1:
                        _add_cross(f"author:{r['author_name']}", f"journal:{r['journal_name']}", int(r["cnt"]), "发表于")
                        per_aj[r["author_name"]] += 1

            if sel_concepts and sel_methods:
                ph_c = ",".join("?" for _ in sel_concepts)
                ph_m = ",".join("?" for _ in sel_methods)
                cm_rows = conn.execute(
                    f"""
                    SELECT k.keyword, m.method_code, COUNT(DISTINCT k.work_id) AS cnt
                    FROM cn_work_keywords k
                    JOIN temp._kg_works kw ON kw.id = k.work_id
                    JOIN cn_work_methods m ON m.work_id = k.work_id
                    WHERE k.keyword IN ({ph_c}) AND m.method_code IN ({ph_m})
                    GROUP BY k.keyword, m.method_code
                    ORDER BY cnt DESC LIMIT 10
                    """,
                    sel_concepts + sel_methods,
                ).fetchall()
                for r in cm_rows:
                    if int(r["cnt"]) >= 2 or center_works < 30:
                        _add_cross(f"concept:{r['keyword']}", f"method:{r['method_code']}", int(r["cnt"]), "常用方法")

            if sel_concepts and sel_theories:
                ph_c = ",".join("?" for _ in sel_concepts)
                ph_t = ",".join("?" for _ in sel_theories)
                ct_rows = conn.execute(
                    f"""
                    SELECT k.keyword, t.theory_code, COUNT(DISTINCT k.work_id) AS cnt
                    FROM cn_work_keywords k
                    JOIN temp._kg_works kw ON kw.id = k.work_id
                    JOIN cn_work_theories t ON t.work_id = k.work_id
                    WHERE k.keyword IN ({ph_c}) AND t.theory_code IN ({ph_t})
                    GROUP BY k.keyword, t.theory_code
                    ORDER BY cnt DESC LIMIT 8
                    """,
                    sel_concepts + sel_theories,
                ).fetchall()
                for r in ct_rows:
                    if int(r["cnt"]) >= 2 or center_works < 30:
                        _add_cross(f"concept:{r['keyword']}", f"theory:{r['theory_code']}", int(r["cnt"]), "理论关联")

            if sel_journals and sel_ref_keys:
                ph_j = ",".join("?" for _ in sel_journals)
                nt_to_nid = {nt: nid for nid, nt in sel_ref_keys}
                nt_list = list(nt_to_nid.keys())
                ph_r = ",".join("?" for _ in nt_list)
                jr_rows = conn.execute(
                    f"""
                    SELECT e.citing_journal_name, e.cited_norm_title, COUNT(DISTINCT e.citing_work_id) AS cnt
                    FROM cn_citation_edges e
                    JOIN temp._kg_works kw ON kw.id = e.citing_work_id
                    WHERE e.citing_journal_name IN ({ph_j}) AND e.cited_norm_title IN ({ph_r})
                    GROUP BY e.citing_journal_name, e.cited_norm_title
                    ORDER BY cnt DESC LIMIT 10
                    """,
                    sel_journals + nt_list,
                ).fetchall()
                for r in jr_rows:
                    target_nid = nt_to_nid.get(r["cited_norm_title"])
                    if target_nid:
                        _add_cross(f"journal:{r['citing_journal_name']}", target_nid, int(r["cnt"]), "引用底座")

            links.extend(cross_links[:42])
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kg_works")

    def _fmt_sample(rows: Sequence[Any]) -> List[Dict[str, Any]]:
        return [
            {
                "id": int(r["id"]),
                "title": r["title"],
                "journal_name": r["journal_name"],
                "layer": r["layer"],
                "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", ""),
                "pub_year": int(r["pub_year"] or 0),
                "authors": json.loads(r["authors_json"] or "[]")[:4],
                "first_institution": r["first_institution"] or "",
                "citations": int(r["citations"] or 0),
                "downloads": int(r["downloads"] or 0),
                "references_count": int(r["references_count"] or 0),
            }
            for r in rows
        ]

    sample_works = _fmt_sample(sample_rows)
    recent_hot_works = _fmt_sample(recent_hot_rows)

    payload = {
        "center": {
            "id": center_meta["id"],
            "entity_type": center_meta["entity_type"],
            "entity_value": center_meta["entity_value"],
            "label": center_meta["label"],
            "subtitle": center_meta["subtitle"],
            "total_works": center_works,
            "recent_works": recent_cnt,
            "recent_start": recent_start,
            "slice_total": slice_total,
            "share_of_slice": round(center_works / max(slice_total, 1), 4),
            "parsed_citation_works": parsed_cit_works,
            "citations_sum": citations_sum,
            "avg_year": avg_year,
            "drill_params": center_meta["drill_base"],
        },
        "categories": KG_ENTITY_TYPES,
        "dimensions": dim_counts,
        "nodes": nodes,
        "links": links,
        "cross_links_count": sum(1 for l in links if l.get("edge_kind") == "cross"),
        "annual_trend": [{"year": int(r["year"]), "works": int(r["works"] or 0)} for r in ann_rows],
        "layer_breakdown": [
            {
                "layer": lc,
                "code": CN_LAYERS[lc]["code"],
                "label": CN_LAYERS[lc]["short"],
                "color": CN_LAYERS[lc]["color"],
                "works": layer_map.get(lc, 0),
                "share": round(layer_map.get(lc, 0) / max(center_works, 1), 4),
            }
            for lc in CN_LAYER_ORDER
        ],
        "sample_works": sample_works,
        "recent_hot_works": recent_hot_works,
        "hot_seeds": KG_DEFAULT_SEEDS,
    }
    _cache_set(key, payload)
    return payload


def suggest_cn_kg_entities(
    q: str = "",
    entity_type: str = "",
    limit: int = 16,
) -> Dict[str, Any]:
    """Fast categorized autocomplete suggestions across concepts, journals, scholars, institutions, theories & methods."""
    q_clean = (q or "").strip()
    et = (entity_type or "").strip().lower()
    lim = max(4, min(30, int(limit or 16)))

    if not q_clean:
        items = [s for s in KG_DEFAULT_SEEDS if not et or s["entity_type"] == et]
        return {"query": "", "items": items[:lim]}

    low = q_clean.lower()
    results: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str]] = set()

    def _add(etype: str, val: str, lbl: str, cnt: int = 0) -> None:
        k = (etype, val)
        if k in seen:
            return
        seen.add(k)
        results.append(
            {
                "entity_type": etype,
                "entity_value": val,
                "label": lbl,
                "type_label": KG_ENTITY_TYPES.get(etype, {}).get("short", etype),
                "color": KG_ENTITY_TYPES.get(etype, {}).get("color", "#475569"),
                "count": cnt,
            }
        )

    # 1. Instant in-memory matches: journals, topics, concepts, theories, methods
    if not et or et == "journal":
        for j in CN_JOURNALS:
            if low in j["name"].lower():
                _add("journal", j["name"], f"《{j['name']}》", 0)
    if not et or et == "concept":
        for code, cname, kws in CN_CONCEPTS:
            if low in cname.lower() or any(low in k.lower() for k in kws):
                _add("concept", cname, cname, 0)
        for code, tname, _, kws in CN_TOPICS:
            if low in tname.lower() or low == code.lower():
                _add("concept", code, tname, 0)
    if not et or et == "theory":
        for code, lbl, kws in CN_THEORIES:
            if low in lbl.lower() or low == code.lower() or any(low in k.lower() for k in kws):
                _add("theory", code, lbl, 0)
    if not et or et == "method":
        for code, lbl, kws in CN_METHODS:
            if low in lbl.lower() or low == code.lower() or any(low in k.lower() for k in kws):
                _add("method", code, lbl, 0)

    # 2. Fast indexed DB prefix/substring matches on keywords, scholars, institutions
    like_pat = f"%{q_clean}%"
    prefix_pat = f"{q_clean}%"
    with get_cn_frontier_db() as conn:
        if not et or et == "concept":
            rows = conn.execute(
                """
                SELECT keyword, COUNT(*) AS cnt
                FROM cn_work_keywords
                WHERE keyword LIKE ?
                GROUP BY keyword
                ORDER BY (CASE WHEN keyword LIKE ? THEN 0 ELSE 1 END), cnt DESC
                LIMIT 8
                """,
                (like_pat, prefix_pat),
            ).fetchall()
            for r in rows:
                if _is_clean_kw(r["keyword"] or ""):
                    _add("concept", r["keyword"], r["keyword"], int(r["cnt"] or 0))
        if not et or et == "author":
            rows = conn.execute(
                """
                SELECT author_name, COUNT(*) AS cnt
                FROM cn_work_authors
                WHERE author_name LIKE ?
                GROUP BY author_name
                ORDER BY (CASE WHEN author_name LIKE ? THEN 0 ELSE 1 END), cnt DESC
                LIMIT 10
                """,
                (like_pat, prefix_pat),
            ).fetchall()
            for r in rows:
                if _is_clean_author(r["author_name"] or ""):
                    _add("author", r["author_name"], r["author_name"], int(r["cnt"] or 0))
        if not et or et == "institution":
            rows = conn.execute(
                """
                SELECT institution_name, COUNT(*) AS cnt
                FROM cn_work_institutions
                WHERE institution_name LIKE ?
                GROUP BY institution_name
                ORDER BY (CASE WHEN institution_name LIKE ? THEN 0 ELSE 1 END), cnt DESC
                LIMIT 10
                """,
                (like_pat, prefix_pat),
            ).fetchall()
            for r in rows:
                _add("institution", r["institution_name"], r["institution_name"], int(r["cnt"] or 0))

    # Rank exact & prefix matches + higher corpus frequency first (and prefer canonical institutions/journals over noisy keywords)
    type_prio = {"journal": 0, "institution": 1, "theory": 1, "method": 1, "author": 2, "concept": 2}
    results.sort(
        key=lambda x: (
            0 if x["entity_value"].lower() == low or x["label"].strip("《》").lower() == low else (1 if x["entity_value"].lower().startswith(low) else 2),
            -int(x["count"] or 0),
            type_prio.get(x["entity_type"], 3),
        )
    )

    # Also allow searching arbitrary concept text directly even if not in keywords table
    if (not et or et == "concept") and ("concept", q_clean) not in seen and len(q_clean) >= 2:
        _add("concept", q_clean, f"{q_clean}（按概念/题名探索）", 0)

    return {"query": q_clean, "items": results[:lim]}
