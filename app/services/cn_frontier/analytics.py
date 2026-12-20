"""Read-model analytics for the Chinese Domestic Publishing Studies Disciplinary Positioning & Cross-Disciplinary Platform."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import (
    CN_ARTICLE_TYPES,
    CN_ARTICLE_TYPE_LABELS,
    CN_CONCEPTS,
    CN_DATA_MODES,
    CN_DISCIPLINES,
    CN_DISCIPLINE_LABELS,
    CN_DOMAINS,
    CN_DOMAIN_LABELS,
    CN_FUNDED_CODES,
    CN_FUND_LEVELS,
    CN_INDEX_TIERS,
    CN_INDEX_TIER_LABELS,
    CN_JOURNALS,
    CN_LAYERS,
    CN_LAYER_ORDER,
    CN_METHODS,
    CN_METHOD_LABELS,
    CN_ORIENTATIONS,
    CN_ORIENTATION_LABELS,
    CN_RELEVANCE_LEVELS,
    CN_RESEARCH_OBJECTS,
    CN_RESEARCH_OBJECT_LABELS,
    CN_SCOPE_MODES,
    CN_THEORIES,
    CN_THEORY_LABELS,
    CN_TOPICS,
    COMM_EXTENDED_JOURNALS,
    HYBRID_FILTER_JOURNALS,
    INST_TYPE_RULES,
    SINO_FOREIGN_COMPARE_BUCKETS,
    canonical_institution,
    classify_index_tier,
)
from .db import get_cn_frontier_db

CACHE_NS = "cn_v212:"

_EFFECTIVE_SCOPE_SQL = """
CASE
    WHEN w.human_final_scope IS NOT NULL AND w.human_final_scope != '' THEN w.human_final_scope
    ELSE w.scope_class
END
"""

_FUNDED_SQL = "w.fund_level IN ('nssfc', 'nsfc', 'moe', 'provincial', 'other_fund')"
_FUND_CHECKED_SQL = "w.fund_level != 'unknown'"

_INST_TYPE_LABELS = {code: label for code, label, _ in INST_TYPE_RULES}
_INST_TYPE_LABELS["other"] = "其他/未详"

_JOURNAL_META_BY_NAME = {j["name"]: j for j in CN_JOURNALS}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    with get_cn_frontier_db() as conn:
        row = conn.execute("SELECT payload_json FROM cn_analysis_cache WHERE cache_key = ?", (CACHE_NS + key,)).fetchone()
    return json.loads(row[0]) if row else None


def _cache_set(key: str, payload: Dict[str, Any]) -> None:
    with get_cn_frontier_db() as conn:
        conn.execute(
            "INSERT INTO cn_analysis_cache (cache_key, payload_json, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET payload_json = excluded.payload_json, created_at = excluded.created_at",
            (CACHE_NS + key, json.dumps(payload, ensure_ascii=False), _now()),
        )


def clear_cn_analysis_cache() -> None:
    with get_cn_frontier_db() as conn:
        conn.execute("DELETE FROM cn_analysis_cache")


def _annualized_growth(recent_cnt: int, recent_yrs: int, base_cnt: int, base_yrs: int) -> float:
    r_rate = recent_cnt / max(recent_yrs, 1)
    b_rate = base_cnt / max(base_yrs, 1)
    if b_rate <= 0:
        return 1.0 if r_rate > 0 else 0.0
    return round((r_rate - b_rate) / b_rate, 4)


def _window_splits(from_year: int, to_year: int) -> Tuple[int, int, int, int]:
    span = max(1, to_year - from_year + 1)
    recent_yrs = min(2, span)
    recent_start = to_year - recent_yrs + 1
    earlier_end = recent_start - 1
    if earlier_end < from_year:
        return recent_start, recent_yrs, from_year, 0
    base_yrs = min(3, earlier_end - from_year + 1)
    base_start = earlier_end - base_yrs + 1
    return recent_start, recent_yrs, base_start, base_yrs


_CORE_TIER_EXPR = "COALESCE(NULLIF(j.core_tier, ''), w.core_tier, '')"


def _index_tier_sql(index_tier: str) -> str:
    if index_tier == "cssci":
        return f"({_CORE_TIER_EXPR} LIKE '%CSSCI%' AND {_CORE_TIER_EXPR} NOT LIKE '%CSSCI扩%' AND {_CORE_TIER_EXPR} NOT LIKE '%非当前CSSCI%')"
    if index_tier == "pkucore":
        return f"({_CORE_TIER_EXPR} LIKE '%北核%')"
    if index_tier == "pkucore_only":
        return f"(({_CORE_TIER_EXPR} LIKE '%北核%' OR {_CORE_TIER_EXPR} LIKE '%CSSCI扩%') AND NOT ({_CORE_TIER_EXPR} LIKE '%CSSCI%' AND {_CORE_TIER_EXPR} NOT LIKE '%CSSCI扩%' AND {_CORE_TIER_EXPR} NOT LIKE '%非当前CSSCI%'))"
    if index_tier == "general":
        return f"(({_CORE_TIER_EXPR} NOT LIKE '%CSSCI%' OR {_CORE_TIER_EXPR} LIKE '%非当前CSSCI%') AND {_CORE_TIER_EXPR} NOT LIKE '%北核%')"
    return ""


def _filters(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    layers: Optional[Sequence[str]] = None,
    journal_group: str = "",
    index_tier: str = "",
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    pub_relevance: str = "",
    article_type: str = "",
    research_object: str = "",
    research_orientation: str = "",
    discipline_code: str = "",
    theory_code: str = "",
    domain_code: str = "",
    topic_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    province: str = "",
    inst_type: str = "",
    journal_id: Optional[int] = None,
    institution: str = "",
    author_name: str = "",
    keyword: str = "",
    q: str = "",
    q_mode: str = "or",
    exact_year: Optional[int] = None,
    data_mode: str = "all",
    center_type: str = "",
    center_value: str = "",
    hot_concept: str = "",
    tracked_concept: str = "",
    affiliation_type: str = "",
) -> Tuple[str, List[Any]]:
    clauses = ["(j.id IS NULL OR j.enabled = 1)"]
    params: List[Any] = []
    if data_mode == "full_meta":
        clauses.append("w.data_tier = 'full_meta'")
    elif data_mode == "toc_catalog":
        clauses.append("w.data_tier = 'toc_catalog'")
    if center_type and center_value:
        # Use the same predicate as the graph, including synonyms and exact keywords.
        from .kg import _resolve_center_filter
        sql, values, _ = _resolve_center_filter(center_type, center_value)
        clauses.append(f"({sql})")
        params.extend(values)
    if tracked_concept:
        words = next((kws for code, _, kws in CN_CONCEPTS if code == tracked_concept), ())
        text = "lower(w.title || ' ' || w.keywords_json || ' ' || COALESCE(w.abstract, ''))"
        clauses.append("(" + (" OR ".join(f"instr({text}, ?) > 0" for _ in words) or "0") + ")")
        params.extend(word.lower() for word in words)
    if hot_concept:
        words = next((kws for code, _, kws in CN_CONCEPTS if code == hot_concept), ())
        clauses.append("(" + (" OR ".join("instr(w.title || ' ' || w.keywords_json, ?) > 0" for _ in words) or "0") + ")")
        params.extend(words)
    clauses.append("w.pub_year BETWEEN ? AND ?")
    params.extend([from_year, to_year])
    if exact_year is not None:
        clauses.append("w.pub_year = ?")
        params.append(int(exact_year))

    if scope_mode == "core_only":
        clauses.append("w.layer = 'cn_l1_core'")
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    elif scope_mode == "publishing_only":
        clauses.append("w.layer IN ('cn_l1_core', 'cn_l2_general')")
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    elif scope_mode == "publishing_direct":
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
        clauses.append("w.pub_relevance = 'direct'")
    elif scope_mode == "filtered":
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    elif scope_mode == "comm_reference":
        comm_list = sorted(COMM_EXTENDED_JOURNALS)
        clauses.append(f"(w.layer = 'cn_l4_comm' OR w.journal_name IN ({','.join('?' for _ in comm_list)}))")
        params.extend(comm_list)
        clauses.append("w.pub_relevance != 'noise'")
    elif scope_mode == "reference":
        clauses.append("w.pub_relevance != 'noise'")
    # all_raw: includes everything including noise

    if layers:
        valid = [l for l in layers if l in CN_LAYERS]
        if valid:
            clauses.append(f"w.layer IN ({','.join('?' for _ in valid)})")
            params.extend(valid)

    if journal_group == "comm_ext19":
        comm_list = sorted(COMM_EXTENDED_JOURNALS)
        clauses.append(f"(w.layer = 'cn_l4_comm' OR w.journal_name IN ({','.join('?' for _ in comm_list)}))")
        params.extend(comm_list)
    elif journal_group in CN_LAYERS:
        clauses.append("w.layer = ?")
        params.append(journal_group)

    idx_sql = _index_tier_sql(index_tier)
    if idx_sql:
        clauses.append(idx_sql)

    if exclude_general:
        clauses.append("w.layer != 'cn_l2_general'")
    if exclude_lis:
        clauses.append("w.layer != 'cn_l3_lis'")
    if exclude_comm:
        clauses.append("w.layer != 'cn_l4_comm'")

    if pub_relevance == "excluded":
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) != 'core_publishing'")
    elif pub_relevance in CN_RELEVANCE_LEVELS:
        clauses.append("w.pub_relevance = ?")
        params.append(pub_relevance)

    if article_type:
        clauses.append("w.article_type = ?")
        params.append(article_type)
    if research_object:
        clauses.append("w.research_object = ?")
        params.append(research_object)
    if research_orientation:
        clauses.append("w.research_orientation = ?")
        params.append(research_orientation)
    if discipline_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_disciplines wdi WHERE wdi.work_id = w.id AND wdi.discipline_code = ?)")
        params.append(discipline_code)
    if theory_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_theories wth WHERE wth.work_id = w.id AND wth.theory_code = ?)")
        params.append(theory_code)
    if domain_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_domains wd WHERE wd.work_id = w.id AND wd.domain_code = ?)")
        params.append(domain_code)
    if topic_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_topics wt WHERE wt.work_id = w.id AND wt.topic_code = ?)")
        params.append(topic_code)
    if method_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_methods wm WHERE wm.work_id = w.id AND wm.method_code = ?)")
        params.append(method_code)
    if fund_level == "funded":
        clauses.append(_FUNDED_SQL)
    elif fund_level == "no_fund":
        clauses.append("w.fund_level IN ('unfunded', 'unknown')")
    elif fund_level:
        clauses.append("w.fund_level = ?")
        params.append(fund_level)
    if province:
        # The province chart counts first affiliations, not every co-author.
        clauses.append("w.province = ?")
        params.append(province)
    if inst_type:
        clauses.append("w.inst_type = ?")
        params.append(inst_type)
    if journal_id is not None:
        clauses.append("w.journal_id = ?")
        params.append(int(journal_id))
    if institution:
        type_clause = " AND wi.inst_type = ?" if affiliation_type else ""
        clauses.append(f"w.id IN (SELECT wi.work_id FROM cn_work_institutions wi WHERE cn_inst(wi.institution_name) = ?{type_clause})")
        params.append(canonical_institution(institution))
        if affiliation_type:
            params.append(affiliation_type)
    if author_name:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_authors wa WHERE wa.work_id = w.id AND wa.author_name = ?)")
        params.append(author_name)
    if keyword:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_keywords wk WHERE wk.work_id = w.id AND wk.keyword = ?)")
        params.append(keyword)
    if q and q.strip():
        terms = [t for t in re.split(r"[\s,;；，]+", q.strip()) if t][:8]
        if terms:
            term_sqls = []
            for t in terms:
                like = f"%{t}%"
                term_sqls.append("(w.title LIKE ? OR w.abstract LIKE ? OR w.keywords_json LIKE ? OR w.authors_json LIKE ? OR w.journal_name LIKE ? OR w.column_name LIKE ? OR w.doi LIKE ?)")
                params.extend([like, like, like, like, like, like, like])
            joiner = " AND " if q_mode == "and" else " OR "
            clauses.append(f"({joiner.join(term_sqls)})")

    return " AND ".join(clauses), params


def _base_from() -> str:
    return "FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id"


def _compute_metadata_coverage(conn, where: str, params: List[Any]) -> Dict[str, Any]:
    row = conn.execute(
        f"""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) AS full_meta_count,
               SUM(CASE WHEN w.data_tier = 'toc_catalog' THEN 1 ELSE 0 END) AS toc_catalog_count,
               SUM(CASE WHEN w.first_institution != '' THEN 1 ELSE 0 END) AS inst_covered,
               SUM(CASE WHEN w.province != '' THEN 1 ELSE 0 END) AS province_covered,
               SUM(CASE WHEN length(w.abstract) >= 15 THEN 1 ELSE 0 END) AS abstract_covered,
               SUM(CASE WHEN w.keywords_json != '[]' AND w.keywords_json != '' THEN 1 ELSE 0 END) AS keyword_covered,
               SUM(CASE WHEN w.data_tier = 'full_meta' AND w.first_institution != '' THEN 1 ELSE 0 END) AS fm_inst_covered,
               SUM(CASE WHEN w.data_tier = 'full_meta' AND length(w.abstract) >= 15 THEN 1 ELSE 0 END) AS fm_abstract_covered,
               SUM(CASE WHEN w.data_tier = 'full_meta' AND w.keywords_json != '[]' AND w.keywords_json != '' THEN 1 ELSE 0 END) AS fm_keyword_covered,
               SUM(CASE WHEN w.citations > 0 THEN 1 ELSE 0 END) AS citation_nonzero,
               SUM(CASE WHEN w.downloads > 0 THEN 1 ELSE 0 END) AS download_nonzero,
               SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS fund_covered,
               SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_identifiable,
               SUM(CASE WHEN w.fund_level = 'unknown' THEN 1 ELSE 0 END) AS fund_unknown,
               SUM(CASE WHEN w.fund_level = 'unknown' AND (w.data_tier = 'toc_catalog' OR length(w.abstract) < 15) THEN 1 ELSE 0 END) AS fund_unknown_no_abs,
               COUNT(DISTINCT CASE WHEN w.pub_year BETWEEN 2024 AND 2026 THEN w.journal_name END) AS recent_2024_2026_journals
        {_base_from()}
        WHERE {where}
        """,
        params,
    ).fetchone()
    tot = int(row["total"] or 0)
    fm_tot = int(row["full_meta_count"] or 0)
    toc_tot = int(row["toc_catalog_count"] or 0)
    m_cov = int(
        conn.execute(
            f"SELECT COUNT(DISTINCT w.id) {_base_from()} JOIN cn_work_methods wm ON wm.work_id = w.id WHERE {where}",
            params,
        ).fetchone()[0]
    )
    th_cov = int(
        conn.execute(
            f"SELECT COUNT(DISTINCT w.id) {_base_from()} JOIN cn_work_theories wth ON wth.work_id = w.id WHERE {where}",
            params,
        ).fetchone()[0]
    )

    def _r(n: int, d: int = tot) -> float:
        return round(int(n or 0) / d, 4) if d else 0.0

    fund_cov = int(row["fund_covered"] or 0)
    fund_id = int(row["fund_identifiable"] or 0)
    fund_unk = int(row["fund_unknown"] or 0)
    fund_unk_no_abs = int(row["fund_unknown_no_abs"] or 0)

    return {
        "total": tot,
        "full_meta_count": fm_tot,
        "toc_catalog_count": toc_tot,
        "inst_covered": int(row["inst_covered"] or 0),
        "inst_rate": _r(row["inst_covered"]),
        "province_covered": int(row["province_covered"] or 0),
        "province_rate": _r(row["province_covered"]),
        "abstract_covered": int(row["abstract_covered"] or 0),
        "abstract_rate": _r(row["abstract_covered"]),
        "keyword_covered": int(row["keyword_covered"] or 0),
        "keyword_rate": _r(row["keyword_covered"]),
        "full_meta_inst_rate": _r(row["fm_inst_covered"], fm_tot),
        "full_meta_abstract_rate": _r(row["fm_abstract_covered"], fm_tot),
        "full_meta_keyword_rate": _r(row["fm_keyword_covered"], fm_tot),
        "citation_nonzero": int(row["citation_nonzero"] or 0),
        "citation_rate": _r(row["citation_nonzero"]),
        "download_nonzero": int(row["download_nonzero"] or 0),
        "download_rate": _r(row["download_nonzero"]),
        "fund_covered": fund_cov,
        "fund_identifiable": fund_id,
        "fund_unknown": fund_unk,
        "fund_unknown_no_abs": fund_unk_no_abs,
        "fund_unknown_ext": max(fund_unk - fund_unk_no_abs, 0),
        "fund_rate": _r(fund_cov, fund_id) if fund_id else 0.0,
        "fund_raw_rate": _r(fund_cov),
        "method_covered": m_cov,
        "method_rate": _r(m_cov),
        "theory_covered": th_cov,
        "theory_rate": _r(th_cov),
        "recent_2024_2026_journals": int(row["recent_2024_2026_journals"] or 0),
    }


def _build_diagnostics(
    total_works: int,
    cov: Dict[str, Any],
    objects: List[Dict[str, Any]],
    article_types: List[Dict[str, Any]],
    layer_purity: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build concise, dual-layer-aware disciplinary positioning diagnostics (4 crisp signals)."""
    spec_objs = [x for x in objects if x["code"] not in ("general_pub", "other_comm")]
    spec_obj_tot = max(sum(x["works"] for x in spec_objs), 1)
    obj_map = {x["code"]: x["works"] for x in spec_objs}
    journal_share = obj_map.get("journal", 0) / spec_obj_tot
    book_share = obj_map.get("book", 0) / spec_obj_tot

    typed_ats = [x for x in article_types if x["code"] != "toc_pending"]
    typed_tot = max(sum(x["works"] for x in typed_ats), 1)
    at_map = {x["code"]: x["works"] for x in typed_ats}
    emp_theory_share = (at_map.get("empirical", 0) + at_map.get("theoretical", 0)) / typed_tot
    ind_policy_share = (at_map.get("industry", 0) + at_map.get("policy", 0)) / typed_tot

    rec_j = cov.get("recent_2024_2026_journals", 0)
    fm_n = cov.get("full_meta_count", 0)
    toc_n = cov.get("toc_catalog_count", 0)

    return [
        {
            "dim": "对象结构",
            "metric": f"期刊 {journal_share*100:.1f}% · 图书 {book_share*100:.1f}%",
            "level": "warn" if journal_share >= 0.35 else "ok",
            "signal": "已细分对象中期刊占比偏高，图书与出版企业研究相对偏少" if journal_share >= 0.35 else "期刊、图书与数字平台研究分布相对均衡",
        },
        {
            "dim": "文本实证度",
            "metric": f"实证+理论 {emp_theory_share*100:.1f}% · 实务+政策 {ind_policy_share*100:.1f}%",
            "level": "warn" if ind_policy_share >= 0.55 else "ok",
            "signal": "按已判定题录计算（已剥离目录待补摘要记录）",
        },
        {
            "dim": "数据分层",
            "metric": f"完整题录 {fm_n:,} · 目录补采 {toc_n:,}",
            "level": "ok" if fm_n > 0 else "warn",
            "signal": f"完整题录摘要 {cov.get('full_meta_abstract_rate', 0)*100:.0f}% / 基金有效率 {cov.get('fund_rate', 0)*100:.0f}%（缺摘要及未采基金字段已单独剥离分母）",
        },
        {
            "dim": "近期覆盖",
            "metric": f"2024–2026 活跃 {rec_j} 刊",
            "level": "ok" if rec_j else "warn",
            "signal": "仅统计当前筛选内有记录的刊物，逐刊缺口见「数据覆盖」",
        },
    ]


def get_cn_meta() -> Dict[str, Any]:
    with get_cn_frontier_db() as conn:
        counts = dict(
            conn.execute(
                f"""
                SELECT
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE j.id IS NULL OR j.enabled = 1) AS total_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing') AS core_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND w.pub_relevance = 'direct') AS direct_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND w.pub_relevance != 'noise') AS research_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND w.data_tier = 'full_meta') AS full_meta_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND w.data_tier = 'toc_catalog') AS toc_catalog_works,
                    (SELECT COUNT(*) FROM cn_visible_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND w.references_parsed = 1) AS parsed_citation_works,
                    (SELECT COUNT(*) FROM cn_citation_edges) AS citation_edges_total,
                    (SELECT COUNT(*) FROM cn_citation_edges WHERE cited_work_id IS NOT NULL) AS citation_internal_links,
                    (SELECT COUNT(*) FROM cn_journals WHERE enabled = 1) AS enabled_journals,
                    (SELECT COUNT(*) FROM cn_import_batches) AS batch_count,
                    (SELECT MIN(pub_year) FROM cn_visible_works WHERE pub_year > 0) AS min_year,
                    (SELECT MAX(pub_year) FROM cn_visible_works WHERE pub_year > 0) AS max_year
                """
            ).fetchone()
        )
        layer_journal_counts = {
            r["layer"]: int(r["cnt"])
            for r in conn.execute("SELECT layer, COUNT(*) AS cnt FROM cn_journals WHERE enabled = 1 GROUP BY layer").fetchall()
        }
        journals = conn.execute(
            """
            SELECT j.id, j.name, j.issn, j.cn_number, j.layer, j.core_tier,
                   j.supervisor, j.sponsor, j.publisher, j.host_organization, j.founded_year,
                   j.enabled, j.note,
                   (SELECT COUNT(*) FROM cn_visible_works w WHERE w.journal_id = j.id) AS works_count
            FROM cn_journals j WHERE j.enabled = 1 ORDER BY j.layer, j.name
            """
        ).fetchall()
        latest_batch = conn.execute("SELECT * FROM cn_import_batches ORDER BY id DESC LIMIT 1").fetchone()
        global_cov = _compute_metadata_coverage(conn, "(j.id IS NULL OR j.enabled = 1)", [])

    j_list = []
    index_tier_counts = {"cssci": 0, "pkucore": 0, "pkucore_only": 0, "general": 0}
    for j in journals:
        d = dict(j)
        cfg = _JOURNAL_META_BY_NAME.get(d["name"], {})
        ct = d.get("core_tier") or ""
        tier_ex = classify_index_tier(ct)
        d["index_tier"] = tier_ex
        d["index_tier_label"] = CN_INDEX_TIERS[tier_ex]["short"]
        index_tier_counts[tier_ex] += 1
        if "北核" in ct:
            index_tier_counts["pkucore"] += 1
        d["hybrid_filter"] = bool(cfg.get("hybrid_filter"))
        d["has_oa_portal"] = bool(cfg.get("oa_archive_url"))
        d["openalex_source_id"] = cfg.get("openalex_source_id") or ""
        d["has_openalex"] = bool(d["openalex_source_id"])
        j_list.append(d)

    return {
        "counts": counts,
        "metadata_coverage": global_cov,
        "layer_journal_counts": layer_journal_counts,
        "index_tiers": CN_INDEX_TIERS,
        "index_tier_journal_counts": index_tier_counts,
        "layers": CN_LAYERS,
        "layer_order": CN_LAYER_ORDER,
        "scope_modes": CN_SCOPE_MODES,
        "data_modes": CN_DATA_MODES,
        "relevance_levels": CN_RELEVANCE_LEVELS,
        "article_types": [{"code": c, "name": n, "desc": d} for c, n, d in CN_ARTICLE_TYPES],
        "research_objects": [{"code": c, "name": n} for c, n, _ in CN_RESEARCH_OBJECTS],
        "orientations": [{"code": c, "name": n, "desc": d} for c, n, d in CN_ORIENTATIONS],
        "disciplines": [{"code": c, "name": n} for c, n, _ in CN_DISCIPLINES],
        "theories": [{"code": c, "name": n} for c, n, _ in CN_THEORIES],
        "concepts": [{"code": c, "name": n} for c, n, _ in CN_CONCEPTS],
        "domains": [{"code": c, "name": n, "desc": d} for c, n, d, _ in CN_DOMAINS],
        "topics": [{"code": c, "name": n, "bucket": b} for c, n, b, _ in CN_TOPICS],
        "methods": [{"code": c, "name": n} for c, n, _ in CN_METHODS],
        "fund_levels": CN_FUND_LEVELS,
        "hybrid_filter_journals": sorted(HYBRID_FILTER_JOURNALS),
        "comm_extended_journals": sorted(COMM_EXTENDED_JOURNALS),
        "journals": j_list,
        "latest_batch": dict(latest_batch) if latest_batch else None,
    }


def _compute_cn_prisma(conn, from_year: int, to_year: int, data_mode: str = "all") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    tier_sql = " AND w.data_tier = 'full_meta'" if data_mode == "full_meta" else (" AND w.data_tier = 'toc_catalog'" if data_mode == "toc_catalog" else "")
    rows = conn.execute(
        f"""
        SELECT w.layer, w.pub_relevance, ({_EFFECTIVE_SCOPE_SQL}) AS eff, COUNT(*) AS cnt
        {_base_from()}
        WHERE w.pub_year BETWEEN ? AND ? AND (j.id IS NULL OR j.enabled = 1){tier_sql}
        GROUP BY w.layer, w.pub_relevance, eff
        """,
        [from_year, to_year],
    ).fetchall()
    by_layer_raw: Counter = Counter()
    by_layer_in: Counter = Counter()
    noise_cnt = 0
    direct_cnt = 0
    cross_cnt = 0
    ref_cnt = 0
    for r in rows:
        lyr = r["layer"]
        eff = r["eff"]
        rel = r["pub_relevance"] or ""
        cnt = int(r["cnt"])
        by_layer_raw[lyr] += cnt
        if eff == "core_publishing":
            by_layer_in[lyr] += cnt
            if rel == "cross":
                cross_cnt += cnt
            else:
                direct_cnt += cnt
        elif eff == "exclude_noise" or rel == "noise":
            noise_cnt += cnt
        else:
            ref_cnt += cnt
    total = sum(by_layer_raw.values())
    non_noise = max(total - noise_cnt, 0)
    core_total = sum(by_layer_in.values())

    prisma = [
        {"stage_order": 1, "stage_name": "全库原始采集题录（出版 + 新传 + 图情）", "input_count": total, "excluded_count": 0, "output_count": total},
        {"stage_order": 2, "stage_name": "研究文献门（剔除卷首语/专题序/征稿/书单）", "input_count": total, "excluded_count": noise_cnt, "output_count": non_noise},
        {"stage_order": 3, "stage_name": "论文级出版学直接研究（跨刊识别，不唯刊名）", "input_count": non_noise, "excluded_count": max(non_noise - direct_cnt, 0), "output_count": direct_cnt},
        {"stage_order": 4, "stage_name": "论文级出版与相邻学科交叉研究（含图情/新传）", "input_count": non_noise, "excluded_count": max(non_noise - cross_cnt, 0), "output_count": cross_cnt},
        {"stage_order": 5, "stage_name": "出版学全景分析集（其余留作新传/图情参照库）", "input_count": non_noise, "excluded_count": ref_cnt, "output_count": core_total},
    ]
    purity = [
        {
            "layer": lyr,
            "code": CN_LAYERS[lyr]["code"],
            "label": CN_LAYERS[lyr]["short"],
            "raw_count": int(by_layer_raw[lyr]),
            "included": int(by_layer_in[lyr]),
            "rate": round(by_layer_in[lyr] / by_layer_raw[lyr], 4) if by_layer_raw[lyr] else 0.0,
        }
        for lyr in CN_LAYER_ORDER
    ]
    return prisma, purity


def get_cn_overview(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    article_type: str = "",
    research_object: str = "",
    data_mode: str = "all",
    index_tier: str = "",
) -> Dict[str, Any]:
    key = f"ov|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{article_type}|{research_object}|{data_mode}|{index_tier}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
        article_type=article_type, research_object=research_object, data_mode=data_mode,
    )
    with get_cn_frontier_db() as conn:
        totals = dict(
            conn.execute(
                f"""
                SELECT COUNT(*) AS works,
                       COALESCE(SUM(w.citations), 0) AS citations,
                       COALESCE(SUM(w.downloads), 0) AS downloads,
                       COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                       COALESCE(ROUND(AVG(w.downloads), 1), 0) AS mean_downloads,
                       SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded_works,
                       SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_checked_works,
                       COUNT(DISTINCT w.journal_name) AS active_journals,
                       COUNT(DISTINCT NULLIF(w.province, '')) AS provinces
                {_base_from()}
                WHERE {where}
                """,
                params,
            ).fetchone()
        )
        totals["authors"] = conn.execute(
            f"SELECT COUNT(DISTINCT wa.author_name) {_base_from()} JOIN cn_work_authors wa ON wa.work_id = w.id WHERE {where}",
            params,
        ).fetchone()[0]
        totals["institutions"] = conn.execute(
            f"SELECT COUNT(DISTINCT cn_inst(wi.institution_name)) {_base_from()} JOIN cn_work_institutions wi ON wi.work_id = w.id WHERE {where}",
            params,
        ).fetchone()[0]
        w_cnt = int(totals["works"] or 0)
        fc_cnt = int(totals.get("fund_checked_works") or 0)
        totals["funded_share"] = round(int(totals["funded_works"] or 0) / w_cnt, 4) if w_cnt else 0.0
        totals["funded_share_effective"] = round(int(totals["funded_works"] or 0) / fc_cnt, 4) if fc_cnt else 0.0
        cov = _compute_metadata_coverage(conn, where, params)

        annual_rows = conn.execute(
            f"""
            SELECT w.pub_year AS year,
                   COUNT(*) AS works,
                   COALESCE(SUM(w.citations), 0) AS citations,
                   COALESCE(SUM(w.downloads), 0) AS downloads,
                   SUM(CASE WHEN w.layer = 'cn_l1_core' THEN 1 ELSE 0 END) AS cn_l1_core,
                   SUM(CASE WHEN w.layer = 'cn_l2_general' THEN 1 ELSE 0 END) AS cn_l2_general,
                   SUM(CASE WHEN w.layer = 'cn_l3_lis' THEN 1 ELSE 0 END) AS cn_l3_lis,
                   SUM(CASE WHEN w.layer = 'cn_l4_comm' THEN 1 ELSE 0 END) AS cn_l4_comm
            {_base_from()}
            WHERE {where} AND w.pub_year > 0
            GROUP BY w.pub_year ORDER BY w.pub_year
            """,
            params,
        ).fetchall()

        dom_rows = conn.execute(
            f"SELECT wd.domain_code, COUNT(DISTINCT w.id) AS works {_base_from()} JOIN cn_work_domains wd ON wd.work_id = w.id WHERE {where} GROUP BY wd.domain_code",
            params,
        ).fetchall()
        dom_map = {r["domain_code"]: int(r["works"]) for r in dom_rows}
        domains = [
            {"code": c, "name": n, "desc": d, "works": dom_map.get(c, 0), "share": round(dom_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, d, _ in CN_DOMAINS
        ]
        domains.sort(key=lambda x: x["works"], reverse=True)

        m_rows = conn.execute(
            f"SELECT wm.method_code, COUNT(DISTINCT w.id) AS works {_base_from()} JOIN cn_work_methods wm ON wm.work_id = w.id WHERE {where} GROUP BY wm.method_code",
            params,
        ).fetchall()
        m_map = {r["method_code"]: int(r["works"]) for r in m_rows}
        methods = [
            {"code": c, "name": n, "works": m_map.get(c, 0), "share": round(m_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, _ in CN_METHODS
        ]
        methods.sort(key=lambda x: x["works"], reverse=True)

        obj_rows = conn.execute(
            f"SELECT w.research_object, COUNT(*) AS works {_base_from()} WHERE {where} GROUP BY w.research_object",
            params,
        ).fetchall()
        obj_map = {r["research_object"]: int(r["works"]) for r in obj_rows}
        research_objects = [
            {"code": c, "name": n, "works": obj_map.get(c, 0), "share": round(obj_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, _ in CN_RESEARCH_OBJECTS
            if obj_map.get(c, 0) > 0 or c != "other_comm"
        ]
        research_objects.sort(key=lambda x: x["works"], reverse=True)

        at_rows = conn.execute(
            f"SELECT w.article_type, COUNT(*) AS works {_base_from()} WHERE {where} GROUP BY w.article_type",
            params,
        ).fetchall()
        at_map = {r["article_type"]: int(r["works"]) for r in at_rows}
        article_types = [
            {"code": c, "name": n, "desc": d, "works": at_map.get(c, 0), "share": round(at_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, d in CN_ARTICLE_TYPES
        ]
        article_types.sort(key=lambda x: x["works"], reverse=True)

        prisma, layer_purity = _compute_cn_prisma(conn, from_year, to_year, data_mode=data_mode)

    diagnostics = _build_diagnostics(w_cnt, cov, research_objects, article_types, layer_purity)

    payload = {
        "totals": totals,
        "metadata_coverage": cov,
        "diagnostics": diagnostics,
        "prisma": prisma,
        "layer_purity": layer_purity,
        "annual": [dict(r) for r in annual_rows],
        "domains": domains,
        "methods": methods,
        "research_objects": research_objects,
        "article_types": article_types,
    }
    _cache_set(key, payload)
    return payload


def get_cn_positioning(
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    data_mode: str = "all",
) -> Dict[str, Any]:
    """Disciplinary positioning analytics: publishing studies in communication & LIS, objects, article types, orientations & boundary cases."""
    key = f"pos|{from_year}|{to_year}|{int(exclude_general)}|{data_mode}"
    cached = _cache_get(key)
    if cached:
        return cached

    tier_sql = " AND w.data_tier = 'full_meta'" if data_mode == "full_meta" else (" AND w.data_tier = 'toc_catalog'" if data_mode == "toc_catalog" else "")
    comm_core_where = f"w.layer = 'cn_l4_comm' AND w.pub_relevance != 'noise'{tier_sql}"
    comm_ext_list = sorted(COMM_EXTENDED_JOURNALS)
    comm_ext_placeholders = ",".join("?" for _ in comm_ext_list)
    comm_ext_where = f"(w.layer = 'cn_l4_comm' OR w.journal_name IN ({comm_ext_placeholders})) AND w.pub_relevance != 'noise'{tier_sql}"
    lis_where = f"w.layer = 'cn_l3_lis' AND w.pub_relevance != 'noise'{tier_sql}"

    pub_where, pub_params = _filters(
        scope_mode="filtered", from_year=from_year, to_year=to_year, exclude_general=exclude_general, data_mode=data_mode
    )
    yr_clause = f"w.pub_year BETWEEN ? AND ? AND (j.id IS NULL OR j.enabled = 1){tier_sql}"

    with get_cn_frontier_db() as conn:
        all_pub_total = int(conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {pub_where}", pub_params).fetchone()[0])

        # Core CN-L4 Communication dual indicators
        c4_row = conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS pub_cnt
            {_base_from()} WHERE {yr_clause} AND {comm_core_where}
            """,
            [from_year, to_year],
        ).fetchone()
        c4_total = int(c4_row["total"] or 0)
        c4_pub = int(c4_row["pub_cnt"] or 0)

        # Extended 19 Communication + Hybrid Media dual indicators
        ce_row = conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS pub_cnt
            {_base_from()} WHERE {yr_clause} AND {comm_ext_where}
            """,
            [from_year, to_year] + comm_ext_list,
        ).fetchone()
        ce_total = int(ce_row["total"] or 0)
        ce_pub = int(ce_row["pub_cnt"] or 0)

        # LIS dual indicators
        lis_row = conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS pub_cnt
            {_base_from()} WHERE {yr_clause} AND {lis_where}
            """,
            [from_year, to_year],
        ).fetchone()
        lis_total = int(lis_row["total"] or 0)
        lis_pub = int(lis_row["pub_cnt"] or 0)

        # Annual trend of publishing share inside Communication & cross-journal publishing ratio
        ann_pub_rows = conn.execute(
            f"""
            SELECT w.pub_year AS year, COUNT(*) AS pub_total,
                   SUM(CASE WHEN w.layer = 'cn_l4_comm' THEN 1 ELSE 0 END) AS comm_pub,
                   SUM(CASE WHEN w.layer = 'cn_l3_lis' THEN 1 ELSE 0 END) AS lis_pub
            {_base_from()} WHERE {pub_where} AND w.pub_year > 0
            GROUP BY w.pub_year ORDER BY w.pub_year
            """,
            pub_params,
        ).fetchall()
        ann_c4_rows = conn.execute(
            f"""
            SELECT w.pub_year AS year, COUNT(*) AS comm_total, COUNT(DISTINCT w.journal_name) AS comm_journals
            {_base_from()} WHERE {yr_clause} AND {comm_core_where} AND w.pub_year > 0
            GROUP BY w.pub_year
            """,
            [from_year, to_year],
        ).fetchall()
        ann_c4_map = {int(r["year"]): dict(r) for r in ann_c4_rows}
        annual_positioning = []
        for r in ann_pub_rows:
            yr = int(r["year"])
            pt = int(r["pub_total"] or 0)
            cp = int(r["comm_pub"] or 0)
            ct = int((ann_c4_map.get(yr) or {}).get("comm_total") or 0)
            cj = int((ann_c4_map.get(yr) or {}).get("comm_journals") or 0)
            annual_positioning.append(
                {
                    "year": yr,
                    "pub_total": pt,
                    "comm_total": ct,
                    "comm_journals": cj,
                    "comm_pub": cp,
                    "lis_pub": int(r["lis_pub"] or 0),
                    "pub_share_in_comm": round(cp / ct, 4) if ct >= 20 else None,
                    "cross_pub_rate": round(cp / pt, 4) if (pt > 0 and ct >= 20) else None,
                    "coverage_adequate": ct >= 20,
                }
            )

        # Research object breakdown (publishing corpus)
        obj_rows = conn.execute(
            f"SELECT w.research_object, COUNT(*) AS works {_base_from()} WHERE {pub_where} GROUP BY w.research_object",
            pub_params,
        ).fetchall()
        obj_map = {r["research_object"]: int(r["works"]) for r in obj_rows}
        research_objects = [
            {"code": c, "name": n, "works": obj_map.get(c, 0), "share": round(obj_map.get(c, 0) / max(all_pub_total, 1), 4)}
            for c, n, _ in CN_RESEARCH_OBJECTS
            if c != "other_comm" or obj_map.get(c, 0) > 0
        ]
        research_objects.sort(key=lambda x: x["works"], reverse=True)

        # Article type & Research orientation breakdown
        at_rows = conn.execute(
            f"SELECT w.article_type, COUNT(*) AS works {_base_from()} WHERE {pub_where} GROUP BY w.article_type",
            pub_params,
        ).fetchall()
        at_map = {r["article_type"]: int(r["works"]) for r in at_rows}
        article_types = [
            {"code": c, "name": n, "desc": d, "works": at_map.get(c, 0), "share": round(at_map.get(c, 0) / max(all_pub_total, 1), 4)}
            for c, n, d in CN_ARTICLE_TYPES
        ]
        article_types.sort(key=lambda x: x["works"], reverse=True)

        or_rows = conn.execute(
            f"SELECT w.research_orientation, COUNT(*) AS works {_base_from()} WHERE {pub_where} GROUP BY w.research_orientation",
            pub_params,
        ).fetchall()
        or_map = {r["research_orientation"]: int(r["works"]) for r in or_rows}
        or_valid_denom = max(sum(or_map.get(c, 0) for c, _, _ in CN_ORIENTATIONS), 1)
        orientations = [
            {"code": c, "name": n, "desc": d, "works": or_map.get(c, 0), "share": round(or_map.get(c, 0) / or_valid_denom, 4)}
            for c, n, d in CN_ORIENTATIONS
        ]

        # Multi-disciplinary co-occurrence across publishing corpus (publishing x 8 adjacent disciplines)
        disc_rows = conn.execute(
            f"SELECT wdi.discipline_code, COUNT(DISTINCT w.id) AS works {_base_from()} JOIN cn_work_disciplines wdi ON wdi.work_id = w.id WHERE {pub_where} GROUP BY wdi.discipline_code",
            pub_params,
        ).fetchall()
        disc_map = {r["discipline_code"]: int(r["works"]) for r in disc_rows}
        adjacent_disciplines = [
            {"code": c, "name": n, "works": disc_map.get(c, 0), "share": round(disc_map.get(c, 0) / max(all_pub_total, 1), 4)}
            for c, n, _ in CN_DISCIPLINES
            if c != "publishing"
        ]
        adjacent_disciplines.sort(key=lambda x: x["works"], reverse=True)

        # Boundary audit examples: (A) rescued publishing papers in L4/L3, (B) filtered non-publishing papers in Hybrid L2
        rescued_rows = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.pub_relevance, w.research_object, w.scope_reason
            {_base_from()}
            WHERE {yr_clause} AND w.layer IN ('cn_l4_comm', 'cn_l3_lis') AND ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'
            ORDER BY CASE WHEN w.title LIKE '%读库%' OR w.title LIKE '%书刊%' OR w.title LIKE '%书籍%' THEN 0 ELSE 1 END, w.pub_year DESC
            LIMIT 8
            """,
            [from_year, to_year],
        ).fetchall()
        hybrid_list = sorted(HYBRID_FILTER_JOURNALS)
        hyb_placeholders = ",".join("?" for _ in hybrid_list)
        filtered_out_rows = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.pub_relevance, w.scope_reason
            {_base_from()}
            WHERE {yr_clause} AND w.journal_name IN ({hyb_placeholders}) AND ({_EFFECTIVE_SCOPE_SQL}) != 'core_publishing' AND w.pub_relevance != 'noise'
            ORDER BY CASE WHEN w.title LIKE '%血观音%' OR w.title LIKE '%电影%' OR w.title LIKE '%综艺%' THEN 0 ELSE 1 END, w.pub_year DESC
            LIMIT 8
            """,
            [from_year, to_year] + hybrid_list,
        ).fetchall()

        cov = _compute_metadata_coverage(conn, pub_where, pub_params)
        _, purity = _compute_cn_prisma(conn, from_year, to_year, data_mode=data_mode)

    diagnostics = _build_diagnostics(all_pub_total, cov, research_objects, article_types, purity)

    payload = {
        "from_year": from_year,
        "to_year": to_year,
        "all_pub_total": all_pub_total,
        "dual_indicators": {
            "comm_core_13": {
                "label": "核心新闻传播刊（CN-L4 · 13刊）",
                "comm_total": c4_total,
                "comm_pub": c4_pub,
                "pub_share_in_comm": round(c4_pub / c4_total, 4) if c4_total else 0.0,
                "cross_pub_rate": round(c4_pub / all_pub_total, 4) if all_pub_total else 0.0,
            },
            "comm_extended_19": {
                "label": "扩展新闻传播刊群（CN-L4 13刊 + 传媒综合普刊 6刊）",
                "comm_total": ce_total,
                "comm_pub": ce_pub,
                "pub_share_in_comm": round(ce_pub / ce_total, 4) if ce_total else 0.0,
                "cross_pub_rate": round(ce_pub / all_pub_total, 4) if all_pub_total else 0.0,
            },
            "lis_13": {
                "label": "信息资源管理 / 图情刊群（CN-L3 · 13刊）",
                "lis_total": lis_total,
                "lis_pub": lis_pub,
                "pub_share_in_lis": round(lis_pub / lis_total, 4) if lis_total else 0.0,
                "cross_pub_rate": round(lis_pub / all_pub_total, 4) if all_pub_total else 0.0,
            },
        },
        "annual_positioning": annual_positioning,
        "research_objects": research_objects,
        "article_types": article_types,
        "orientations": orientations,
        "adjacent_disciplines": adjacent_disciplines,
        "diagnostics": diagnostics,
        "boundary_examples": {
            "rescued_cross_journal": [
                {**dict(r), "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", r["layer"]), "object_label": CN_RESEARCH_OBJECT_LABELS.get(r["research_object"], "")}
                for r in rescued_rows
            ],
            "filtered_out_hybrid": [
                {**dict(r), "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", r["layer"])}
                for r in filtered_out_rows
            ],
        },
        "metadata_coverage": cov,
    }
    _cache_set(key, payload)
    return payload


def get_cn_journals_and_topics(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    data_mode: str = "all",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    key = f"jt|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{data_mode}|{index_tier}|{article_type}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, data_mode=data_mode,
    )
    r_start, r_yrs, b_start, b_yrs = _window_splits(from_year, to_year)
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        raw_by_j = {
            r["journal_name"]: int(r["cnt"])
            for r in conn.execute(
                f"SELECT w.journal_name, COUNT(*) AS cnt {_base_from()} WHERE w.pub_year BETWEEN ? AND ? AND (j.id IS NULL OR j.enabled = 1) GROUP BY w.journal_name",
                [from_year, to_year],
            ).fetchall()
        }
        j_rows = conn.execute(
            f"""
            SELECT COALESCE(w.journal_id, 0) AS journal_id, w.journal_name AS name, w.layer, COALESCE(j.core_tier, w.core_tier) AS core_tier,
                   COUNT(*) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   COALESCE(ROUND(AVG(w.downloads), 1), 0) AS mean_downloads,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded_works,
                   SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_checked_works,
                   SUM(CASE WHEN w.pub_year >= ? THEN 1 ELSE 0 END) AS recent_works,
                   SUM(CASE WHEN w.pub_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
            {_base_from()}
            WHERE {where}
            GROUP BY w.journal_name
            ORDER BY works DESC
            """,
            [r_start, b_start, r_start - 1] + params,
        ).fetchall()
        journals = []
        for r in j_rows:
            d = dict(r)
            raw_c = raw_by_j.get(d["name"], d["works"])
            d["raw_works"] = raw_c
            d["inclusion_rate"] = round(d["works"] / max(raw_c, 1), 4)
            fc_w = int(d.get("fund_checked_works") or 0)
            d["fund_checked_works"] = fc_w
            d["funded_rate"] = round(d["funded_works"] / fc_w, 4) if fc_w > 0 else None
            d["funded_raw_rate"] = round(d["funded_works"] / max(d["works"], 1), 4)
            d["growth_rate"] = _annualized_growth(d["recent_works"], r_yrs, d["base_works"], b_yrs)
            d["layer_code"] = CN_LAYERS.get(d["layer"], {}).get("code", d["layer"])
            d["layer_label"] = CN_LAYERS.get(d["layer"], {}).get("short", d["layer"])
            journals.append(d)

        # 18 topics momentum quadrant
        t_rows = conn.execute(
            f"""
            SELECT wt.topic_code,
                   COUNT(DISTINCT w.id) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   COALESCE(ROUND(AVG(w.downloads), 1), 0) AS mean_downloads,
                   COUNT(DISTINCT CASE WHEN w.pub_year >= ? THEN w.id END) AS recent_works,
                   COUNT(DISTINCT CASE WHEN w.pub_year BETWEEN ? AND ? THEN w.id END) AS base_works
            {_base_from()}
            JOIN cn_work_topics wt ON wt.work_id = w.id
            WHERE {where}
            GROUP BY wt.topic_code
            """,
            [r_start, b_start, r_start - 1] + params,
        ).fetchall()
        t_map = {r["topic_code"]: dict(r) for r in t_rows}
        topics = []
        for code, name, bucket, _ in CN_TOPICS:
            tr = t_map.get(code)
            w_c = int(tr["works"]) if tr else 0
            share = round(w_c / max(total_works, 1), 4)
            g = _annualized_growth(int(tr["recent_works"]), r_yrs, int(tr["base_works"]), b_yrs) if tr else 0.0
            if share >= 0.06 and g >= 0.15:
                quad = "主流热点"
            elif share < 0.06 and g >= 0.15:
                quad = "新兴前沿"
            elif share >= 0.06:
                quad = "成熟议题"
            else:
                quad = "长尾专题"
            topics.append(
                {
                    "topic_code": code,
                    "topic_name": name,
                    "bucket": bucket,
                    "works": w_c,
                    "share": share,
                    "growth_rate": g,
                    "quadrant": quad,
                    "mean_citations": float(tr["mean_citations"]) if tr else 0.0,
                    "mean_downloads": float(tr["mean_downloads"]) if tr else 0.0,
                }
            )
        topics.sort(key=lambda x: x["works"], reverse=True)

        # Top 8 topics annual evolution
        top8_codes = [t["topic_code"] for t in topics[:8] if t["works"] > 0]
        topic_name_map = {c: n for c, n, _, _ in CN_TOPICS}
        evo_rows = []
        if top8_codes:
            q_rows = conn.execute(
                f"""
                SELECT w.pub_year AS year, wt.topic_code, COUNT(DISTINCT w.id) AS cnt
                {_base_from()}
                JOIN cn_work_topics wt ON wt.work_id = w.id
                WHERE {where} AND w.pub_year > 0 AND wt.topic_code IN ({','.join('?' for _ in top8_codes)})
                GROUP BY w.pub_year, wt.topic_code
                ORDER BY w.pub_year
                """,
                params + top8_codes,
            ).fetchall()
            yr_totals = {
                int(r["year"]): int(r["cnt"])
                for r in conn.execute(
                    f"SELECT w.pub_year AS year, COUNT(*) AS cnt {_base_from()} WHERE {where} AND w.pub_year > 0 GROUP BY w.pub_year",
                    params,
                ).fetchall()
            }
            by_yr: Dict[int, Dict[str, int]] = defaultdict(dict)
            for r in q_rows:
                by_yr[int(r["year"])][r["topic_code"]] = int(r["cnt"])
            for yr in sorted(yr_totals.keys()):
                row_d: Dict[str, Any] = {"year": yr, "total": yr_totals[yr]}
                for tc in top8_codes:
                    c_val = by_yr[yr].get(tc, 0)
                    row_d[tc] = c_val
                    row_d[f"{tc}_share"] = round(c_val / max(yr_totals[yr], 1), 4)
                evo_rows.append(row_d)

        # Domestic concept supply tracker (12 Chinese publishing concepts)
        text_rows = conn.execute(
            f"SELECT w.title, w.keywords_json, w.abstract, w.pub_year {_base_from()} WHERE {where}",
            params,
        ).fetchall()
        concept_counts: Counter = Counter()
        concept_recent: Counter = Counter()
        for r in text_rows:
            blob = f"{r['title'] or ''} {r['keywords_json'] or ''} {r['abstract'] or ''}".lower()
            yr = int(r["pub_year"] or 0)
            for ccode, _, ckws in CN_CONCEPTS:
                if any(ck.lower() in blob for ck in ckws):
                    concept_counts[ccode] += 1
                    if yr >= 2023:
                        concept_recent[ccode] += 1
        concepts = [
            {
                "code": ccode,
                "name": cname,
                "works": int(concept_counts[ccode]),
                "share": round(concept_counts[ccode] / max(total_works, 1), 4),
                "recent_2023_2026": int(concept_recent[ccode]),
            }
            for ccode, cname, _ in CN_CONCEPTS
        ]
        concepts.sort(key=lambda x: x["works"], reverse=True)

        # Keyword frequency & co-word network (FIXED: NEVER default unclassified works to CD01!)
        kw_rows = conn.execute(
            f"""
            SELECT wk.work_id, wk.keyword,
                   COALESCE((SELECT wd.domain_code FROM cn_work_domains wd WHERE wd.work_id = w.id LIMIT 1), 'UNCLASSIFIED') AS dom
            {_base_from()}
            JOIN cn_work_keywords wk ON wk.work_id = w.id
            WHERE {where}
            """,
            params,
        ).fetchall()

    kw_counts: Counter = Counter()
    kw_dom: Dict[str, Counter] = defaultdict(Counter)
    kws_by_work: Dict[int, List[str]] = defaultdict(list)
    for r in kw_rows:
        kw = r["keyword"]
        kw_counts[kw] += 1
        kw_dom[kw][r["dom"]] += 1
        kws_by_work[int(r["work_id"])].append(kw)

    top_kws = [
        {"keyword": kw, "works": cnt, "domain": kw_dom[kw].most_common(1)[0][0] if kw_dom[kw] else "UNCLASSIFIED"}
        for kw, cnt in kw_counts.most_common(40)
    ]
    node_set = {x["keyword"] for x in top_kws[:32]}
    pair_cnt: Counter = Counter()
    for _, klist in kws_by_work.items():
        filt = sorted({k for k in klist if k in node_set})
        for a, b in itertools.combinations(filt, 2):
            pair_cnt[(a, b)] += 1

    coword_links = [{"source": a, "target": b, "weight": c} for (a, b), c in pair_cnt.most_common(75) if c >= 1]
    connected = {l["source"] for l in coword_links} | {l["target"] for l in coword_links}
    coword_nodes = [
        {
            "id": x["keyword"],
            "name": x["keyword"],
            "works": x["works"],
            "domain": x["domain"],
            "domain_label": CN_DOMAIN_LABELS.get(x["domain"], "待识别 / 跨学科泛议题"),
        }
        for x in top_kws[:32]
        if (not coword_links) or (x["keyword"] in connected)
    ]

    payload = {
        "total_works": total_works,
        "journals": journals,
        "topics": topics,
        "concepts": concepts,
        "topic_evolution": {
            "topics": [{"code": c, "name": topic_name_map.get(c, c)} for c in top8_codes],
            "rows": evo_rows,
        },
        "keywords_top": top_kws,
        "keyword_coword": {"nodes": coword_nodes, "links": coword_links},
    }
    _cache_set(key, payload)
    return payload


def get_cn_regions_and_insts(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    inst_type: str = "",
    data_mode: str = "all",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    key = f"ri|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{inst_type}|{data_mode}|{index_tier}|{article_type}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, inst_type=inst_type, data_mode=data_mode,
    )
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        cov = _compute_metadata_coverage(conn, where, params)
        valid_inst_denom = max(cov["inst_covered"], 1)
        valid_prov_denom = max(cov["province_covered"], 1)

        prov_rows = conn.execute(
            f"""
            SELECT w.province,
                   COUNT(*) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded_works,
                   SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_checked_works,
                   SUM(CASE WHEN w.layer = 'cn_l1_core' THEN 1 ELSE 0 END) AS l1_works
            {_base_from()}
            WHERE {where} AND w.province != ''
            GROUP BY w.province
            ORDER BY works DESC
            """,
            params,
        ).fetchall()
        provinces = [
            {
                "province": r["province"],
                "works": int(r["works"]),
                "share": round(int(r["works"]) / valid_prov_denom, 4),
                "mean_citations": float(r["mean_citations"] or 0),
                "fund_checked_works": int(r["fund_checked_works"] or 0),
                "funded_rate": round(int(r["funded_works"] or 0) / int(r["fund_checked_works"]), 4) if int(r["fund_checked_works"] or 0) > 0 else None,
                "l1_share": round(int(r["l1_works"] or 0) / max(int(r["works"]), 1), 4),
            }
            for r in prov_rows
        ]

        # Institutional types computed strictly on works WITH identified institution (never hiding 75% missing inside pie!)
        itype_rows = conn.execute(
            f"""
            SELECT w.inst_type, COUNT(*) AS works
            {_base_from()}
            WHERE {where} AND w.first_institution != ''
            GROUP BY w.inst_type ORDER BY works DESC
            """,
            params,
        ).fetchall()
        inst_types = [
            {"code": r["inst_type"], "label": _INST_TYPE_LABELS.get(r["inst_type"], r["inst_type"]), "works": int(r["works"]), "share": round(int(r["works"]) / valid_inst_denom, 4)}
            for r in itype_rows
        ]

        inst_rows = conn.execute(
            f"""
            SELECT wi.institution_name AS name,
                   MAX(wi.province) AS province,
                   MAX(wi.inst_type) AS inst_type,
                   COUNT(DISTINCT w.id) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded_works,
                   SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_checked_works,
                   SUM(CASE WHEN w.layer = 'cn_l1_core' THEN 1 ELSE 0 END) AS l1_works
            {_base_from()}
            JOIN (
                SELECT work_id, cn_inst(institution_name) AS institution_name,
                       MAX(province) AS province, MAX(inst_type) AS inst_type
                FROM cn_work_institutions GROUP BY work_id, cn_inst(institution_name)
            ) wi ON wi.work_id = w.id
            WHERE {where}
            GROUP BY wi.institution_name
            ORDER BY works DESC, mean_citations DESC
            LIMIT 40
            """,
            params,
        ).fetchall()
        institutions = [
            {
                "name": r["name"],
                "province": r["province"] or "未标注",
                "inst_type": r["inst_type"] or "other",
                "inst_type_label": _INST_TYPE_LABELS.get(r["inst_type"] or "other", "其他"),
                "works": int(r["works"]),
                "mean_citations": float(r["mean_citations"] or 0),
                "fund_checked_works": int(r["fund_checked_works"] or 0),
                "funded_rate": round(int(r["funded_works"] or 0) / int(r["fund_checked_works"]), 4) if int(r["fund_checked_works"] or 0) > 0 else None,
                "l1_share": round(int(r["l1_works"] or 0) / max(int(r["works"]), 1), 4),
            }
            for r in inst_rows
        ]

        # Industry-academia collaboration summary (university + publisher/journal_office co-authored works)
        acad_ind = int(
            conn.execute(
                f"""
                SELECT COUNT(DISTINCT w.id) {_base_from()}
                WHERE {where}
                  AND EXISTS (SELECT 1 FROM cn_work_institutions wi1 WHERE wi1.work_id = w.id AND wi1.inst_type = 'university')
                  AND EXISTS (SELECT 1 FROM cn_work_institutions wi2 WHERE wi2.work_id = w.id AND wi2.inst_type IN ('publisher', 'journal_office'))
                """,
                params,
            ).fetchone()[0]
        )

        top_inst_set = {x["name"] for x in institutions[:35]}
        co_rows = conn.execute(
            f"""
            SELECT wi.work_id, cn_inst(wi.institution_name) AS institution_name
            {_base_from()}
            JOIN cn_work_institutions wi ON wi.work_id = w.id
            WHERE {where}
            """,
            params,
        ).fetchall()

    insts_by_work: Dict[int, List[str]] = defaultdict(list)
    for r in co_rows:
        if r["institution_name"] in top_inst_set:
            insts_by_work[int(r["work_id"])].append(r["institution_name"])
    pair_c: Counter = Counter()
    for _, ilist in insts_by_work.items():
        uniq = sorted(set(ilist))
        for a, b in itertools.combinations(uniq, 2):
            pair_c[(a, b)] += 1
    links = [{"source": a, "target": b, "works": c} for (a, b), c in pair_c.most_common(65)]
    conn_set = {l["source"] for l in links} | {l["target"] for l in links}
    nodes = [
        {"id": x["name"], "name": x["name"], "works": x["works"], "province": x["province"], "inst_type": x["inst_type"], "inst_type_label": x["inst_type_label"]}
        for x in institutions[:35]
        if (not links) or (x["name"] in conn_set)
    ]

    payload = {
        "total_works": total_works,
        "metadata_coverage": cov,
        "industry_academia_coauth_works": acad_ind,
        "provinces": provinces,
        "inst_types": inst_types,
        "institutions": institutions,
        "inst_coauth_graph": {"nodes": nodes, "links": links},
    }
    _cache_set(key, payload)
    return payload


def get_cn_authors(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    sort_by: str = "works",
    data_mode: str = "all",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    key = f"au|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{sort_by}|{data_mode}|{index_tier}|{article_type}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, data_mode=data_mode,
    )
    order = "citations DESC, works DESC" if sort_by == "citations" else ("downloads DESC, works DESC" if sort_by == "downloads" else "works DESC, citations DESC")
    with get_cn_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT wa.author_name AS name,
                   COUNT(DISTINCT w.id) AS works,
                   COALESCE(SUM(w.citations), 0) AS citations,
                   COALESCE(SUM(w.downloads), 0) AS downloads,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded_works,
                   MAX(NULLIF(w.first_institution, '')) AS primary_institution,
                   MAX(NULLIF(w.province, '')) AS province,
                   GROUP_CONCAT(DISTINCT w.layer) AS layers
            {_base_from()}
            JOIN cn_work_authors wa ON wa.work_id = w.id
            WHERE {where}
            GROUP BY wa.author_name
            ORDER BY {order}
            LIMIT 60
            """,
            params,
        ).fetchall()
        items = [dict(r) for r in rows]
        top_names = {x["name"] for x in items[:45]}
        co_rows = conn.execute(
            f"SELECT wa.work_id, wa.author_name {_base_from()} JOIN cn_work_authors wa ON wa.work_id = w.id WHERE {where}",
            params,
        ).fetchall()

    by_work: Dict[int, List[str]] = defaultdict(list)
    for r in co_rows:
        if r["author_name"] in top_names:
            by_work[int(r["work_id"])].append(r["author_name"])
    pair_c: Counter = Counter()
    for _, alist in by_work.items():
        for a, b in itertools.combinations(sorted(set(alist)), 2):
            pair_c[(a, b)] += 1
    links = [{"source": a, "target": b, "works": c} for (a, b), c in pair_c.most_common(75)]
    conn_set = {l["source"] for l in links} | {l["target"] for l in links}
    nodes = [
        {
            "id": x["name"],
            "name": x["name"],
            "works": int(x["works"]),
            "citations": int(x["citations"]),
            "institution": x["primary_institution"] or "",
            "province": x["province"] or "",
        }
        for x in items[:45]
        if (not links) or (x["name"] in conn_set)
    ]

    payload = {"items": items, "coauth_graph": {"nodes": nodes, "links": links}}
    _cache_set(key, payload)
    return payload


def _graph_components_metrics(node_ids: List[str], edges: List[Tuple[str, str]]) -> Tuple[int, float]:
    """Compute connected-component count and giant-component node share via pure-stdlib BFS."""
    if not node_ids:
        return 0, 0.0
    adj: Dict[str, List[str]] = {n: [] for n in node_ids}
    nset = set(node_ids)
    for a, b in edges:
        if a in nset and b in nset and a != b:
            adj[a].append(b)
            adj[b].append(a)
    visited: set = set()
    comp_sizes: List[int] = []
    for n in node_ids:
        if n in visited:
            continue
        stack = [n]
        visited.add(n)
        sz = 0
        while stack:
            cur = stack.pop()
            sz += 1
            for nxt in adj[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        comp_sizes.append(sz)
    max_sz = max(comp_sizes) if comp_sizes else 0
    return len(comp_sizes), round(max_sz / max(len(node_ids), 1), 4)


def get_cn_tier_coauth(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    data_mode: str = "all",
    compare_mode: str = "exclusive",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    """Compare scholar co-authorship network structures across CSSCI / 北核 / 普刊 in a single SQL pass."""
    if compare_mode not in ("exclusive", "inclusive"):
        compare_mode = "exclusive"
    key = f"tco|{compare_mode}|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{data_mode}|{article_type}|{index_tier}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type, index_tier=index_tier,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, data_mode=data_mode,
    )

    tier_defs = (
        [
            ("cssci", "CSSCI 来源刊", "南大核心正刊（含双核心，31 刊）", "#002147", "cssci"),
            ("pkucore_only", "仅北核 / CSSCI 扩", "非 C 正刊之北核及 C 扩（4 刊，互斥对照）", "#2a6f68", "pkucore_only"),
            ("general", "其他（非 CSSCI / 非北核）", "含 AMI/RCCSE/CACJ 及专业普刊", "#9a5b13", "general"),
        ]
        if compare_mode == "exclusive"
        else [
            ("cssci", "CSSCI 来源刊", "南大核心正刊（含双核心，31 刊）", "#002147", "cssci"),
            ("pkucore", "北大中文核心（全量）", "含双核心 + 北核/C扩（32 刊，与 CSSCI 存在重叠）", "#2a6f68", "pkucore"),
            ("general", "其他（非 CSSCI / 非北核）", "含 AMI/RCCSE/CACJ 及专业普刊", "#9a5b13", "general"),
        ]
    )
    tier_keys = [t[0] for t in tier_defs]

    # Single SQL pass across all works + authors in slice
    with get_cn_frontier_db() as conn:
        work_meta_rows = conn.execute(
            f"""
            SELECT w.id, {_CORE_TIER_EXPR} AS ct, w.journal_name, w.first_institution, w.province, w.citations
            {_base_from()}
            WHERE {where}
            """,
            params,
        ).fetchall()
        author_rows = conn.execute(
            f"""
            SELECT wa.work_id, wa.author_name
            {_base_from()}
            JOIN cn_work_authors wa ON wa.work_id = w.id
            WHERE {where}
            """,
            params,
        ).fetchall()

    # Group authors per work_id (filtering obvious editorial placeholder strings)
    _NOISE_AUTH = {"本刊编辑部", "编辑部", "本刊记者", "本刊讯", "佚名", "无"}
    authors_by_work: Dict[int, List[str]] = defaultdict(list)
    for r in author_rows:
        an = (r["author_name"] or "").strip()
        if an and an not in _NOISE_AUTH:
            authors_by_work[int(r["work_id"])].append(an)

    # Distribute works into the 3 tiers
    tier_works: Dict[str, List[int]] = {k: [] for k in tier_keys}
    tier_journals: Dict[str, set] = {k: set() for k in tier_keys}
    tier_author_works: Dict[str, Counter] = {k: Counter() for k in tier_keys}
    tier_author_cites: Dict[str, Counter] = {k: Counter() for k in tier_keys}
    author_inst: Dict[str, str] = {}
    author_prov: Dict[str, str] = {}

    for r in work_meta_rows:
        wid = int(r["id"])
        ct = r["ct"] or ""
        is_c = ("CSSCI" in ct) and ("CSSCI扩" not in ct) and ("非当前CSSCI" not in ct)
        is_pku = "北核" in ct
        is_cext = "CSSCI扩" in ct
        if compare_mode == "exclusive":
            buckets = ["cssci"] if is_c else (["pkucore_only"] if (is_pku or is_cext) else ["general"])
        else:
            buckets = []
            if is_c:
                buckets.append("cssci")
            if is_pku:
                buckets.append("pkucore")
            if (not is_c) and (not is_pku) and (not is_cext):
                buckets.append("general")
        alist = list(dict.fromkeys(authors_by_work.get(wid, [])))
        inst = r["first_institution"] or ""
        prov = r["province"] or ""
        cites = int(r["citations"] or 0)
        for tk in buckets:
            tier_works[tk].append(wid)
            tier_journals[tk].add(r["journal_name"])
            for an in alist:
                tier_author_works[tk][an] += 1
                tier_author_cites[tk][an] += cites
                if inst and an not in author_inst:
                    author_inst[an] = inst
                if prov and an not in author_prov:
                    author_prov[an] = prov

    # Cross-tier author sets & bridge identification
    author_sets: Dict[str, set] = {tk: set(tier_author_works[tk].keys()) for tk in tier_keys}
    k0, k1, k2 = tier_keys[0], tier_keys[1], tier_keys[2]
    all_authors_union = author_sets[k0] | author_sets[k1] | author_sets[k2]
    bridge_map: Dict[str, List[str]] = {}
    for an in all_authors_union:
        present = [tk for tk in tier_keys if an in author_sets[tk]]
        if len(present) >= 2:
            bridge_map[an] = present

    def _jaccard(s1: set, s2: set) -> Tuple[int, float]:
        inter = len(s1 & s2)
        uni = len(s1 | s2)
        return inter, round(inter / uni, 4) if uni else 0.0

    c_p_n, c_p_j = _jaccard(author_sets[k0], author_sets[k1])
    c_g_n, c_g_j = _jaccard(author_sets[k0], author_sets[k2])
    p_g_n, p_g_j = _jaccard(author_sets[k1], author_sets[k2])
    all_three = author_sets[k0] & author_sets[k1] & author_sets[k2]

    # Top bridge scholars spanning CSSCI & non-CSSCI (or multi-tier)
    bridge_scholars = []
    for an, tlist in bridge_map.items():
        tot_w = sum(tier_author_works[tk][an] for tk in tier_keys)
        bridge_scholars.append(
            {
                "name": an,
                "institution": author_inst.get(an, ""),
                "province": author_prov.get(an, ""),
                "tiers": tlist,
                "tier_count": len(tlist),
                "total_works": tot_w,
                "counts": {tk: int(tier_author_works[tk][an]) for tk in tier_keys},
            }
        )
    bridge_scholars.sort(key=lambda x: (x["tier_count"], min(x["counts"][k0], max(x["counts"][k1], x["counts"][k2])), x["total_works"]), reverse=True)

    # Build per-tier topology metrics + interactive core co-authorship graph
    tiers_out = []
    for tk, label, desc, color, filter_code in tier_defs:
        wids = tier_works[tk]
        total_w = len(wids)
        with_auth = 0
        coauth_w = 0
        sum_auths = 0
        all_neighbors: Dict[str, set] = defaultdict(set)
        all_pairs: Counter = Counter()

        for wid in wids:
            alist = sorted(set(authors_by_work.get(wid, [])))
            if not alist:
                continue
            with_auth += 1
            sum_auths += len(alist)
            if len(alist) >= 2:
                coauth_w += 1
                # Cap extreme consortium edge explosion at first 12 authors per paper
                for a, b in itertools.combinations(alist[:12], 2):
                    all_pairs[(a, b)] += 1
                    all_neighbors[a].add(b)
                    all_neighbors[b].add(a)

        uniq_a = len(author_sets[tk])
        coauth_rate = round(coauth_w / with_auth, 4) if with_auth else 0.0
        avg_auths = round(sum_auths / with_auth, 2) if with_auth else 0.0
        avg_degree = round(sum(len(v) for v in all_neighbors.values()) / uniq_a, 2) if uniq_a else 0.0
        multi_author_scholars = sum(1 for v in all_neighbors.values() if v)
        collab_scholar_rate = round(multi_author_scholars / uniq_a, 4) if uniq_a else 0.0

        # Core subgraph (Top 50 prolific authors in this tier)
        top_authors = [name for name, _ in tier_author_works[tk].most_common(50)]
        top_set = set(top_authors)
        core_pair_c: Counter = Counter()
        for (a, b), cnt in all_pairs.items():
            if a in top_set and b in top_set:
                core_pair_c[(a, b)] = cnt

        top_links = [{"source": a, "target": b, "works": int(c)} for (a, b), c in core_pair_c.most_common(75)]
        conn_nodes = {l["source"] for l in top_links} | {l["target"] for l in top_links}
        # Show connected core authors first; if sparse, keep top 25 authors so graph isn't blank
        display_names = [a for a in top_authors if a in conn_nodes] if len(conn_nodes) >= 6 else top_authors[:25]
        disp_set = set(display_names)
        display_links = [l for l in top_links if l["source"] in disp_set and l["target"] in disp_set]

        comp_cnt, giant_share = _graph_components_metrics(display_names, [(l["source"], l["target"]) for l in display_links])
        max_possible_edges = len(display_names) * (len(display_names) - 1) / 2
        core_density = round(len(display_links) / max_possible_edges, 4) if max_possible_edges > 0 else 0.0

        node_deg: Counter = Counter()
        for l in display_links:
            node_deg[l["source"]] += 1
            node_deg[l["target"]] += 1

        nodes = [
            {
                "id": an,
                "name": an,
                "works": int(tier_author_works[tk][an]),
                "citations": int(tier_author_cites[tk][an]),
                "degree": int(node_deg[an]),
                "total_coauthors": len(all_neighbors.get(an, ())),
                "institution": author_inst.get(an, ""),
                "province": author_prov.get(an, ""),
                "is_bridge": an in bridge_map,
                "bridge_tiers": bridge_map.get(an, [tk]),
            }
            for an in display_names
        ]
        top_pairs_global = [
            {"a": a, "b": b, "works": int(c)}
            for (a, b), c in all_pairs.most_common(6)
        ]

        tiers_out.append(
            {
                "tier_key": tk,
                "filter_code": filter_code,
                "label": label,
                "desc": desc,
                "color": color,
                "journal_count": len(tier_journals[tk]),
                "works": total_w,
                "works_with_authors": with_auth,
                "unique_authors": uniq_a,
                "coauthored_works": coauth_w,
                "coauth_rate": coauth_rate,
                "single_author_rate": round(1.0 - coauth_rate, 4) if with_auth else 0.0,
                "avg_authors_per_work": avg_auths,
                "avg_degree": avg_degree,
                "collab_scholar_rate": collab_scholar_rate,
                "core_nodes_count": len(nodes),
                "core_edges_count": len(display_links),
                "core_density": core_density,
                "components_count": comp_cnt,
                "giant_component_share": giant_share,
                "bridge_authors_in_tier": sum(1 for an in author_sets[tk] if an in bridge_map),
                "top_pairs": top_pairs_global,
                "coauth_graph": {"nodes": nodes, "links": display_links},
            }
        )

    # Auto-generated comparative insights grounded directly in the computed numbers
    t_c, t_p, t_g = tiers_out[0], tiers_out[1], tiers_out[2]
    insights: List[str] = []
    if t_c["works_with_authors"] and t_g["works_with_authors"]:
        diff_pp = (t_c["coauth_rate"] - t_g["coauth_rate"]) * 100
        direction = "高于" if diff_pp >= 0 else "低于"
        insights.append(
            f"合著率分化：{t_c['label']}合著率 {t_c['coauth_rate']*100:.1f}%（篇均 {t_c['avg_authors_per_work']} 人），"
            f"{t_p['label']} {t_p['coauth_rate']*100:.1f}%（篇均 {t_p['avg_authors_per_work']} 人），"
            f"{t_g['label']} {t_g['coauth_rate']*100:.1f}%（篇均 {t_g['avg_authors_per_work']} 人）——"
            f"C 刊合著率{direction}普刊 {abs(diff_pp):.1f} 个百分点。"
        )
    if t_c["core_nodes_count"] and t_g["core_nodes_count"]:
        insights.append(
            f"网络抱团形态：{t_c['label']}核心网最大连通团占 {t_c['giant_component_share']*100:.1f}%（人均合作者 {t_c['avg_degree']} 人、{t_c['components_count']} 个社群），"
            f"而{t_g['label']}最大连通团占 {t_g['giant_component_share']*100:.1f}%（人均合作者 {t_g['avg_degree']} 人、{t_g['components_count']} 个社群）。"
        )
    insights.append(
        f"共同体分层：同时活跃在 {t_c['label']} 与 {t_g['label']} 的跨层学者仅 {c_g_n:,} 人（Jaccard 重合率 {c_g_j*100:.1f}%），"
        f"横跨全部三层的全梯队桥接学者共 {len(all_three):,} 人。"
    )

    payload = {
        "compare_mode": compare_mode,
        "from_year": from_year,
        "to_year": to_year,
        "scope_mode": scope_mode,
        "tiers": tiers_out,
        "overlap": {
            "cssci_vs_pku": {"count": c_p_n, "jaccard": c_p_j, "labels": [t_c["label"], t_p["label"]]},
            "cssci_vs_general": {"count": c_g_n, "jaccard": c_g_j, "labels": [t_c["label"], t_g["label"]]},
            "pku_vs_general": {"count": p_g_n, "jaccard": p_g_j, "labels": [t_p["label"], t_g["label"]]},
            "all_three_count": len(all_three),
            "bridge_total": len(bridge_map),
        },
        "bridge_scholars": bridge_scholars[:16],
        "insights": insights,
    }
    _cache_set(key, payload)
    return payload


def get_cn_funds_and_cited(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    metric: str = "citations",
    data_mode: str = "all",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    key = f"fc|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{metric}|{data_mode}|{index_tier}|{article_type}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, data_mode=data_mode,
    )
    order = "w.downloads DESC, w.citations DESC" if metric == "downloads" else ("w.pub_year DESC, w.citations DESC" if metric == "recent" else "w.citations DESC, w.downloads DESC")
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        cov = _compute_metadata_coverage(conn, where, params)

        # Theories & Methods breakdown for the unified Theory/Method/Funds tab
        th_rows = conn.execute(
            f"SELECT wth.theory_code, COUNT(DISTINCT w.id) AS works {_base_from()} JOIN cn_work_theories wth ON wth.work_id = w.id WHERE {where} GROUP BY wth.theory_code",
            params,
        ).fetchall()
        th_map = {r["theory_code"]: int(r["works"]) for r in th_rows}
        theories = [
            {"code": c, "name": n, "works": th_map.get(c, 0), "share": round(th_map.get(c, 0) / max(total_works, 1), 4)}
            for c, n, _ in CN_THEORIES
        ]
        theories.sort(key=lambda x: x["works"], reverse=True)

        m_rows = conn.execute(
            f"SELECT wm.method_code, COUNT(DISTINCT w.id) AS works {_base_from()} JOIN cn_work_methods wm ON wm.work_id = w.id WHERE {where} GROUP BY wm.method_code",
            params,
        ).fetchall()
        m_map = {r["method_code"]: int(r["works"]) for r in m_rows}
        methods = [
            {"code": c, "name": n, "works": m_map.get(c, 0), "share": round(m_map.get(c, 0) / max(total_works, 1), 4)}
            for c, n, _ in CN_METHODS
        ]
        methods.sort(key=lambda x: x["works"], reverse=True)

        f_rows = conn.execute(
            f"SELECT w.fund_level, COUNT(*) AS works, COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations {_base_from()} WHERE {where} GROUP BY w.fund_level",
            params,
        ).fetchall()
        f_map = {r["fund_level"]: dict(r) for r in f_rows}
        fund_ident_denom = max(int(cov.get("fund_identifiable") or 0), 1)
        fund_cov_denom = max(int(cov.get("fund_covered") or 0), 1)
        fund_breakdown = [
            {
                "code": code,
                "label": label,
                "works": int(f_map[code]["works"]) if code in f_map else 0,
                "share": round((int(f_map[code]["works"]) if code in f_map else 0) / max(total_works, 1), 4),
                "identifiable_share": round((int(f_map[code]["works"]) if code in f_map else 0) / fund_ident_denom, 4) if code != "unknown" else None,
                "funded_share": round((int(f_map[code]["works"]) if code in f_map else 0) / fund_cov_denom, 4) if code in CN_FUNDED_CODES else None,
                "mean_citations": float(f_map[code]["mean_citations"]) if code in f_map else 0.0,
            }
            for code, label in CN_FUND_LEVELS.items()
        ]
        fa_rows = conn.execute(
            f"""
            SELECT w.pub_year AS year,
                   COUNT(*) AS total,
                   SUM(CASE WHEN w.fund_level = 'nssfc' THEN 1 ELSE 0 END) AS nssfc,
                   SUM(CASE WHEN w.fund_level = 'nsfc' THEN 1 ELSE 0 END) AS nsfc,
                   SUM(CASE WHEN w.fund_level = 'moe' THEN 1 ELSE 0 END) AS moe,
                   SUM(CASE WHEN w.fund_level = 'provincial' THEN 1 ELSE 0 END) AS provincial,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS funded,
                   SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS checked
            {_base_from()}
            WHERE {where} AND w.pub_year > 0
            GROUP BY w.pub_year ORDER BY w.pub_year
            """,
            params,
        ).fetchall()
        fund_annual = [
            {
                **dict(r),
                "funded_rate": round(int(r["funded"]) / int(r["checked"]), 4) if int(r["checked"] or 0) > 0 else None,
            }
            for r in fa_rows
        ]
        items = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.core_tier, w.pub_year, w.authors_json,
                   w.first_institution, w.province, w.fund_level, w.fund_raw, w.citations, w.downloads,
                   w.doi, w.cnki_url, w.article_type, w.research_object
            {_base_from()}
            WHERE {where}
            ORDER BY {order}
            LIMIT 60
            """,
            params,
        ).fetchall()
        scatter = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.citations, w.downloads
            {_base_from()}
            WHERE {where} AND (w.citations > 0 OR w.downloads > 0)
            ORDER BY (w.citations * 20 + w.downloads) DESC
            LIMIT 120
            """,
            params,
        ).fetchall()

    out_items = []
    for r in items:
        d = dict(r)
        d["authors"] = json.loads(d.pop("authors_json") or "[]")
        d["layer_code"] = CN_LAYERS.get(d["layer"], {}).get("code", d["layer"])
        d["fund_label"] = CN_FUND_LEVELS.get(d["fund_level"], d["fund_level"])
        d["article_type_label"] = CN_ARTICLE_TYPE_LABELS.get(d.get("article_type") or "", "")
        out_items.append(d)

    payload = {
        "total_works": total_works,
        "metadata_coverage": cov,
        "theories": theories,
        "methods": methods,
        "fund_breakdown": fund_breakdown,
        "fund_annual": fund_annual,
        "items": out_items,
        "scatter": [dict(r) for r in scatter],
    }
    _cache_set(key, payload)
    return payload


def get_cn_compare_intl(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    method_code: str = "",
    fund_level: str = "",
    data_mode: str = "all",
    index_tier: str = "",
    article_type: str = "",
) -> Dict[str, Any]:
    """Verified Sino-Foreign comparison using single-pass distinct work_id counting on verified T01–T28 codes + 4-orientation profile."""
    from ..frontier.analytics import _filters as intl_filters
    from ..frontier.analytics import _base_joins as intl_base_joins
    from ..frontier.db import get_frontier_db

    ckey = f"cmp|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{data_mode}|{index_tier}|{article_type}"
    cached = _cache_get(ckey)
    if cached:
        return cached

    where, params = _filters(
        article_type=article_type,
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, data_mode=data_mode,
    )
    cn_topic_to_buckets: Dict[str, List[str]] = defaultdict(list)
    for tc, _, b, _ in CN_TOPICS:
        cn_topic_to_buckets[tc].append(b)

    with get_cn_frontier_db() as conn:
        cn_total = int(conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0])
        cn_bucket_sets: Dict[str, set] = defaultdict(set)
        for wid, tc in conn.execute(
            f"SELECT w.id, wt.topic_code {_base_from()} JOIN cn_work_topics wt ON wt.work_id = w.id WHERE {where}",
            params,
        ).fetchall():
            for b in cn_topic_to_buckets.get(tc, ()):
                cn_bucket_sets[b].add(wid)
        cn_bucket_counts: Dict[str, int] = {b: len(cn_bucket_sets.get(b, ())) for b, _, _, _, _ in SINO_FOREIGN_COMPARE_BUCKETS}

        cn_orient_rows = conn.execute(
            f"SELECT w.research_orientation, COUNT(*) AS cnt {_base_from()} WHERE {where} GROUP BY w.research_orientation",
            params,
        ).fetchall()
        cn_orient_map = {r["research_orientation"]: int(r["cnt"]) for r in cn_orient_rows}

    # Query International L1+L2 corpus directly in ONE pass with strict work_id deduplication — ZERO double-counting!
    intl_topic_to_buckets: Dict[str, List[str]] = defaultdict(list)
    for bcode, _, intl_codes, comp_status, _ in SINO_FOREIGN_COMPARE_BUCKETS:
        if intl_codes and comp_status != "unmapped":
            for ic in intl_codes:
                intl_topic_to_buckets[ic].append(bcode)

    intl_where, intl_params = intl_filters("filtered", from_year, to_year, ["article", "review"])
    with get_frontier_db() as iconn:
        intl_total = int(iconn.execute(f"SELECT COUNT(*) {intl_base_joins()} WHERE {intl_where}", intl_params).fetchone()[0])
        intl_bucket_sets: Dict[str, set] = defaultdict(set)
        for wid, ic in iconn.execute(
            f"SELECT w.id, wt.topic_code {intl_base_joins()} JOIN frontier_work_topics wt ON wt.work_id = w.id WHERE {intl_where}",
            intl_params,
        ).fetchall():
            for b in intl_topic_to_buckets.get(ic, ()):
                intl_bucket_sets[b].add(wid)
        intl_bucket_counts: Dict[str, Optional[int]] = {
            bcode: (None if (not intl_codes or comp_status == "unmapped") else len(intl_bucket_sets.get(bcode, ())))
            for bcode, _, intl_codes, comp_status, _ in SINO_FOREIGN_COMPARE_BUCKETS
        }
        intl_orient_rows = iconn.execute(
            f"""
            SELECT o.orientation, COUNT(DISTINCT w.id) AS cnt
            {intl_base_joins()}
            JOIN frontier_research_orientations o ON o.work_id = w.id AND o.is_primary = 1
            WHERE {intl_where}
            GROUP BY o.orientation
            """,
            intl_params,
        ).fetchall()
        intl_orient_map = {r["orientation"]: int(r["cnt"]) for r in intl_orient_rows}

    rows = []
    for bcode, label, intl_codes, comp_status, comp_note in SINO_FOREIGN_COMPARE_BUCKETS:
        cn_w = cn_bucket_counts.get(bcode, 0)
        cn_s = round(cn_w / max(cn_total, 1), 4) if cn_total else 0.0
        intl_w = intl_bucket_counts.get(bcode)
        if intl_w is None:
            intl_s = None
            diff_val = None
        else:
            intl_s = round(intl_w / max(intl_total, 1), 4) if intl_total else 0.0
            diff_val = round(cn_s - intl_s, 4)
        rows.append(
            {
                "bucket": bcode,
                "label": label,
                "comparability": comp_status,
                "comparability_note": comp_note,
                "intl_topic_codes": intl_codes,
                "cn_works": cn_w,
                "cn_share": cn_s,
                "intl_works": intl_w,
                "intl_share": intl_s,
                "diff_cn_minus_intl": diff_val,
            }
        )
    # Sort direct & partial comparable buckets by diff descending, keeping unmapped cleanly at the bottom
    rows.sort(key=lambda x: (x["comparability"] == "unmapped", -(x["diff_cn_minus_intl"] if x["diff_cn_minus_intl"] is not None else -99)))

    cn_orient_valid = sum(cn_orient_map.get(ocode, 0) for ocode, _, _ in CN_ORIENTATIONS)
    orientation_compare = [
        {
            "code": ocode,
            "label": olabel,
            "cn_works": cn_orient_map.get(ocode, 0),
            "cn_share": round(cn_orient_map.get(ocode, 0) / max(cn_orient_valid, 1), 4) if cn_orient_valid else 0.0,
            "intl_works": intl_orient_map.get(ocode, 0),
            "intl_share": round(intl_orient_map.get(ocode, 0) / max(intl_total, 1), 4) if intl_total else 0.0,
        }
        for ocode, olabel, _ in CN_ORIENTATIONS
    ]

    filter_applied = bool(domain_code or method_code or fund_level or article_type or index_tier
                          or exclude_general or exclude_lis or exclude_comm or scope_mode != "filtered" or data_mode != "all")
    filter_note = (
        "已同步应用国内筛选条件（研究取向按已判定题录分母计算，国际侧保持 L1+L2 同年份参照）"
        if filter_applied
        else f"同年份可比口径，多议题按论文 ID 去重；研究取向基于有效已判定样本 {cn_orient_valid:,} 篇（不含目录待补摘要项）"
    )

    payload = {
        "from_year": from_year,
        "to_year": to_year,
        "cn_total_works": cn_total,
        "cn_orient_valid_works": cn_orient_valid,
        "intl_total_works": intl_total,
        "filter_applied": filter_applied,
        "filter_note": filter_note,
        "items": rows,
        "orientation_compare": orientation_compare,
    }
    _cache_set(ckey, payload)
    return payload


def get_cn_quality_matrix(from_year: int = 2016, to_year: int = 2026, data_mode: str = "all") -> Dict[str, Any]:
    """49-journal x year coverage heatmap matrix + per-journal metadata completeness audit."""
    key = f"qm_abs|{from_year}|{to_year}|{data_mode}"
    cached = _cache_get(key)
    if cached:
        return cached

    tier_sql = " AND w.data_tier = 'full_meta'" if data_mode == "full_meta" else (" AND w.data_tier = 'toc_catalog'" if data_mode == "toc_catalog" else "")
    years = list(range(from_year, to_year + 1))
    with get_cn_frontier_db() as conn:
        j_rows = conn.execute(
            "SELECT id, name, issn, layer, core_tier, publisher, enabled FROM cn_journals WHERE enabled = 1 ORDER BY layer, name"
        ).fetchall()
        cell_rows = conn.execute(
            f"""
            SELECT w.journal_name, w.pub_year AS year,
                   COUNT(*) AS total,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS included
            {_base_from()}
            WHERE (j.id IS NULL OR j.enabled = 1) AND w.pub_year BETWEEN ? AND ?{tier_sql}
            GROUP BY w.journal_name, w.pub_year
            """,
            [from_year, to_year],
        ).fetchall()
        audit_rows = conn.execute(
            f"""
            SELECT w.journal_name,
                   COUNT(*) AS raw_works,
                   SUM(CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) AS full_meta_works,
                   SUM(CASE WHEN w.data_tier = 'toc_catalog' THEN 1 ELSE 0 END) AS toc_catalog_works,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS included_works,
                   MIN(CASE WHEN w.pub_year > 0 THEN w.pub_year END) AS min_year,
                   MAX(CASE WHEN w.pub_year > 0 THEN w.pub_year END) AS max_year,
                   COUNT(DISTINCT CASE WHEN w.pub_year BETWEEN ? AND ? THEN w.pub_year END) AS years_covered,
                   SUM(CASE WHEN length(w.abstract) >= 15 THEN 1 ELSE 0 END) AS abs_cnt,
                   SUM(CASE WHEN w.keywords_json != '[]' AND w.keywords_json != '' THEN 1 ELSE 0 END) AS kw_cnt,
                   SUM(CASE WHEN w.first_institution != '' THEN 1 ELSE 0 END) AS inst_cnt,
                   SUM(CASE WHEN w.citations > 0 THEN 1 ELSE 0 END) AS cite_cnt,
                   SUM(CASE WHEN w.downloads > 0 THEN 1 ELSE 0 END) AS dl_cnt,
                   SUM(CASE WHEN {_FUNDED_SQL} THEN 1 ELSE 0 END) AS fund_cnt,
                   SUM(CASE WHEN {_FUND_CHECKED_SQL} THEN 1 ELSE 0 END) AS fund_chk_cnt
            {_base_from()}
            WHERE (j.id IS NULL OR j.enabled = 1) AND w.pub_year BETWEEN ? AND ?{tier_sql}
            GROUP BY w.journal_name
            """,
            [from_year, to_year, from_year, to_year],
        ).fetchall()
        global_cov = _compute_metadata_coverage(
            conn,
            f"(j.id IS NULL OR j.enabled = 1) AND w.pub_year BETWEEN ? AND ?{tier_sql}",
            [from_year, to_year],
        )

    cells_by_j: Dict[str, Dict[int, Dict[str, int]]] = defaultdict(dict)
    for r in cell_rows:
        tot = int(r["total"] or 0)
        inc = int(r["included"] or 0)
        cells_by_j[r["journal_name"]][int(r["year"])] = {"all": tot, "in": inc, "out": max(tot - inc, 0)}
    audit_by_j = {r["journal_name"]: dict(r) for r in audit_rows}

    matrix_rows = []
    year_totals = {y: {"all": 0, "in": 0, "out": 0} for y in years}
    active_j_count = 0
    recent_active_count = 0

    for j in j_rows:
        name = j["name"]
        cfg = _JOURNAL_META_BY_NAME.get(name, {})
        au = audit_by_j.get(name) or {}
        raw_w = int(au.get("raw_works") or 0)
        inc_w = int(au.get("included_works") or 0)
        if raw_w > 0:
            active_j_count += 1
        y_map: Dict[str, Dict[str, int]] = {}
        has_recent = False
        for y in years:
            c = cells_by_j.get(name, {}).get(y, {"all": 0, "in": 0, "out": 0})
            y_map[str(y)] = c
            year_totals[y]["all"] += c["all"]
            year_totals[y]["in"] += c["in"]
            year_totals[y]["out"] += c["out"]
            if 2024 <= y <= 2026 and c["all"] > 0:
                has_recent = True
        if has_recent:
            recent_active_count += 1

        def _pct(v: int) -> float:
            return round(v / raw_w, 4) if raw_w else 0.0

        matrix_rows.append(
            {
                "journal_id": int(j["id"]),
                "name": name,
                "layer": j["layer"],
                "layer_code": CN_LAYERS.get(j["layer"], {}).get("code", j["layer"]),
                "core_tier": j["core_tier"] or "",
                "founded_year": int(cfg.get("founded_year") or 0),
                "hybrid_filter": bool(cfg.get("hybrid_filter")),
                "has_oa_portal": bool(cfg.get("oa_archive_url")),
                "has_openalex": bool(cfg.get("openalex_source_id")),
                "raw_works": raw_w,
                "full_meta_works": int(au.get("full_meta_works") or 0),
                "toc_catalog_works": int(au.get("toc_catalog_works") or 0),
                "included_works": inc_w,
                "issn": j["issn"] or "",
                "inclusion_rate": _pct(inc_w),
                "min_year": au.get("min_year") or 0,
                "max_year": au.get("max_year") or 0,
                "years_covered": int(au.get("years_covered") or 0),
                "abstract_covered": int(au.get("abs_cnt") or 0),
                "abstract_rate": _pct(int(au.get("abs_cnt") or 0)),
                "keyword_rate": _pct(int(au.get("kw_cnt") or 0)),
                "inst_rate": _pct(int(au.get("inst_cnt") or 0)),
                "citation_rate": _pct(int(au.get("cite_cnt") or 0)),
                "download_rate": _pct(int(au.get("dl_cnt") or 0)),
                "fund_checked_works": int(au.get("fund_chk_cnt") or 0),
                "fund_rate": round(int(au.get("fund_cnt") or 0) / int(au["fund_chk_cnt"]), 4) if int(au.get("fund_chk_cnt") or 0) > 0 else None,
                "fund_raw_rate": _pct(int(au.get("fund_cnt") or 0)),
                "by_year": y_map,
            }
        )

    payload = {
        "from_year": from_year,
        "to_year": to_year,
        "years": years,
        "enabled_journals": len(j_rows),
        "active_journals": active_j_count,
        "recent_2024_2026_journals": recent_active_count,
        "global_coverage": global_cov,
        "year_totals": {str(y): year_totals[y] for y in years},
        "journals": matrix_rows,
    }
    _cache_set(key, payload)
    return payload


def _works_query(layer: str = "", sort_by: str = "year_desc", **filters):
    where, params = _filters(layers=[layer] if layer else None, **filters)
    order_sql = (
        "w.citations DESC, w.downloads DESC, w.pub_year DESC, w.id DESC"
        if sort_by == "citations"
        else ("w.downloads DESC, w.citations DESC, w.pub_year DESC, w.id DESC" if sort_by == "downloads" else "w.pub_year DESC, w.citations DESC, w.downloads DESC, w.id DESC")
    )
    sql = f"""
        SELECT w.id, w.title, w.journal_name, w.layer, {_CORE_TIER_EXPR} AS core_tier, w.pub_year, w.pub_date,
               w.issue, w.pages, w.column_name, w.data_tier,
               w.authors_json, w.institutions_json, w.first_institution, w.province, w.inst_type,
               w.keywords_json, CASE WHEN af.display_ok=0 THEN '' ELSE w.abstract END AS abstract,
               af.source AS abstract_source, af.source_url AS abstract_url, af.license_url AS abstract_license,
               af.display_ok AS abstract_public, w.fund_raw, w.fund_level, w.citations, w.downloads,
               w.doi, w.cnki_url, w.pub_relevance, w.article_type, w.research_object, w.research_orientation,
               w.disciplines_json, w.theories_json,
               ({_EFFECTIVE_SCOPE_SQL}) AS effective_scope, w.scope_reason
        {_base_from()}
        LEFT JOIN cn_abstract_fills af ON af.work_id=w.id
        WHERE {where}
        ORDER BY {order_sql}
    """
    return sql, where, params


def _work_item(r) -> Dict[str, Any]:
    d = dict(r)
    d["authors"] = json.loads(d.pop("authors_json") or "[]")
    d["institutions"] = json.loads(d.pop("institutions_json") or "[]")
    d["keywords"] = json.loads(d.pop("keywords_json") or "[]")
    d["disciplines"] = json.loads(d.pop("disciplines_json") or "[]")
    d["theories"] = json.loads(d.pop("theories_json") or "[]")
    d["layer_code"] = CN_LAYERS.get(d["layer"], {}).get("code", d["layer"])
    d["layer_label"] = CN_LAYERS.get(d["layer"], {}).get("short", d["layer"])
    itier = classify_index_tier(d.get("core_tier") or "")
    d["index_tier"] = itier
    d["index_tier_label"] = CN_INDEX_TIERS[itier]["short"]
    d["fund_label"] = CN_FUND_LEVELS.get(d["fund_level"], d["fund_level"])
    d["relevance_label"] = CN_RELEVANCE_LEVELS.get(d.get("pub_relevance") or "", "")
    d["article_type_label"] = CN_ARTICLE_TYPE_LABELS.get(d.get("article_type") or "", "")
    d["object_label"] = CN_RESEARCH_OBJECT_LABELS.get(d.get("research_object") or "", "")
    d["orientation_label"] = CN_ORIENTATION_LABELS.get(d.get("research_orientation") or "", "")
    d["discipline_labels"] = [CN_DISCIPLINE_LABELS.get(c, c) for c in d["disciplines"]]
    return d


def list_cn_works(
    scope_mode: str = "filtered", from_year: int = 2016, to_year: int = 2026,
    *, page: int = 1, per_page: int = 25, **filters,
) -> Dict[str, Any]:
    sql, where, params = _works_query(scope_mode=scope_mode, from_year=from_year, to_year=to_year, **filters)
    offset = (max(page, 1) - 1) * per_page
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN")
        total = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        rows = conn.execute(sql + " LIMIT ? OFFSET ?", params + [per_page, offset]).fetchall()
    return {"total": total, "page": page, "per_page": per_page, "items": [_work_item(r) for r in rows]}


def iter_cn_works(**filters):
    """Export the same ordered query from one SQLite snapshot without a row cap."""
    sql, _, params = _works_query(**filters)
    with get_cn_frontier_db() as conn:
        for row in conn.execute(sql, params):
            yield _work_item(row)


_REF_TYPE_LABELS_ZH = {
    "journal": "期刊论文 [J]",
    "book": "学术专著/图书 [M]",
    "policy_web": "政策/标准/报告/网络 [EB/OL·N·R]",
    "thesis": "博硕士学位论文 [D]",
    "conference": "会议论文集 [C]",
}


def get_cn_cross_citations(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    data_mode: str = "all",
    index_tier: str = "",
) -> Dict[str, Any]:
    """Cross-citation network, 4x4 layer matrix, external disciplinary knowledge inflow & top locally-cited works."""
    key = (
        f"cit|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|"
        f"{domain_code}|{article_type}|{fund_level}|{data_mode}|{index_tier}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        exclude_general=exclude_general,
        exclude_lis=exclude_lis,
        exclude_comm=exclude_comm,
        domain_code=domain_code,
        article_type=article_type,
        fund_level=fund_level,
        data_mode=data_mode,
        index_tier=index_tier,
    )

    with get_cn_frontier_db() as conn:
        # 1. Single-pass journal/layer/global coverage scan
        j_cov_rows = conn.execute(
            f"""
            SELECT w.journal_name, w.layer,
                   COUNT(*) AS total_works,
                   SUM(CASE WHEN w.references_parsed = 1 THEN 1 ELSE 0 END) AS parsed_works,
                   SUM(w.references_count) AS refs_sum
            {_base_from()} WHERE {where}
            GROUP BY w.journal_name, w.layer
            ORDER BY parsed_works DESC, total_works DESC
            """,
            params,
        ).fetchall()
        j_cov_map = {r["journal_name"]: dict(r) for r in j_cov_rows}
        total_works = sum(int(r["total_works"] or 0) for r in j_cov_rows)
        parsed_works = sum(int(r["parsed_works"] or 0) for r in j_cov_rows)
        layer_cov_map: Dict[str, Dict[str, int]] = {}
        for r in j_cov_rows:
            lc = layer_cov_map.setdefault(r["layer"], {"total_works": 0, "parsed_works": 0, "refs_sum": 0})
            lc["total_works"] += int(r["total_works"] or 0)
            lc["parsed_works"] += int(r["parsed_works"] or 0)
            lc["refs_sum"] += int(r["refs_sum"] or 0)

        # 2. Materialize only parsed works in slice into TEMP PK table so all edge aggregations avoid 233k scans
        conn.execute("DROP TABLE IF EXISTS temp._cit_slice")
        conn.execute("CREATE TEMP TABLE _cit_slice (id INTEGER PRIMARY KEY)")
        try:
            conn.execute(
                f"INSERT INTO temp._cit_slice (id) SELECT w.id {_base_from()} WHERE {where} AND w.references_parsed = 1",
                params,
            )

            edge_sum = conn.execute(
                """
                SELECT COUNT(*) AS total_edges,
                       SUM(CASE WHEN e.cited_layer != '' THEN 1 ELSE 0 END) AS internal_50_edges,
                       SUM(CASE WHEN e.cited_layer != '' AND e.citing_journal_name != e.cited_journal_name THEN 1 ELSE 0 END) AS cross_journal_edges,
                       SUM(CASE WHEN e.cited_work_id IS NOT NULL THEN 1 ELSE 0 END) AS linked_local_works,
                       SUM(CASE WHEN e.cited_layer = '' THEN 1 ELSE 0 END) AS external_edges
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                """
            ).fetchone()
            total_edges = int((edge_sum["total_edges"] if edge_sum else 0) or 0)
            internal_50_edges = int((edge_sum["internal_50_edges"] if edge_sum else 0) or 0)
            cross_journal_edges = int((edge_sum["cross_journal_edges"] if edge_sum else 0) or 0)
            linked_local_works = int((edge_sum["linked_local_works"] if edge_sum else 0) or 0)
            external_edges = int((edge_sum["external_edges"] if edge_sum else 0) or 0)

            # 4x4 layer citation matrix + external count in a single grouped query
            lm_all_rows = conn.execute(
                """
                SELECT e.citing_layer, e.cited_layer, COUNT(*) AS edges
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                GROUP BY e.citing_layer, e.cited_layer
                """
            ).fetchall()
            lm_rows = [r for r in lm_all_rows if r["cited_layer"] != ""]
            layer_ext_map = {r["citing_layer"]: int(r["edges"] or 0) for r in lm_all_rows if r["cited_layer"] == ""}

            jj_rows = conn.execute(
                """
                SELECT e.citing_journal_name AS src, e.citing_layer AS src_layer,
                       e.cited_journal_name AS dst, e.cited_layer AS dst_layer,
                       COUNT(*) AS edges
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                WHERE e.cited_layer != ''
                GROUP BY e.citing_journal_name, e.citing_layer, e.cited_journal_name, e.cited_layer
                """
            ).fetchall()

            rt_rows = conn.execute(
                """
                SELECT e.ref_type, COUNT(*) AS edges
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                GROUP BY e.ref_type ORDER BY edges DESC
                """
            ).fetchall()

            ext_disc_rows = conn.execute(
                """
                SELECT e.external_discipline, e.citing_layer, COUNT(*) AS edges
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                WHERE e.cited_layer = '' AND e.external_discipline != ''
                GROUP BY e.external_discipline, e.citing_layer
                """
            ).fetchall()

            top_ext_journals_rows = conn.execute(
                """
                SELECT e.cited_journal_name AS name, e.external_discipline AS discipline,
                       COUNT(*) AS edges, COUNT(DISTINCT e.citing_work_id) AS citing_papers
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                WHERE e.cited_layer = '' AND e.ref_type = 'journal' AND e.cited_journal_name != ''
                GROUP BY e.cited_journal_name
                ORDER BY edges DESC LIMIT 25
                """
            ).fetchall()

            top_books_rows = conn.execute(
                """
                SELECT MIN(e.cited_title) AS title,
                       MIN(e.cited_authors) AS authors,
                       MIN(e.cited_journal_name) AS publisher,
                       MAX(e.cited_year) AS cited_year,
                       MIN(e.external_discipline) AS discipline,
                       COUNT(*) AS cited_count
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                WHERE e.ref_type = 'book' AND e.cited_norm_title != '' AND LENGTH(e.cited_title) >= 2
                GROUP BY e.cited_norm_title
                ORDER BY cited_count DESC LIMIT 20
                """
            ).fetchall()

            top_local_rows = conn.execute(
                """
                SELECT w2.id AS work_id, w2.title, w2.journal_name, w2.layer, w2.pub_year, w2.authors_json,
                       COUNT(DISTINCT e.citing_work_id) AS local_citations,
                       COUNT(DISTINCT CASE WHEN e.citing_layer != w2.layer THEN e.citing_work_id END) AS cross_layer_citations,
                       COUNT(DISTINCT CASE WHEN e.citing_journal_name != w2.journal_name THEN e.citing_work_id END) AS cross_journal_citations
                FROM cn_citation_edges e
                JOIN temp._cit_slice s ON s.id = e.citing_work_id
                JOIN cn_works w2 ON w2.id = e.cited_work_id
                WHERE e.cited_work_id IS NOT NULL
                GROUP BY w2.id
                ORDER BY local_citations DESC, cross_journal_citations DESC, w2.pub_year DESC
                LIMIT 25
                """
            ).fetchall()
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._cit_slice")

    # Format 4x4 layer matrix
    lm_lookup: Dict[Tuple[str, str], int] = {(r["citing_layer"], r["cited_layer"]): int(r["edges"] or 0) for r in lm_rows}
    layer_matrix = []
    for cl in CN_LAYER_ORDER:
        row_cells = {dl: lm_lookup.get((cl, dl), 0) for dl in CN_LAYER_ORDER}
        int_sum = sum(row_cells.values())
        ext_cnt = layer_ext_map.get(cl, 0)
        tot_cnt = int_sum + ext_cnt
        cov_info = layer_cov_map.get(cl) or {}
        layer_matrix.append(
            {
                "layer": cl,
                "code": CN_LAYERS[cl]["code"],
                "label": CN_LAYERS[cl]["short"],
                "color": CN_LAYERS[cl]["color"],
                "total_works": int(cov_info.get("total_works") or 0),
                "parsed_works": int(cov_info.get("parsed_works") or 0),
                "internal_edges": int_sum,
                "external_edges": ext_cnt,
                "total_edges": tot_cnt,
                "cells": row_cells,
            }
        )

    # Journal node stats & cross-citation graph
    j_out_int: Counter = Counter()
    j_out_cross: Counter = Counter()
    j_in_int: Counter = Counter()
    j_in_cross: Counter = Counter()
    j_self: Counter = Counter()
    pair_edges: Dict[Tuple[str, str], Tuple[str, str, int]] = {}
    for r in jj_rows:
        src, sl, dst, dl, cnt = r["src"], r["src_layer"], r["dst"], r["dst_layer"], int(r["edges"] or 0)
        j_out_int[src] += cnt
        j_in_int[dst] += cnt
        if src == dst:
            j_self[src] += cnt
        else:
            j_out_cross[src] += cnt
            j_in_cross[dst] += cnt
            pair_edges[(src, dst)] = (sl, dl, cnt)

    active_j_set = set(j_out_int.keys()) | set(j_in_int.keys())
    ranked_journals = sorted(
        active_j_set,
        key=lambda jn: (
            (j_cov_map.get(jn, {}).get("parsed_works") or 0) > 0,
            j_out_cross[jn] + j_in_cross[jn],
            j_out_int[jn] + j_in_int[jn],
        ),
        reverse=True,
    )
    top_node_names = set(ranked_journals[:28])

    nodes = []
    for jn in ranked_journals:
        if jn not in top_node_names:
            continue
        meta_j = _JOURNAL_META_BY_NAME.get(jn, {})
        layer = (j_cov_map.get(jn) or {}).get("layer") or meta_j.get("layer") or "cn_l2_general"
        p_works = int((j_cov_map.get(jn) or {}).get("parsed_works") or 0)
        t_works = int((j_cov_map.get(jn) or {}).get("total_works") or 0)
        nodes.append(
            {
                "id": jn,
                "name": jn,
                "layer": layer,
                "layer_code": CN_LAYERS.get(layer, {}).get("code", layer),
                "color": CN_LAYERS.get(layer, {}).get("color", "#475569"),
                "total_works": t_works,
                "parsed_works": p_works,
                "out_internal": j_out_int[jn],
                "out_cross": j_out_cross[jn],
                "in_internal": j_in_int[jn],
                "in_cross": j_in_cross[jn],
                "self_cites": j_self[jn],
                "self_cite_rate": round(j_self[jn] / j_out_int[jn], 4) if j_out_int[jn] else 0.0,
                "degree_score": j_out_cross[jn] + j_in_cross[jn] + (10 if p_works else 0),
            }
        )

    links = []
    for (src, dst), (sl, dl, cnt) in sorted(pair_edges.items(), key=lambda kv: -kv[1][2]):
        if src in top_node_names and dst in top_node_names and cnt >= 1:
            links.append(
                {
                    "source": src,
                    "target": dst,
                    "value": cnt,
                    "src_layer": sl,
                    "dst_layer": dl,
                    "is_cross_layer": sl != dl,
                }
            )
            if len(links) >= 180:
                break

    # Journal matrix (top citing journals with parsed refs vs top cited CN journals)
    citing_matrix_j = [jn for jn in ranked_journals if int((j_cov_map.get(jn) or {}).get("parsed_works") or 0) > 0][:14]
    cited_matrix_j = sorted(active_j_set, key=lambda jn: (j_in_cross[jn], j_in_int[jn]), reverse=True)[:16]
    # Include citing journals in columns if needed for symmetry
    for cjn in citing_matrix_j:
        if cjn not in cited_matrix_j and len(cited_matrix_j) < 18:
            cited_matrix_j.append(cjn)

    edge_grid_lookup: Dict[Tuple[str, str], int] = {(r["src"], r["dst"]): int(r["edges"] or 0) for r in jj_rows}
    matrix_rows = []
    for sj in citing_matrix_j:
        s_layer = (j_cov_map.get(sj) or {}).get("layer") or (_JOURNAL_META_BY_NAME.get(sj) or {}).get("layer") or "cn_l2_general"
        matrix_rows.append(
            {
                "journal_name": sj,
                "layer": s_layer,
                "layer_code": CN_LAYERS.get(s_layer, {}).get("code", ""),
                "parsed_works": int((j_cov_map.get(sj) or {}).get("parsed_works") or 0),
                "out_internal": j_out_int[sj],
                "self_cite_rate": round(j_self[sj] / j_out_int[sj], 4) if j_out_int[sj] else 0.0,
                "cells": [edge_grid_lookup.get((sj, dj), 0) for dj in cited_matrix_j],
            }
        )

    # External discipline breakdown
    disc_totals: Counter = Counter()
    disc_by_layer: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in ext_disc_rows:
        ed = r["external_discipline"]
        cl = r["citing_layer"]
        c = int(r["edges"] or 0)
        disc_totals[ed] += c
        disc_by_layer[ed][cl] += c
    external_disciplines = [
        {
            "discipline": ed,
            "edges": cnt,
            "share": round(cnt / max(external_edges, 1), 4),
            "by_layer": {cl: disc_by_layer[ed].get(cl, 0) for cl in CN_LAYER_ORDER},
        }
        for ed, cnt in disc_totals.most_common()
    ]

    ref_types = [
        {
            "ref_type": r["ref_type"],
            "label": _REF_TYPE_LABELS_ZH.get(r["ref_type"], r["ref_type"]),
            "edges": int(r["edges"] or 0),
            "share": round(int(r["edges"] or 0) / max(total_edges, 1), 4),
        }
        for r in rt_rows
    ]

    top_local_works = []
    for r in top_local_rows:
        top_local_works.append(
            {
                "work_id": int(r["work_id"]),
                "title": r["title"],
                "journal_name": r["journal_name"],
                "layer": r["layer"],
                "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", ""),
                "pub_year": int(r["pub_year"] or 0),
                "authors": json.loads(r["authors_json"] or "[]")[:4],
                "local_citations": int(r["local_citations"] or 0),
                "cross_journal_citations": int(r["cross_journal_citations"] or 0),
                "cross_layer_citations": int(r["cross_layer_citations"] or 0),
            }
        )

    # Full 50-journal coverage list for transparency
    journal_coverage_table = []
    for jrow in sorted(j_cov_map.values(), key=lambda x: (-int(x["parsed_works"] or 0), -int(x["total_works"] or 0))):
        tw = int(jrow["total_works"] or 0)
        pw = int(jrow["parsed_works"] or 0)
        jn = jrow["journal_name"]
        journal_coverage_table.append(
            {
                "journal_name": jn,
                "layer": jrow["layer"],
                "layer_code": CN_LAYERS.get(jrow["layer"], {}).get("code", ""),
                "total_works": tw,
                "parsed_works": pw,
                "parse_rate": round(pw / max(tw, 1), 4),
                "refs_sum": int(jrow["refs_sum"] or 0),
                "in_internal": j_in_int[jn],
                "in_cross": j_in_cross[jn],
            }
        )

    payload = {
        "coverage": {
            "total_works": total_works,
            "parsed_works": parsed_works,
            "parse_rate": round(parsed_works / max(total_works, 1), 4),
            "total_edges": total_edges,
            "internal_50_edges": internal_50_edges,
            "cross_journal_edges": cross_journal_edges,
            "linked_local_works": linked_local_works,
            "external_edges": external_edges,
            "parsed_journals": sum(1 for x in journal_coverage_table if x["parsed_works"] > 0),
            "cited_target_journals": len(active_j_set),
            "by_layer": [
                {
                    "layer": row["layer"],
                    "code": row["code"],
                    "label": row["label"],
                    "total_works": row["total_works"],
                    "parsed_works": row["parsed_works"],
                    "parse_rate": round(row["parsed_works"] / max(row["total_works"], 1), 4),
                }
                for row in layer_matrix
            ],
            "journals": journal_coverage_table,
        },
        "layer_matrix": layer_matrix,
        "graph": {"nodes": nodes, "links": links},
        "journal_matrix": {
            "cited_columns": [
                {
                    "journal_name": jn,
                    "layer": (j_cov_map.get(jn) or {}).get("layer") or (_JOURNAL_META_BY_NAME.get(jn) or {}).get("layer") or "",
                    "layer_code": CN_LAYERS.get((j_cov_map.get(jn) or {}).get("layer") or (_JOURNAL_META_BY_NAME.get(jn) or {}).get("layer") or "", {}).get("code", ""),
                    "in_internal": j_in_int[jn],
                }
                for jn in cited_matrix_j
            ],
            "rows": matrix_rows,
        },
        "ref_types": ref_types,
        "external_disciplines": external_disciplines,
        "top_external_journals": [dict(r) for r in top_ext_journals_rows],
        "top_books": [dict(r) for r in top_books_rows],
        "top_local_works": top_local_works,
    }
    _cache_set(key, payload)
    return payload
