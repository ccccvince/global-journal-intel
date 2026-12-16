"""Read-model analytics for the Chinese Domestic Publishing Studies Frontier Workspace (CN-L1~CN-L4)."""

from __future__ import annotations

import itertools
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import (
    CN_DOMAINS,
    CN_DOMAIN_LABELS,
    CN_FUND_LEVELS,
    CN_LAYERS,
    CN_LAYER_ORDER,
    CN_METHODS,
    CN_METHOD_LABELS,
    CN_SCOPE_MODES,
    CN_TOPICS,
    INST_TYPE_RULES,
    SINO_FOREIGN_COMPARE_BUCKETS,
)
from .db import get_cn_frontier_db

CACHE_NS = "cn_v1:"

_EFFECTIVE_SCOPE_SQL = """
CASE
    WHEN w.human_final_scope IS NOT NULL AND w.human_final_scope != '' THEN w.human_final_scope
    ELSE w.scope_class
END
"""

_INST_TYPE_LABELS = {code: label for code, label, _ in INST_TYPE_RULES}
_INST_TYPE_LABELS["other"] = "其他/未详"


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


def _filters(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    layers: Optional[Sequence[str]] = None,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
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
) -> Tuple[str, List[Any]]:
    clauses = ["(w.pub_year = 0 OR w.pub_year BETWEEN ? AND ?)", "(j.id IS NULL OR j.enabled = 1)"]
    params: List[Any] = [from_year, to_year]

    if scope_mode == "core_only":
        clauses.append("w.layer = 'cn_l1_core'")
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    elif scope_mode == "publishing_only":
        clauses.append("w.layer IN ('cn_l1_core', 'cn_l2_general')")
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    elif scope_mode == "filtered":
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
    # reference: includes all enabled imported works (even out_of_scope/noise)

    if layers:
        valid = [l for l in layers if l in CN_LAYERS]
        if valid:
            clauses.append(f"w.layer IN ({','.join('?' for _ in valid)})")
            params.extend(valid)

    if exclude_general:
        clauses.append("w.layer != 'cn_l2_general'")
    if exclude_lis:
        clauses.append("w.layer != 'cn_l3_lis'")
    if exclude_comm:
        clauses.append("w.layer != 'cn_l4_comm'")

    if domain_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_domains wd WHERE wd.work_id = w.id AND wd.domain_code = ?)")
        params.append(domain_code)
    if topic_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_topics wt WHERE wt.work_id = w.id AND wt.topic_code = ?)")
        params.append(topic_code)
    if method_code:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_methods wm WHERE wm.work_id = w.id AND wm.method_code = ?)")
        params.append(method_code)
    if fund_level:
        clauses.append("w.fund_level = ?")
        params.append(fund_level)
    if province:
        clauses.append("(w.province = ? OR EXISTS (SELECT 1 FROM cn_work_institutions wi WHERE wi.work_id = w.id AND wi.province = ?))")
        params.extend([province, province])
    if inst_type:
        clauses.append("w.inst_type = ?")
        params.append(inst_type)
    if journal_id is not None:
        clauses.append("w.journal_id = ?")
        params.append(int(journal_id))
    if institution:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_institutions wi WHERE wi.work_id = w.id AND wi.institution_name = ?)")
        params.append(institution)
    if author_name:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_authors wa WHERE wa.work_id = w.id AND wa.author_name = ?)")
        params.append(author_name)
    if keyword:
        clauses.append("EXISTS (SELECT 1 FROM cn_work_keywords wk WHERE wk.work_id = w.id AND wk.keyword = ?)")
        params.append(keyword)
    if q:
        like = f"%{q.strip()}%"
        clauses.append("(w.title LIKE ? OR w.abstract LIKE ? OR w.keywords_json LIKE ? OR w.authors_json LIKE ? OR w.journal_name LIKE ?)")
        params.extend([like, like, like, like, like])

    return " AND ".join(clauses), params


def _base_from() -> str:
    return "FROM cn_works w LEFT JOIN cn_journals j ON j.id = w.journal_id"


def get_cn_meta() -> Dict[str, Any]:
    with get_cn_frontier_db() as conn:
        counts = conn.execute(
            f"""
            SELECT
                (SELECT COUNT(*) FROM cn_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE j.id IS NULL OR j.enabled = 1) AS total_works,
                (SELECT COUNT(*) FROM cn_works w LEFT JOIN cn_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR j.enabled = 1) AND ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing') AS core_works,
                (SELECT COUNT(*) FROM cn_journals WHERE enabled = 1) AS enabled_journals,
                (SELECT COUNT(*) FROM cn_import_batches) AS batch_count,
                (SELECT MIN(pub_year) FROM cn_works WHERE pub_year > 0) AS min_year,
                (SELECT MAX(pub_year) FROM cn_works WHERE pub_year > 0) AS max_year
            """
        ).fetchone()
        layer_journal_counts = {
            r["layer"]: int(r["cnt"])
            for r in conn.execute("SELECT layer, COUNT(*) AS cnt FROM cn_journals WHERE enabled = 1 GROUP BY layer").fetchall()
        }
        journals = conn.execute(
            "SELECT id, name, issn, layer, core_tier, publisher, enabled, note FROM cn_journals WHERE enabled = 1 ORDER BY layer, name"
        ).fetchall()
        latest_batch = conn.execute("SELECT * FROM cn_import_batches ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "counts": dict(counts),
        "layer_journal_counts": layer_journal_counts,
        "layers": CN_LAYERS,
        "layer_order": CN_LAYER_ORDER,
        "scope_modes": CN_SCOPE_MODES,
        "domains": [{"code": c, "name": n, "desc": d} for c, n, d, _ in CN_DOMAINS],
        "topics": [{"code": c, "name": n, "bucket": b} for c, n, b, _ in CN_TOPICS],
        "methods": [{"code": c, "name": n} for c, n, _ in CN_METHODS],
        "fund_levels": CN_FUND_LEVELS,
        "journals": [dict(j) for j in journals],
        "latest_batch": dict(latest_batch) if latest_batch else None,
    }


def _compute_cn_prisma(conn, from_year: int, to_year: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows = conn.execute(
        f"""
        SELECT w.layer, ({_EFFECTIVE_SCOPE_SQL}) AS eff, COUNT(*) AS cnt
        {_base_from()}
        WHERE (w.pub_year = 0 OR w.pub_year BETWEEN ? AND ?) AND (j.id IS NULL OR j.enabled = 1)
        GROUP BY w.layer, eff
        """,
        [from_year, to_year],
    ).fetchall()
    by_layer_raw: Counter = Counter()
    by_layer_in: Counter = Counter()
    noise_cnt = 0
    for r in rows:
        lyr = r["layer"]
        eff = r["eff"]
        cnt = int(r["cnt"])
        by_layer_raw[lyr] += cnt
        if eff == "core_publishing":
            by_layer_in[lyr] += cnt
        elif eff == "exclude_noise":
            noise_cnt += cnt
    total = sum(by_layer_raw.values())
    non_noise = max(total - noise_cnt, 0)
    pub_raw = by_layer_raw["cn_l1_core"] + by_layer_raw["cn_l2_general"]
    pub_in = by_layer_in["cn_l1_core"] + by_layer_in["cn_l2_general"]
    cross_raw = by_layer_raw["cn_l3_lis"] + by_layer_raw["cn_l4_comm"]
    cross_in = by_layer_in["cn_l3_lis"] + by_layer_in["cn_l4_comm"]
    core_total = sum(by_layer_in.values())

    prisma = [
        {"stage_order": 1, "stage_name": "原始导入总量（CN-L1～L4）", "input_count": total, "excluded_count": 0, "output_count": total},
        {"stage_order": 2, "stage_name": "研究文献门（剔除卷首语/书讯/征稿/广告）", "input_count": total, "excluded_count": noise_cnt, "output_count": non_noise},
        {"stage_order": 3, "stage_name": "CN-L1 出版核心 + CN-L2 出版普刊纳入", "input_count": pub_raw, "excluded_count": max(pub_raw - pub_in, 0), "output_count": pub_in},
        {"stage_order": 4, "stage_name": "CN-L3 图情 + CN-L4 新传交叉边界过滤纳入", "input_count": cross_raw, "excluded_count": max(cross_raw - cross_in, 0), "output_count": cross_in},
        {"stage_order": 5, "stage_name": "最终中国出版学核心分析集", "input_count": non_noise, "excluded_count": max(non_noise - core_total, 0), "output_count": core_total},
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
) -> Dict[str, Any]:
    key = f"ov|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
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
                       SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded_works,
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
            f"SELECT COUNT(DISTINCT wi.institution_name) {_base_from()} JOIN cn_work_institutions wi ON wi.work_id = w.id WHERE {where}",
            params,
        ).fetchone()[0]
        w_cnt = int(totals["works"] or 0)
        totals["funded_share"] = round(int(totals["funded_works"] or 0) / w_cnt, 4) if w_cnt else 0.0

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
            f"""
            SELECT wd.domain_code, COUNT(DISTINCT w.id) AS works
            {_base_from()}
            JOIN cn_work_domains wd ON wd.work_id = w.id
            WHERE {where}
            GROUP BY wd.domain_code
            """,
            params,
        ).fetchall()
        dom_map = {r["domain_code"]: int(r["works"]) for r in dom_rows}
        domains = [
            {"code": c, "name": n, "desc": d, "works": dom_map.get(c, 0), "share": round(dom_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, d, _ in CN_DOMAINS
        ]
        domains.sort(key=lambda x: x["works"], reverse=True)

        m_rows = conn.execute(
            f"""
            SELECT wm.method_code, COUNT(DISTINCT w.id) AS works
            {_base_from()}
            JOIN cn_work_methods wm ON wm.work_id = w.id
            WHERE {where}
            GROUP BY wm.method_code
            """,
            params,
        ).fetchall()
        m_map = {r["method_code"]: int(r["works"]) for r in m_rows}
        methods = [
            {"code": c, "name": n, "works": m_map.get(c, 0), "share": round(m_map.get(c, 0) / max(w_cnt, 1), 4)}
            for c, n, _ in CN_METHODS
        ]
        methods.sort(key=lambda x: x["works"], reverse=True)

        prisma, layer_purity = _compute_cn_prisma(conn, from_year, to_year)

    payload = {
        "totals": totals,
        "prisma": prisma,
        "layer_purity": layer_purity,
        "annual": [dict(r) for r in annual_rows],
        "domains": domains,
        "methods": methods,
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
) -> Dict[str, Any]:
    key = f"jt|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
    )
    r_start, r_yrs, b_start, b_yrs = _window_splits(from_year, to_year)
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        raw_by_j = {
            r["journal_name"]: int(r["cnt"])
            for r in conn.execute(
                f"SELECT w.journal_name, COUNT(*) AS cnt {_base_from()} WHERE (w.pub_year = 0 OR w.pub_year BETWEEN ? AND ?) AND (j.id IS NULL OR j.enabled = 1) GROUP BY w.journal_name",
                [from_year, to_year],
            ).fetchall()
        }
        j_rows = conn.execute(
            f"""
            SELECT COALESCE(w.journal_id, 0) AS journal_id, w.journal_name AS name, w.layer, COALESCE(j.core_tier, w.core_tier) AS core_tier,
                   COUNT(*) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   COALESCE(ROUND(AVG(w.downloads), 1), 0) AS mean_downloads,
                   SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded_works,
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
            d["funded_rate"] = round(d["funded_works"] / max(d["works"], 1), 4)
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

        # Keyword frequency & co-word network
        kw_rows = conn.execute(
            f"""
            SELECT wk.work_id, wk.keyword, COALESCE((SELECT wd.domain_code FROM cn_work_domains wd WHERE wd.work_id = w.id LIMIT 1), 'CD01') AS dom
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
        {"keyword": kw, "works": cnt, "domain": kw_dom[kw].most_common(1)[0][0] if kw_dom[kw] else "CD01"}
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
            "domain_label": CN_DOMAIN_LABELS.get(x["domain"], x["domain"]),
        }
        for x in top_kws[:32]
        if (not coword_links) or (x["keyword"] in connected)
    ]

    payload = {
        "total_works": total_works,
        "journals": journals,
        "topics": topics,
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
) -> Dict[str, Any]:
    key = f"ri|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{inst_type}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level, inst_type=inst_type,
    )
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        prov_rows = conn.execute(
            f"""
            SELECT w.province,
                   COUNT(*) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded_works,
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
                "share": round(int(r["works"]) / max(total_works, 1), 4),
                "mean_citations": float(r["mean_citations"] or 0),
                "funded_rate": round(int(r["funded_works"] or 0) / max(int(r["works"]), 1), 4),
                "l1_share": round(int(r["l1_works"] or 0) / max(int(r["works"]), 1), 4),
            }
            for r in prov_rows
        ]

        itype_rows = conn.execute(
            f"""
            SELECT w.inst_type, COUNT(*) AS works
            {_base_from()}
            WHERE {where}
            GROUP BY w.inst_type ORDER BY works DESC
            """,
            params,
        ).fetchall()
        inst_types = [
            {"code": r["inst_type"], "label": _INST_TYPE_LABELS.get(r["inst_type"], r["inst_type"]), "works": int(r["works"]), "share": round(int(r["works"]) / max(total_works, 1), 4)}
            for r in itype_rows
        ]

        inst_rows = conn.execute(
            f"""
            SELECT wi.institution_name AS name,
                   MAX(wi.province) AS province,
                   MAX(wi.inst_type) AS inst_type,
                   COUNT(DISTINCT w.id) AS works,
                   COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations,
                   SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded_works,
                   SUM(CASE WHEN w.layer = 'cn_l1_core' THEN 1 ELSE 0 END) AS l1_works
            {_base_from()}
            JOIN cn_work_institutions wi ON wi.work_id = w.id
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
                "funded_rate": round(int(r["funded_works"] or 0) / max(int(r["works"]), 1), 4),
                "l1_share": round(int(r["l1_works"] or 0) / max(int(r["works"]), 1), 4),
            }
            for r in inst_rows
        ]

        top_inst_set = {x["name"] for x in institutions[:35]}
        co_rows = conn.execute(
            f"""
            SELECT wi.work_id, wi.institution_name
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
) -> Dict[str, Any]:
    key = f"au|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{sort_by}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
    )
    order = "citations DESC, works DESC" if sort_by == "citations" else ("downloads DESC, works DESC" if sort_by == "downloads" else "works DESC, citations DESC")
    with get_cn_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT wa.author_name AS name,
                   COUNT(DISTINCT w.id) AS works,
                   COALESCE(SUM(w.citations), 0) AS citations,
                   COALESCE(SUM(w.downloads), 0) AS downloads,
                   SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded_works,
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
) -> Dict[str, Any]:
    key = f"fc|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|{int(exclude_comm)}|{domain_code}|{method_code}|{fund_level}|{metric}"
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
    )
    order = "w.downloads DESC, w.citations DESC" if metric == "downloads" else ("w.pub_year DESC, w.citations DESC" if metric == "recent" else "w.citations DESC, w.downloads DESC")
    with get_cn_frontier_db() as conn:
        total_works = conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0]
        f_rows = conn.execute(
            f"SELECT w.fund_level, COUNT(*) AS works, COALESCE(ROUND(AVG(w.citations), 2), 0) AS mean_citations {_base_from()} WHERE {where} GROUP BY w.fund_level",
            params,
        ).fetchall()
        f_map = {r["fund_level"]: dict(r) for r in f_rows}
        fund_breakdown = [
            {
                "code": code,
                "label": label,
                "works": int(f_map[code]["works"]) if code in f_map else 0,
                "share": round((int(f_map[code]["works"]) if code in f_map else 0) / max(total_works, 1), 4),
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
                   SUM(CASE WHEN w.fund_level != 'unfunded' THEN 1 ELSE 0 END) AS funded
            {_base_from()}
            WHERE {where} AND w.pub_year > 0
            GROUP BY w.pub_year ORDER BY w.pub_year
            """,
            params,
        ).fetchall()
        fund_annual = [
            {**dict(r), "funded_rate": round(int(r["funded"]) / max(int(r["total"]), 1), 4)}
            for r in fa_rows
        ]
        items = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.core_tier, w.pub_year, w.authors_json,
                   w.first_institution, w.province, w.fund_level, w.fund_raw, w.citations, w.downloads, w.doi, w.cnki_url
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
        out_items.append(d)

    payload = {
        "total_works": total_works,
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
) -> Dict[str, Any]:
    """Compare Chinese domestic CN-L1~L4 corpus vs International L1+L2 corpus on shared thematic buckets."""
    from ..frontier.analytics import get_topic_stats as get_intl_topic_stats
    from ..frontier.analytics import get_overview as get_intl_overview

    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
    )
    with get_cn_frontier_db() as conn:
        cn_total = int(conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0])
        cn_trows = conn.execute(
            f"SELECT wt.topic_code, COUNT(DISTINCT w.id) AS cnt {_base_from()} JOIN cn_work_topics wt ON wt.work_id = w.id WHERE {where} GROUP BY wt.topic_code",
            params,
        ).fetchall()
    cn_by_topic = {r["topic_code"]: int(r["cnt"]) for r in cn_trows}
    bucket_to_cn_topics: Dict[str, List[str]] = defaultdict(list)
    for tc, _, b, _ in CN_TOPICS:
        bucket_to_cn_topics[b].append(tc)

    intl_ov = get_intl_overview("filtered", from_year, to_year, ["article", "review"])
    intl_total = int((intl_ov.get("totals") or {}).get("works") or 0)
    intl_topics = get_intl_topic_stats("filtered", from_year, to_year, ["article", "review"])
    intl_by_code = {t["topic_code"]: int(t.get("works") or 0) for t in intl_topics}

    rows = []
    for bcode, label, intl_codes in SINO_FOREIGN_COMPARE_BUCKETS:
        cn_w = sum(cn_by_topic.get(tc, 0) for tc in bucket_to_cn_topics.get(bcode, []))
        intl_w = sum(intl_by_code.get(ic, 0) for ic in intl_codes)
        cn_s = round(cn_w / max(cn_total, 1), 4) if cn_total else 0.0
        intl_s = round(intl_w / max(intl_total, 1), 4) if intl_total else 0.0
        rows.append(
            {
                "bucket": bcode,
                "label": label,
                "cn_works": cn_w,
                "cn_share": cn_s,
                "intl_works": intl_w,
                "intl_share": intl_s,
                "diff_cn_minus_intl": round(cn_s - intl_s, 4),
            }
        )
    rows.sort(key=lambda x: x["diff_cn_minus_intl"], reverse=True)
    return {
        "from_year": from_year,
        "to_year": to_year,
        "cn_total_works": cn_total,
        "intl_total_works": intl_total,
        "items": rows,
    }


def list_cn_works(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    layer: str = "",
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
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
    page: int = 1,
    per_page: int = 25,
) -> Dict[str, Any]:
    layers = [layer] if layer else None
    where, params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year, layers=layers,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, topic_code=topic_code, method_code=method_code,
        fund_level=fund_level, province=province, inst_type=inst_type,
        journal_id=journal_id, institution=institution, author_name=author_name,
        keyword=keyword, q=q,
    )
    offset = (max(page, 1) - 1) * per_page
    with get_cn_frontier_db() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) {_base_from()} WHERE {where}", params).fetchone()[0])
        rows = conn.execute(
            f"""
            SELECT w.id, w.title, w.journal_name, w.layer, w.core_tier, w.pub_year, w.pub_date,
                   w.authors_json, w.institutions_json, w.first_institution, w.province, w.inst_type,
                   w.keywords_json, w.abstract, w.fund_raw, w.fund_level, w.citations, w.downloads,
                   w.doi, w.cnki_url, ({_EFFECTIVE_SCOPE_SQL}) AS effective_scope, w.scope_reason
            {_base_from()}
            WHERE {where}
            ORDER BY w.citations DESC, w.downloads DESC, w.pub_year DESC
            LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["authors"] = json.loads(d.pop("authors_json") or "[]")
        d["institutions"] = json.loads(d.pop("institutions_json") or "[]")
        d["keywords"] = json.loads(d.pop("keywords_json") or "[]")
        d["layer_code"] = CN_LAYERS.get(d["layer"], {}).get("code", d["layer"])
        d["layer_label"] = CN_LAYERS.get(d["layer"], {}).get("short", d["layer"])
        d["fund_label"] = CN_FUND_LEVELS.get(d["fund_level"], d["fund_level"])
        items.append(d)
    return {"total": total, "page": page, "per_page": per_page, "items": items}
