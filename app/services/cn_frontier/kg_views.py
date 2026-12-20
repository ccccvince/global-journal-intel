"""Standalone Multi-Perspective Knowledge Graphs (v2.10.0) for the CN Frontier Workspace.

Provides 4 dedicated, decoupled graph read-models complementing the 5D Ego Knowledge Graph:
1. Recent Publication Hotspots Graph (`get_cn_kg_hotspots`) — surging topics & concepts vs baseline
2. Institution Collaboration & Topic Graph (`get_cn_kg_institutions`) — bipartite + co-affiliation networks
3. Publishing Journal–Domain–Topic Graph (`get_cn_kg_publishing`) — 3-layer flow + topic-similarity camps
4. Research Method–Theory–Topic Graph (`get_cn_kg_methods`) — methodological landscape + annual evolution
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .analytics import _annualized_growth, _base_from, _cache_get, _cache_set, _filters
from .config import (
    CN_CONCEPTS,
    CN_DOMAINS,
    CN_DOMAIN_LABELS,
    CN_JOURNALS,
    CN_LAYERS,
    CN_LAYER_ORDER,
    CN_METHODS,
    CN_METHOD_LABELS,
    CN_THEORIES,
    CN_THEORY_LABELS,
    CN_TOPICS,
    INST_TYPE_RULES,
    infer_province,
)
from .db import get_cn_frontier_db
from .kg import _is_clean_kw, _norm_kw_key

_TOPIC_NAME: Dict[str, str] = {c: n for c, n, _, _ in CN_TOPICS}
_TOPIC_BUCKET: Dict[str, str] = {c: b for c, _, b, _ in CN_TOPICS}
_DOMAIN_COLORS: Dict[str, str] = {
    "CD01": "#002147",
    "CD02": "#1f5a8a",
    "CD03": "#2a6f68",
    "CD04": "#9a5b13",
    "CD05": "#5b3e7a",
    "CD06": "#7c3f1d",
    "CD07": "#0f766e",
    "CD08": "#475569",
}
_INST_TYPE_LABELS: Dict[str, str] = {c: lbl for c, lbl, _ in INST_TYPE_RULES}
_INST_TYPE_LABELS["other"] = "其他/未详"
_INST_TYPE_COLORS: Dict[str, str] = {
    "university": "#1d4ed8",
    "research_inst": "#0f766e",
    "publisher": "#be123c",
    "journal_office": "#b45309",
    "other": "#64748b",
}
_JOURNAL_META: Dict[str, Dict[str, Any]] = {j["name"]: j for j in CN_JOURNALS}

_HOT_STATUS_META: Dict[str, Dict[str, str]] = {
    "burst": {"label": "爆发升温", "color": "#bf462b"},
    "emerging": {"label": "新涌现", "color": "#b45309"},
    "rising": {"label": "稳步增长", "color": "#0f766e"},
    "mainstream": {"label": "主流盘面", "color": "#002147"},
}


def _slice_windows(from_year: int, to_year: int, recent_years: int = 2) -> Tuple[int, int, int, int, int, int]:
    """Return (recent_start, recent_end, recent_span, base_start, base_end, base_span)."""
    r_span_req = max(1, min(5, int(recent_years or 2)))
    span = max(1, to_year - from_year + 1)
    r_span = min(r_span_req, span)
    r_start = to_year - r_span + 1
    b_end = r_start - 1
    if b_end < from_year:
        return r_start, to_year, r_span, from_year, from_year - 1, 0
    b_span = min(3, b_end - from_year + 1)
    b_start = b_end - b_span + 1
    return r_start, to_year, r_span, b_start, b_end, b_span


def _hot_status(recent_cnt: int, base_cnt: int, base_span: int, growth: float) -> str:
    if base_span <= 0:
        return "mainstream"
    if base_cnt == 0 and recent_cnt > 0:
        return "emerging"
    if (base_cnt <= 2 and recent_cnt >= 5) or growth >= 0.30:
        return "burst"
    if growth >= 0.0:
        return "rising"
    return "mainstream"


def _row_to_work(r: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": int(r["id"]),
        "title": r["title"],
        "journal_name": r["journal_name"],
        "layer": r["layer"],
        "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", ""),
        "pub_year": int(r["pub_year"] or 0),
        "issue": r["issue"] or "",
        "authors": json.loads(r["authors_json"] or "[]")[:4],
        "first_institution": r["first_institution"] or "",
        "citations": int(r["citations"] or 0),
        "downloads": int(r["downloads"] or 0),
        "data_tier": r["data_tier"] or "full_meta",
    }


def _populate_slice_table(
    conn: sqlite3.Connection,
    table_name: str,
    where: str,
    params: Sequence[Any],
) -> None:
    conn.execute(f"DROP TABLE IF EXISTS temp.{table_name}")
    conn.execute(f"CREATE TEMP TABLE {table_name} (id INTEGER PRIMARY KEY)")
    conn.execute(f"INSERT INTO temp.{table_name} (id) SELECT w.id {_base_from()} WHERE {where}", list(params))


def _slice_key(
    prefix: str,
    scope_mode: str,
    from_year: int,
    to_year: int,
    exclude_general: bool,
    exclude_lis: bool,
    exclude_comm: bool,
    data_mode: str,
    index_tier: str,
    domain_code: str,
    article_type: str,
    fund_level: str,
    extra: str = "",
) -> str:
    return (
        f"{prefix}|{scope_mode}|{from_year}|{to_year}|{int(exclude_general)}|{int(exclude_lis)}|"
        f"{int(exclude_comm)}|{data_mode}|{index_tier}|{domain_code}|{article_type}|{fund_level}|{extra}"
    )


def _match_concept_ids_from_text(text: str) -> List[str]:
    if not text:
        return []
    hits: List[str] = []
    for code, _, kws in CN_CONCEPTS:
        if any(k in text for k in kws):
            hits.append(code)
    return hits


def _build_concept_counts_and_co(
    conn: sqlite3.Connection,
    table_name: str,
    collect_co: bool = False,
) -> Tuple[Counter, Dict[str, Counter], Counter]:
    """Scan titles/keywords of works in temp table for CN_CONCEPTS hits cleanly."""
    cc_counts: Counter = Counter()
    cc_topics: Dict[str, Counter] = defaultdict(Counter)
    cc_pairs: Counter = Counter()

    if collect_co:
        rows = conn.execute(
            f"""
            SELECT w.id, w.title, w.keywords_json,
                   GROUP_CONCAT(DISTINCT wt.topic_code) AS tcodes
            FROM cn_works w
            JOIN temp.{table_name} tw ON tw.id = w.id
            LEFT JOIN cn_work_topics wt ON wt.work_id = w.id
            GROUP BY w.id
            """
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT w.id, w.title, w.keywords_json FROM cn_works w JOIN temp.{table_name} tw ON tw.id = w.id"
        ).fetchall()

    for r in rows:
        txt = (r["title"] or "") + " " + (r["keywords_json"] or "")
        hits = _match_concept_ids_from_text(txt)
        if not hits:
            continue
        for c in hits:
            cc_counts[c] += 1
        if collect_co:
            tc_raw = r["tcodes"] or ""
            if tc_raw:
                tlist = tc_raw.split(",")
                for c in hits:
                    for tc in tlist:
                        if tc:
                            cc_topics[c][tc] += 1
            if len(hits) >= 2:
                hs = sorted(hits)
                for i in range(len(hs)):
                    for j in range(i + 1, len(hs)):
                        cc_pairs[(hs[i], hs[j])] += 1
    return cc_counts, cc_topics, cc_pairs


# ---------------------------------------------------------------------------
# 1. Recent Publication Hotspots Knowledge Graph
# ---------------------------------------------------------------------------

def get_cn_kg_hotspots(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    recent_years: int = 2,
    max_nodes: int = 24,
) -> Dict[str, Any]:
    """Dedicated graph of recent publication hotspots (topics + domestic concepts + emerging keywords)."""
    r_yrs = max(1, min(5, int(recent_years or 2)))
    cap = max(12, min(34, int(max_nodes or 24)))
    key = _slice_key(
        "kg_hot_v1", scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        data_mode, index_tier, domain_code, article_type, fund_level, f"{r_yrs}|{cap}",
    )
    cached = _cache_get(key)
    if cached:
        return cached

    r_start, r_end, r_span, b_start, b_end, b_span = _slice_windows(from_year, to_year, r_yrs)
    where_all, params_all = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )
    where_rec, params_rec = _filters(
        scope_mode=scope_mode, from_year=r_start, to_year=r_end,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )
    where_base, params_base = _filters(
        scope_mode=scope_mode, from_year=b_start, to_year=b_end,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    ) if b_span > 0 else ("1 = 0", [])

    where_rec = f"({where_rec}) AND w.pub_year > 0"
    where_base = f"({where_base}) AND w.pub_year > 0" if b_span > 0 else "1 = 0"

    _concept_name = {c: n for c, n, _ in CN_CONCEPTS}
    _concept_kws = {c: kws for c, _, kws in CN_CONCEPTS}

    with get_cn_frontier_db() as conn:
        _populate_slice_table(conn, "_kgh_all", where_all, params_all)
        _populate_slice_table(conn, "_kgh_rec", where_rec, params_rec)
        _populate_slice_table(conn, "_kgh_base", where_base, params_base)
        try:
            rec_cov = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) AS full_meta,
                       SUM(CASE WHEN w.data_tier = 'toc_catalog' THEN 1 ELSE 0 END) AS toc_catalog,
                       COUNT(DISTINCT w.journal_name) AS journals,
                       SUM(CASE WHEN w.downloads > 0 THEN 1 ELSE 0 END) AS dl_nonzero,
                       SUM(CASE WHEN w.citations > 0 THEN 1 ELSE 0 END) AS cit_nonzero
                FROM cn_works w JOIN temp._kgh_rec tw ON tw.id = w.id
                """
            ).fetchone()
            base_total = int(conn.execute("SELECT COUNT(*) FROM temp._kgh_base").fetchone()[0] or 0)
            rec_total = int((rec_cov["total"] if rec_cov else 0) or 0)

            # Topics recent vs baseline
            t_rec_rows = conn.execute(
                """
                SELECT wt.topic_code, COUNT(*) AS cnt, COALESCE(SUM(w.downloads), 0) AS dl
                FROM cn_work_topics wt
                JOIN temp._kgh_rec tw ON tw.id = wt.work_id
                JOIN cn_works w ON w.id = wt.work_id
                GROUP BY wt.topic_code
                """
            ).fetchall()
            t_base_rows = conn.execute(
                """
                SELECT wt.topic_code, COUNT(*) AS cnt
                FROM cn_work_topics wt
                JOIN temp._kgh_base tw ON tw.id = wt.work_id
                GROUP BY wt.topic_code
                """
            ).fetchall()
            t_rec = {r["topic_code"]: (int(r["cnt"] or 0), int(r["dl"] or 0)) for r in t_rec_rows}
            t_base = {r["topic_code"]: int(r["cnt"] or 0) for r in t_base_rows}

            # Topic-topic co-occurrence inside recent window
            tt_rows = conn.execute(
                """
                SELECT t1.topic_code AS a, t2.topic_code AS b, COUNT(*) AS w
                FROM cn_work_topics t1
                JOIN temp._kgh_rec tw ON tw.id = t1.work_id
                JOIN cn_work_topics t2 ON t2.work_id = t1.work_id AND t1.topic_code < t2.topic_code
                GROUP BY t1.topic_code, t2.topic_code
                ORDER BY w DESC LIMIT 120
                """
            ).fetchall()

            # Domestic concepts (title + keywords scan — covers TOC-only recent rows too!)
            cc_rec, cc_topics, cc_pairs = _build_concept_counts_and_co(conn, "_kgh_rec", collect_co=True)
            cc_base, _, _ = _build_concept_counts_and_co(conn, "_kgh_base", collect_co=False) if b_span > 0 else (Counter(), {}, Counter())

            # Recent fine-grained keywords (full_meta subset) to surface newest buzzwords not yet in CT/CC
            kw_rec_rows = conn.execute(
                """
                SELECT k.keyword, COUNT(*) AS cnt
                FROM cn_work_keywords k
                JOIN temp._kgh_rec tw ON tw.id = k.work_id
                GROUP BY k.keyword
                ORDER BY cnt DESC LIMIT 60
                """
            ).fetchall()
            kw_candidates = [
                (r["keyword"].strip(), int(r["cnt"] or 0))
                for r in kw_rec_rows
                if _is_clean_kw((r["keyword"] or "").strip())
            ]
            kw_base_map: Dict[str, int] = {}
            if kw_candidates and b_span > 0:
                kw_names = [k for k, _ in kw_candidates]
                ph = ",".join("?" for _ in kw_names)
                for r in conn.execute(
                    f"SELECT k.keyword, COUNT(*) AS cnt FROM cn_work_keywords k JOIN temp._kgh_base tw ON tw.id = k.work_id WHERE k.keyword IN ({ph}) GROUP BY k.keyword",
                    kw_names,
                ).fetchall():
                    kw_base_map[r["keyword"]] = int(r["cnt"] or 0)

            # Annual total & annual topic shares across slice
            ann_tot_rows = conn.execute(
                """
                SELECT w.pub_year AS year, COUNT(*) AS total
                FROM cn_works w JOIN temp._kgh_all tw ON tw.id = w.id
                WHERE w.pub_year > 0
                GROUP BY w.pub_year ORDER BY w.pub_year
                """
            ).fetchall()
            ann_totals = {int(r["year"]): int(r["total"] or 0) for r in ann_tot_rows}
            years_list = sorted(ann_totals.keys())

            ann_t_rows = conn.execute(
                """
                SELECT w.pub_year AS year, wt.topic_code, COUNT(*) AS cnt
                FROM cn_work_topics wt
                JOIN temp._kgh_all tw ON tw.id = wt.work_id
                JOIN cn_works w ON w.id = wt.work_id
                WHERE w.pub_year > 0
                GROUP BY w.pub_year, wt.topic_code
                """
            ).fetchall()
            ann_topic_map: Dict[str, Dict[int, int]] = defaultdict(dict)
            for r in ann_t_rows:
                ann_topic_map[r["topic_code"]][int(r["year"])] = int(r["cnt"] or 0)

            # Build unified hotspot nodes (up to ~14 topics + up to ~8 concepts + up to ~6 emerging keywords)
            nodes: List[Dict[str, Any]] = []
            topic_items: List[Dict[str, Any]] = []
            for code, name, _, _ in CN_TOPICS:
                rcnt, rdl = t_rec.get(code, (0, 0))
                if rcnt <= 0:
                    continue
                bcnt = t_base.get(code, 0)
                gr = _annualized_growth(rcnt, r_span, bcnt, b_span) if b_span > 0 else 0.0
                st = _hot_status(rcnt, bcnt, b_span, gr)
                item = {
                    "id": f"topic:{code}",
                    "node_type": "topic",
                    "code": code,
                    "label": name,
                    "recent_works": rcnt,
                    "base_works": bcnt,
                    "share": round(rcnt / max(rec_total, 1), 4),
                    "growth_rate": gr,
                    "status": st,
                    "status_label": _HOT_STATUS_META[st]["label"],
                    "color": _HOT_STATUS_META[st]["color"],
                    "recent_downloads": rdl,
                    "drill_params": {"topic_code": code, "from_year": r_start, "to_year": r_end},
                    "pivot": {"entity_type": "concept", "entity_value": code, "label": name},
                }
                topic_items.append(item)

            topic_items.sort(key=lambda x: (x["recent_works"], x["growth_rate"]), reverse=True)
            sel_topics = topic_items[: min(14, max(8, cap - 8))]
            sel_topic_codes = {x["code"] for x in sel_topics}
            nodes.extend(sel_topics)

            seen_norm = {_norm_kw_key(x["label"]) for x in sel_topics}
            concept_items: List[Dict[str, Any]] = []
            for ccode, cname in _concept_name.items():
                rcnt = int(cc_rec.get(ccode, 0))
                if rcnt <= 0:
                    continue
                bcnt = int(cc_base.get(ccode, 0))
                gr = _annualized_growth(rcnt, r_span, bcnt, b_span) if b_span > 0 else 0.0
                st = _hot_status(rcnt, bcnt, b_span, gr)
                concept_items.append(
                    {
                        "id": f"concept:{ccode}",
                        "node_type": "concept",
                        "code": ccode,
                        "label": cname,
                        "recent_works": rcnt,
                        "base_works": bcnt,
                        "share": round(rcnt / max(rec_total, 1), 4),
                        "growth_rate": gr,
                        "status": st,
                        "status_label": _HOT_STATUS_META[st]["label"],
                        "color": _HOT_STATUS_META[st]["color"],
                        "recent_downloads": 0,
                        "drill_params": {"q": _concept_kws[ccode][0], "from_year": r_start, "to_year": r_end},
                        "pivot": {"entity_type": "concept", "entity_value": ccode, "label": cname},
                    }
                )
            concept_items.sort(key=lambda x: (x["growth_rate"] if x["recent_works"] >= 10 else -9, x["recent_works"]), reverse=True)
            sel_concepts = [c for c in concept_items if _norm_kw_key(c["label"]) not in seen_norm][: min(8, max(3, cap - len(nodes)))]
            sel_concept_codes = {c["code"] for c in sel_concepts}
            for c in sel_concepts:
                seen_norm.add(_norm_kw_key(c["label"]))
            nodes.extend(sel_concepts)

            # Emerging fine-grained keywords (fill remaining cap)
            kw_slots = max(0, cap - len(nodes))
            sel_kws: List[str] = []
            if kw_slots > 0 and kw_candidates:
                kw_items: List[Dict[str, Any]] = []
                for kw, rcnt in kw_candidates:
                    nk = _norm_kw_key(kw)
                    if nk in seen_norm or (rec_total >= 50 and rcnt < 3):
                        continue
                    # Avoid duplicating short stems already represented by selected concepts
                    if any(nk == _norm_kw_key(c_kw) for cc in sel_concept_codes for c_kw in _concept_kws[cc]):
                        continue
                    bcnt = kw_base_map.get(kw, 0)
                    gr = _annualized_growth(rcnt, r_span, bcnt, b_span) if b_span > 0 else 0.0
                    st = _hot_status(rcnt, bcnt, b_span, gr)
                    kw_items.append(
                        {
                            "id": f"keyword:{kw}",
                            "node_type": "keyword",
                            "code": kw,
                            "label": kw,
                            "recent_works": rcnt,
                            "base_works": bcnt,
                            "share": round(rcnt / max(int((rec_cov["full_meta"] if rec_cov else 0) or rec_total), 1), 4),
                            "growth_rate": gr,
                            "status": st,
                            "status_label": _HOT_STATUS_META[st]["label"],
                            "color": _HOT_STATUS_META[st]["color"],
                            "recent_downloads": 0,
                            "drill_params": {"keyword": kw, "from_year": r_start, "to_year": r_end},
                            "pivot": {"entity_type": "concept", "entity_value": kw, "label": kw},
                        }
                    )
                    seen_norm.add(nk)
                kw_items.sort(key=lambda x: (x["recent_works"], x["growth_rate"]), reverse=True)
                for it in kw_items[:kw_slots]:
                    nodes.append(it)
                    sel_kws.append(it["code"])

            # Links: topic-topic, concept-topic, concept-concept, keyword-topic
            links: List[Dict[str, Any]] = []
            seen_edges: set[Tuple[str, str]] = set()
            min_w = 1 if rec_total < 40 else 2

            def _add_link(s: str, t: str, w: int, rel: str) -> None:
                if s == t or w < min_w or (s, t) in seen_edges or (t, s) in seen_edges:
                    return
                seen_edges.add((s, t))
                links.append({"source": s, "target": t, "weight": int(w), "relation": rel})

            for r in tt_rows:
                if r["a"] in sel_topic_codes and r["b"] in sel_topic_codes:
                    _add_link(f"topic:{r['a']}", f"topic:{r['b']}", int(r["w"]), "议题共现")
            for cc in sel_concept_codes:
                for tc, cnt in cc_topics.get(cc, Counter()).most_common(4):
                    if tc in sel_topic_codes:
                        _add_link(f"concept:{cc}", f"topic:{tc}", int(cnt), "概念—议题")
            for (c1, c2), cnt in cc_pairs.most_common(25):
                if c1 in sel_concept_codes and c2 in sel_concept_codes:
                    _add_link(f"concept:{c1}", f"concept:{c2}", int(cnt), "概念共现")

            if sel_kws:
                ph_k = ",".join("?" for _ in sel_kws)
                kt_rows = conn.execute(
                    f"""
                    SELECT k.keyword, wt.topic_code, COUNT(DISTINCT k.work_id) AS cnt
                    FROM cn_work_keywords k
                    JOIN temp._kgh_rec tw ON tw.id = k.work_id
                    JOIN cn_work_topics wt ON wt.work_id = k.work_id
                    WHERE k.keyword IN ({ph_k})
                    GROUP BY k.keyword, wt.topic_code
                    ORDER BY cnt DESC LIMIT 60
                    """,
                    sel_kws,
                ).fetchall()
                per_kw: Counter = Counter()
                for r in kt_rows:
                    if r["topic_code"] in sel_topic_codes and per_kw[r["keyword"]] < 3:
                        _add_link(f"keyword:{r['keyword']}", f"topic:{r['topic_code']}", int(r["cnt"]), "新词—议题")
                        per_kw[r["keyword"]] += 1

            links.sort(key=lambda x: x["weight"], reverse=True)
            links = links[:95]

            # Surging leaderboard (top 12 across topics + concepts sorted by annualized growth with min support)
            min_sup = 1 if rec_total < 40 else 8
            ranking = [x for x in (topic_items + concept_items) if x["recent_works"] >= min_sup]
            ranking.sort(key=lambda x: (1 if x["status"] in ("burst", "emerging") else 0, x["growth_rate"], x["recent_works"]), reverse=True)
            surging_top = ranking[:12]

            # Annual share evolution for Top 6 surging/largest recent topics
            evo_candidates = sorted(
                topic_items,
                key=lambda x: (1 if x["growth_rate"] > 0.1 and x["recent_works"] >= max(5, rec_total * 0.015) else 0, x["recent_works"]),
                reverse=True,
            )[:6]
            evo_series = [
                {
                    "code": x["code"],
                    "name": x["label"],
                    "color": x["color"],
                    "data": [
                        round(ann_topic_map.get(x["code"], {}).get(y, 0) / max(ann_totals.get(y, 0), 1), 4)
                        for y in years_list
                    ],
                    "counts": [ann_topic_map.get(x["code"], {}).get(y, 0) for y in years_list],
                }
                for x in evo_candidates
            ]

            # Recent representative papers: latest hot vs highest downloads
            latest_rows = conn.execute(
                """
                SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.issue, w.authors_json,
                       w.first_institution, w.citations, w.downloads, w.data_tier
                FROM cn_works w JOIN temp._kgh_rec tw ON tw.id = w.id
                ORDER BY w.pub_year DESC, (CASE WHEN w.data_tier = 'full_meta' THEN 1 ELSE 0 END) DESC,
                         w.downloads DESC, w.references_count DESC, w.id DESC
                LIMIT 15
                """
            ).fetchall()
            dl_rows = conn.execute(
                """
                SELECT w.id, w.title, w.journal_name, w.layer, w.pub_year, w.issue, w.authors_json,
                       w.first_institution, w.citations, w.downloads, w.data_tier
                FROM cn_works w JOIN temp._kgh_rec tw ON tw.id = w.id
                ORDER BY w.downloads DESC, w.citations DESC, w.pub_year DESC, w.id DESC
                LIMIT 15
                """
            ).fetchall()
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kgh_all")
            conn.execute("DROP TABLE IF EXISTS temp._kgh_rec")
            conn.execute("DROP TABLE IF EXISTS temp._kgh_base")

    payload = {
        "window": {
            "recent_start": r_start,
            "recent_end": r_end,
            "recent_years": r_span,
            "base_start": b_start,
            "base_end": b_end,
            "base_years": b_span,
            "recent_total": rec_total,
            "base_total": base_total,
        },
        "coverage": {
            "recent_full_meta": int((rec_cov["full_meta"] if rec_cov else 0) or 0),
            "recent_toc_catalog": int((rec_cov["toc_catalog"] if rec_cov else 0) or 0),
            "recent_journals": int((rec_cov["journals"] if rec_cov else 0) or 0),
            "dl_nonzero": int((rec_cov["dl_nonzero"] if rec_cov else 0) or 0),
            "cit_nonzero": int((rec_cov["cit_nonzero"] if rec_cov else 0) or 0),
        },
        "statuses": _HOT_STATUS_META,
        "nodes": nodes,
        "links": links,
        "surging_ranking": surging_top,
        "annual_evolution": {"years": years_list, "series": evo_series},
        "recent_works_latest": [_row_to_work(r) for r in latest_rows],
        "recent_works_downloads": [_row_to_work(r) for r in dl_rows],
    }
    _cache_set(key, payload)
    return payload


# ---------------------------------------------------------------------------
# 2. Standalone Institution Collaboration & Topic Bipartite Graph
# ---------------------------------------------------------------------------

def get_cn_kg_institutions(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    inst_type: str = "",
    sub_mode: str = "topic",
    max_insts: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """Dedicated institution graph: either institution-topic bipartite map (with canonical dedup & pagination) or co-authorship network."""
    sm = "collab" if sub_mode == "collab" else "topic"
    cap = max(10, min(160, int(max_insts or 50)))
    off = max(0, int(offset or 0))
    key = _slice_key(
        "kg_inst_v3", scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        data_mode, index_tier, domain_code, article_type, fund_level, f"{inst_type}|{sm}|{cap}|{off}",
    )
    cached = _cache_get(key)
    if cached:
        return cached

    r_start, r_end, _, _, _, _ = _slice_windows(from_year, to_year, 2)
    where, base_params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )
    type_sql = " AND i.inst_type = ?" if inst_type in _INST_TYPE_LABELS else ""
    type_params = [inst_type] if type_sql else []

    with get_cn_frontier_db() as conn:
        _populate_slice_table(conn, "_kgi_works", where, base_params)
        try:
            total_works = int(conn.execute("SELECT COUNT(*) FROM temp._kgi_works").fetchone()[0] or 0)
            inst_covered = int(
                conn.execute(
                    "SELECT COUNT(DISTINCT i.work_id) FROM cn_work_institutions i JOIN temp._kgi_works tw ON tw.id = i.work_id"
                ).fetchone()[0] or 0
            )

            # Type & province breakdown over valid institutions
            type_rows = conn.execute(
                """
                SELECT i.inst_type, COUNT(DISTINCT i.work_id) AS works, COUNT(DISTINCT i.institution_name) AS insts
                FROM cn_work_institutions i
                JOIN temp._kgi_works tw ON tw.id = i.work_id
                GROUP BY i.inst_type
                ORDER BY works DESC
                """
            ).fetchall()
            prov_rows = conn.execute(
                f"""
                SELECT i.province, COUNT(DISTINCT i.work_id) AS works
                FROM cn_work_institutions i
                JOIN temp._kgi_works tw ON tw.id = i.work_id
                WHERE i.province != '' {type_sql}
                GROUP BY i.province
                ORDER BY works DESC LIMIT 12
                """,
                type_params,
            ).fetchall()

            # Load raw institution rows for matching slice so canonical cleaning & pagination are exact (no '1）武汉大学' splits!)
            raw_inst_rows = conn.execute(
                f"""
                SELECT i.work_id, i.institution_name, i.province, i.inst_type, w.pub_year
                FROM cn_work_institutions i
                JOIN temp._kgi_works tw ON tw.id = i.work_id
                JOIN cn_works w ON w.id = i.work_id
                WHERE i.institution_name != '' AND LENGTH(i.institution_name) >= 2 {type_sql}
                """,
                type_params,
            ).fetchall()

            inst_work_ids: Dict[str, set[int]] = defaultdict(set)
            inst_recent_ids: Dict[str, set[int]] = defaultdict(set)
            inst_raw_names: Dict[str, Counter] = defaultdict(Counter)
            inst_prov_cnt: Dict[str, Counter] = defaultdict(Counter)
            inst_type_cnt: Dict[str, Counter] = defaultdict(Counter)
            work_to_canons: Dict[int, set[str]] = defaultdict(set)
            raw_seen: set[str] = set()

            for r in raw_inst_rows:
                raw_nm = (r["institution_name"] or "").strip()
                canon = _clean_inst_display(raw_nm)
                if not canon or len(canon) < 2 or re.fullmatch(r"[\d\W_]+", canon):
                    continue
                raw_seen.add(raw_nm)
                wid = int(r["work_id"])
                yr = int(r["pub_year"] or 0)
                prov = (r["province"] or "").strip() or infer_province(canon)
                it_val = (r["inst_type"] or "other").strip()

                inst_work_ids[canon].add(wid)
                if r_start <= yr <= r_end:
                    inst_recent_ids[canon].add(wid)
                inst_raw_names[canon][raw_nm] += 1
                if prov:
                    inst_prov_cnt[canon][prov] += 1
                inst_type_cnt[canon][it_val] += 1
                work_to_canons[wid].add(canon)

            all_canons_sorted = sorted(
                inst_work_ids.keys(),
                key=lambda nm: (-len(inst_work_ids[nm]), -len(inst_recent_ids.get(nm, ())), nm),
            )
            total_matching_insts = len(all_canons_sorted)
            merged_variants = max(0, len(raw_seen) - total_matching_insts)
            safe_off = min(off, max(0, total_matching_insts - 1)) if total_matching_insts else 0
            page_canons = all_canons_sorted[safe_off : safe_off + cap]
            page_set = set(page_canons)
            canon_rank = {nm: idx + 1 for idx, nm in enumerate(all_canons_sorted)}

            # Map raw_name -> canon only for selected page institutions so SQL topic/collab lookups are fast
            inst_meta: Dict[str, Dict[str, Any]] = {}
            raw_to_canon: Dict[str, str] = {}
            for nm in page_canons:
                it_val = inst_type_cnt[nm].most_common(1)[0][0] if inst_type_cnt[nm] else "other"
                prov = inst_prov_cnt[nm].most_common(1)[0][0] if inst_prov_cnt[nm] else ""
                drill_raw = inst_raw_names[nm].most_common(1)[0][0]
                inst_meta[nm] = {
                    "works": len(inst_work_ids[nm]),
                    "recent_works": len(inst_recent_ids.get(nm, ())),
                    "province": prov,
                    "inst_type": it_val,
                    "inst_type_label": _INST_TYPE_LABELS.get(it_val, "其他/未详"),
                    "drill_name": drill_raw,
                    "rank": canon_rank[nm],
                    "variants": len(inst_raw_names[nm]),
                }
                for rnm in inst_raw_names[nm]:
                    raw_to_canon[rnm] = nm

            # Compute collab edges strictly among selected page canonical institutions
            pair_weights: Counter = Counter()
            collab_peers_by_inst: Counter = Counter()
            for w_canons in work_to_canons.values():
                hit = sorted(c for c in w_canons if c in page_set)
                if len(hit) < 2:
                    continue
                for i in range(len(hit)):
                    for j in range(i + 1, len(hit)):
                        pair_weights[(hit[i], hit[j])] += 1
            col_limit = min(360, max(120, cap * 4))
            top_pairs = pair_weights.most_common(col_limit)
            for (a, b), _ in top_pairs:
                collab_peers_by_inst[a] += 1
                collab_peers_by_inst[b] += 1

            # Also count global collab peers per page institution across ALL institutions (not just page peers)
            global_peers: Dict[str, set[str]] = defaultdict(set)
            for w_canons in work_to_canons.values():
                if len(w_canons) < 2:
                    continue
                hit = [c for c in w_canons if c in page_set]
                if not hit:
                    continue
                for c in hit:
                    for other in w_canons:
                        if other != c:
                            global_peers[c].add(other)

            top_topic_by_inst: Dict[str, Tuple[str, int]] = {}
            nodes: List[Dict[str, Any]] = []
            links: List[Dict[str, Any]] = []

            if page_canons:
                # Topic associations per canonical institution (deduped by work_id)
                work_ids_needed: set[int] = set()
                for nm in page_canons:
                    work_ids_needed.update(inst_work_ids[nm])
                w_topics: Dict[int, List[str]] = defaultdict(list)
                for tr in conn.execute(
                    "SELECT DISTINCT wt.work_id, wt.topic_code FROM cn_work_topics wt JOIN temp._kgi_works tw ON tw.id = wt.work_id"
                ).fetchall():
                    wid = int(tr["work_id"])
                    if wid in work_ids_needed:
                        w_topics[wid].append(tr["topic_code"])

                inst_topic_cnt: Dict[str, Counter] = defaultdict(Counter)
                topic_totals: Counter = Counter()
                for nm in page_canons:
                    for wid in inst_work_ids[nm]:
                        for tc in w_topics.get(wid, ()):
                            inst_topic_cnt[nm][tc] += 1
                            topic_totals[tc] += 1
                    if inst_topic_cnt[nm]:
                        top_topic_by_inst[nm] = inst_topic_cnt[nm].most_common(1)[0]

                if sm == "collab":
                    active_insts = {a for (a, _), _ in top_pairs} | {b for (_, b), _ in top_pairs}
                    chosen = [nm for nm in page_canons if nm in active_insts] if active_insts else page_canons
                    chosen_set = set(chosen)
                    for nm in chosen:
                        m = inst_meta[nm]
                        tc_top = top_topic_by_inst.get(nm, ("", 0))[0]
                        nodes.append(
                            {
                                "id": f"inst:{nm}",
                                "node_type": "institution",
                                "inst_type": m["inst_type"],
                                "label": nm,
                                "works": m["works"],
                                "recent_works": m["recent_works"],
                                "province": m["province"],
                                "inst_type_label": m["inst_type_label"],
                                "top_topic": _TOPIC_NAME.get(tc_top, ""),
                                "collab_peers": len(global_peers.get(nm, ())),
                                "color": _INST_TYPE_COLORS.get(m["inst_type"], "#64748b"),
                                "drill_params": {"institution": m["drill_name"]},
                                "pivot": {"entity_type": "institution", "entity_value": m["drill_name"], "label": nm},
                            }
                        )
                    for (a, b), wcnt in top_pairs:
                        if a in chosen_set and b in chosen_set:
                            links.append(
                                {
                                    "source": f"inst:{a}",
                                    "target": f"inst:{b}",
                                    "weight": int(wcnt),
                                    "relation": "跨机构合著",
                                }
                            )
                else:
                    # Bipartite: selected canonical institutions ↔ active topics (up to 16 so long-tail colleges connect cleanly!)
                    topic_cap = 16 if (cap >= 40 or safe_off > 0) else 14
                    top_tcs = [tc for tc, _ in topic_totals.most_common(topic_cap)]
                    top_tc_set = set(top_tcs)
                    for nm in page_canons:
                        m = inst_meta[nm]
                        tc_top = top_topic_by_inst.get(nm, ("", 0))[0]
                        nodes.append(
                            {
                                "id": f"inst:{nm}",
                                "node_type": "institution",
                                "inst_type": m["inst_type"],
                                "label": nm,
                                "rank": m["rank"],
                                "works": m["works"],
                                "recent_works": m["recent_works"],
                                "province": m["province"],
                                "inst_type_label": m["inst_type_label"],
                                "top_topic": _TOPIC_NAME.get(tc_top, ""),
                                "collab_peers": len(global_peers.get(nm, ())),
                                "color": _INST_TYPE_COLORS.get(m["inst_type"], "#64748b"),
                                "drill_params": {"institution": m["drill_name"]},
                                "pivot": {"entity_type": "institution", "entity_value": m["drill_name"], "label": nm},
                            }
                        )
                    for tc in top_tcs:
                        nodes.append(
                            {
                                "id": f"topic:{tc}",
                                "node_type": "topic",
                                "label": _TOPIC_NAME.get(tc, tc),
                                "works": int(topic_totals[tc]),
                                "color": "#002147",
                                "drill_params": {"topic_code": tc},
                                "pivot": {"entity_type": "concept", "entity_value": tc, "label": _TOPIC_NAME.get(tc, tc)},
                            }
                        )
                    edge_cap = 3 if cap > 36 else 4
                    for nm in page_canons:
                        kept = 0
                        for tc, cnt in inst_topic_cnt[nm].most_common(6):
                            if tc in top_tc_set and kept < edge_cap:
                                links.append(
                                    {
                                        "source": f"inst:{nm}",
                                        "target": f"topic:{tc}",
                                        "weight": int(cnt),
                                        "relation": "主攻议题",
                                    }
                                )
                                kept += 1

            ranking = [
                {
                    "institution": nm,
                    "drill_name": inst_meta[nm]["drill_name"],
                    "rank": inst_meta[nm]["rank"],
                    "variants": inst_meta[nm]["variants"],
                    "works": inst_meta[nm]["works"],
                    "recent_works": inst_meta[nm]["recent_works"],
                    "province": inst_meta[nm]["province"],
                    "inst_type": inst_meta[nm]["inst_type"],
                    "inst_type_label": inst_meta[nm]["inst_type_label"],
                    "top_topic_code": top_topic_by_inst.get(nm, ("", 0))[0],
                    "top_topic_name": _TOPIC_NAME.get(top_topic_by_inst.get(nm, ("", 0))[0], ""),
                    "collab_peers": len(global_peers.get(nm, ())),
                }
                for nm in page_canons
            ]
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kgi_works")

    payload = {
        "sub_mode": sm,
        "window": {"from_year": from_year, "to_year": to_year, "recent_start": r_start, "recent_end": r_end},
        "coverage": {
            "total_works": total_works,
            "inst_covered": inst_covered,
            "inst_rate": round(inst_covered / max(total_works, 1), 4),
            "total_matching_insts": total_matching_insts,
            "merged_variants": merged_variants,
            "shown_insts": len([n for n in nodes if n.get("node_type") == "institution"]),
            "offset": safe_off,
            "limit": cap,
        },
        "type_colors": _INST_TYPE_COLORS,
        "type_labels": _INST_TYPE_LABELS,
        "type_breakdown": [
            {
                "inst_type": r["inst_type"] or "other",
                "label": _INST_TYPE_LABELS.get(r["inst_type"] or "other", "其他/未详"),
                "color": _INST_TYPE_COLORS.get(r["inst_type"] or "other", "#64748b"),
                "works": int(r["works"] or 0),
                "insts": int(r["insts"] or 0),
            }
            for r in type_rows
        ],
        "province_top": [{"province": r["province"], "works": int(r["works"] or 0)} for r in prov_rows],
        "nodes": nodes,
        "links": links,
        "ranking": ranking,
    }
    _cache_set(key, payload)
    return payload


_INST_PREFIX_RE = re.compile(
    r"^(?:[\s\ue000-\uf8ff\(\)（）\[\]【】①-⑩\.．、,，;；:：]+|\d+[\)）\]】\.．、\s\ue000-\uf8ff]+)+"
)
_INST_PUA_RE = re.compile(r"[\ue000-\uf8ff]+")


def _clean_inst_display(raw: str) -> str:
    """Non-destructively strip OCR/PDF PUA chars and leading numbering prefixes (e.g. '1）武汉大学', '2\\ue010武汉大学')."""
    s = _INST_PREFIX_RE.sub("", (raw or "").strip())
    s = _INST_PUA_RE.sub("", s).strip()
    return _INST_PREFIX_RE.sub("", s).strip()


_PROV_PALETTE: List[str] = [
    "#002147", "#1d4ed8", "#0f766e", "#2a6f68", "#1f5a8a", "#5b3e7a",
    "#b45309", "#9a5b13", "#be123c", "#7c3f1d", "#0e7490", "#334155",
]


def get_cn_kg_inst_universe(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    inst_type: str = "university",
) -> Dict[str, Any]:
    """Full-universe canonical institution/university landscape: every matching school, province treemap, tier histogram & CSV-ready directory."""
    it_norm = inst_type if inst_type in _INST_TYPE_LABELS else ""
    key = _slice_key(
        "kg_inst_univ_v1", scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        data_mode, index_tier, domain_code, article_type, fund_level, it_norm,
    )
    cached = _cache_get(key)
    if cached:
        return cached

    r_start, r_end, _, _, _, _ = _slice_windows(from_year, to_year, 2)
    where, base_params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )
    type_sql = " AND i.inst_type = ?" if it_norm else ""
    type_params = [it_norm] if it_norm else []

    with get_cn_frontier_db() as conn:
        _populate_slice_table(conn, "_kgu_works", where, base_params)
        try:
            total_works = int(conn.execute("SELECT COUNT(*) FROM temp._kgu_works").fetchone()[0] or 0)
            inst_covered = int(
                conn.execute(
                    "SELECT COUNT(DISTINCT i.work_id) FROM cn_work_institutions i JOIN temp._kgu_works tw ON tw.id = i.work_id"
                ).fetchone()[0] or 0
            )
            type_rows = conn.execute(
                """
                SELECT i.inst_type, COUNT(DISTINCT i.work_id) AS works, COUNT(DISTINCT i.institution_name) AS insts
                FROM cn_work_institutions i
                JOIN temp._kgu_works tw ON tw.id = i.work_id
                GROUP BY i.inst_type
                ORDER BY works DESC
                """
            ).fetchall()

            # Load all (work_id, raw_name, province, inst_type, pub_year) for matching slice (~4k-6k rows!)
            rows = conn.execute(
                f"""
                SELECT i.work_id, i.institution_name, i.province, i.inst_type, w.pub_year
                FROM cn_work_institutions i
                JOIN temp._kgu_works tw ON tw.id = i.work_id
                JOIN cn_works w ON w.id = i.work_id
                WHERE i.institution_name != '' AND LENGTH(i.institution_name) >= 2 {type_sql}
                """,
                type_params,
            ).fetchall()

            # Topic mappings per work_id inside matching institutions
            work_topics: Dict[int, List[str]] = defaultdict(list)
            for tr in conn.execute(
                f"""
                SELECT DISTINCT wt.work_id, wt.topic_code
                FROM cn_work_topics wt
                JOIN temp._kgu_works tw ON tw.id = wt.work_id
                WHERE EXISTS (
                    SELECT 1 FROM cn_work_institutions i
                    WHERE i.work_id = wt.work_id {type_sql}
                )
                """,
                type_params,
            ).fetchall():
                work_topics[int(tr["work_id"])].append(tr["topic_code"])
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kgu_works")

    # Canonicalize & deduplicate work_ids cleanly per merged institution
    inst_work_ids: Dict[str, set[int]] = defaultdict(set)
    inst_recent_ids: Dict[str, set[int]] = defaultdict(set)
    inst_raw_counts: Dict[str, Counter] = defaultdict(Counter)
    inst_prov_counts: Dict[str, Counter] = defaultdict(Counter)
    inst_type_counts: Dict[str, Counter] = defaultdict(Counter)
    work_to_canons: Dict[int, set[str]] = defaultdict(set)
    unique_works_set: set[int] = set()
    raw_names_seen: set[str] = set()

    for r in rows:
        raw_nm = (r["institution_name"] or "").strip()
        canon = _clean_inst_display(raw_nm)
        if not canon or len(canon) < 2 or re.fullmatch(r"[\d\W_]+", canon):
            continue
        raw_names_seen.add(raw_nm)
        wid = int(r["work_id"])
        yr = int(r["pub_year"] or 0)
        prov = (r["province"] or "").strip() or infer_province(canon)
        it_val = (r["inst_type"] or "other").strip()

        inst_work_ids[canon].add(wid)
        unique_works_set.add(wid)
        if r_start <= yr <= r_end:
            inst_recent_ids[canon].add(wid)
        inst_raw_counts[canon][raw_nm] += 1
        if prov:
            inst_prov_counts[canon][prov] += 1
        inst_type_counts[canon][it_val] += 1
        work_to_canons[wid].add(canon)

    # Collaboration peer counts (canonical-level)
    collab_peers: Dict[str, set[str]] = defaultdict(set)
    for w_canons in work_to_canons.values():
        if len(w_canons) < 2:
            continue
        clist = list(w_canons)
        for a in clist:
            for b in clist:
                if a != b:
                    collab_peers[a].add(b)

    # Build full items list
    items: List[Dict[str, Any]] = []
    prov_totals: Counter = Counter()
    prov_inst_cnt: Counter = Counter()
    topic_avail: Counter = Counter()

    for canon, wset in inst_work_ids.items():
        wcnt = len(wset)
        rcnt = len(inst_recent_ids.get(canon, ()))
        prov = inst_prov_counts[canon].most_common(1)[0][0] if inst_prov_counts[canon] else "其他/待核"
        it_val = inst_type_counts[canon].most_common(1)[0][0] if inst_type_counts[canon] else "other"
        drill_raw = inst_raw_counts[canon].most_common(1)[0][0]
        raw_variants = len(inst_raw_counts[canon])

        tc_counter: Counter = Counter()
        for wid in wset:
            for tc in work_topics.get(wid, ()):
                tc_counter[tc] += 1
        top_tc, _ = tc_counter.most_common(1)[0] if tc_counter else ("", 0)
        if top_tc:
            topic_avail[top_tc] += 1

        prov_totals[prov] += wcnt
        prov_inst_cnt[prov] += 1

        if wcnt >= 100:
            tb = "100+"
        elif wcnt >= 30:
            tb = "30-99"
        elif wcnt >= 10:
            tb = "10-29"
        elif wcnt >= 5:
            tb = "5-9"
        elif wcnt >= 2:
            tb = "2-4"
        else:
            tb = "1"

        items.append(
            {
                "name": canon,
                "drill_name": drill_raw,
                "variants": raw_variants,
                "province": prov,
                "inst_type": it_val,
                "inst_type_label": _INST_TYPE_LABELS.get(it_val, "其他/未详"),
                "works": wcnt,
                "recent_works": rcnt,
                "collab_peers": len(collab_peers.get(canon, ())),
                "top_topic_code": top_tc,
                "top_topic_name": _TOPIC_NAME.get(top_tc, ""),
                "tier_bucket": tb,
            }
        )

    items.sort(key=lambda x: (-x["works"], -x["recent_works"], -x["collab_peers"], x["name"]))
    for idx, it in enumerate(items, 1):
        it["rank"] = idx

    total_insts = len(items)
    merged_variants = max(0, len(raw_names_seen) - total_insts)
    total_occ = sum(x["works"] for x in items) or 1
    top10_share = round(sum(x["works"] for x in items[:10]) / total_occ, 4)
    top30_share = round(sum(x["works"] for x in items[:30]) / total_occ, 4)
    top50_share = round(sum(x["works"] for x in items[:50]) / total_occ, 4)

    tier_order = ["100+", "30-99", "10-29", "5-9", "2-4", "1"]
    tier_labels = {
        "100+": "100 篇以上",
        "30-99": "30–99 篇",
        "10-29": "10–29 篇",
        "5-9": "5–9 篇",
        "2-4": "2–4 篇",
        "1": "仅 1 篇（长尾）",
    }
    tier_counts: Counter = Counter()
    tier_works: Counter = Counter()
    for it in items:
        tier_counts[it["tier_bucket"]] += 1
        tier_works[it["tier_bucket"]] += it["works"]
    tier_hist = [
        {
            "bucket": b,
            "label": tier_labels[b],
            "insts": int(tier_counts[b]),
            "works": int(tier_works[b]),
            "inst_share": round(tier_counts[b] / max(total_insts, 1), 4),
        }
        for b in tier_order
    ]

    # Hierarchical Province → ALL Universities Treemap payload
    by_prov: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for it in items:
        by_prov[it["province"]].append(it)

    sorted_provs = [p for p, _ in prov_totals.most_common()]
    treemap: List[Dict[str, Any]] = []
    for p_idx, prov in enumerate(sorted_provs):
        pcol = "#64748b" if prov == "其他/待核" else _PROV_PALETTE[p_idx % len(_PROV_PALETTE)]
        children = [
            {
                "name": it["name"],
                "value": it["works"],
                "rank": it["rank"],
                "province": it["province"],
                "inst_type": it["inst_type"],
                "inst_type_label": it["inst_type_label"],
                "recent_works": it["recent_works"],
                "collab_peers": it["collab_peers"],
                "top_topic_name": it["top_topic_name"],
                "drill_name": it["drill_name"],
            }
            for it in by_prov[prov]
        ]
        treemap.append(
            {
                "name": prov,
                "value": int(prov_totals[prov]),
                "inst_count": int(prov_inst_cnt[prov]),
                "itemStyle": {"color": pcol, "borderColor": "#ffffff", "borderWidth": 2},
                "children": children,
            }
        )

    provinces_list = [
        {"province": p, "works": int(prov_totals[p]), "inst_count": int(prov_inst_cnt[p])}
        for p in sorted_provs
    ]
    topics_list = [
        {"code": tc, "name": _TOPIC_NAME.get(tc, tc), "inst_count": int(cnt)}
        for tc, cnt in topic_avail.most_common()
    ]

    payload = {
        "inst_type": it_norm,
        "window": {"from_year": from_year, "to_year": to_year, "recent_start": r_start, "recent_end": r_end},
        "coverage": {
            "total_works": total_works,
            "inst_covered": inst_covered,
            "inst_rate": round(inst_covered / max(total_works, 1), 4),
        },
        "summary": {
            "total_insts": total_insts,
            "unique_works": len(unique_works_set),
            "total_occ": int(sum(x["works"] for x in items)),
            "provinces_count": len([p for p in sorted_provs if p != "其他/待核"]),
            "merged_variants": merged_variants,
            "top10_share": top10_share,
            "top30_share": top30_share,
            "top50_share": top50_share,
            "ge10_count": int(tier_counts["100+"] + tier_counts["30-99"] + tier_counts["10-29"]),
            "single_count": int(tier_counts["1"]),
        },
        "type_breakdown": [
            {
                "inst_type": r["inst_type"] or "other",
                "label": _INST_TYPE_LABELS.get(r["inst_type"] or "other", "其他/未详"),
                "color": _INST_TYPE_COLORS.get(r["inst_type"] or "other", "#64748b"),
                "works": int(r["works"] or 0),
                "insts": int(r["insts"] or 0),
            }
            for r in type_rows
        ],
        "province_top": [{"province": p["province"], "works": p["works"]} for p in provinces_list[:12]],
        "tier_hist": tier_hist,
        "provinces": provinces_list,
        "topics": topics_list,
        "treemap": treemap,
        "items": items,
    }
    _cache_set(key, payload)
    return payload


# ---------------------------------------------------------------------------
# 3. Standalone Publishing (Journal–Domain–Topic Flow & Topic Similarity) Graph
# ---------------------------------------------------------------------------

def get_cn_kg_publishing(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    sub_mode: str = "flow",
    max_journals: int = 20,
) -> Dict[str, Any]:
    """Dedicated publishing output graph: Journal-Domain-Topic 3-layer flow OR Journal topic-similarity camps."""
    sm = "similarity" if sub_mode == "similarity" else "flow"
    cap = max(10, min(30, int(max_journals or 20)))
    key = _slice_key(
        "kg_pub_v1", scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        data_mode, index_tier, domain_code, article_type, fund_level, f"{sm}|{cap}",
    )
    cached = _cache_get(key)
    if cached:
        return cached

    r_start, r_end, r_span, b_start, b_end, b_span = _slice_windows(from_year, to_year, 2)
    where, base_params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )

    with get_cn_frontier_db() as conn:
        _populate_slice_table(conn, "_kgp_works", where, base_params)
        try:
            total_works = int(conn.execute("SELECT COUNT(*) FROM temp._kgp_works").fetchone()[0] or 0)
            j_rows = conn.execute(
                """
                SELECT w.journal_id, w.journal_name, w.layer,
                       COUNT(*) AS works,
                       SUM(CASE WHEN w.pub_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS rec_works,
                       SUM(CASE WHEN w.pub_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
                FROM cn_works w JOIN temp._kgp_works tw ON tw.id = w.id
                GROUP BY w.journal_id, w.journal_name, w.layer
                ORDER BY works DESC
                LIMIT ?
                """,
                (r_start, r_end, b_start if b_span > 0 else -1, b_end if b_span > 0 else -1, cap + (10 if sm == "similarity" else 0)),
            ).fetchall()

            sel_jnames = [r["journal_name"] for r in j_rows]
            j_info = {
                r["journal_name"]: {
                    "journal_id": int(r["journal_id"]) if r["journal_id"] else None,
                    "layer": r["layer"],
                    "layer_code": CN_LAYERS.get(r["layer"], {}).get("code", ""),
                    "color": CN_LAYERS.get(r["layer"], {}).get("color", "#475569"),
                    "core_tier": (_JOURNAL_META.get(r["journal_name"]) or {}).get("core_tier", ""),
                    "works": int(r["works"] or 0),
                    "recent_works": int(r["rec_works"] or 0),
                    "growth_rate": _annualized_growth(int(r["rec_works"] or 0), r_span, int(r["base_works"] or 0), b_span) if b_span > 0 else 0.0,
                }
                for r in j_rows
            }

            # Layer x Domain stacked shares for secondary bar chart
            ld_rows = conn.execute(
                """
                SELECT w.layer, wd.domain_code, COUNT(DISTINCT w.id) AS cnt
                FROM cn_works w
                JOIN temp._kgp_works tw ON tw.id = w.id
                JOIN cn_work_domains wd ON wd.work_id = w.id
                GROUP BY w.layer, wd.domain_code
                """
            ).fetchall()
            layer_tot_rows = conn.execute(
                "SELECT w.layer, COUNT(*) AS cnt FROM cn_works w JOIN temp._kgp_works tw ON tw.id = w.id GROUP BY w.layer"
            ).fetchall()
            layer_totals = {r["layer"]: int(r["cnt"] or 0) for r in layer_tot_rows}
            ld_map: Dict[str, Dict[str, int]] = defaultdict(dict)
            for r in ld_rows:
                ld_map[r["layer"]][r["domain_code"]] = int(r["cnt"] or 0)

            layer_domain_matrix = {
                "domains": [{"code": c, "name": n, "color": _DOMAIN_COLORS.get(c, "#475569")} for c, n, _, _ in CN_DOMAINS],
                "layers": [
                    {
                        "layer": lc,
                        "code": CN_LAYERS[lc]["code"],
                        "label": CN_LAYERS[lc]["short"],
                        "total_works": layer_totals.get(lc, 0),
                        "shares": [round(ld_map[lc].get(c, 0) / max(layer_totals.get(lc, 0), 1), 4) for c, _, _, _ in CN_DOMAINS],
                        "counts": [ld_map[lc].get(c, 0) for c, _, _, _ in CN_DOMAINS],
                    }
                    for lc in CN_LAYER_ORDER
                    if layer_totals.get(lc, 0) > 0
                ],
            }

            nodes: List[Dict[str, Any]] = []
            links: List[Dict[str, Any]] = []
            top_topic_by_j: Dict[str, str] = {}
            top_dom_by_j: Dict[str, str] = {}

            if sel_jnames:
                ph_j = ",".join("?" for _ in sel_jnames)
                jt_rows = conn.execute(
                    f"""
                    SELECT w.journal_name, wt.topic_code, COUNT(*) AS cnt
                    FROM cn_works w
                    JOIN temp._kgp_works tw ON tw.id = w.id
                    JOIN cn_work_topics wt ON wt.work_id = w.id
                    WHERE w.journal_name IN ({ph_j})
                    GROUP BY w.journal_name, wt.topic_code
                    ORDER BY cnt DESC
                    """,
                    sel_jnames,
                ).fetchall()
                j_topic_vec: Dict[str, Dict[str, int]] = defaultdict(dict)
                for r in jt_rows:
                    jn, tc, cnt = r["journal_name"], r["topic_code"], int(r["cnt"] or 0)
                    j_topic_vec[jn][tc] = cnt
                    if jn not in top_topic_by_j:
                        top_topic_by_j[jn] = tc

                jd_rows = conn.execute(
                    f"""
                    SELECT w.journal_name, wd.domain_code, COUNT(*) AS cnt
                    FROM cn_works w
                    JOIN temp._kgp_works tw ON tw.id = w.id
                    JOIN cn_work_domains wd ON wd.work_id = w.id
                    WHERE w.journal_name IN ({ph_j})
                    GROUP BY w.journal_name, wd.domain_code
                    ORDER BY cnt DESC
                    """,
                    sel_jnames,
                ).fetchall()
                for r in jd_rows:
                    if r["journal_name"] not in top_dom_by_j:
                        top_dom_by_j[r["journal_name"]] = r["domain_code"]

                if sm == "similarity":
                    # Cosine similarity between journals across 18 topic vectors
                    chosen = [jn for jn in sel_jnames if j_topic_vec.get(jn)][: cap + 8]
                    norms: Dict[str, float] = {
                        jn: math.sqrt(sum(v * v for v in j_topic_vec[jn].values())) or 1.0
                        for jn in chosen
                    }
                    for jn in chosen:
                        inf = j_info[jn]
                        nodes.append(
                            {
                                "id": f"journal:{jn}",
                                "node_type": "journal",
                                "layer": inf["layer"],
                                "layer_code": inf["layer_code"],
                                "core_tier": inf["core_tier"],
                                "label": f"《{jn}》",
                                "raw_name": jn,
                                "works": inf["works"],
                                "recent_works": inf["recent_works"],
                                "growth_rate": inf["growth_rate"],
                                "top_topic": _TOPIC_NAME.get(top_topic_by_j.get(jn, ""), ""),
                                "top_domain": CN_DOMAIN_LABELS.get(top_dom_by_j.get(jn, ""), ""),
                                "color": inf["color"],
                                "drill_params": {"journal_id": inf["journal_id"]} if inf["journal_id"] else {"q": jn},
                                "pivot": {"entity_type": "journal", "entity_value": jn, "label": f"《{jn}》"},
                            }
                        )
                    sim_pairs: List[Tuple[str, str, float]] = []
                    for j1 in chosen:
                        v1 = j_topic_vec[j1]
                        cands: List[Tuple[str, float]] = []
                        for j2 in chosen:
                            if j1 == j2:
                                continue
                            v2 = j_topic_vec[j2]
                            dot = sum(val * v2.get(k, 0) for k, val in v1.items())
                            if dot <= 0:
                                continue
                            cos = dot / (norms[j1] * norms[j2])
                            if cos >= 0.35:
                                cands.append((j2, cos))
                        cands.sort(key=lambda x: x[1], reverse=True)
                        for j2, cos in cands[:3]:
                            a, b = (j1, j2) if j1 < j2 else (j2, j1)
                            sim_pairs.append((a, b, round(cos, 3)))
                    seen_p: set[Tuple[str, str]] = set()
                    sim_pairs.sort(key=lambda x: x[2], reverse=True)
                    for a, b, cos in sim_pairs:
                        if (a, b) in seen_p:
                            continue
                        seen_p.add((a, b))
                        links.append(
                            {
                                "source": f"journal:{a}",
                                "target": f"journal:{b}",
                                "weight": round(cos * 100, 1),
                                "similarity": cos,
                                "relation": f"议题相似度 {int(round(cos * 100))}%",
                            }
                        )
                else:
                    # 3-layer flow: Journal (left) → Domain (middle) → Topic (right)
                    chosen_j = sel_jnames[:cap]
                    chosen_j_set = set(chosen_j)
                    for jn in chosen_j:
                        inf = j_info[jn]
                        nodes.append(
                            {
                                "id": f"journal:{jn}",
                                "node_type": "journal",
                                "layer": inf["layer"],
                                "layer_code": inf["layer_code"],
                                "core_tier": inf["core_tier"],
                                "label": f"《{jn}》",
                                "raw_name": jn,
                                "works": inf["works"],
                                "recent_works": inf["recent_works"],
                                "growth_rate": inf["growth_rate"],
                                "top_topic": _TOPIC_NAME.get(top_topic_by_j.get(jn, ""), ""),
                                "top_domain": CN_DOMAIN_LABELS.get(top_dom_by_j.get(jn, ""), ""),
                                "color": inf["color"],
                                "drill_params": {"journal_id": inf["journal_id"]} if inf["journal_id"] else {"q": jn},
                                "pivot": {"entity_type": "journal", "entity_value": jn, "label": f"《{jn}》"},
                            }
                        )
                    dom_totals: Counter = Counter()
                    per_j_dom: Counter = Counter()
                    jd_kept: List[Tuple[str, str, int]] = []
                    for r in jd_rows:
                        jn, dc, cnt = r["journal_name"], r["domain_code"], int(r["cnt"] or 0)
                        if jn not in chosen_j_set:
                            continue
                        dom_totals[dc] += cnt
                        if per_j_dom[jn] < 3:
                            jd_kept.append((jn, dc, cnt))
                            per_j_dom[jn] += 1

                    active_doms = [c for c, _, _, _ in CN_DOMAINS if dom_totals.get(c, 0) > 0]
                    for dc in active_doms:
                        nodes.append(
                            {
                                "id": f"domain:{dc}",
                                "node_type": "domain",
                                "label": CN_DOMAIN_LABELS.get(dc, dc),
                                "works": dom_totals[dc],
                                "color": _DOMAIN_COLORS.get(dc, "#475569"),
                                "drill_params": {"domain_code": dc},
                                "pivot": None,
                            }
                        )
                    for jn, dc, cnt in jd_kept:
                        links.append({"source": f"journal:{jn}", "target": f"domain:{dc}", "weight": cnt, "relation": "载文领域"})

                    # Domain → Top 14 Topics empirical overlap
                    dt_rows = conn.execute(
                        """
                        SELECT wd.domain_code, wt.topic_code, COUNT(DISTINCT wt.work_id) AS cnt
                        FROM cn_work_domains wd
                        JOIN temp._kgp_works tw ON tw.id = wd.work_id
                        JOIN cn_work_topics wt ON wt.work_id = wd.work_id
                        GROUP BY wd.domain_code, wt.topic_code
                        ORDER BY cnt DESC
                        """
                    ).fetchall()
                    t_totals: Counter = Counter()
                    dt_by_topic: Dict[str, Tuple[str, int]] = {}
                    for r in dt_rows:
                        dc, tc, cnt = r["domain_code"], r["topic_code"], int(r["cnt"] or 0)
                        t_totals[tc] += cnt
                        if tc not in dt_by_topic:
                            dt_by_topic[tc] = (dc, cnt)
                    top_tcs = [tc for tc, _ in t_totals.most_common(14)]
                    top_tc_set = set(top_tcs)
                    for tc in top_tcs:
                        nodes.append(
                            {
                                "id": f"topic:{tc}",
                                "node_type": "topic",
                                "label": _TOPIC_NAME.get(tc, tc),
                                "works": t_totals[tc],
                                "color": "#334155",
                                "drill_params": {"topic_code": tc},
                                "pivot": {"entity_type": "concept", "entity_value": tc, "label": _TOPIC_NAME.get(tc, tc)},
                            }
                        )
                    per_t: Counter = Counter()
                    for r in dt_rows:
                        dc, tc, cnt = r["domain_code"], r["topic_code"], int(r["cnt"] or 0)
                        if tc in top_tc_set and dc in active_doms and per_t[tc] < 2:
                            links.append({"source": f"domain:{dc}", "target": f"topic:{tc}", "weight": cnt, "relation": "细分议题"})
                            per_t[tc] += 1

            ranking = [
                {
                    "journal_name": jn,
                    "journal_id": j_info[jn]["journal_id"],
                    "layer": j_info[jn]["layer"],
                    "layer_code": j_info[jn]["layer_code"],
                    "core_tier": j_info[jn]["core_tier"],
                    "works": j_info[jn]["works"],
                    "recent_works": j_info[jn]["recent_works"],
                    "growth_rate": j_info[jn]["growth_rate"],
                    "top_domain_name": CN_DOMAIN_LABELS.get(top_dom_by_j.get(jn, ""), ""),
                    "top_topic_name": _TOPIC_NAME.get(top_topic_by_j.get(jn, ""), ""),
                }
                for jn in sel_jnames[:16]
            ]
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kgp_works")

    payload = {
        "sub_mode": sm,
        "window": {"from_year": from_year, "to_year": to_year, "recent_start": r_start, "recent_end": r_end},
        "total_works": total_works,
        "nodes": nodes,
        "links": links,
        "layer_domain_matrix": layer_domain_matrix,
        "ranking": ranking,
    }
    _cache_set(key, payload)
    return payload


# ---------------------------------------------------------------------------
# 4. Standalone Research Method–Theory–Topic & Method–Journal Graph
# ---------------------------------------------------------------------------

def get_cn_kg_methods(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    exclude_general: bool = False,
    exclude_lis: bool = False,
    exclude_comm: bool = False,
    data_mode: str = "all",
    index_tier: str = "",
    domain_code: str = "",
    article_type: str = "",
    fund_level: str = "",
    sub_mode: str = "theory_topic",
) -> Dict[str, Any]:
    """Dedicated research method graph: Method-Topic-Theory triad OR Method-Journal preference network."""
    sm = "journal" if sub_mode == "journal" else "theory_topic"
    key = _slice_key(
        "kg_meth_v1", scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        data_mode, index_tier, domain_code, article_type, fund_level, sm,
    )
    cached = _cache_get(key)
    if cached:
        return cached

    r_start, r_end, r_span, b_start, b_end, b_span = _slice_windows(from_year, to_year, 2)
    where, base_params = _filters(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
    )

    _meth_palette = ["#0f766e", "#0d9488", "#115e59", "#0e7490", "#0284c7", "#2a6f68", "#1d4ed8", "#bf462b"]
    _meth_color = {c: _meth_palette[i % len(_meth_palette)] for i, (c, _, _) in enumerate(CN_METHODS)}

    with get_cn_frontier_db() as conn:
        _populate_slice_table(conn, "_kgm_works", where, base_params)
        try:
            total_works = int(conn.execute("SELECT COUNT(*) FROM temp._kgm_works").fetchone()[0] or 0)
            m_cov = int(conn.execute("SELECT COUNT(DISTINCT wm.work_id) FROM cn_work_methods wm JOIN temp._kgm_works tw ON tw.id = wm.work_id").fetchone()[0] or 0)
            t_cov = int(conn.execute("SELECT COUNT(DISTINCT wt.work_id) FROM cn_work_theories wt JOIN temp._kgm_works tw ON tw.id = wt.work_id").fetchone()[0] or 0)

            m_rows = conn.execute(
                """
                SELECT wm.method_code,
                       COUNT(*) AS works,
                       SUM(CASE WHEN w.pub_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS rec_works,
                       SUM(CASE WHEN w.pub_year BETWEEN ? AND ? THEN 1 ELSE 0 END) AS base_works
                FROM cn_work_methods wm
                JOIN temp._kgm_works tw ON tw.id = wm.work_id
                JOIN cn_works w ON w.id = wm.work_id
                GROUP BY wm.method_code
                """,
                (r_start, r_end, b_start if b_span > 0 else -1, b_end if b_span > 0 else -1),
            ).fetchall()
            m_map = {r["method_code"]: r for r in m_rows}

            mt_topic_rows = conn.execute(
                """
                SELECT wm.method_code, wt.topic_code, COUNT(*) AS cnt
                FROM cn_work_methods wm
                JOIN temp._kgm_works tw ON tw.id = wm.work_id
                JOIN cn_work_topics wt ON wt.work_id = wm.work_id
                GROUP BY wm.method_code, wt.topic_code
                ORDER BY cnt DESC
                """
            ).fetchall()
            top_topic_by_m: Dict[str, str] = {}
            topic_totals: Counter = Counter()
            for r in mt_topic_rows:
                mc, tc, cnt = r["method_code"], r["topic_code"], int(r["cnt"] or 0)
                if mc not in top_topic_by_m:
                    top_topic_by_m[mc] = tc
                topic_totals[tc] += cnt

            mth_rows = conn.execute(
                """
                SELECT wm.method_code, wth.theory_code, COUNT(*) AS cnt
                FROM cn_work_methods wm
                JOIN temp._kgm_works tw ON tw.id = wm.work_id
                JOIN cn_work_theories wth ON wth.work_id = wm.work_id
                GROUP BY wm.method_code, wth.theory_code
                ORDER BY cnt DESC
                """
            ).fetchall()
            top_theory_by_m: Dict[str, str] = {}
            for r in mth_rows:
                if r["method_code"] not in top_theory_by_m:
                    top_theory_by_m[r["method_code"]] = r["theory_code"]

            mj_rows = conn.execute(
                """
                SELECT wm.method_code, w.journal_id, w.journal_name, w.layer, COUNT(*) AS cnt
                FROM cn_work_methods wm
                JOIN temp._kgm_works tw ON tw.id = wm.work_id
                JOIN cn_works w ON w.id = wm.work_id
                GROUP BY wm.method_code, w.journal_id, w.journal_name, w.layer
                ORDER BY cnt DESC
                """
            ).fetchall()
            top_j_by_m: Dict[str, str] = {}
            j_meth_tot: Counter = Counter()
            j_meta_local: Dict[str, Tuple[Optional[int], str]] = {}
            for r in mj_rows:
                mc, jn, cnt = r["method_code"], r["journal_name"], int(r["cnt"] or 0)
                if mc not in top_j_by_m:
                    top_j_by_m[mc] = jn
                j_meth_tot[jn] += cnt
                j_meta_local[jn] = (int(r["journal_id"]) if r["journal_id"] else None, r["layer"])

            # Annual evolution of method share (%)
            ann_tot_rows = conn.execute(
                "SELECT w.pub_year AS year, COUNT(*) AS total FROM cn_works w JOIN temp._kgm_works tw ON tw.id = w.id WHERE w.pub_year > 0 GROUP BY w.pub_year ORDER BY w.pub_year"
            ).fetchall()
            ann_totals = {int(r["year"]): int(r["total"] or 0) for r in ann_tot_rows}
            years_list = sorted(ann_totals.keys())
            ann_m_rows = conn.execute(
                """
                SELECT w.pub_year AS year, wm.method_code, COUNT(*) AS cnt
                FROM cn_work_methods wm
                JOIN temp._kgm_works tw ON tw.id = wm.work_id
                JOIN cn_works w ON w.id = wm.work_id
                WHERE w.pub_year > 0
                GROUP BY w.pub_year, wm.method_code
                """
            ).fetchall()
            ann_m_map: Dict[str, Dict[int, int]] = defaultdict(dict)
            for r in ann_m_rows:
                ann_m_map[r["method_code"]][int(r["year"])] = int(r["cnt"] or 0)

            nodes: List[Dict[str, Any]] = []
            links: List[Dict[str, Any]] = []

            # Add all active methods
            methods_stats: List[Dict[str, Any]] = []
            active_m: List[str] = []
            for mc, mlabel, _ in CN_METHODS:
                rr = m_map.get(mc)
                wcnt = int(rr["works"] or 0) if rr else 0
                rcnt = int(rr["rec_works"] or 0) if rr else 0
                bcnt = int(rr["base_works"] or 0) if rr else 0
                gr = _annualized_growth(rcnt, r_span, bcnt, b_span) if b_span > 0 else 0.0
                methods_stats.append(
                    {
                        "code": mc,
                        "name": mlabel,
                        "works": wcnt,
                        "share": round(wcnt / max(total_works, 1), 4),
                        "recent_works": rcnt,
                        "growth_rate": gr,
                        "color": _meth_color[mc],
                        "top_topic_name": _TOPIC_NAME.get(top_topic_by_m.get(mc, ""), ""),
                        "top_theory_name": CN_THEORY_LABELS.get(top_theory_by_m.get(mc, ""), ""),
                        "top_journal_name": top_j_by_m.get(mc, ""),
                    }
                )
                if wcnt > 0:
                    active_m.append(mc)
                    nodes.append(
                        {
                            "id": f"method:{mc}",
                            "node_type": "method",
                            "code": mc,
                            "label": mlabel,
                            "works": wcnt,
                            "recent_works": rcnt,
                            "growth_rate": gr,
                            "share": round(wcnt / max(total_works, 1), 4),
                            "color": "#0f766e",
                            "drill_params": {"method_code": mc},
                            "pivot": {"entity_type": "method", "entity_value": mc, "label": mlabel},
                        }
                    )
            methods_stats.sort(key=lambda x: x["works"], reverse=True)
            active_m_set = set(active_m)

            if sm == "journal":
                top_js = [jn for jn, _ in j_meth_tot.most_common(18)]
                top_j_set = set(top_js)
                for jn in top_js:
                    jid, lyr = j_meta_local[jn]
                    nodes.append(
                        {
                            "id": f"journal:{jn}",
                            "node_type": "journal",
                            "layer": lyr,
                            "layer_code": CN_LAYERS.get(lyr, {}).get("code", ""),
                            "label": f"《{jn}》",
                            "works": j_meth_tot[jn],
                            "color": CN_LAYERS.get(lyr, {}).get("color", "#475569"),
                            "drill_params": {"journal_id": jid} if jid else {"q": jn},
                            "pivot": {"entity_type": "journal", "entity_value": jn, "label": f"《{jn}》"},
                        }
                    )
                per_j: Counter = Counter()
                for r in mj_rows:
                    mc, jn, cnt = r["method_code"], r["journal_name"], int(r["cnt"] or 0)
                    if mc in active_m_set and jn in top_j_set and per_j[jn] < 4:
                        links.append(
                            {
                                "source": f"method:{mc}",
                                "target": f"journal:{jn}",
                                "weight": cnt,
                                "share_in_journal": round(cnt / max(j_meth_tot[jn], 1), 4),
                                "relation": "期刊常用方法",
                            }
                        )
                        per_j[jn] += 1
            else:
                # 3-layer triad: Method (left) ↔ Topic (center) ↔ Theory (right)
                top_tcs = [tc for tc, _ in topic_totals.most_common(12)]
                top_tc_set = set(top_tcs)
                for tc in top_tcs:
                    nodes.append(
                        {
                            "id": f"topic:{tc}",
                            "node_type": "topic",
                            "code": tc,
                            "label": _TOPIC_NAME.get(tc, tc),
                            "works": topic_totals[tc],
                            "color": "#002147",
                            "drill_params": {"topic_code": tc},
                            "pivot": {"entity_type": "concept", "entity_value": tc, "label": _TOPIC_NAME.get(tc, tc)},
                        }
                    )
                per_tc_m: Counter = Counter()
                for r in mt_topic_rows:
                    mc, tc, cnt = r["method_code"], r["topic_code"], int(r["cnt"] or 0)
                    if mc in active_m_set and tc in top_tc_set and per_tc_m[tc] < 3:
                        links.append({"source": f"method:{mc}", "target": f"topic:{tc}", "weight": cnt, "relation": "研究方法—议题"})
                        per_tc_m[tc] += 1

                th_rows = conn.execute(
                    """
                    SELECT wth.theory_code, COUNT(*) AS cnt
                    FROM cn_work_theories wth JOIN temp._kgm_works tw ON tw.id = wth.work_id
                    GROUP BY wth.theory_code ORDER BY cnt DESC
                    """
                ).fetchall()
                active_th = [r["theory_code"] for r in th_rows if int(r["cnt"] or 0) > 0][:10]
                active_th_set = set(active_th)
                for r in th_rows:
                    thc = r["theory_code"]
                    if thc in active_th_set:
                        lbl = CN_THEORY_LABELS.get(thc, thc)
                        nodes.append(
                            {
                                "id": f"theory:{thc}",
                                "node_type": "theory",
                                "code": thc,
                                "label": lbl,
                                "works": int(r["cnt"] or 0),
                                "color": "#5b3e7a",
                                "drill_params": {"theory_code": thc},
                                "pivot": {"entity_type": "theory", "entity_value": thc, "label": lbl},
                            }
                        )
                tth_rows = conn.execute(
                    """
                    SELECT wt.topic_code, wth.theory_code, COUNT(*) AS cnt
                    FROM cn_work_topics wt
                    JOIN temp._kgm_works tw ON tw.id = wt.work_id
                    JOIN cn_work_theories wth ON wth.work_id = wt.work_id
                    GROUP BY wt.topic_code, wth.theory_code
                    ORDER BY cnt DESC LIMIT 60
                    """
                ).fetchall()
                per_th: Counter = Counter()
                for r in tth_rows:
                    tc, thc, cnt = r["topic_code"], r["theory_code"], int(r["cnt"] or 0)
                    if tc in top_tc_set and thc in active_th_set and per_th[thc] < 3:
                        links.append({"source": f"topic:{tc}", "target": f"theory:{thc}", "weight": cnt, "relation": "议题—理论"})
                        per_th[thc] += 1

                # Also add top direct Method ↔ Theory arcs (dashed cross-links)
                for r in mth_rows[:18]:
                    mc, thc, cnt = r["method_code"], r["theory_code"], int(r["cnt"] or 0)
                    if mc in active_m_set and thc in active_th_set and (cnt >= 2 or total_works < 40):
                        links.append({"source": f"method:{mc}", "target": f"theory:{thc}", "weight": cnt, "relation": "方法—理论搭配", "edge_kind": "cross"})
        finally:
            conn.execute("DROP TABLE IF EXISTS temp._kgm_works")

    annual_method_shares = {
        "years": years_list,
        "series": [
            {
                "code": m["code"],
                "name": m["name"],
                "color": m["color"],
                "data": [round(ann_m_map.get(m["code"], {}).get(y, 0) / max(ann_totals.get(y, 0), 1), 4) for y in years_list],
                "counts": [ann_m_map.get(m["code"], {}).get(y, 0) for y in years_list],
            }
            for m in methods_stats
            if m["works"] > 0
        ],
    }

    payload = {
        "sub_mode": sm,
        "window": {"from_year": from_year, "to_year": to_year, "recent_start": r_start, "recent_end": r_end},
        "coverage": {
            "total_works": total_works,
            "method_covered": m_cov,
            "method_rate": round(m_cov / max(total_works, 1), 4),
            "theory_covered": t_cov,
            "theory_rate": round(t_cov / max(total_works, 1), 4),
        },
        "nodes": nodes,
        "links": links,
        "methods_stats": methods_stats,
        "annual_method_shares": annual_method_shares,
    }
    _cache_set(key, payload)
    return payload
