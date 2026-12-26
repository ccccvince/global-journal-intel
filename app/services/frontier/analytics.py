"""Read-model analytics (Phase 1 core + shared slice filters) for the publishing-studies frontier workspace."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import (
    ANALYTICAL_GROUPS,
    BOUNDARY_RULES_VERSION,
    DOCUMENT_TYPES,
    GEOGRAPHY_SCHEMES,
    PUBLISHER_GROUP_LABELS,
    PUBLISHING_DOMAINS,
    PUBLISHING_DOMAIN_LABELS,
    RESEARCH_METHODS,
    RESEARCH_METHOD_LABELS,
    RESEARCH_ORIENTATIONS,
    SCOPE_MODES,
    TOPICS,
    VALIDITY_AUDIT_SUMMARY,
)
from .db import get_frontier_db
from .geography import M49_REGION_LABELS, classify_analytical_group, get_country_info
from .sync import compute_prisma_live

UNNAMED_PUBLISHER = "未标注出版商"


_EFFECTIVE_SCOPE_SQL = """
CASE
    WHEN s.human_final_scope IS NOT NULL AND s.human_final_scope != '' THEN s.human_final_scope
    WHEN s.rule_suggested_scope = 'core_candidate' THEN 'core_publishing'
    ELSE s.rule_suggested_scope
END
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


CACHE_NAMESPACE = "v15:"

_PARATEXT_EXACT_TITLES_SQL = (
    "('journal information', 'award', 'awards', 'issue information', "
    "'editorial board', 'front matter', 'back matter', 'author guidelines', "
    "'call for papers', 'instructions for authors', 'notes for contributors', "
    "'information for authors', 'forthcoming articles', 'forthcoming papers')"
)


def _dup_doi_exclusion_sql(strict_only: bool = False) -> str:
    layer_cond = "dj.layer = 'core_seed'" if strict_only else "(dj.id IS NULL OR (dj.enabled = 1 AND dj.layer IN ('core_seed', 'adjacent_filtered')))"
    return f"""w.id NOT IN (
        SELECT dup_id FROM (
            SELECT dw.id AS dup_id,
                   ROW_NUMBER() OVER (
                       PARTITION BY LOWER(TRIM(dw.doi)), dw.type
                       ORDER BY COALESCE(dw.cited_by_count, 0) DESC, dw.id ASC
                   ) AS rn
            FROM frontier_works dw
            JOIN frontier_scope_classifications ds ON ds.work_id = dw.id
            LEFT JOIN frontier_journals dj ON dj.id = dw.journal_id
            WHERE dw.doi IS NOT NULL AND TRIM(dw.doi) != ''
              AND {layer_cond}
              AND LOWER(TRIM(dw.title)) NOT IN {_PARATEXT_EXACT_TITLES_SQL}
              AND (CASE WHEN ds.human_final_scope IS NOT NULL AND ds.human_final_scope != '' THEN ds.human_final_scope WHEN ds.rule_suggested_scope = 'core_candidate' THEN 'core_publishing' ELSE ds.rule_suggested_scope END) = 'core_publishing'
        ) WHERE rn > 1
    )"""


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    namespaced = CACHE_NAMESPACE + key
    with get_frontier_db() as conn:
        row = conn.execute("SELECT payload_json FROM frontier_analysis_cache WHERE cache_key = ?", (namespaced,)).fetchone()
    return json.loads(row[0]) if row else None


def _cache_set(key: str, payload: Dict[str, Any]) -> None:
    namespaced = CACHE_NAMESPACE + key
    with get_frontier_db() as conn:
        conn.execute(
            "INSERT INTO frontier_analysis_cache (cache_key, payload_json, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET payload_json = excluded.payload_json, created_at = excluded.created_at",
            (namespaced, json.dumps(payload, ensure_ascii=False), _now()),
        )


def clear_analysis_cache() -> None:
    with get_frontier_db() as conn:
        conn.execute("DELETE FROM frontier_analysis_cache")


def _annualized_growth(recent_count: int, recent_years: int, base_count: int, base_years: int) -> float:
    recent_rate = recent_count / max(recent_years, 1)
    base_rate = base_count / max(base_years, 1)
    if base_rate <= 0:
        return 1.0 if recent_rate > 0 else 0.0
    return round((recent_rate - base_rate) / base_rate, 4)


def _window_splits(from_year: int, to_year: int) -> Tuple[int, int, int, int]:
    """Return (recent_start, recent_years, base_start, base_years) for fair annualized momentum comparison."""
    span = max(1, to_year - from_year + 1)
    recent_years = min(2, span)
    recent_start = to_year - recent_years + 1
    earlier_end = recent_start - 1
    if earlier_end < from_year:
        return recent_start, recent_years, from_year, 0
    base_years = min(3, earlier_end - from_year + 1)
    base_start = earlier_end - base_years + 1
    return recent_start, recent_years, base_start, base_years


def _filters(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    country: str = "",
    study_country: str = "",
    source_id: str = "",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    domain_code: str = "",
    method_code: str = "",
    include_disabled: bool = False,
    publisher_name: str = "",
) -> Tuple[str, List[Any]]:
    clauses = ["w.publication_year BETWEEN ? AND ?"]
    params: List[Any] = [from_year, to_year]

    if not include_disabled:
        clauses.append("(j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered')))")

    if exclude_publications:
        clauses.append("w.source_id != 'S2738007992'")
    if exclude_book_history:
        clauses.append("w.source_id != 'S149807985'")
    if exclude_l3_comm:
        clauses.append("(j.layer IS NULL OR j.layer != 'comm_ssci_targeted')")
    if exclude_latam:
        clauses.append("(j.layer IS NULL OR j.layer != 'latam_ssci_targeted')")
    if exclude_africa:
        clauses.append("(j.layer IS NULL OR j.layer != 'africa_ssci_targeted')")

    if document_types is None:
        document_types = ["article", "review"]
    if document_types:
        clauses.append(f"w.type IN ({','.join('?' for _ in document_types)})")
        params.extend(document_types)

    if scope_mode == "strict":
        clauses.append("j.layer = 'core_seed'")
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
        clauses.append(f"LOWER(TRIM(w.title)) NOT IN {_PARATEXT_EXACT_TITLES_SQL}")
        clauses.append(_dup_doi_exclusion_sql(strict_only=True))
    elif scope_mode == "filtered":
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
        clauses.append(f"LOWER(TRIM(w.title)) NOT IN {_PARATEXT_EXACT_TITLES_SQL}")
        clauses.append(_dup_doi_exclusion_sql(strict_only=False))
    elif scope_mode == "reference":
        pass
    else:
        clauses.append(f"({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing'")
        clauses.append(f"LOWER(TRIM(w.title)) NOT IN {_PARATEXT_EXACT_TITLES_SQL}")
        clauses.append(_dup_doi_exclusion_sql(strict_only=False))

    if orientation:
        clauses.append(
            "EXISTS (SELECT 1 FROM frontier_research_orientations o WHERE o.work_id = w.id AND o.orientation = ?)"
        )
        params.append(orientation)
    if domain_code:
        clauses.append(
            "EXISTS (SELECT 1 FROM frontier_work_domains d WHERE d.work_id = w.id AND d.domain_code = ?)"
        )
        params.append(domain_code.upper())
    if method_code:
        clauses.append(
            "EXISTS (SELECT 1 FROM frontier_work_methods m WHERE m.work_id = w.id AND m.method_code = ?)"
        )
        params.append(method_code.upper())
    if country:
        clauses.append(
            """
            EXISTS (
                SELECT 1 FROM frontier_work_authors wa
                WHERE wa.work_id = w.id AND wa.institution_country_code = ?
            )
            """
        )
        params.append(country.upper())
    if study_country:
        clauses.append(
            """
            EXISTS (
                SELECT 1 FROM frontier_work_study_countries sc
                WHERE sc.work_id = w.id AND sc.country_code = ?
            )
            """
        )
        params.append(study_country.upper())
    if source_id:
        clauses.append("w.source_id = ?")
        params.append(source_id)
    if publisher_name:
        if publisher_name.strip() == UNNAMED_PUBLISHER:
            clauses.append("COALESCE(TRIM(w.publisher_name), '') = ''")
        else:
            clauses.append("CASEFOLD(TRIM(COALESCE(w.publisher_name, ''))) = CASEFOLD(TRIM(?))")
            params.append(publisher_name)
    return " AND ".join(clauses), params


def _base_joins() -> str:
    return """
    FROM frontier_works w
    JOIN frontier_scope_classifications s ON s.work_id = w.id
    LEFT JOIN frontier_journals j ON j.id = w.journal_id
    """


def get_meta() -> Dict[str, Any]:
    with get_frontier_db() as conn:
        counts = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM frontier_works w LEFT JOIN frontier_journals j ON j.id = w.journal_id WHERE j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered'))) AS total_works,
                (SELECT COUNT(*) FROM frontier_works w LEFT JOIN frontier_journals j ON j.id = w.journal_id WHERE (j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered'))) AND w.type IN ('article','review')) AS eligible_works,
                (SELECT COUNT(*) FROM frontier_scope_classifications s JOIN frontier_works w ON w.id = s.work_id LEFT JOIN frontier_journals j ON j.id = w.journal_id
                  WHERE (j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered')))
                    AND COALESCE(NULLIF(s.human_final_scope, ''), CASE WHEN s.rule_suggested_scope = 'core_candidate' THEN 'core_publishing' ELSE s.rule_suggested_scope END) = 'core_publishing') AS core_candidates,
                (SELECT COUNT(*) FROM frontier_scope_classifications s JOIN frontier_works w ON w.id = s.work_id LEFT JOIN frontier_journals j ON j.id = w.journal_id
                  WHERE (j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered')))
                    AND COALESCE(NULLIF(s.human_final_scope, ''), s.rule_suggested_scope) = 'borderline') AS borderline,
                (SELECT COUNT(*) FROM frontier_journals WHERE enabled = 1 AND layer IN ('core_seed', 'adjacent_filtered')) AS enabled_journals,
                (SELECT COUNT(*) FROM frontier_external_works) AS external_works_enriched,
                (SELECT COUNT(*) FROM frontier_outflow_stats) AS outflow_fields_sampled
            """
        ).fetchone()
        snapshot = conn.execute("SELECT * FROM frontier_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        journals = conn.execute("SELECT * FROM frontier_journals WHERE enabled = 1 AND layer IN ('core_seed', 'adjacent_filtered') ORDER BY layer, name").fetchall()
    journal_items: List[Dict[str, Any]] = []
    for row in journals:
        item = dict(row)
        try:
            item["legacy_issns"] = json.loads(item.get("legacy_issns_json") or "[]")
        except Exception:
            item["legacy_issns"] = []
        journal_items.append(item)
    return {
        "boundary_rules_version": BOUNDARY_RULES_VERSION,
        "counts": dict(counts),
        "snapshot": dict(snapshot) if snapshot else None,
        "journals": journal_items,
        "scope_modes": SCOPE_MODES,
        "document_types": DOCUMENT_TYPES,
        "research_orientations": RESEARCH_ORIENTATIONS,
        "research_methods": RESEARCH_METHOD_LABELS,
        "publishing_domains": PUBLISHING_DOMAIN_LABELS,
        "geography_schemes": GEOGRAPHY_SCHEMES,
        "analytical_groups": ANALYTICAL_GROUPS,
        "m49_regions": M49_REGION_LABELS,
        "publisher_groups": PUBLISHER_GROUP_LABELS,
        "validity_audit": VALIDITY_AUDIT_SUMMARY,
        "defaults": {
            "scope_mode": "filtered",
            "from_year": 2016,
            "to_year": 2026,
            "document_types": ["article", "review"],
            "geography_scheme": "china_separate",
        },
    }


def get_overview(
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
) -> Dict[str, Any]:
    key = f"overview|{scope_mode}|{from_year}|{to_year}|{','.join(document_types or [])}|{orientation}|{int(exclude_publications)}|{int(exclude_book_history)}|{domain_code}|{int(exclude_l3_comm)}|{int(exclude_latam)}|{int(exclude_africa)}|{method_code}"
    cached = _cache_get(key)
    if cached:
        return cached
    where, params = _filters(
        scope_mode,
        from_year,
        to_year,
        document_types,
        orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    with get_frontier_db() as conn:
        totals = conn.execute(
            f"""
            SELECT COUNT(*) AS works,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   COALESCE(SUM(w.local_citation_count), 0) AS local_citations,
                   COALESCE(ROUND(AVG(w.cited_by_count), 2), 0) AS mean_citations,
                   SUM(CASE WHEN w.is_oa = 1 THEN 1 ELSE 0 END) AS oa_works
            {_base_joins()}
            WHERE {where}
            """,
            params,
        ).fetchone()
        country_total = conn.execute(
            f"""
            SELECT COUNT(DISTINCT wa.institution_country_code) AS countries
            {_base_joins()}
            JOIN frontier_work_authors wa ON wa.work_id = w.id
            WHERE {where} AND wa.institution_country_code != ''
            """,
            params,
        ).fetchone()[0]
        author_total = conn.execute(
            f"""
            SELECT COUNT(DISTINCT wa.author_id) AS authors
            {_base_joins()}
            JOIN frontier_work_authors wa ON wa.work_id = w.id
            WHERE {where}
            """,
            params,
        ).fetchone()[0]
        annual = conn.execute(
            f"""
            SELECT w.publication_year AS year,
                   COUNT(*) AS works,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   SUM(CASE WHEN w.is_oa = 1 THEN 1 ELSE 0 END) AS oa_works
            {_base_joins()}
            WHERE {where}
            GROUP BY w.publication_year ORDER BY w.publication_year
            """,
            params,
        ).fetchall()
        orientations = conn.execute(
            f"""
            SELECT o.orientation, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_research_orientations o ON o.work_id = w.id AND o.is_primary = 1
            WHERE {where}
            GROUP BY o.orientation ORDER BY works DESC
            """,
            params,
        ).fetchall()
        domain_rows = conn.execute(
            f"""
            SELECT d.domain_code, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_domains d ON d.work_id = w.id
            WHERE {where}
            GROUP BY d.domain_code
            """,
            params,
        ).fetchall()

        method_rows = conn.execute(
            f"""
            SELECT m.method_code, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY m.method_code
            """,
            params,
        ).fetchall()

        method_annual_rows = conn.execute(
            f"""
            SELECT w.publication_year AS year, m.method_code, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where} AND w.publication_year IS NOT NULL
            GROUP BY w.publication_year, m.method_code
            ORDER BY w.publication_year
            """,
            params,
        ).fetchall()

        method_coverage = conn.execute(
            f"""
            SELECT COUNT(DISTINCT m.work_id) AS works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            """,
            params,
        ).fetchone()[0]

        ori_annual_rows = conn.execute(
            f"""
            SELECT w.publication_year AS year, o.orientation, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_research_orientations o ON o.work_id = w.id
            WHERE {where} AND w.publication_year IS NOT NULL
            GROUP BY w.publication_year, o.orientation
            ORDER BY w.publication_year
            """,
            params,
        ).fetchall()

        dom_ori_rows = conn.execute(
            f"""
            SELECT d.domain_code, o.orientation, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_domains d ON d.work_id = w.id
            JOIN frontier_research_orientations o ON o.work_id = w.id
            WHERE {where}
            GROUP BY d.domain_code, o.orientation
            """,
            params,
        ).fetchall()
        # Distinct works per country (fixes author-headcount inflation bug!)
        countries_raw = conn.execute(
            f"""
            SELECT wa.institution_country_code AS country, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_authors wa ON wa.work_id = w.id
            WHERE {where} AND wa.institution_country_code != ''
            GROUP BY wa.institution_country_code ORDER BY works DESC LIMIT 20
            """,
            params,
        ).fetchall()
        languages = conn.execute(
            f"""
            SELECT COALESCE(NULLIF(w.language, ''), 'unknown') AS language, COUNT(*) AS works
            {_base_joins()}
            WHERE {where}
            GROUP BY language ORDER BY works DESC LIMIT 12
            """,
            params,
        ).fetchall()
        prisma = compute_prisma_live(conn)
        scope_counts = conn.execute(
            f"""
            SELECT ({_EFFECTIVE_SCOPE_SQL}) AS effective_scope, COUNT(*) AS count
            {_base_joins()}
            WHERE w.publication_year BETWEEN ? AND ? AND (j.id IS NULL OR (j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered')))
            GROUP BY effective_scope
            """,
            [from_year, to_year],
        ).fetchall()
        layer_purity = conn.execute(
            f"""
            SELECT j.layer,
                   COUNT(*) AS raw_eligible,
                   SUM(CASE WHEN ({_EFFECTIVE_SCOPE_SQL}) = 'core_publishing' THEN 1 ELSE 0 END) AS included
            {_base_joins()}
            WHERE w.publication_year BETWEEN ? AND ? AND j.enabled = 1 AND j.layer IN ('core_seed', 'adjacent_filtered') AND w.type IN ('article', 'review')
            GROUP BY j.layer
            ORDER BY CASE j.layer WHEN 'core_seed' THEN 0 ELSE 1 END
            """,
            [from_year, to_year],
        ).fetchall()
        audit_row = conn.execute(
            f"""
            SELECT
                (SELECT COUNT(*) FROM (
                    SELECT dw.id,
                           ROW_NUMBER() OVER (
                               PARTITION BY LOWER(TRIM(dw.doi)), dw.type
                               ORDER BY COALESCE(dw.cited_by_count, 0) DESC, dw.id ASC
                           ) AS rn
                    FROM frontier_works dw
                    JOIN frontier_scope_classifications ds ON ds.work_id = dw.id
                    LEFT JOIN frontier_journals dj ON dj.id = dw.journal_id
                    WHERE dw.publication_year BETWEEN ? AND ?
                      AND dw.doi IS NOT NULL AND TRIM(dw.doi) != ''
                      AND (dj.id IS NULL OR (dj.enabled = 1 AND dj.layer IN ('core_seed', 'adjacent_filtered')))
                      AND LOWER(TRIM(dw.title)) NOT IN {_PARATEXT_EXACT_TITLES_SQL}
                      AND (CASE WHEN ds.human_final_scope IS NOT NULL AND ds.human_final_scope != '' THEN ds.human_final_scope WHEN ds.rule_suggested_scope = 'core_candidate' THEN 'core_publishing' ELSE ds.rule_suggested_scope END) = 'core_publishing'
                ) WHERE rn > 1) AS duplicate_dois_collapsed,
                (SELECT COUNT(*)
                    FROM frontier_works pw
                    JOIN frontier_scope_classifications ps ON ps.work_id = pw.id
                    LEFT JOIN frontier_journals pj ON pj.id = pw.journal_id
                    WHERE pw.publication_year BETWEEN ? AND ?
                      AND (pj.id IS NULL OR (pj.enabled = 1 AND pj.layer IN ('core_seed', 'adjacent_filtered')))
                      AND pw.type IN ('article', 'review')
                      AND LOWER(TRIM(pw.title)) IN {_PARATEXT_EXACT_TITLES_SQL}
                      AND (CASE WHEN ps.human_final_scope IS NOT NULL AND ps.human_final_scope != '' THEN ps.human_final_scope WHEN ps.rule_suggested_scope = 'core_candidate' THEN 'core_publishing' ELSE ps.rule_suggested_scope END) = 'core_publishing'
                ) AS paratext_excluded
            """,
            [from_year, to_year, from_year, to_year],
        ).fetchone()

    totals_dict = dict(totals)
    totals_dict["countries"] = country_total
    totals_dict["authors"] = author_total
    totals_dict["oa_share"] = round(totals_dict["oa_works"] / totals_dict["works"], 4) if totals_dict["works"] else 0.0

    countries = []
    for r in countries_raw:
        info = get_country_info(r["country"])
        countries.append(
            {
                "country": r["country"],
                "name_zh": info["name_zh"],
                "name_en": info["name_en"],
                "works": r["works"],
                "group": classify_analytical_group(r["country"], "china_separate"),
            }
        )

    domain_map = {r["domain_code"]: int(r["works"]) for r in domain_rows}
    total_w = totals_dict["works"] or 1
    domains_out = [
        {
            "code": code,
            "name": name,
            "desc": desc,
            "works": domain_map.get(code, 0),
            "share": round(domain_map.get(code, 0) / total_w, 4) if totals_dict["works"] else 0.0,
        }
        for code, name, desc, _ in PUBLISHING_DOMAINS
    ]

    # Orientation annual evolution
    ori_keys = list(RESEARCH_ORIENTATIONS.keys())
    ori_yr_map: Dict[int, Dict[str, int]] = {}
    for r in ori_annual_rows:
        yr = int(r["year"])
        ori_yr_map.setdefault(yr, {k: 0 for k in ori_keys})[r["orientation"]] = int(r["works"])
    orientation_annual = [
        {"year": yr, **{k: ori_yr_map[yr].get(k, 0) for k in ori_keys}}
        for yr in sorted(ori_yr_map)
    ]

    # 9 Domains x 4 Research Orientations cross-matrix
    dom_order = [code for code, _, _, _ in PUBLISHING_DOMAINS]
    dom_ori_counts: Dict[Tuple[str, str], int] = {
        (r["domain_code"], r["orientation"]): int(r["works"]) for r in dom_ori_rows
    }
    dom_ori_cells: List[Dict[str, Any]] = []
    for d_idx, d_code in enumerate(dom_order):
        d_tot = max(sum(dom_ori_counts.get((d_code, o_key), 0) for o_key in ori_keys), 1)
        for o_idx, o_key in enumerate(ori_keys):
            cnt = dom_ori_counts.get((d_code, o_key), 0)
            dom_ori_cells.append(
                {
                    "domain_idx": d_idx,
                    "ori_idx": o_idx,
                    "domain_code": d_code,
                    "domain_name": PUBLISHING_DOMAIN_LABELS.get(d_code, d_code),
                    "orientation": o_key,
                    "orientation_label": RESEARCH_ORIENTATIONS.get(o_key, o_key),
                    "works": cnt,
                    "share": round(cnt / d_tot, 4) if cnt else 0.0,
                }
            )

    # Research methods distribution & annual evolution
    method_map = {r["method_code"]: int(r["works"]) for r in method_rows}
    methods_out = sorted(
        [
            {
                "code": code,
                "name": name,
                "desc": desc,
                "works": method_map.get(code, 0),
                "share": round(method_map.get(code, 0) / total_w, 4) if totals_dict["works"] else 0.0,
            }
            for code, name, desc, _ in RESEARCH_METHODS
        ],
        key=lambda x: x["works"],
        reverse=True,
    )
    method_keys = [code for code, _, _, _ in RESEARCH_METHODS]
    m_yr_map: Dict[int, Dict[str, int]] = {}
    for r in method_annual_rows:
        yr = int(r["year"])
        m_yr_map.setdefault(yr, {k: 0 for k in method_keys})[r["method_code"]] = int(r["works"])
    method_annual = [
        {"year": yr, **{k: m_yr_map[yr].get(k, 0) for k in method_keys}}
        for yr in sorted(m_yr_map)
    ]

    payload = {
        "totals": {**totals_dict, "method_tagged_works": int(method_coverage or 0)},
        "annual": [dict(r) for r in annual],
        "orientations": [dict(r) for r in orientations],
        "orientation_annual": orientation_annual,
        "methods": methods_out,
        "method_annual": method_annual,
        "domain_orientation_matrix": {
            "domains": [{"code": c, "name": n} for c, n, _, _ in PUBLISHING_DOMAINS],
            "orientations": [{"code": k, "label": RESEARCH_ORIENTATIONS[k]} for k in ori_keys],
            "cells": dom_ori_cells,
        },
        "domains": domains_out,
        "countries": countries,
        "languages": [dict(r) for r in languages],
        "prisma": prisma,
        "scope_counts": {r["effective_scope"]: r["count"] for r in scope_counts},
        "layer_purity": [dict(r) for r in layer_purity],
        "data_quality_audit": {
            "duplicate_dois_collapsed": int(audit_row["duplicate_dois_collapsed"] or 0) if audit_row else 0,
            "paratext_excluded": int(audit_row["paratext_excluded"] or 0) if audit_row else 0,
        },
        "filters": {
            "scope_mode": scope_mode,
            "from_year": from_year,
            "to_year": to_year,
            "document_types": list(document_types or []),
            "orientation": orientation,
            "method_code": method_code,
            "exclude_publications": exclude_publications,
        },
    }
    _cache_set(key, payload)
    return payload


def get_journal_stats(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> List[Dict[str, Any]]:
    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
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
        rows = conn.execute(
            f"""
            SELECT j.id, j.openalex_source_id, j.name, j.name_zh, j.issn, j.layer, j.enabled,
                   COUNT(w.id) AS core_works,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   COALESCE(ROUND(AVG(w.cited_by_count), 2), 0) AS mean_citations,
                   SUM(CASE WHEN w.is_oa = 1 THEN 1 ELSE 0 END) AS oa_works,
                   SUM(CASE WHEN w.publication_year >= ? THEN 1 ELSE 0 END) AS recent_works,
                   SUM(CASE WHEN w.publication_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
            {_base_joins()}
            WHERE {where}
            GROUP BY j.id
            ORDER BY core_works DESC
            """,
            [recent_start, base_start, recent_start - 1] + params,
        ).fetchall()
        # Denominator matched to same time window & document types
        raw_where, raw_params = _filters(
            "reference", from_year, to_year, document_types,
            exclude_publications=exclude_publications,
            exclude_book_history=exclude_book_history,
            exclude_l3_comm=exclude_l3_comm,
            exclude_latam=exclude_latam,
            exclude_africa=exclude_africa,
        )
        raw = conn.execute(
            f"""
            SELECT j.id, COUNT(w.id) AS raw_works
            {_base_joins()}
            WHERE {raw_where}
            GROUP BY j.id
            """,
            raw_params,
        ).fetchall()
    raw_map = {r["id"]: int(r["raw_works"]) for r in raw}
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        raw_cnt = raw_map.get(item["id"], item["core_works"])
        item["raw_works"] = raw_cnt
        item["inclusion_rate"] = round(item["core_works"] / raw_cnt, 4) if raw_cnt else 0.0
        item["oa_share"] = round(item["oa_works"] / item["core_works"], 4) if item["core_works"] else 0.0
        recent = int(item.pop("recent_works", 0) or 0)
        base = int(item.pop("base_works", 0) or 0)
        item["growth_rate"] = _annualized_growth(recent, recent_years, base, base_years)
        out.append(item)
    return out


def get_journal_citation_matrix(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    """L1–L5 internal journal-to-journal citation matrix from local citation edges."""
    key = (
        f"jcite:{scope_mode}:{from_year}:{to_year}:{','.join(document_types or [])}:"
        f"{int(exclude_publications)}:{int(exclude_book_history)}:{domain_code}:{int(exclude_l3_comm)}:{int(exclude_latam)}:{int(exclude_africa)}:{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    subq = f"SELECT w.id {_base_joins()} WHERE {where}"
    with get_frontier_db() as conn:
        j_rows = conn.execute(
            f"""
            SELECT j.id, j.openalex_source_id, j.name, j.name_zh, j.layer, COUNT(w.id) AS works
            {_base_joins()}
            WHERE {where} AND j.id IS NOT NULL
            GROUP BY j.id
            ORDER BY CASE WHEN j.layer = 'core_seed' THEN 0 ELSE 1 END, works DESC
            LIMIT 16
            """,
            params,
        ).fetchall()
        edge_rows = conn.execute(
            f"""
            SELECT w1.journal_id AS citing_jid, w2.journal_id AS cited_jid, COUNT(*) AS edges
            FROM frontier_citation_edges e
            JOIN frontier_works w1 ON w1.id = e.citing_work_id
            JOIN frontier_works w2 ON w2.id = e.cited_work_id
            WHERE e.citing_work_id IN ({subq}) AND e.cited_work_id IN ({subq})
              AND w1.journal_id IS NOT NULL AND w2.journal_id IS NOT NULL
            GROUP BY w1.journal_id, w2.journal_id
            """,
            params + params,
        ).fetchall()

    journals = [dict(r) for r in j_rows]
    idx_map = {j["id"]: i for i, j in enumerate(journals)}
    cells: List[Dict[str, Any]] = []
    total_edges = 0
    for r in edge_rows:
        i_from = idx_map.get(r["citing_jid"])
        i_to = idx_map.get(r["cited_jid"])
        if i_from is None or i_to is None:
            continue
        cnt = int(r["edges"])
        total_edges += cnt
        cells.append(
            {
                "citing_idx": i_from,
                "cited_idx": i_to,
                "citing_name": journals[i_from]["name"],
                "cited_name": journals[i_to]["name"],
                "citing_source_id": journals[i_from]["openalex_source_id"],
                "cited_source_id": journals[i_to]["openalex_source_id"],
                "edges": cnt,
            }
        )
    payload = {"journals": journals, "cells": cells, "total_edges": total_edges}
    _cache_set(key, payload)
    return payload


def get_topic_stats(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> List[Dict[str, Any]]:
    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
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
        total_works = conn.execute(f"SELECT COUNT(*) {_base_joins()} WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT t.topic_code, t.topic_name, COUNT(DISTINCT w.id) AS works,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   COALESCE(ROUND(AVG(w.cited_by_count), 2), 0) AS mean_citations,
                   SUM(CASE WHEN w.publication_year >= ? THEN 1 ELSE 0 END) AS recent_works,
                   SUM(CASE WHEN w.publication_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
            {_base_joins()}
            JOIN frontier_work_topics t ON t.work_id = w.id
            WHERE {where}
            GROUP BY t.topic_code, t.topic_name
            """,
            [recent_start, base_start, recent_start - 1] + params,
        ).fetchall()
    row_map = {r["topic_code"]: dict(r) for r in rows}
    active_shares = [int(r["works"]) / total_works for r in rows if total_works > 0 and int(r["works"]) > 0]
    median_share = sorted(active_shares)[len(active_shares) // 2] if active_shares else 0.05

    out: List[Dict[str, Any]] = []
    for code, name, _ in TOPICS:
        item = row_map.get(
            code,
            {
                "topic_code": code,
                "topic_name": name,
                "works": 0,
                "citations": 0,
                "mean_citations": 0.0,
                "recent_works": 0,
                "base_works": 0,
            },
        )
        recent = int(item.get("recent_works") or 0)
        base = int(item.get("base_works") or 0)
        growth = _annualized_growth(recent, recent_years, base, base_years)
        share = round(item["works"] / total_works, 4) if total_works else 0.0
        item["share"] = share
        item["growth_rate"] = growth
        if item["works"] == 0:
            quad = "未命中"
        elif share >= median_share and growth >= 0.15:
            quad = "主流热点"
        elif share < median_share and growth >= 0.15:
            quad = "新兴前沿"
        elif share >= median_share:
            quad = "成熟基石"
        else:
            quad = "缓行/小众"
        item["quadrant"] = quad
        out.append(item)
    out.sort(key=lambda x: (x["works"], x["growth_rate"], x["citations"]), reverse=True)
    return out


def get_topic_evolution_and_bursts(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    """Annual evolution stream (Top 8 topics) + CiteSpace-style topic burst detection."""
    key = (
        f"tevo:{scope_mode}:{from_year}:{to_year}:{','.join(document_types or [])}:"
        f"{int(exclude_publications)}:{int(exclude_book_history)}:{domain_code}:{int(exclude_l3_comm)}:{int(exclude_latam)}:{int(exclude_africa)}:{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    with get_frontier_db() as conn:
        yr_tot_rows = conn.execute(
            f"""
            SELECT w.publication_year AS year, COUNT(DISTINCT w.id) AS total
            {_base_joins()}
            WHERE {where} AND w.publication_year IS NOT NULL
            GROUP BY w.publication_year
            ORDER BY w.publication_year
            """,
            params,
        ).fetchall()
        t_yr_rows = conn.execute(
            f"""
            SELECT t.topic_code, t.topic_name, w.publication_year AS year, COUNT(DISTINCT w.id) AS works
            {_base_joins()}
            JOIN frontier_work_topics t ON t.work_id = w.id
            WHERE {where} AND w.publication_year IS NOT NULL
            GROUP BY t.topic_code, t.topic_name, w.publication_year
            """,
            params,
        ).fetchall()

    years = [int(r["year"]) for r in yr_tot_rows]
    yr_totals = {int(r["year"]): int(r["total"]) for r in yr_tot_rows}
    topic_names: Dict[str, str] = {code: name for code, name, _ in TOPICS}
    topic_yr_counts: Dict[str, Dict[int, int]] = {}
    topic_totals: Dict[str, int] = {}
    for r in t_yr_rows:
        tc = r["topic_code"]
        yr = int(r["year"])
        cnt = int(r["works"])
        topic_names[tc] = r["topic_name"]
        topic_yr_counts.setdefault(tc, {})[yr] = cnt
        topic_totals[tc] = topic_totals.get(tc, 0) + cnt

    top_codes = [tc for tc, _ in sorted(topic_totals.items(), key=lambda x: x[1], reverse=True)[:8]]
    evolution_topics = [{"code": tc, "name": topic_names.get(tc, tc), "works": topic_totals.get(tc, 0)} for tc in top_codes]
    evolution_rows = []
    for yr in years:
        tot = max(yr_totals.get(yr, 0), 1)
        counts_map = {tc: topic_yr_counts.get(tc, {}).get(yr, 0) for tc in top_codes}
        shares_map = {tc: round(counts_map[tc] / tot, 4) for tc in top_codes}
        evolution_rows.append({"year": yr, "total": yr_totals.get(yr, 0), "counts": counts_map, "shares": shares_map})

    # Contiguous Z-score Burst Detection (Kleinberg-inspired)
    bursts: List[Dict[str, Any]] = []
    if len(years) >= 4:
        for tc, tot in topic_totals.items():
            if tot < 5:
                continue
            shares = [topic_yr_counts.get(tc, {}).get(yr, 0) / max(yr_totals.get(yr, 0), 1) for yr in years]
            counts = [topic_yr_counts.get(tc, {}).get(yr, 0) for yr in years]
            mean_s = sum(shares) / len(shares)
            var_s = sum((s - mean_s) ** 2 for s in shares) / len(shares)
            std_s = max(var_s ** 0.5, 0.004)
            z_scores = [(s - mean_s) / std_s for s in shares]

            best_score = 0.0
            best_span: Optional[Tuple[int, int]] = None
            n = len(years)
            for i in range(n):
                running = 0.0
                for j in range(i, min(n, i + 7)):
                    running += z_scores[j] - 0.55
                    if running > best_score and max(counts[i : j + 1]) >= 2:
                        span_mean = sum(shares[i : j + 1]) / (j - i + 1)
                        if mean_s <= 0 or span_mean >= mean_s * 1.25:
                            best_score = running
                            best_span = (i, j)
            if best_span and best_score >= 0.85:
                i, j = best_span
                span_counts = counts[i : j + 1]
                peak_offset = max(range(len(span_counts)), key=lambda k: span_counts[k])
                bursts.append(
                    {
                        "topic_code": tc,
                        "topic_name": topic_names.get(tc, tc),
                        "start_year": years[i],
                        "end_year": years[j],
                        "peak_year": years[i + peak_offset],
                        "strength": round(best_score, 2),
                        "burst_works": sum(span_counts),
                        "total_works": tot,
                        "active_now": years[j] >= (to_year - 1),
                    }
                )
    bursts.sort(key=lambda b: (1 if b["active_now"] else 0, b["strength"], b["burst_works"]), reverse=True)
    payload = {
        "evolution": {"years": years, "topics": evolution_topics, "rows": evolution_rows},
        "bursts": bursts[:14],
    }
    _cache_set(key, payload)
    return payload


def get_author_stats(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    sort_by: str = "prolific",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    limit: int = 50,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> List[Dict[str, Any]]:
    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    order_sql = {
        "prolific": "works DESC, local_citations DESC, global_citations DESC",
        "local_impact": "local_citations DESC, works DESC, global_citations DESC",
        "bridging": "(topic_count * 2 + country_count * 3 + (CASE WHEN core_works > 0 AND adj_works > 0 THEN 4 ELSE 0 END)) DESC, works DESC",
    }.get(sort_by, "works DESC, local_citations DESC")

    with get_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT a.id, a.display_name, a.orcid, a.works_count AS global_works_count,
                   COUNT(DISTINCT w.id) AS works,
                   COUNT(DISTINCT CASE WHEN j.layer = 'core_seed' THEN w.id END) AS core_works,
                   COUNT(DISTINCT CASE WHEN j.layer = 'adjacent_filtered' THEN w.id END) AS adj_works,
                   COALESCE(SUM(w.local_citation_count), 0) AS local_citations,
                   COALESCE(SUM(w.cited_by_count), 0) AS global_citations,
                   COUNT(DISTINCT CASE WHEN w.publication_year >= ? THEN w.id END) AS recent_works,
                   COUNT(DISTINCT CASE WHEN wa.institution_country_code != '' THEN wa.institution_country_code END) AS country_count,
                   GROUP_CONCAT(DISTINCT NULLIF(wa.institution_country_code, '')) AS countries,
                   (SELECT COUNT(DISTINCT t.topic_code)
                    FROM frontier_work_topics t
                    JOIN frontier_work_authors wa2 ON wa2.work_id = t.work_id
                    WHERE wa2.author_id = a.id) AS topic_count,
                   MAX(wa.institution_name) AS primary_institution
            {_base_joins()}
            JOIN frontier_work_authors wa ON wa.work_id = w.id
            JOIN frontier_authors a ON a.id = wa.author_id
            WHERE {where}
            GROUP BY a.id
            ORDER BY {order_sql}
            LIMIT ?
            """,
            [to_year - 2] + params + [limit],
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["core_ratio"] = round(item["core_works"] / item["works"], 3) if item["works"] else 0.0
        out.append(item)
    return out


def get_author_coauthorship_graph(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    sort_by: str = "prolific",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    top_authors: Optional[List[Dict[str, Any]]] = None,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    """Co-authorship network among leading publishing-studies scholars."""
    key = (
        f"agraph:{scope_mode}:{from_year}:{to_year}:{','.join(document_types or [])}:"
        f"{sort_by}:{int(exclude_publications)}:{int(exclude_book_history)}:{domain_code}:{int(exclude_l3_comm)}:{int(exclude_latam)}:{int(exclude_africa)}:{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    authors = (top_authors or get_author_stats(
        scope_mode, from_year, to_year, document_types, sort_by, exclude_publications, exclude_book_history, domain_code, 45, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, method_code=method_code
    ))[:45]
    if not authors:
        return {"nodes": [], "links": []}

    a_ids = [int(a["id"]) for a in authors]
    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    subq = f"SELECT w.id {_base_joins()} WHERE {where}"
    id_placeholders = ",".join("?" for _ in a_ids)
    with get_frontier_db() as conn:
        edge_rows = conn.execute(
            f"""
            SELECT wa1.author_id AS src, wa2.author_id AS tgt, COUNT(DISTINCT wa1.work_id) AS shared_works
            FROM frontier_work_authors wa1
            JOIN frontier_work_authors wa2 ON wa1.work_id = wa2.work_id AND wa1.author_id < wa2.author_id
            WHERE wa1.work_id IN ({subq})
              AND wa1.author_id IN ({id_placeholders})
              AND wa2.author_id IN ({id_placeholders})
            GROUP BY wa1.author_id, wa2.author_id
            ORDER BY shared_works DESC
            LIMIT 120
            """,
            params + a_ids + a_ids,
        ).fetchall()

    links = [
        {"source": str(r["src"]), "target": str(r["tgt"]), "works": int(r["shared_works"])}
        for r in edge_rows
    ]
    connected = {int(l["source"]) for l in links} | {int(l["target"]) for l in links}
    selected = [a for a in authors if int(a["id"]) in connected or len(connected) < 12][:36]
    selected_ids = {str(a["id"]) for a in selected}
    links = [l for l in links if l["source"] in selected_ids and l["target"] in selected_ids]

    nodes = []
    for a in selected:
        first_country = (a.get("countries") or "").split(",")[0].strip().upper()
        grp = classify_analytical_group(first_country, "china_separate") if first_country else "other_or_unspecified"
        nodes.append(
            {
                "id": str(a["id"]),
                "author_id": int(a["id"]),
                "name": a["display_name"],
                "works": int(a["works"]),
                "local_citations": int(a["local_citations"]),
                "country": first_country,
                "group": grp,
                "institution": a.get("primary_institution") or "",
            }
        )
    payload = {"nodes": nodes, "links": links}
    _cache_set(key, payload)
    return payload


def get_author_detail(
    author_id: int,
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
) -> Optional[Dict[str, Any]]:
    where, params = _filters(scope_mode, from_year, to_year, document_types)
    with get_frontier_db() as conn:
        author = conn.execute("SELECT * FROM frontier_authors WHERE id = ?", (author_id,)).fetchone()
        if not author:
            return None
        works = conn.execute(
            f"""
            SELECT DISTINCT w.id, w.openalex_id, w.title, w.publication_year, w.journal_name,
                            w.cited_by_count, w.local_citation_count, wa.institution_name, wa.institution_country_code
            {_base_joins()}
            JOIN frontier_work_authors wa ON wa.work_id = w.id
            WHERE {where} AND wa.author_id = ?
            ORDER BY w.publication_year DESC, w.cited_by_count DESC
            LIMIT 60
            """,
            params + [author_id],
        ).fetchall()
        work_ids = [int(r["id"]) for r in works]
        coauthors: List[Dict[str, Any]] = []
        topics: List[Dict[str, Any]] = []
        journals: List[Dict[str, Any]] = []
        if work_ids:
            ph = ",".join("?" for _ in work_ids)
            coauthors = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT a.id, a.display_name, COUNT(DISTINCT wa.work_id) AS shared_works,
                           MAX(wa.institution_country_code) AS country
                    FROM frontier_work_authors wa
                    JOIN frontier_authors a ON a.id = wa.author_id
                    WHERE wa.work_id IN ({ph}) AND wa.author_id != ?
                    GROUP BY a.id
                    ORDER BY shared_works DESC
                    LIMIT 15
                    """,
                    work_ids + [author_id],
                ).fetchall()
            ]
            topics = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT topic_code, topic_name, COUNT(DISTINCT work_id) AS works
                    FROM frontier_work_topics
                    WHERE work_id IN ({ph})
                    GROUP BY topic_code, topic_name
                    ORDER BY works DESC LIMIT 10
                    """,
                    work_ids,
                ).fetchall()
            ]
            journals = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT journal_name, COUNT(*) AS works
                    FROM frontier_works WHERE id IN ({ph})
                    GROUP BY journal_name ORDER BY works DESC LIMIT 8
                    """,
                    work_ids,
                ).fetchall()
            ]
    return {
        "author": dict(author),
        "works": [dict(r) for r in works],
        "coauthors": coauthors,
        "topics": topics,
        "journals": journals,
    }


def get_highly_cited(
    metric: str = "lcs",
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    domain_code: str = "",
    limit: int = 50,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    method_code: str = "",
) -> Dict[str, Any]:
    where, params = _filters(
        scope_mode, from_year, to_year, document_types,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    if metric == "external_seminal":
        with get_frontier_db() as conn:
            rows = conn.execute(
                f"""
                SELECT e.cited_openalex_id AS openalex_id,
                       COUNT(DISTINCT e.citing_work_id) AS cocite_count,
                       COALESCE(x.title, e.cited_openalex_id) AS title,
                       COALESCE(x.publication_year, 0) AS publication_year,
                       COALESCE(x.source_name, '') AS source_name,
                       COALESCE(x.primary_field, '') AS primary_field,
                       COALESCE(x.primary_subfield, '') AS primary_subfield,
                       COALESCE(x.authors_short, '') AS authors_short,
                       COALESCE(x.doi, '') AS doi,
                       COALESCE(x.cited_by_count, 0) AS cited_by_count,
                       CASE WHEN x.openalex_id IS NOT NULL THEN 1 ELSE 0 END AS enriched
                FROM frontier_citation_edges e
                JOIN frontier_works w ON w.id = e.citing_work_id
                JOIN frontier_scope_classifications s ON s.work_id = w.id
                LEFT JOIN frontier_journals j ON j.id = w.journal_id
                LEFT JOIN frontier_external_works x ON x.openalex_id = e.cited_openalex_id
                WHERE {where} AND e.cited_work_id IS NULL
                GROUP BY e.cited_openalex_id
                ORDER BY cocite_count DESC, cited_by_count DESC
                LIMIT ?
                """,
                params + [limit],
            ).fetchall()
        return {"metric": metric, "items": [dict(r) for r in rows], "scatter": []}

    order = {
        "lcs": "w.local_citation_count DESC, w.cited_by_count DESC",
        "gcs": "w.cited_by_count DESC, w.local_citation_count DESC",
        "recent": "(w.cited_by_count * 1.0 / MAX(1, ? - w.publication_year + 1)) DESC, w.cited_by_count DESC",
        "external_reach": "(w.cited_by_count - w.local_citation_count) DESC, w.cited_by_count DESC",
    }.get(metric, "w.local_citation_count DESC, w.cited_by_count DESC")

    query_params = list(params)
    if metric == "recent":
        query_params.append(to_year + 1)
    query_params.append(limit)

    with get_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT w.id, w.openalex_id, w.doi, w.title, w.publication_year, w.journal_name,
                   w.cited_by_count, w.local_citation_count, w.language, w.oa_status,
                   ROUND(w.cited_by_count * 1.0 / MAX(1, ? - w.publication_year + 1), 2) AS cites_per_year,
                   ({_EFFECTIVE_SCOPE_SQL}) AS scope_class
            {_base_joins()}
            WHERE {where}
            ORDER BY {order}
            LIMIT ?
            """,
            [to_year + 1] + query_params,
        ).fetchall()
        scatter_rows = conn.execute(
            f"""
            SELECT w.id, w.title, w.publication_year, w.journal_name, w.cited_by_count AS gcs, w.local_citation_count AS lcs
            {_base_joins()}
            WHERE {where} AND (w.cited_by_count > 0 OR w.local_citation_count > 0)
            ORDER BY (w.local_citation_count * 5 + w.cited_by_count) DESC
            LIMIT 120
            """,
            params,
        ).fetchall()
    return {
        "metric": metric,
        "items": [dict(r) for r in rows],
        "scatter": [dict(r) for r in scatter_rows],
    }


def list_works(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    country: str = "",
    study_country: str = "",
    source_id: str = "",
    topic_code: str = "",
    theory_code: str = "",
    domain_code: str = "",
    method_code: str = "",
    author_id: Optional[int] = None,
    analytical_group: str = "",
    geography_scheme: str = "china_separate",
    m49_region: str = "",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
    q: str = "",
    publisher_name: str = "",
    page: int = 1,
    per_page: int = 25,
) -> Dict[str, Any]:
    where, params = _filters(
        scope_mode,
        from_year,
        to_year,
        document_types,
        orientation,
        country,
        study_country,
        source_id,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
        publisher_name=publisher_name,
    )
    if topic_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_topics t WHERE t.work_id = w.id AND t.topic_code = ?)"
        params.append(topic_code)
    if theory_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_theories th WHERE th.work_id = w.id AND th.theory_code = ?)"
        params.append(theory_code)
    if author_id:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_authors wa WHERE wa.work_id = w.id AND wa.author_id = ?)"
        params.append(author_id)
    if analytical_group:
        # Resolve matching ISO codes for the requested analytical group
        from .geography import COUNTRY_CATALOG

        codes = [
            c for c in COUNTRY_CATALOG if not c.startswith("REG_") and classify_analytical_group(c, geography_scheme) == analytical_group
        ]
        if codes:
            ph = ",".join("?" for _ in codes)
            where += f" AND EXISTS (SELECT 1 FROM frontier_work_authors wa WHERE wa.work_id = w.id AND wa.institution_country_code IN ({ph}))"
            params.extend(codes)
        else:
            where += " AND 1 = 0"
    if m49_region:
        from .geography import COUNTRY_CATALOG

        codes = [c for c, meta in COUNTRY_CATALOG.items() if not c.startswith("REG_") and meta[2] == m49_region]
        if codes:
            ph = ",".join("?" for _ in codes)
            where += f" AND EXISTS (SELECT 1 FROM frontier_work_authors wa WHERE wa.work_id = w.id AND wa.institution_country_code IN ({ph}))"
            params.extend(codes)
        else:
            where += " AND 1 = 0"
    if q:
        where += " AND (w.title LIKE ? OR w.abstract LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])

    with get_frontier_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) {_base_joins()} WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT w.id, w.openalex_id, w.doi, w.title, w.title_zh, w.publication_year, w.journal_name,
                   w.cited_by_count, w.local_citation_count, w.language, w.oa_status, w.oa_url, w.apc_usd,
                   ({_EFFECTIVE_SCOPE_SQL}) AS scope_class,
                   s.rule_suggested_scope, s.primary_object, s.practice_problem, s.confidence,
                   s.human_final_scope, s.human_override_reason
            {_base_joins()}
            WHERE {where}
            ORDER BY w.publication_year DESC, w.cited_by_count DESC
            LIMIT ? OFFSET ?
            """,
            params + [per_page, (page - 1) * per_page],
        ).fetchall()
    return {"total": total, "page": page, "per_page": per_page, "items": [dict(r) for r in rows]}


def get_work_detail(work_id: int) -> Optional[Dict[str, Any]]:
    with get_frontier_db() as conn:
        row = conn.execute(
            f"""
            SELECT w.*, j.layer AS source_layer, j.name AS source_name,
                   s.scope_class, s.primary_object, s.practice_problem, s.evaluation_target, s.evaluation_use,
                   s.practical_contribution, s.evidence_quote, s.confidence, s.rules_version,
                   s.rule_a_hits_json, s.rule_b_hits_json, s.rule_c_hits_json, s.rule_suggested_scope,
                   s.human_final_scope, s.human_override_reason, s.human_reviewed_by, s.human_reviewed_at,
                   ({_EFFECTIVE_SCOPE_SQL}) AS effective_scope
            FROM frontier_works w
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            LEFT JOIN frontier_scope_classifications s ON s.work_id = w.id
            WHERE w.id = ?
            """,
            (work_id,),
        ).fetchone()
        if not row:
            return None
        authors = conn.execute(
            """
            SELECT a.id, a.display_name, a.orcid, wa.raw_author_name, wa.author_position,
                   wa.is_corresponding, wa.institution_name, wa.institution_country_code
            FROM frontier_work_authors wa JOIN frontier_authors a ON a.id = wa.author_id
            WHERE wa.work_id = ? ORDER BY wa.id
            """,
            (work_id,),
        ).fetchall()
        topics = conn.execute(
            "SELECT topic_code, topic_name, confidence FROM frontier_work_topics WHERE work_id = ? ORDER BY confidence DESC",
            (work_id,),
        ).fetchall()
        domains = conn.execute(
            "SELECT domain_code, domain_name, confidence FROM frontier_work_domains WHERE work_id = ? ORDER BY domain_code",
            (work_id,),
        ).fetchall()
        methods = conn.execute(
            "SELECT method_code, method_name, confidence FROM frontier_work_methods WHERE work_id = ? ORDER BY confidence DESC, method_code",
            (work_id,),
        ).fetchall()
        theories = conn.execute(
            "SELECT theory_code, theory_name, source_discipline, matched_terms_json, confidence FROM frontier_work_theories WHERE work_id = ? ORDER BY confidence DESC",
            (work_id,),
        ).fetchall()
        study_countries = conn.execute(
            "SELECT country_code, region_code, analytical_group, evidence_term, confidence FROM frontier_work_study_countries WHERE work_id = ? ORDER BY confidence DESC",
            (work_id,),
        ).fetchall()
        orientation = conn.execute(
            "SELECT orientation, confidence FROM frontier_research_orientations WHERE work_id = ? ORDER BY confidence DESC LIMIT 1",
            (work_id,),
        ).fetchone()
    result = dict(row)
    result["authors"] = [dict(r) for r in authors]
    result["domains"] = [dict(r) for r in domains]
    result["methods"] = [dict(r) for r in methods]
    result["topics"] = [dict(r) for r in topics]
    result["theories"] = [dict(r) for r in theories]
    result["study_countries"] = [
        {**dict(r), "name_zh": get_country_info(r["country_code"])["name_zh"]}
        for r in study_countries
    ]
    result["research_orientation"] = dict(orientation) if orientation else None
    return result


_LAYER_LABELS = {
    "core_seed": "L1 核心母体刊",
    "adjacent_filtered": "L2 邻近交叉刊",
    "comm_ssci_targeted": "L3 新传/文化 SSCI",
    "latam_ssci_targeted": "L4 拉美 SSCI/SciELO",
    "africa_ssci_targeted": "L5 非洲核心刊",
}
_LAYER_ORDER = ["core_seed", "adjacent_filtered"]


def get_methods_analytics(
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
    """Dedicated Read-Model for View 8 (Research Methods: distribution, annual shift, domains, countries, camps, layers)."""
    key = (
        f"methods|{scope_mode}|{from_year}|{to_year}|{','.join(document_types or [])}|"
        f"{orientation}|{geography_scheme}|{int(exclude_publications)}|{int(exclude_book_history)}|"
        f"{domain_code}|{int(exclude_l3_comm)}|{int(exclude_latam)}|{int(exclude_africa)}|{method_code}"
    )
    cached = _cache_get(key)
    if cached:
        return cached

    where, params = _filters(
        scope_mode,
        from_year,
        to_year,
        document_types,
        orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        domain_code=domain_code,
        method_code=method_code,
    )
    recent_start, recent_years, base_start, base_years = _window_splits(from_year, to_year)
    method_keys = [code for code, _, _, _ in RESEARCH_METHODS]
    method_name_map = {code: name for code, name, _, _ in RESEARCH_METHODS}
    method_desc_map = {code: desc for code, _, desc, _ in RESEARCH_METHODS}
    work_subq = f"SELECT w.id {_base_joins()} WHERE {where}"

    with get_frontier_db() as conn:
        total_works = int(
            conn.execute(f"SELECT COUNT(*) {_base_joins()} WHERE {where}", params).fetchone()[0]
        )
        tagged_row = conn.execute(
            f"""
            SELECT COUNT(*) AS tagged,
                   COALESCE(SUM(CASE WHEN mc >= 2 THEN 1 ELSE 0 END), 0) AS mixed
            FROM (
                SELECT w.id, COUNT(DISTINCT m.method_code) AS mc
                {_base_joins()}
                JOIN frontier_work_methods m ON m.work_id = w.id
                WHERE {where}
                GROUP BY w.id
            )
            """,
            params,
        ).fetchone()
        item_rows = conn.execute(
            f"""
            SELECT m.method_code,
                   COUNT(*) AS works,
                   COALESCE(SUM(w.cited_by_count), 0) AS citations,
                   SUM(CASE WHEN w.is_oa = 1 THEN 1 ELSE 0 END) AS oa_works,
                   SUM(CASE WHEN w.publication_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS recent_works,
                   SUM(CASE WHEN w.publication_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY m.method_code
            """,
            [recent_start, to_year, base_start, recent_start - 1, *params],
        ).fetchall()
        annual_rows = conn.execute(
            f"""
            SELECT w.publication_year AS year, m.method_code, COUNT(*) AS works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY w.publication_year, m.method_code
            ORDER BY w.publication_year ASC
            """,
            params,
        ).fetchall()
        dom_tot_rows = conn.execute(
            f"""
            SELECT d.domain_code, COUNT(*) AS works
            {_base_joins()}
            JOIN frontier_work_domains d ON d.work_id = w.id
            WHERE {where}
            GROUP BY d.domain_code
            """,
            params,
        ).fetchall()
        dom_method_rows = conn.execute(
            f"""
            SELECT d.domain_code, m.method_code, COUNT(*) AS works
            {_base_joins()}
            JOIN frontier_work_domains d ON d.work_id = w.id
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY d.domain_code, m.method_code
            """,
            params,
        ).fetchall()
        work_country_rows = conn.execute(
            f"""
            SELECT DISTINCT work_id, institution_country_code AS code
            FROM frontier_work_authors
            WHERE work_id IN ({work_subq}) AND institution_country_code != ''
            """,
            params,
        ).fetchall()
        work_method_rows = conn.execute(
            f"""
            SELECT work_id, method_code
            FROM frontier_work_methods
            WHERE work_id IN ({work_subq})
            """,
            params,
        ).fetchall()
        layer_tot_rows = conn.execute(
            f"""
            SELECT COALESCE(j.layer, 'other') AS layer, COUNT(*) AS total_works
            {_base_joins()}
            WHERE {where}
            GROUP BY layer
            """,
            params,
        ).fetchall()
        layer_tagged_rows = conn.execute(
            f"""
            SELECT COALESCE(j.layer, 'other') AS layer, COUNT(DISTINCT w.id) AS tagged_works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY layer
            """,
            params,
        ).fetchall()
        layer_method_rows = conn.execute(
            f"""
            SELECT COALESCE(j.layer, 'other') AS layer, m.method_code, COUNT(*) AS works
            {_base_joins()}
            JOIN frontier_work_methods m ON m.work_id = w.id
            WHERE {where}
            GROUP BY layer, m.method_code
            """,
            params,
        ).fetchall()

    tagged_works = int(tagged_row["tagged"] or 0) if tagged_row else 0
    mixed_works = int(tagged_row["mixed"] or 0) if tagged_row else 0
    tot_denom = max(total_works, 1)
    tagged_denom = max(tagged_works, 1)

    item_map = {r["method_code"]: dict(r) for r in item_rows}
    items = []
    for code in method_keys:
        r = item_map.get(code)
        w = int(r["works"]) if r else 0
        cites = int(r["citations"]) if r else 0
        oa = int(r["oa_works"]) if r else 0
        recent_w = int(r["recent_works"]) if r else 0
        base_w = int(r["base_works"]) if r else 0
        items.append(
            {
                "code": code,
                "name": method_name_map[code],
                "desc": method_desc_map[code],
                "works": w,
                "share": round(w / tot_denom, 4) if total_works else 0.0,
                "tagged_share": round(w / tagged_denom, 4) if tagged_works else 0.0,
                "citations": cites,
                "mean_citations": round(cites / w, 2) if w else 0.0,
                "oa_share": round(oa / w, 4) if w else 0.0,
                "recent_works": recent_w,
                "growth_rate": _annualized_growth(recent_w, recent_years, base_w, base_years) if w else 0.0,
            }
        )
    items.sort(key=lambda x: x["works"], reverse=True)

    # Annual series
    yr_map: Dict[int, Dict[str, int]] = {}
    for r in annual_rows:
        yr = int(r["year"])
        yr_map.setdefault(yr, {k: 0 for k in method_keys})[r["method_code"]] = int(r["works"])
    annual = [{"year": yr, **{k: yr_map[yr].get(k, 0) for k in method_keys}} for yr in sorted(yr_map)]

    # 9 Domains x 8 Methods matrix
    dom_tot_map = {r["domain_code"]: int(r["works"]) for r in dom_tot_rows}
    dom_m_map = {(r["domain_code"], r["method_code"]): int(r["works"]) for r in dom_method_rows}
    dom_cells = []
    for d_idx, (d_code, d_name, _, _) in enumerate(PUBLISHING_DOMAINS):
        d_tot = max(dom_tot_map.get(d_code, 0), 1)
        for m_idx, m_code in enumerate(method_keys):
            cnt = dom_m_map.get((d_code, m_code), 0)
            dom_cells.append(
                {
                    "domain_idx": d_idx,
                    "method_idx": m_idx,
                    "domain_code": d_code,
                    "domain_name": d_name,
                    "method_code": m_code,
                    "method_name": method_name_map[m_code],
                    "works": cnt,
                    "share": round(cnt / d_tot, 4) if cnt else 0.0,
                }
            )

    # Country & Camp method distribution (producer perspective, distinct work counting per country/camp)
    methods_by_work: Dict[int, List[str]] = {}
    for r in work_method_rows:
        methods_by_work.setdefault(int(r["work_id"]), []).append(r["method_code"])

    country_total: Dict[str, int] = {}
    country_tagged: Dict[str, int] = {}
    country_mixed: Dict[str, int] = {}
    country_m_counts: Dict[str, Dict[str, int]] = {}
    work_groups: Dict[int, set] = {}

    for r in work_country_rows:
        wid = int(r["work_id"])
        cc = r["code"]
        country_total[cc] = country_total.get(cc, 0) + 1
        m_list = methods_by_work.get(wid)
        if m_list:
            country_tagged[cc] = country_tagged.get(cc, 0) + 1
            if len(m_list) >= 2:
                country_mixed[cc] = country_mixed.get(cc, 0) + 1
            bucket = country_m_counts.setdefault(cc, {k: 0 for k in method_keys})
            for mc in m_list:
                bucket[mc] = bucket.get(mc, 0) + 1
        grp = classify_analytical_group(cc, geography_scheme)
        work_groups.setdefault(wid, set()).add(grp)

    ranked_countries = sorted(
        country_total.keys(),
        key=lambda cc: (country_tagged.get(cc, 0), country_total.get(cc, 0)),
        reverse=True,
    )[:15]

    country_methods = []
    country_cells = []
    for c_idx, cc in enumerate(ranked_countries):
        c_info = get_country_info(cc)
        c_tot = country_total.get(cc, 0)
        c_tag = country_tagged.get(cc, 0)
        c_mix = country_mixed.get(cc, 0)
        c_counts = country_m_counts.get(cc, {k: 0 for k in method_keys})
        c_shares = {k: (round(c_counts.get(k, 0) / c_tag, 4) if c_tag else 0.0) for k in method_keys}
        dom_mc = max(method_keys, key=lambda k: c_counts.get(k, 0)) if c_tag else ""
        country_methods.append(
            {
                "country": cc,
                "name_zh": c_info["name_zh"],
                "analytical_group": classify_analytical_group(cc, geography_scheme),
                "total_works": c_tot,
                "tagged_works": c_tag,
                "mixed_works": c_mix,
                "coverage_rate": round(c_tag / c_tot, 4) if c_tot else 0.0,
                "dominant_method_code": dom_mc,
                "dominant_method_name": method_name_map.get(dom_mc, ""),
                "methods": {k: c_counts.get(k, 0) for k in method_keys},
                "shares": c_shares,
            }
        )
        for m_idx, m_code in enumerate(method_keys):
            cnt = c_counts.get(m_code, 0)
            country_cells.append(
                {
                    "country_idx": c_idx,
                    "method_idx": m_idx,
                    "country": cc,
                    "name_zh": c_info["name_zh"],
                    "method_code": m_code,
                    "method_name": method_name_map[m_code],
                    "works": cnt,
                    "share": c_shares[m_code],
                }
            )

    # Group comparison (Global North / Global South excl. China / China)
    group_labels = dict(ANALYTICAL_GROUPS)
    group_order = [k for k in ANALYTICAL_GROUPS if any(k in gs for gs in work_groups.values())]
    group_total: Dict[str, int] = {k: 0 for k in group_order}
    group_tagged: Dict[str, int] = {k: 0 for k in group_order}
    group_m_counts: Dict[str, Dict[str, int]] = {k: {mc: 0 for mc in method_keys} for k in group_order}
    for wid, gs in work_groups.items():
        m_list = methods_by_work.get(wid)
        for g in gs:
            if g not in group_total:
                continue
            group_total[g] += 1
            if m_list:
                group_tagged[g] += 1
                for mc in m_list:
                    group_m_counts[g][mc] += 1

    group_comparison = []
    for g in group_order:
        g_tot = group_total[g]
        g_tag = group_tagged[g]
        counts = group_m_counts[g]
        shares = {mc: (round(counts[mc] / g_tag, 4) if g_tag else 0.0) for mc in method_keys}
        group_comparison.append(
            {
                "group": g,
                "label": group_labels.get(g, g),
                "total_works": g_tot,
                "tagged_works": g_tag,
                "coverage_rate": round(g_tag / g_tot, 4) if g_tot else 0.0,
                "methods": counts,
                "shares": shares,
            }
        )

    # Journal Layer comparison (L1-L5)
    layer_tot_map = {r["layer"]: int(r["total_works"]) for r in layer_tot_rows}
    layer_tag_map = {r["layer"]: int(r["tagged_works"]) for r in layer_tagged_rows}
    layer_m_map: Dict[str, Dict[str, int]] = {}
    for r in layer_method_rows:
        layer_m_map.setdefault(r["layer"], {})[r["method_code"]] = int(r["works"])

    layer_comparison = []
    for lyr in _LAYER_ORDER:
        l_tot = layer_tot_map.get(lyr, 0)
        if not l_tot:
            continue
        l_tag = layer_tag_map.get(lyr, 0)
        counts = {mc: layer_m_map.get(lyr, {}).get(mc, 0) for mc in method_keys}
        shares = {mc: (round(counts[mc] / l_tag, 4) if l_tag else 0.0) for mc in method_keys}
        layer_comparison.append(
            {
                "layer": lyr,
                "label": _LAYER_LABELS.get(lyr, lyr),
                "total_works": l_tot,
                "tagged_works": l_tag,
                "coverage_rate": round(l_tag / l_tot, 4) if l_tot else 0.0,
                "methods": counts,
                "shares": shares,
            }
        )

    payload = {
        "totals": {
            "works": total_works,
            "tagged_works": tagged_works,
            "mixed_method_works": mixed_works,
            "coverage_rate": round(tagged_works / tot_denom, 4) if total_works else 0.0,
            "mixed_rate": round(mixed_works / tagged_denom, 4) if tagged_works else 0.0,
        },
        "items": items,
        "items_total": len(items),
        "annual": annual,
        "domain_method_matrix": {
            "domains": [{"code": c, "name": n} for c, n, _, _ in PUBLISHING_DOMAINS],
            "methods": [{"code": c, "name": n} for c, n, _, _ in RESEARCH_METHODS],
            "cells": dom_cells,
        },
        "country_methods": country_methods,
        "country_methods_total": len(country_total),
        "country_method_matrix": {
            "countries": [{"country": c["country"], "name_zh": c["name_zh"], "tagged_works": c["tagged_works"], "total_works": c["total_works"]} for c in country_methods],
            "methods": [{"code": c, "name": n} for c, n, _, _ in RESEARCH_METHODS],
            "cells": country_cells,
        },
        "group_comparison": group_comparison,
        "layer_comparison": layer_comparison,
        "filters": {
            "scope_mode": scope_mode,
            "from_year": from_year,
            "to_year": to_year,
            "document_types": list(document_types or []),
            "orientation": orientation,
            "geography_scheme": geography_scheme,
            "method_code": method_code,
            "domain_code": domain_code,
        },
    }
    _cache_set(key, payload)
    return payload
