"""Phase 2 analytics: Country-Topic RCA & Producer/Subject split, Knowledge Flow & Theories, Global South vs North."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .analytics import _annualized_growth, _base_joins, _cache_get, _cache_set, _filters, _window_splits
from .config import (
    ANALYTICAL_GROUPS,
    DIFFUSION_CONCEPTS,
    PUBLISHER_GROUP_LABELS,
    THEORIES,
)
from .db import get_frontier_db
from .geography import (
    M49_REGION_LABELS,
    classify_analytical_group,
    get_country_info,
    is_north_group,
    is_south_group,
)


def _compile_diffusion_concepts() -> List[Tuple[str, str, List[re.Pattern]]]:
    compiled = []
    for code, name, phrases in DIFFUSION_CONCEPTS:
        pats = [
            re.compile(rf"(?<![A-Za-z0-9]){re.escape(p)}(?![A-Za-z0-9])", re.IGNORECASE)
            if p.isascii()
            else re.compile(re.escape(p), re.IGNORECASE)
            for p in phrases
        ]
        compiled.append((code, name, pats))
    return compiled


_COMPILED_DIFFUSION = _compile_diffusion_concepts()


# ---------------------------------------------------------------------------
# Module 3: Countries & Topics (Producer vs Subject, Fractional Counting, RCA)
# ---------------------------------------------------------------------------

def get_country_analytics(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    perspective: str = "producer",  # producer | subject
    counting: str = "full",  # full | fractional
    geography_scheme: str = "china_separate",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    key = (
        f"countries|{scope_mode}|{from_year}|{to_year}|{','.join(document_types or [])}|"
        f"{orientation}|{perspective}|{counting}|{geography_scheme}|{int(exclude_publications)}|{int(exclude_book_history)}|{domain_code}|{int(exclude_l3_comm)}|{int(exclude_latam)}|{int(exclude_africa)}|{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode, from_year, to_year, document_types, orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    with get_frontier_db() as conn:
        works_rows = conn.execute(
            f"""
            SELECT w.id, w.publication_year, w.title, w.journal_name,
                   w.cited_by_count, w.local_citation_count, w.is_oa
            {_base_joins()}
            WHERE {where}
            """,
            params,
        ).fetchall()
        work_ids = [int(r["id"]) for r in works_rows]
        work_meta = {int(r["id"]): dict(r) for r in works_rows}
        total_works = len(work_ids)

        if not work_ids:
            empty = {
                "perspective": perspective,
                "counting": counting,
                "geography_scheme": geography_scheme,
                "total_works": 0,
                "coverage_works": 0,
                "coverage_rate": 0.0,
                "top_countries": [],
                "mncs_outlier": None,
                "rca_heatmap": {"countries": [], "topics": [], "cells": []},
                "self_vs_external": [],
                "coauthorship_pairs": [],
            }
            return empty

        work_subq = f"SELECT w.id {_base_joins()} WHERE {where}"
        prod_rows = conn.execute(
            f"""
            SELECT DISTINCT work_id, institution_country_code AS code
            FROM frontier_work_authors
            WHERE work_id IN ({work_subq}) AND institution_country_code != ''
            """,
            params,
        ).fetchall()
        subj_rows = conn.execute(
            f"""
            SELECT DISTINCT work_id, country_code AS code
            FROM frontier_work_study_countries
            WHERE work_id IN ({work_subq}) AND country_code != ''
            """,
            params,
        ).fetchall()
        topic_rows = conn.execute(
            f"""
            SELECT work_id, topic_code, topic_name
            FROM frontier_work_topics
            WHERE work_id IN ({work_subq})
            """,
            params,
        ).fetchall()

    prod_by_work: Dict[int, Set[str]] = defaultdict(set)
    for r in prod_rows:
        prod_by_work[int(r["work_id"])].add(r["code"])

    subj_by_work: Dict[int, Set[str]] = defaultdict(set)
    for r in subj_rows:
        subj_by_work[int(r["work_id"])].add(r["code"])

    topics_by_work: Dict[int, List[Tuple[str, str]]] = defaultdict(list)
    topic_name_map: Dict[str, str] = {}
    for r in topic_rows:
        topics_by_work[int(r["work_id"])].append((r["topic_code"], r["topic_name"]))
        topic_name_map[r["topic_code"]] = r["topic_name"]

    active_map = prod_by_work if perspective == "producer" else subj_by_work
    coverage_works = len(active_map)

    # Year-normalized citation baselines (MNCS = 1.00 is slice publication-year mean)
    year_cites: Dict[int, float] = defaultdict(float)
    year_counts: Counter = Counter()
    max_cite_row: Optional[Dict[str, Any]] = None
    for meta in work_meta.values():
        yr = int(meta.get("publication_year") or 0)
        ct = float(meta.get("cited_by_count") or 0)
        year_cites[yr] += ct
        year_counts[yr] += 1
        if max_cite_row is None or ct > float(max_cite_row.get("cited_by_count") or 0):
            max_cite_row = meta
    year_mean: Dict[int, float] = {
        yr: (year_cites[yr] / year_counts[yr]) if year_counts[yr] > 0 else 0.0
        for yr in year_counts
    }

    # Detect extreme single-paper citation outlier (e.g., SANRA 2019 in RIPR, 5,889 cites)
    outlier_id: Optional[int] = None
    mncs_outlier: Optional[Dict[str, Any]] = None
    year_mean_ex: Dict[int, float] = {}
    if max_cite_row is not None:
        top_ct = float(max_cite_row.get("cited_by_count") or 0)
        top_yr = int(max_cite_row.get("publication_year") or 0)
        top_yr_mean = year_mean.get(top_yr, 0.0)
        if top_ct >= 1500 and year_counts[top_yr] >= 5 and top_yr_mean > 0 and top_ct >= 15.0 * top_yr_mean:
            outlier_id = int(max_cite_row["id"])
            for yr, cnt in year_counts.items():
                if yr == top_yr:
                    rem_cnt = cnt - 1
                    year_mean_ex[yr] = ((year_cites[yr] - top_ct) / rem_cnt) if rem_cnt > 0 else 0.0
                else:
                    year_mean_ex[yr] = year_mean[yr]
            outlier_codes = sorted(active_map.get(outlier_id, set()))
            mncs_outlier = {
                "work_id": outlier_id,
                "title": str(max_cite_row.get("title") or ""),
                "year": top_yr,
                "journal_name": str(max_cite_row.get("journal_name") or ""),
                "cited_by_count": int(top_ct),
                "countries": [
                    {"code": c, "name_zh": get_country_info(c)["name_zh"]}
                    for c in outlier_codes
                ],
            }

    country_works: Dict[str, float] = defaultdict(float)
    country_raw_works: Counter = Counter()
    country_cites: Dict[str, float] = defaultdict(float)
    country_mncs_sum: Dict[str, float] = defaultdict(float)
    country_mncs_ex_sum: Dict[str, float] = defaultdict(float)
    country_works_ex: Dict[str, float] = defaultdict(float)
    country_oa: Dict[str, float] = defaultdict(float)
    country_topic: Dict[Tuple[str, str], float] = defaultdict(float)
    topic_totals: Dict[str, float] = defaultdict(float)

    for wid, codes in active_map.items():
        if not codes:
            continue
        weight = (1.0 / len(codes)) if counting == "fractional" else 1.0
        meta = work_meta[wid]
        yr = int(meta.get("publication_year") or 0)
        ct = float(meta.get("cited_by_count") or 0)
        ym = year_mean.get(yr, 0.0)
        ncs = (ct / ym) if ym > 0 else 0.0
        ncs_ex = None
        if outlier_id is not None and wid != outlier_id:
            ym_ex = year_mean_ex.get(yr, 0.0)
            ncs_ex = (ct / ym_ex) if ym_ex > 0 else 0.0
        w_topics = topics_by_work.get(wid, [])
        for c in codes:
            country_works[c] += weight
            country_raw_works[c] += 1
            country_cites[c] += ct * weight
            country_mncs_sum[c] += ncs * weight
            if ncs_ex is not None:
                country_mncs_ex_sum[c] += ncs_ex * weight
                country_works_ex[c] += weight
            country_oa[c] += float(meta["is_oa"]) * weight
            for tc, _ in w_topics:
                country_topic[(c, tc)] += weight
                topic_totals[tc] += weight

    sorted_countries = sorted(country_works.items(), key=lambda x: x[1], reverse=True)
    all_countries_out = []
    for code, val in sorted_countries:
        info = get_country_info(code)
        grp = classify_analytical_group(code, geography_scheme)
        entry: Dict[str, Any] = {
            "code": code,
            "name_zh": info["name_zh"],
            "name_en": info["name_en"],
            "m49_region": info["m49_region"],
            "m49_label": info["m49_label"],
            "group": grp,
            "group_label": ANALYTICAL_GROUPS.get(grp, grp),
            "works": round(val, 2) if counting == "fractional" else int(round(val)),
            "raw_works": country_raw_works[code],
            "share": round(val / max(coverage_works, 1), 4),
            "mean_citations": round(country_cites[code] / val, 2) if val > 0 else 0.0,
            "mncs": round(country_mncs_sum[code] / val, 2) if val > 0 else 0.0,
            "oa_share": round(country_oa[code] / val, 4) if val > 0 else 0.0,
        }
        if outlier_id is not None:
            ex_w = country_works_ex.get(code, 0.0)
            entry["mncs_ex_outlier"] = round(country_mncs_ex_sum[code] / ex_w, 2) if ex_w > 0 else 0.0
        all_countries_out.append(entry)
    top_countries = all_countries_out[:25]
    if mncs_outlier is not None:
        affected_codes = {x["code"] for x in mncs_outlier["countries"]}
        mncs_outlier["country_shifts"] = [
            {
                "code": c["code"],
                "name_zh": c["name_zh"],
                "mncs": c["mncs"],
                "mncs_ex_outlier": c.get("mncs_ex_outlier", c["mncs"]),
            }
            for c in top_countries
            if c["code"] in affected_codes
        ]
        if top_countries:
            ex_leader = max(top_countries[:15], key=lambda c: c.get("mncs_ex_outlier", 0.0))
            mncs_outlier["top15_ex_leader"] = {
                "code": ex_leader["code"],
                "name_zh": ex_leader["name_zh"],
                "mncs_ex_outlier": ex_leader.get("mncs_ex_outlier", 0.0),
            }
    map_countries = [c for c in all_countries_out if not str(c["code"]).startswith("REG_")]

    # RCA (Revealed Comparative Advantage) Heatmap: Top 12 countries × Top 12 topics
    hm_countries = [c["code"] for c in top_countries[:12]]
    hm_topics = [tc for tc, _ in sorted(topic_totals.items(), key=lambda x: x[1], reverse=True)[:12]]
    grand_topic_sum = sum(topic_totals.values()) or 1.0
    country_topic_sums = {
        c: sum(country_topic.get((c, tc), 0.0) for tc in topic_totals)
        for c in hm_countries
    }
    cells: List[Dict[str, Any]] = []
    for ci, c in enumerate(hm_countries):
        c_sum = country_topic_sums.get(c, 0.0)
        for ti, tc in enumerate(hm_topics):
            val = country_topic.get((c, tc), 0.0)
            t_sum = topic_totals.get(tc, 0.0)
            if c_sum > 0 and t_sum > 0:
                rca = (val / c_sum) / (t_sum / grand_topic_sum)
            else:
                rca = 0.0
            cells.append(
                {
                    "country_idx": ci,
                    "topic_idx": ti,
                    "country": c,
                    "country_zh": get_country_info(c)["name_zh"],
                    "topic_code": tc,
                    "topic_name": topic_name_map.get(tc, tc),
                    "works": round(val, 2),
                    "rca": round(rca, 2),
                }
            )

    # Self-studied vs Externally-studied matrix (for study-object countries)
    self_ext_rows = []
    subj_totals = Counter()
    subj_self = Counter()
    subj_ext = Counter()
    for wid, scodes in subj_by_work.items():
        pcodes = prod_by_work.get(wid, set())
        for sc in scodes:
            if sc.startswith("REG_"):
                continue
            subj_totals[sc] += 1
            if sc in pcodes:
                subj_self[sc] += 1
            elif pcodes:
                subj_ext[sc] += 1
    for code, tot in subj_totals.most_common(15):
        s_cnt = subj_self[code]
        e_cnt = subj_ext[code]
        denom = max(s_cnt + e_cnt, 1)
        info = get_country_info(code)
        self_ext_rows.append(
            {
                "code": code,
                "name_zh": info["name_zh"],
                "group": classify_analytical_group(code, geography_scheme),
                "total_studied": tot,
                "self_studied": s_cnt,
                "externally_studied": e_cnt,
                "external_share": round(e_cnt / denom, 4),
            }
        )

    # International co-authorship country pairs
    pair_counts: Counter = Counter()
    for wid, pcodes in prod_by_work.items():
        if len(pcodes) < 2:
            continue
        ordered = sorted(pcodes)
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                pair_counts[(ordered[i], ordered[j])] += 1
    coauthorship_pairs = [
        {
            "source": a,
            "source_zh": get_country_info(a)["name_zh"],
            "target": b,
            "target_zh": get_country_info(b)["name_zh"],
            "works": cnt,
        }
        for (a, b), cnt in pair_counts.most_common(20)
    ]

    # International co-authorship force graph (top 45 edges, connected countries)
    graph_pairs = pair_counts.most_common(45)
    graph_country_codes: Set[str] = set()
    for (a, b), _ in graph_pairs:
        graph_country_codes.add(a)
        graph_country_codes.add(b)
    country_works_lookup = {c["code"]: c["works"] for c in all_countries_out}
    coauth_graph_nodes = [
        {
            "id": code,
            "code": code,
            "name": get_country_info(code)["name_zh"],
            "works": country_works_lookup.get(code, 1),
            "group": classify_analytical_group(code, geography_scheme),
        }
        for code in sorted(graph_country_codes, key=lambda x: country_works_lookup.get(x, 0), reverse=True)[:30]
    ]
    keep_c_ids = {n["id"] for n in coauth_graph_nodes}
    coauth_graph_links = [
        {"source": a, "target": b, "works": cnt}
        for (a, b), cnt in graph_pairs
        if a in keep_c_ids and b in keep_c_ids
    ]

    payload = {
        "perspective": perspective,
        "counting": counting,
        "geography_scheme": geography_scheme,
        "total_works": total_works,
        "coverage_works": coverage_works,
        "coverage_rate": round(coverage_works / max(total_works, 1), 4),
        "top_countries": top_countries,
        "mncs_outlier": mncs_outlier,
        "map_countries": map_countries,
        "rca_heatmap": {
            "countries": [{"code": c, "name_zh": get_country_info(c)["name_zh"]} for c in hm_countries],
            "topics": [{"code": tc, "name": topic_name_map.get(tc, tc)} for tc in hm_topics],
            "cells": cells,
        },
        "self_vs_external": self_ext_rows,
        "coauthorship_pairs": coauthorship_pairs,
        "coauthorship_graph": {"nodes": coauth_graph_nodes, "links": coauth_graph_links},
    }
    _cache_set(key, payload)
    return payload


# ---------------------------------------------------------------------------
# Module 6: Theoretical & Knowledge Flow (Sankey, Theories Ledger, L2->L1 Lag)
# ---------------------------------------------------------------------------

_MACRO_FIELD_ZH: Dict[str, str] = {
    "Social Sciences": "社会科学（合并）",
    "Business, Management and Accounting": "商业与管理",
    "Computer Science": "计算机科学",
    "Arts and Humanities": "人文与艺术",
    "Decision Sciences": "决策科学",
    "Economics, Econometrics and Finance": "经济学与金融",
    "Psychology": "心理学",
    "Medicine": "医学",
    "Physics and Astronomy": "物理与天文",
    "Mathematics": "数学",
    "Environmental Science": "环境科学",
    "Engineering": "工程学",
    "Health Professions": "卫生健康专业",
    "Agricultural and Biological Sciences": "农学与生命科学",
    "Biochemistry, Genetics and Molecular Biology": "生化与分子生物学",
    "Neuroscience": "神经科学",
    "Nursing": "护理学",
    "Dentistry": "口腔医学",
    "Materials Science": "材料科学",
    "Earth and Planetary Sciences": "地球与行星科学",
    "Energy": "能源科学",
    "Chemistry": "化学",
    "Pharmacology, Toxicology and Pharmaceutics": "药学与毒理学",
    "Immunology and Microbiology": "免疫与微生物学",
    "Veterinary": "兽医学",
    "Chemical Engineering": "化学工程",
}

_SS_SUBFIELD_ZH: Dict[str, str] = {
    "Library and Information Sciences": "图书情报学",
    "Education": "教育学",
    "Sociology and Political Science": "社会学与政治学",
    "Linguistics and Language": "语言学",
    "Gender Studies": "性别研究",
    "Political Science and International Relations": "政治与国际关系",
    "General Social Sciences": "综合社会科学",
    "Public Administration": "公共管理",
    "Communication": "新闻传播学",
    "Law": "法学",
    "Urban Studies": "城市研究",
    "Geography, Planning and Development": "地理规划与发展",
    "Development": "发展研究",
    "Demography": "人口学",
    "Cultural Studies": "文化研究",
    "Anthropology": "人类学",
    "Health": "健康社会学",
    "Health (social science)": "健康社会学",
    "Safety Research": "安全研究",
    "Transportation": "交通与出行",
    "Human Factors and Ergonomics": "人因工程",
    "Life-span and Life-course Studies": "生命历程研究",
    "Archeology": "考古学",
    "Architecture": "建筑与人居",
    "E-learning": "在线教育与学习",
}


def _label_macro_field(raw: str) -> str:
    clean = (raw or "").strip()
    return _MACRO_FIELD_ZH.get(clean, clean or "未分类学科")


def _label_ss_subfield(raw: str, *, with_prefix: bool = True) -> str:
    clean = (raw or "").strip()
    zh = _SS_SUBFIELD_ZH.get(clean, clean or "其他社会科学")
    return f"社科·{zh}" if with_prefix else zh


def get_knowledge_flow(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
    social_mode: str = "refined",  # refined | refined_no_lis | macro
) -> Dict[str, Any]:
    if social_mode not in ("refined", "refined_no_lis", "macro"):
        social_mode = "refined"
    key = (
        f"flow_v2|{scope_mode}|{from_year}|{to_year}|{','.join(document_types or [])}|{orientation}|"
        f"{int(exclude_publications)}|{int(exclude_book_history)}|{domain_code}|"
        f"{int(exclude_l3_comm)}|{int(exclude_latam)}|{int(exclude_africa)}|{method_code}|{social_mode}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode, from_year, to_year, document_types, orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    recent_start, recent_years, base_start, base_years = _window_splits(from_year, to_year)

    with get_frontier_db() as conn:
        # 1. Inflow: external references' OpenAlex primary_field + primary_subfield
        raw_inflow_rows = conn.execute(
            f"""
            SELECT COALESCE(NULLIF(x.primary_field, ''), '未分类学科') AS ext_field,
                   COALESCE(NULLIF(x.primary_subfield, ''), '') AS ext_subfield,
                   COUNT(*) AS ref_edges,
                   COUNT(DISTINCT e.cited_openalex_id) AS unique_ext_works,
                   COUNT(DISTINCT e.citing_work_id) AS citing_works
            FROM frontier_citation_edges e
            JOIN frontier_works w ON w.id = e.citing_work_id
            JOIN frontier_scope_classifications s ON s.work_id = w.id
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            JOIN frontier_external_works x ON x.openalex_id = e.cited_openalex_id
            WHERE {where} AND e.cited_work_id IS NULL AND x.primary_field != ''
            GROUP BY ext_field, ext_subfield
            """,
            params,
        ).fetchall()

        raw_inflow_yr_rows = conn.execute(
            f"""
            SELECT w.publication_year AS year,
                   COALESCE(NULLIF(x.primary_field, ''), '未分类学科') AS ext_field,
                   COALESCE(NULLIF(x.primary_subfield, ''), '') AS ext_subfield,
                   COUNT(*) AS edges
            FROM frontier_citation_edges e
            JOIN frontier_works w ON w.id = e.citing_work_id
            JOIN frontier_scope_classifications s ON s.work_id = w.id
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            JOIN frontier_external_works x ON x.openalex_id = e.cited_openalex_id
            WHERE {where} AND e.cited_work_id IS NULL AND x.primary_field != '' AND w.publication_year IS NOT NULL
            GROUP BY w.publication_year, ext_field, ext_subfield
            ORDER BY w.publication_year
            """,
            params,
        ).fetchall()

        # 2. Outflow (macro fields + Social Sciences subfields sampled from OpenAlex)
        macro_outflow_rows = conn.execute(
            """
            SELECT target_field, citing_works_count, sampled_source_works, created_at
            FROM frontier_outflow_stats
            WHERE COALESCE(granularity, 'field') = 'field'
            ORDER BY citing_works_count DESC
            LIMIT 25
            """
        ).fetchall()
        ss_outflow_rows = conn.execute(
            """
            SELECT target_field, citing_works_count, sampled_source_works, created_at
            FROM frontier_outflow_stats
            WHERE granularity = 'subfield' AND parent_field = 'Social Sciences'
            ORDER BY citing_works_count DESC
            LIMIT 25
            """
        ).fetchall()

        # 3. Core Theories Ledger
        theory_rows = conn.execute(
            f"""
            SELECT th.theory_code, th.theory_name, th.source_discipline,
                   COUNT(DISTINCT w.id) AS works,
                   MIN(w.publication_year) AS first_year,
                   MAX(w.publication_year) AS latest_year,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   COUNT(DISTINCT CASE WHEN w.publication_year >= ? THEN w.id END) AS recent_works,
                   COUNT(DISTINCT CASE WHEN w.publication_year BETWEEN ? AND ? THEN w.id END) AS base_works
            {_base_joins()}
            JOIN frontier_work_theories th ON th.work_id = w.id
            WHERE {where}
            GROUP BY th.theory_code, th.theory_name, th.source_discipline
            ORDER BY works DESC, citations DESC
            """,
            [recent_start, base_start, recent_start - 1] + params,
        ).fetchall()

        # 3b. Per-year counts per theory for lifecycle peak year
        theory_yr_rows = conn.execute(
            f"""
            SELECT th.theory_code, w.publication_year AS year, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_theories th ON th.work_id = w.id
            WHERE {where} AND w.publication_year IS NOT NULL
            GROUP BY th.theory_code, w.publication_year
            """,
            params,
        ).fetchall()

        # 4. Concept Diffusion Lag: L2 adjacent vs L1 core across years
        diff_works = conn.execute(
            f"""
            SELECT w.publication_year, j.layer, w.title, w.abstract
            {_base_joins()}
            WHERE w.publication_year BETWEEN ? AND ? AND j.enabled = 1 AND w.type IN ('article', 'review')
            """,
            [from_year, to_year],
        ).fetchall()

    # Aggregate inflow by active social_mode & build dedicated Social Sciences subfield breakdown
    def _inflow_bucket_label(pf: str, sf: str) -> Optional[str]:
        if pf == "Social Sciences":
            if social_mode == "macro":
                return _label_macro_field(pf)
            sf_clean = sf or "General Social Sciences"
            if social_mode == "refined_no_lis" and sf_clean == "Library and Information Sciences":
                return None
            return _label_ss_subfield(sf_clean, with_prefix=True)
        return _label_macro_field(pf)

    inflow_agg: Dict[str, Dict[str, Any]] = {}
    ss_inflow_map: Dict[str, Dict[str, int]] = {}
    ss_inflow_total = 0

    for r in raw_inflow_rows:
        pf = r["ext_field"]
        sf = r["ext_subfield"]
        edges = int(r["ref_edges"])
        u_ext = int(r["unique_ext_works"])
        c_wks = int(r["citing_works"])
        if pf == "Social Sciences":
            sf_key = sf or "General Social Sciences"
            if social_mode == "refined_no_lis" and sf_key == "Library and Information Sciences":
                continue
            ss_inflow_total += edges
            slot = ss_inflow_map.setdefault(sf_key, {"inflow_edges": 0, "unique_ext_works": 0, "citing_works": 0})
            slot["inflow_edges"] += edges
            slot["unique_ext_works"] += u_ext
            slot["citing_works"] += c_wks
        lbl = _inflow_bucket_label(pf, sf)
        if not lbl:
            continue
        b = inflow_agg.setdefault(
            lbl,
            {"field_name": lbl, "raw_field": sf if (pf == "Social Sciences" and social_mode != "macro") else pf, "is_social_subfield": pf == "Social Sciences" and social_mode != "macro", "ref_edges": 0, "unique_ext_works": 0, "citing_works": 0},
        )
        b["ref_edges"] += edges
        b["unique_ext_works"] += u_ext
        b["citing_works"] += c_wks

    inflow_list = sorted(inflow_agg.values(), key=lambda x: x["ref_edges"], reverse=True)
    top_inflow_fields = [r["field_name"] for r in inflow_list[:6]]
    top_inflow_set = set(top_inflow_fields)
    year_map: Dict[int, Dict[str, Any]] = {}
    for r in raw_inflow_yr_rows:
        lbl = _inflow_bucket_label(r["ext_field"], r["ext_subfield"])
        if not lbl or lbl not in top_inflow_set:
            continue
        yr = int(r["year"])
        row_d = year_map.setdefault(yr, {"year": yr})
        row_d[lbl] = int(row_d.get(lbl, 0)) + int(r["edges"])
    inflow_annual = [year_map[yr] for yr in sorted(year_map)]

    # Aggregate outflow by active social_mode & build Social Sciences subfield outflow map
    ss_outflow_map: Dict[str, int] = {}
    ss_outflow_total = 0
    for r in ss_outflow_rows:
        sf_key = (r["target_field"] or "").strip() or "General Social Sciences"
        if social_mode == "refined_no_lis" and sf_key == "Library and Information Sciences":
            continue
        cnt = int(r["citing_works_count"] or 0)
        ss_outflow_map[sf_key] = ss_outflow_map.get(sf_key, 0) + cnt
        ss_outflow_total += cnt

    has_ss_outflow = bool(ss_outflow_map)
    outflow_list: List[Dict[str, Any]] = []
    sampled_source_works = int(macro_outflow_rows[0]["sampled_source_works"]) if macro_outflow_rows else 0
    if social_mode in ("refined", "refined_no_lis") and has_ss_outflow:
        for r in macro_outflow_rows:
            tf = r["target_field"]
            if tf == "Social Sciences":
                continue
            outflow_list.append(
                {
                    "target_field": _label_macro_field(tf),
                    "raw_field": tf,
                    "is_social_subfield": False,
                    "citing_works_count": int(r["citing_works_count"]),
                    "sampled_source_works": int(r["sampled_source_works"]),
                }
            )
        for sf_key, cnt in ss_outflow_map.items():
            if social_mode == "refined_no_lis" and sf_key == "Library and Information Sciences":
                continue
            outflow_list.append(
                {
                    "target_field": _label_ss_subfield(sf_key, with_prefix=True),
                    "raw_field": sf_key,
                    "is_social_subfield": True,
                    "citing_works_count": cnt,
                    "sampled_source_works": sampled_source_works,
                }
            )
        outflow_list.sort(key=lambda x: x["citing_works_count"], reverse=True)
    else:
        for r in macro_outflow_rows:
            tf = r["target_field"]
            outflow_list.append(
                {
                    "target_field": _label_macro_field(tf),
                    "raw_field": tf,
                    "is_social_subfield": False,
                    "citing_works_count": int(r["citing_works_count"]),
                    "sampled_source_works": int(r["sampled_source_works"]),
                }
            )

    # Combined Social Sciences internal subfield breakdown (Inflow vs Outflow)
    all_ss_keys = set(ss_inflow_map.keys()) | set(ss_outflow_map.keys())
    ss_subfields: List[Dict[str, Any]] = []
    for sf_key in all_ss_keys:
        inf = ss_inflow_map.get(sf_key, {})
        inf_edges = int(inf.get("inflow_edges", 0))
        out_wks = int(ss_outflow_map.get(sf_key, 0))
        ss_subfields.append(
            {
                "subfield": sf_key,
                "label_zh": _label_ss_subfield(sf_key, with_prefix=False),
                "is_lis": sf_key == "Library and Information Sciences",
                "inflow_edges": inf_edges,
                "inflow_share": round(inf_edges / ss_inflow_total, 4) if ss_inflow_total else 0.0,
                "unique_ext_works": int(inf.get("unique_ext_works", 0)),
                "citing_works": int(inf.get("citing_works", 0)),
                "outflow_works": out_wks,
                "outflow_share": round(out_wks / ss_outflow_total, 4) if ss_outflow_total else 0.0,
            }
        )
    # Input edges and outflow works are different units; never add their raw values.
    ss_subfields.sort(key=lambda x: max(x["inflow_share"], x["outflow_share"]), reverse=True)
    lis_in_edges = ss_inflow_map.get("Library and Information Sciences", {}).get("inflow_edges", 0)
    lis_out_wks = ss_outflow_map.get("Library and Information Sciences", 0)
    lis_excluded = social_mode == "refined_no_lis"

    # Build Sankey nodes & links
    center_node = "国际出版学核心语料"
    sankey_nodes: List[Dict[str, str]] = [{"name": center_node}]
    sankey_links: List[Dict[str, Any]] = []
    seen_nodes = {center_node}

    for r in inflow_list[:12]:
        src_name = f"流入 · {r['field_name']}"
        if src_name not in seen_nodes:
            sankey_nodes.append({"name": src_name})
            seen_nodes.add(src_name)
        sankey_links.append({"source": src_name, "target": center_node, "value": int(r["ref_edges"])})

    for r in outflow_list[:12]:
        tgt_name = f"外溢 · {r['target_field']}"
        if tgt_name not in seen_nodes:
            sankey_nodes.append({"name": tgt_name})
            seen_nodes.add(tgt_name)
        sankey_links.append({"source": center_node, "target": tgt_name, "value": int(r["citing_works_count"])})

    # Format theories ledger + lifecycle timeline (first -> peak -> latest)
    theory_peak: Dict[str, Tuple[int, int]] = {}
    for r in theory_yr_rows:
        tc = r["theory_code"]
        yr = int(r["year"])
        cnt = int(r["works"])
        prev = theory_peak.get(tc)
        if prev is None or cnt > prev[1] or (cnt == prev[1] and yr > prev[0]):
            theory_peak[tc] = (yr, cnt)

    theory_map = {r["theory_code"]: dict(r) for r in theory_rows}
    theories_out = []
    for code, name_zh, name_en, source_disc, _ in THEORIES:
        row = theory_map.get(code)
        if row:
            rec = int(row.get("recent_works") or 0)
            bas = int(row.get("base_works") or 0)
            pk_yr, pk_cnt = theory_peak.get(code, (row["latest_year"], 0))
            theories_out.append(
                {
                    "theory_code": code,
                    "theory_name": name_zh,
                    "theory_name_en": name_en,
                    "source_discipline": source_disc,
                    "works": int(row["works"]),
                    "recent_works": rec,
                    "first_year": row["first_year"],
                    "peak_year": pk_yr,
                    "peak_works": pk_cnt,
                    "latest_year": row["latest_year"],
                    "citations": int(row["citations"]),
                    "growth_rate": _annualized_growth(rec, recent_years, bas, base_years),
                }
            )
    theories_out.sort(key=lambda x: (x["works"], x["citations"]), reverse=True)
    theory_timeline = sorted(
        [t for t in theories_out if t.get("first_year") and t.get("latest_year")][:18],
        key=lambda x: (x["first_year"], -x["works"]),
    )

    # Diffusion Lag Computation
    layer_year_totals: Dict[Tuple[str, int], int] = Counter()
    concept_hits: Dict[Tuple[str, str, int], int] = Counter()
    for r in diff_works:
        yr = r["publication_year"]
        layer = r["layer"] or "core_seed"
        if yr is None:
            continue
        layer_year_totals[(layer, yr)] += 1
        txt = f"{r['title'] or ''}\n{r['abstract'] or ''}"
        for code, _name, pats in _COMPILED_DIFFUSION:
            if any(p.search(txt) for p in pats):
                concept_hits[(code, layer, yr)] += 1

    years_range = list(range(from_year, to_year + 1))
    diffusion_out = []
    for code, name, _ in _COMPILED_DIFFUSION:
        l1_series = []
        l2_series = []
        l1_first = None
        l2_first = None
        l1_peak_yr = None
        l1_peak_val = 0
        l2_peak_yr = None
        l2_peak_val = 0
        l1_total = 0
        l2_total = 0
        for yr in years_range:
            c1 = concept_hits[(code, "core_seed", yr)]
            c2 = concept_hits[(code, "adjacent_filtered", yr)]
            l1_total += c1
            l2_total += c2
            if c1 > 0 and l1_first is None:
                l1_first = yr
            if c2 > 0 and l2_first is None:
                l2_first = yr
            if c1 > l1_peak_val:
                l1_peak_val = c1
                l1_peak_yr = yr
            if c2 > l2_peak_val:
                l2_peak_val = c2
                l2_peak_yr = yr
            t1 = layer_year_totals[("core_seed", yr)]
            t2 = layer_year_totals[("adjacent_filtered", yr)]
            l1_series.append({"year": yr, "count": c1, "share": round(c1 / t1, 4) if t1 else 0.0})
            l2_series.append({"year": yr, "count": c2, "share": round(c2 / t2, 4) if t2 else 0.0})
        lag_years = (l1_first - l2_first) if (l1_first is not None and l2_first is not None) else None
        diffusion_out.append(
            {
                "code": code,
                "name": name,
                "l1_total": l1_total,
                "l2_total": l2_total,
                "l1_first_year": l1_first,
                "l2_first_year": l2_first,
                "l1_peak_year": l1_peak_yr,
                "l2_peak_year": l2_peak_yr,
                "lag_years": lag_years,
                "l1_series": l1_series,
                "l2_series": l2_series,
            }
        )

    payload = {
        "social_mode": social_mode,
        "sankey": {"nodes": sankey_nodes, "links": sankey_links},
        "inflow_fields": inflow_list[:20],
        "inflow_annual": {"fields": top_inflow_fields, "rows": inflow_annual},
        "outflow_fields": outflow_list[:20],
        "outflow_sampled_works": sampled_source_works,
        "social_sciences_breakdown": {
            "inflow_total_edges": ss_inflow_total,
            "outflow_total_works": ss_outflow_total,
            "has_outflow_subfields": has_ss_outflow,
            "lis_inflow_share": round(lis_in_edges / ss_inflow_total, 4) if ss_inflow_total else 0.0,
            "lis_outflow_share": round(lis_out_wks / ss_outflow_total, 4) if ss_outflow_total else 0.0,
            "lis_excluded": lis_excluded,
            "share_basis": "non_lis_social_sciences" if lis_excluded else "all_social_sciences",
            "subfields": ss_subfields,
            "subfields_total": len(ss_subfields),
        },
        "theories": theories_out,
        "theory_timeline": theory_timeline,
        "diffusion_lag": diffusion_out,
    }
    _cache_set(key, payload)
    return payload


# ---------------------------------------------------------------------------
# Module 7: Global South vs Global North Mirror Observatory
# ---------------------------------------------------------------------------

def _effective_oa_bucket(is_oa: int, oa_status: str, apc_usd: Optional[float]) -> str:
    st = (oa_status or "").strip().lower()
    if st == "diamond":
        return "diamond"
    if is_oa and st == "gold" and apc_usd is not None and apc_usd == 0:
        return "diamond"
    if st in {"gold", "hybrid", "green", "bronze", "closed"}:
        return st
    return "green" if is_oa else "closed"


def get_north_south_comparison(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    geography_scheme: str = "china_separate",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    key = (
        f"ns|{scope_mode}|{from_year}|{to_year}|{','.join(document_types or [])}|"
        f"{orientation}|{geography_scheme}|{int(exclude_publications)}|{int(exclude_book_history)}|{domain_code}|{int(exclude_l3_comm)}|{int(exclude_latam)}|{int(exclude_africa)}|{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode, from_year, to_year, document_types, orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    with get_frontier_db() as conn:
        works_rows = conn.execute(
            f"""
            SELECT w.id, w.publication_year, w.cited_by_count, w.local_citation_count,
                   w.is_oa, w.oa_status, w.apc_usd, w.publisher_group
            {_base_joins()}
            WHERE {where}
            """,
            params,
        ).fetchall()
        work_ids = [int(r["id"]) for r in works_rows]
        if not work_ids:
            return {
                "geography_scheme": geography_scheme,
                "total_works": 0,
                "groups": [],
                "annual_groups": [],
                "topic_divergence": [],
                "parachute_research": {"total_south_studies": 0, "breakdown": {}, "annual": []},
                "oa_breakdown": [],
                "oa_apc_annual": [],
                "publisher_annual": [],
                "citation_matrix": [],
                "publisher_gatekeeping": [],
                "regional_slices": [],
            }

        work_subq = f"SELECT w.id {_base_joins()} WHERE {where}"
        auth_rows = conn.execute(
            f"""
            SELECT work_id, author_position, is_corresponding, institution_country_code AS code
            FROM frontier_work_authors
            WHERE work_id IN ({work_subq}) AND institution_country_code != ''
            ORDER BY id
            """,
            params,
        ).fetchall()
        subj_rows = conn.execute(
            f"""
            SELECT work_id, country_code
            FROM frontier_work_study_countries
            WHERE work_id IN ({work_subq})
            """,
            params,
        ).fetchall()
        topic_rows = conn.execute(
            f"""
            SELECT work_id, topic_code, topic_name
            FROM frontier_work_topics
            WHERE work_id IN ({work_subq})
            """,
            params,
        ).fetchall()
        cite_rows = conn.execute(
            f"""
            SELECT citing_work_id, cited_work_id
            FROM frontier_citation_edges
            WHERE citing_work_id IN ({work_subq}) AND cited_work_id IN ({work_subq})
            """,
            params + params,
        ).fetchall()

    # Map authors -> per-work groups, lead (first) group, corresponding group, and M49 regions
    work_groups: Dict[int, Set[str]] = defaultdict(set)
    work_lead_group: Dict[int, str] = {}
    work_corr_groups: Dict[int, Set[str]] = defaultdict(set)
    work_regions: Dict[int, Set[str]] = defaultdict(set)
    work_lead_region: Dict[int, str] = {}

    for r in auth_rows:
        wid = int(r["work_id"])
        code = r["code"]
        grp = classify_analytical_group(code, geography_scheme)
        info = get_country_info(code)
        work_groups[wid].add(grp)
        work_regions[wid].add(info["m49_region"])
        if wid not in work_lead_group or r["author_position"] == "first":
            if r["author_position"] == "first" or wid not in work_lead_group:
                work_lead_group[wid] = grp
                work_lead_region[wid] = info["m49_region"]
        if r["is_corresponding"]:
            work_corr_groups[wid].add(grp)

    subj_by_work: Dict[int, Set[str]] = defaultdict(set)
    for r in subj_rows:
        subj_by_work[int(r["work_id"])].add(r["country_code"])

    topics_by_work: Dict[int, List[Tuple[str, str]]] = defaultdict(list)
    topic_names: Dict[str, str] = {}
    for r in topic_rows:
        topics_by_work[int(r["work_id"])].append((r["topic_code"], r["topic_name"]))
        topic_names[r["topic_code"]] = r["topic_name"]

    scheme_groups = (
        ["global_north", "global_south_excluding_china", "china"]
        if geography_scheme == "china_separate"
        else (["global_north", "global_south"] if geography_scheme == "unctad_binary" else ["high_income", "middle_low_income"])
    )

    grp_works: Counter = Counter()
    grp_first: Counter = Counter()
    grp_corr: Counter = Counter()
    grp_cites: Counter = Counter()
    grp_oa: Counter = Counter()
    grp_diamond: Counter = Counter()
    grp_apcs: Dict[str, List[float]] = defaultdict(list)
    grp_oa_buckets: Dict[str, Counter] = defaultdict(Counter)
    grp_pub_buckets: Dict[str, Counter] = defaultdict(Counter)
    grp_topics: Dict[str, Counter] = defaultdict(Counter)
    annual_grp: Dict[int, Counter] = defaultdict(Counter)

    # Regional sub-slices
    reg_works: Counter = Counter()
    reg_first: Counter = Counter()
    reg_oa: Counter = Counter()
    reg_cites: Counter = Counter()
    reg_topics: Dict[str, Counter] = defaultdict(Counter)

    # Parachute research tracking (works whose study-object country is in Global South)
    parachute_counts = Counter()
    parachute_annual: Dict[int, Counter] = defaultdict(Counter)

    # Annual OA / APC trajectory & Publisher concentration trajectory
    yr_total_cnt: Counter = Counter()
    yr_oa_buckets: Dict[int, Counter] = defaultdict(Counter)
    yr_apcs: Dict[int, List[float]] = defaultdict(list)
    yr_pub_buckets: Dict[int, Counter] = defaultdict(Counter)
    yr_camp_total: Dict[int, Counter] = defaultdict(Counter)
    yr_camp_diamond: Dict[int, Counter] = defaultdict(Counter)

    for w in works_rows:
        wid = int(w["id"])
        yr = int(w["publication_year"] or 0)
        cites = int(w["cited_by_count"] or 0)
        is_oa = int(w["is_oa"] or 0)
        oa_bucket = _effective_oa_bucket(is_oa, w["oa_status"] or "", w["apc_usd"])
        pub_grp = w["publisher_group"] or "other"
        if yr:
            yr_total_cnt[yr] += 1
            yr_oa_buckets[yr][oa_bucket] += 1
            yr_pub_buckets[yr][pub_grp] += 1
            if w["apc_usd"] is not None and float(w["apc_usd"]) > 0:
                yr_apcs[yr].append(float(w["apc_usd"]))
            lead_g = work_lead_group.get(wid)
            if lead_g:
                camp = "north" if lead_g in {"global_north", "high_income"} else "south"
                yr_camp_total[yr][camp] += 1
                if oa_bucket == "diamond":
                    yr_camp_diamond[yr][camp] += 1
        grps = work_groups.get(wid, set())
        lead = work_lead_group.get(wid, "other_or_unspecified")
        corrs = work_corr_groups.get(wid, set())
        w_topics = topics_by_work.get(wid, [])

        for g in grps:
            if g not in scheme_groups:
                continue
            grp_works[g] += 1
            grp_cites[g] += cites
            grp_oa[g] += is_oa
            if oa_bucket == "diamond":
                grp_diamond[g] += 1
            if w["apc_usd"] is not None and float(w["apc_usd"]) > 0:
                grp_apcs[g].append(float(w["apc_usd"]))
            grp_oa_buckets[g][oa_bucket] += 1
            grp_pub_buckets[g][pub_grp] += 1
            for tc, _ in w_topics:
                grp_topics[g][tc] += 1
            if yr:
                annual_grp[yr][g] += 1
        if lead in scheme_groups:
            grp_first[lead] += 1
        for cg in corrs:
            if cg in scheme_groups:
                grp_corr[cg] += 1

        # Regions
        for reg in work_regions.get(wid, set()):
            reg_works[reg] += 1
            reg_oa[reg] += is_oa
            reg_cites[reg] += cites
            for tc, _ in w_topics:
                reg_topics[reg][tc] += 1
        lead_reg = work_lead_region.get(wid)
        if lead_reg:
            reg_first[lead_reg] += 1

        # Parachute research check: does this work study a Global South country/region?
        scodes = subj_by_work.get(wid, set())
        studies_south = any(
            is_south_group(classify_analytical_group(sc, "unctad_binary")) for sc in scodes
        )
        if studies_south and grps:
            # Classify team into 4 buckets using standard UNCTAD binary for clarity (or China counted with South/North per scheme)
            has_south_author = any(is_south_group(g) or g == "china" for g in grps)
            has_north_author = any(is_north_group(g) for g in grps)
            if has_south_author and not has_north_author:
                cat = "south_only"
            elif has_north_author and not has_south_author:
                cat = "north_only"
            elif is_south_group(lead) or lead == "china":
                cat = "collab_south_lead"
            else:
                cat = "collab_north_lead"
            parachute_counts[cat] += 1
            if yr:
                parachute_annual[yr][cat] += 1

    total_with_country = len(work_groups) or 1
    groups_summary = []
    for g in scheme_groups:
        cnt = grp_works[g]
        groups_summary.append(
            {
                "group": g,
                "label": ANALYTICAL_GROUPS.get(g, g),
                "works": cnt,
                "share": round(cnt / total_with_country, 4),
                "first_author_works": grp_first[g],
                "first_author_share": round(grp_first[g] / total_with_country, 4),
                "corresponding_works": grp_corr[g],
                "mean_citations": round(grp_cites[g] / cnt, 2) if cnt else 0.0,
                "oa_share": round(grp_oa[g] / cnt, 4) if cnt else 0.0,
                "diamond_share": round(grp_diamond[g] / cnt, 4) if cnt else 0.0,
                "median_apc_usd": round(median(grp_apcs[g]), 0) if grp_apcs[g] else None,
            }
        )

    annual_groups = [
        {"year": yr, **{g: annual_grp[yr][g] for g in scheme_groups}}
        for yr in sorted(annual_grp)
    ]

    # Topic Divergence (South vs North share difference)
    north_key = "high_income" if geography_scheme == "wb_income" else "global_north"
    south_key = (
        "middle_low_income"
        if geography_scheme == "wb_income"
        else ("global_south" if geography_scheme == "unctad_binary" else "global_south_excluding_china")
    )
    n_tot = max(grp_works[north_key], 1)
    s_tot = max(grp_works[south_key], 1)
    c_tot = max(grp_works["china"], 1)

    topic_divergence = []
    all_tcs = set(grp_topics[north_key]) | set(grp_topics[south_key]) | set(grp_topics["china"])
    for tc in all_tcs:
        n_sh = grp_topics[north_key][tc] / n_tot
        s_sh = grp_topics[south_key][tc] / s_tot
        c_sh = grp_topics["china"][tc] / c_tot if geography_scheme == "china_separate" else None
        if grp_topics[north_key][tc] + grp_topics[south_key][tc] == 0:
            continue
        topic_divergence.append(
            {
                "topic_code": tc,
                "topic_name": topic_names.get(tc, tc),
                "north_works": grp_topics[north_key][tc],
                "south_works": grp_topics[south_key][tc],
                "north_share": round(n_sh, 4),
                "south_share": round(s_sh, 4),
                "china_share": round(c_sh, 4) if c_sh is not None else None,
                "diff_south_minus_north": round(s_sh - n_sh, 4),
            }
        )
    topic_divergence.sort(key=lambda x: abs(x["diff_south_minus_north"]), reverse=True)

    # OA & Publisher breakdowns
    oa_order = ["diamond", "gold", "hybrid", "green", "bronze", "closed"]
    oa_breakdown = [
        {
            "group": g,
            "label": ANALYTICAL_GROUPS.get(g, g),
            "total": grp_works[g],
            **{b: grp_oa_buckets[g][b] for b in oa_order},
        }
        for g in scheme_groups
    ]
    pub_order = ["big5_commercial", "university_press", "society_nonprofit", "other_commercial", "other"]
    publisher_gatekeeping = [
        {
            "group": g,
            "label": ANALYTICAL_GROUPS.get(g, g),
            "total": grp_works[g],
            **{p: grp_pub_buckets[g][p] for p in pub_order},
        }
        for g in scheme_groups
    ]

    # Local Citation Matrix (citing lead group -> cited lead group)
    cite_pairs: Counter = Counter()
    for r in cite_rows:
        g_from = work_lead_group.get(int(r["citing_work_id"]))
        g_to = work_lead_group.get(int(r["cited_work_id"]))
        if g_from in scheme_groups and g_to in scheme_groups:
            cite_pairs[(g_from, g_to)] += 1
    citation_matrix = []
    for gf in scheme_groups:
        row_total = sum(cite_pairs[(gf, gt)] for gt in scheme_groups) or 1
        citation_matrix.append(
            {
                "from_group": gf,
                "from_label": ANALYTICAL_GROUPS.get(gf, gf),
                "total_out": sum(cite_pairs[(gf, gt)] for gt in scheme_groups),
                "targets": [
                    {
                        "to_group": gt,
                        "to_label": ANALYTICAL_GROUPS.get(gt, gt),
                        "edges": cite_pairs[(gf, gt)],
                        "share": round(cite_pairs[(gf, gt)] / row_total, 4),
                    }
                    for gt in scheme_groups
                ],
            }
        )

    # Regional sub-slices
    regional_slices = []
    for reg, cnt in reg_works.most_common():
        top_t = reg_topics[reg].most_common(1)
        regional_slices.append(
            {
                "region": reg,
                "label": M49_REGION_LABELS.get(reg, reg),
                "works": cnt,
                "first_author_works": reg_first[reg],
                "oa_share": round(reg_oa[reg] / cnt, 4) if cnt else 0.0,
                "mean_citations": round(reg_cites[reg] / cnt, 2) if cnt else 0.0,
                "top_topic": topic_names.get(top_t[0][0], top_t[0][0]) if top_t else "—",
            }
        )

    oa_apc_annual = []
    publisher_annual = []
    for yr in sorted(yr_total_cnt):
        tot = max(yr_total_cnt[yr], 1)
        apcs_y = yr_apcs.get(yr, [])
        s_tot = yr_camp_total[yr]["south"]
        n_tot = yr_camp_total[yr]["north"]
        oa_apc_annual.append(
            {
                "year": yr,
                "total": yr_total_cnt[yr],
                "diamond_share": round(yr_oa_buckets[yr]["diamond"] / tot, 4),
                "gold_share": round(yr_oa_buckets[yr]["gold"] / tot, 4),
                "hybrid_share": round(yr_oa_buckets[yr]["hybrid"] / tot, 4),
                "green_share": round(yr_oa_buckets[yr]["green"] / tot, 4),
                "closed_share": round(yr_oa_buckets[yr]["closed"] / tot, 4),
                "median_apc_usd": round(median(apcs_y), 0) if apcs_y else None,
                "mean_apc_usd": round(sum(apcs_y) / len(apcs_y), 0) if apcs_y else None,
                "apc_n": len(apcs_y),
                "south_diamond_share": round(yr_camp_diamond[yr]["south"] / s_tot, 4) if s_tot else None,
                "north_diamond_share": round(yr_camp_diamond[yr]["north"] / n_tot, 4) if n_tot else None,
            }
        )
        pb = yr_pub_buckets[yr]
        publisher_annual.append(
            {
                "year": yr,
                "total": yr_total_cnt[yr],
                "big5_share": round(pb["big5_commercial"] / tot, 4),
                "university_press_share": round(pb["university_press"] / tot, 4),
                "society_share": round(pb["society_nonprofit"] / tot, 4),
                "other_share": round((pb["other_commercial"] + pb["oa_pure"] + pb["other"]) / tot, 4),
            }
        )

    payload = {
        "geography_scheme": geography_scheme,
        "total_works": len(work_ids),
        "coverage_works": len(work_groups),
        "groups": groups_summary,
        "annual_groups": annual_groups,
        "topic_divergence": topic_divergence[:16],
        "parachute_research": {
            "total_south_studies": sum(parachute_counts.values()),
            "breakdown": {
                "south_only": parachute_counts["south_only"],
                "collab_south_lead": parachute_counts["collab_south_lead"],
                "collab_north_lead": parachute_counts["collab_north_lead"],
                "north_only": parachute_counts["north_only"],
            },
            "annual": [
                {
                    "year": yr,
                    "south_only": parachute_annual[yr]["south_only"],
                    "collab_south_lead": parachute_annual[yr]["collab_south_lead"],
                    "collab_north_lead": parachute_annual[yr]["collab_north_lead"],
                    "north_only": parachute_annual[yr]["north_only"],
                }
                for yr in sorted(parachute_annual)
            ],
        },
        "oa_breakdown": oa_breakdown,
        "oa_apc_annual": oa_apc_annual,
        "publisher_annual": publisher_annual,
        "citation_matrix": citation_matrix,
        "publisher_gatekeeping": publisher_gatekeeping,
        "regional_slices": regional_slices,
    }
    _cache_set(key, payload)
    return payload
