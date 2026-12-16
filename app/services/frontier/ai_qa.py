"""Auditable per-chart research cards and grounded AI deep-read for the 8 Frontier primary charts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..ai_analyst import get_llm_config
from ..safe_http import UnsafeURLError, safe_post_json
from .analytics import (
    get_author_coauthorship_graph,
    get_author_stats,
    get_highly_cited,
    get_methods_analytics,
    get_overview,
    get_topic_stats,
)
from .analytics_phase2 import (
    get_country_analytics,
    get_knowledge_flow,
    get_north_south_comparison,
)
from .db import get_frontier_db

VIEW_LABELS: Dict[str, str] = {
    "overview": "总览与界定",
    "journals": "期刊与前沿",
    "countries": "国家与议题",
    "authors": "作者共同体",
    "cited": "双口径高被引",
    "flow": "理论与知识流动",
    "north_south": "全球南方 vs 北方",
    "methods": "研究方法",
}

PRIMARY_CHARTS: Dict[str, Dict[str, str]] = {
    "overview_annual": {
        "chart_id": "overview_annual",
        "view": "overview",
        "view_label": "总览与界定",
        "title": "年度发文量与全局被引演进",
        "default_question": "请解读「年度发文量与全局被引演进」这张主图呈現的阶段变化、体量与被引节奏。",
        "how_to_read": "柱状系列为各年入选核心语料的论文数（左轴），折线为对应发表年份论文截至当前的累计全局被引（右轴）。对比两条曲线时，应注意早年论文累积被引时间更长。",
        "limitation": "最新一至两年受出版排期、索引延迟及引文窗口偏短影响存在天然截断；另据 240 篇分层双盲人工核查（双人 κ=0.842），全库规则加权精确率 79.3%、召回率 69.6%，商业订阅交叉刊因 OpenAlex 缺摘要存在一定局部低估，少数书评/通告存在错标。",
    },
    "journals_quadrant": {
        "chart_id": "journals_quadrant",
        "view": "journals",
        "view_label": "期刊与前沿",
        "title": "前沿议题动量四象限（占比 × 年均增速）",
        "default_question": "请解读「前沿议题动量四象限」中各象限议题的分布格局与体量增速分化。",
        "how_to_read": "横轴表示各二级议题在当前切片中的文献占比（支持对数/线性切换），纵轴为近 2 年年均发文相对前 3 年年均的增速，气泡大小反映绝对篇数。右上方为主流热点，左上方为高增速新兴议题。",
        "limitation": "体量很小的议题在分母偏小时容易出现极高百分比增速；此外多标签归类允许单篇论文同时归入多个议题，占比总和可超过 100%。",
    },
    "countries_rca": {
        "chart_id": "countries_rca",
        "view": "countries",
        "view_label": "国家与议题",
        "title": "国家 × 出版议题 RCA 比较优势热力图",
        "default_question": "请解读「国家 × 出版议题 RCA 比较优势热力图」中主要国家在议题专长上的分化。",
        "how_to_read": "RCA（显性比较优势）等于某国在某议题的占比除以全球该议题占比。RCA 大于 1 说明该国在该议题上的相对投入高于全球均值，颜色越深相对专长越突出。",
        "limitation": "RCA 属于相对比值指标，单国或单格篇数偏少时波动较大；跨国影响力比较应结合同年标准化被引（MNCS）并留意单篇极端高引文（如 2019 年 SANRA 量表论文）的拉动效应。",
    },
    "authors_graph": {
        "chart_id": "authors_graph",
        "view": "authors",
        "view_label": "作者共同体",
        "title": "核心学者合著网络图谱",
        "default_question": "请解读「核心学者合著网络图谱」反映的合作团簇、阵营分布与桥梁学者结构。",
        "how_to_read": "节点代表当前排序下的头部学者，节点大小对应发文量或影响力，颜色区分全球北方、中国、全球南方等阵营，连线粗细表示两人共同署名的核心论文数。",
        "limitation": "图谱仅抽取当前排序前 45 位学者中存在合作连线的子集，未进入头部阈值的中小团队不会显现；同名消歧与机构归属依赖 OpenAlex 作者档案。",
    },
    "cited_scatter": {
        "chart_id": "cited_scatter",
        "view": "cited",
        "view_label": "双口径高被引",
        "title": "GCS vs LCS 定位散点图",
        "default_question": "请解读「GCS vs LCS 定位散点图」中学科内奠基文献与跨学科出圈文献的分布差异。",
        "how_to_read": "横轴为全库总被引（GCS，反映跨学科传播度），纵轴为语料内互引（LCS，反映出版学同行内部的直接引用共识）。越靠右上方越具双口径影响力，右下偏外溢，左上偏学科内核心。",
        "limitation": "LCS 仅统计本观测库 L1+L2 入选论文内部的互相引用，受语料边界与参考文献解析完整度约束；发表越早的论文在两个轴向上通常都拥有更长的累计窗口。",
    },
    "flow_sankey": {
        "chart_id": "flow_sankey",
        "view": "flow",
        "view_label": "理论与知识流动",
        "title": "宏观学科知识流入 / 外溢桑基图",
        "default_question": "请解读「宏观学科知识流入 / 外溢桑基图」中出版学与外部学科的双向知识往来格局。",
        "how_to_read": "左侧连线展示出版学核心论文引用外部学科参考文献的引文边（引用流入），右侧连线展示外部学科论文引用出版学核心文献的施引文献（施引外溢）。两侧单位与样本范围不同，只比较各侧内部占比，不直接比较绝对量。",
        "limitation": "知识流向依据 OpenAlex 的文献引文边与学科概念标签聚合，属于宏观引用关联而非内容级理论吸收检验；输入侧受结构化参考文献覆盖影响，外溢侧来自高被引核心样本且已按施引文献 ID 全局去重，仍不能代表全语料。",
    },
    "ns_divergence": {
        "chart_id": "ns_divergence",
        "view": "north_south",
        "view_label": "全球南方 vs 北方",
        "title": "议题偏好镜像差（南方占比 − 北方占比）",
        "default_question": "请解读「议题偏好镜像差」中全球南方与全球北方在研究关注点上的结构性差异。",
        "how_to_read": "横轴为全球南方议题占比减去全球北方议题占比的百分点差值。条形向右延伸表示南方研究在该议题的相对比重更高，向左延伸表示北方研究相对更集中。",
        "limitation": "结果高度依赖当前所选地理分组口径（例如中国是否单列）以及 L1+L2 英文主流出版期刊的覆盖范围；占比差反映相对侧重，不直接等同于绝对发文篇数高低。",
    },
    "methods_country": {
        "chart_id": "methods_country",
        "view": "methods",
        "view_label": "研究方法",
        "title": "国家 × 研究方法分布（Top 15 发文国）",
        "default_question": "请解读「国家 × 研究方法分布」中主要发文国的研究方法偏好与结构差异。",
        "how_to_read": "热力格数值表示某国在已识别研究方法的论文中采用该类方法（M01–M08）的占比。因混合方法论文会同时计入多类方法，同一国家各列占比之和可以超过 100%。",
        "limitation": "方法识别基于标题与摘要规则匹配。240 篇双盲审计中的 110 篇人工共识核心论文同步核查显示，自动方法标签仅覆盖 40.9%（45/110），且与单人人工编码重合率仅 57.8%–62.2%，因此当前图表仅作探索性分布参考，不宜直接支撑细粒度研究方法演变推断。",
    },
}

VIEW_DEFAULT_CHART: Dict[str, str] = {spec["view"]: cid for cid, spec in PRIMARY_CHARTS.items()}

_AI_CACHE_NAMESPACE = "ai_chart_v4:"
_PCT = lambda v: f"{float(v or 0) * 100:.1f}%"
_SPCT = lambda v: f"{float(v or 0) * 100:+.1f}%"

_METHOD_NAMES: Dict[str, str] = {
    "M01": "文献计量与引文分析",
    "M02": "数据库审计与平台抓取",
    "M03": "问卷调查与访谈研究",
    "M04": "案例研究与民族志",
    "M05": "内容、话语与政策文本分析",
    "M06": "量化统计、回归与实验审计",
    "M07": "系统综述与元分析",
    "M08": "史料档案与理论概念建构",
}


def resolve_chart_id(chart_id: str = "", view: str = "") -> str:
    cid = (chart_id or "").strip().lower()
    if cid in PRIMARY_CHARTS:
        return cid
    vk = (view or "").strip().lower()
    if vk in VIEW_DEFAULT_CHART:
        return VIEW_DEFAULT_CHART[vk]
    raise ValueError("仅支持 8 个主图的定向深读，请传入有效的 chart_id 或板块标识")


def _build_slice_summary(
    scope_mode: str,
    from_year: int,
    to_year: int,
    domain_code: str = "",
    method_code: str = "",
    orientation: str = "",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
) -> str:
    scope_zh = {"filtered": "L1+L2 过滤核心口径", "strict": "严格 L1 核心刊", "reference": "全量 L1+L2 参照"}.get(scope_mode, scope_mode)
    parts = [f"{from_year}–{to_year}", scope_zh]
    if domain_code:
        parts.append(f"领域={domain_code}")
    if method_code:
        parts.append(f"方法={method_code}")
    if orientation:
        parts.append(f"取向={orientation}")
    excl = []
    if exclude_publications:
        excl.append("Publications")
    if exclude_book_history:
        excl.append("书籍史")
    if exclude_l3_comm:
        excl.append("L3新传")
    if exclude_latam:
        excl.append("L4拉美")
    if exclude_africa:
        excl.append("L5非洲")
    if excl:
        parts.append("排除:" + "/".join(excl))
    return " · ".join(parts)


def _ai_cache_key(
    chart_id: str,
    question: str,
    model: str,
    slice_dict: Dict[str, Any],
) -> str:
    norm_q = " ".join((question or "").strip().split())
    raw = json.dumps(
        {"chart_id": chart_id, "question": norm_q, "model": model, "slice": slice_dict},
        ensure_ascii=False,
        sort_keys=True,
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"{_AI_CACHE_NAMESPACE}{chart_id}:{digest}"


def _ai_cache_get(cache_key: str) -> Optional[Dict[str, Any]]:
    try:
        with get_frontier_db() as conn:
            row = conn.execute(
                "SELECT payload_json FROM frontier_analysis_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        return json.loads(row[0]) if row else None
    except Exception:
        return None


def _ai_cache_set(cache_key: str, payload: Dict[str, Any]) -> None:
    try:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with get_frontier_db() as conn:
            conn.execute(
                "INSERT INTO frontier_analysis_cache (cache_key, payload_json, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(cache_key) DO UPDATE SET payload_json = excluded.payload_json, created_at = excluded.created_at",
                (cache_key, json.dumps(payload, ensure_ascii=False), now),
            )
    except Exception:
        pass


def check_ai_cache_hit(
    *,
    chart_id: str = "",
    view: str = "",
    question: str = "",
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    domain_code: str = "",
    method_code: str = "",
    perspective: str = "producer",
    counting: str = "full",
    geography_scheme: str = "china_separate",
    metric: str = "lcs",
    sort_by: str = "prolific",
    social_mode: str = "refined",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
) -> Optional[Dict[str, Any]]:
    """Fast cache lookup before quota charging; returns cached payload with cached=True on hit."""
    try:
        cid = resolve_chart_id(chart_id, view)
    except ValueError:
        return None
    spec = PRIMARY_CHARTS[cid]
    q_clean = (question or "").strip()[:400] or spec["default_question"]
    cfg = get_llm_config()
    model = cfg.get("model", "deepseek-chat")
    doc_types = list(document_types) if document_types is not None else ["article", "review"]
    slice_dict = {
        "scope_mode": scope_mode,
        "from_year": from_year,
        "to_year": to_year,
        "types": sorted(doc_types),
        "orientation": orientation,
        "domain_code": domain_code,
        "method_code": method_code,
        "perspective": perspective if cid == "countries_rca" else "",
        "counting": counting if cid == "countries_rca" else "",
        "geography_scheme": geography_scheme if cid in ("ns_divergence", "methods_country") else "",
        "metric": metric if cid == "cited_scatter" else "",
        "sort_by": sort_by if cid == "authors_graph" else "",
        "ex_pub": bool(exclude_publications),
        "ex_bh": bool(exclude_book_history),
        "ex_l3": bool(exclude_l3_comm),
        "ex_l4": bool(exclude_latam),
        "ex_l5": bool(exclude_africa),
    }
    if cid == "flow_sankey":
        slice_dict["social_mode"] = social_mode
    hit = _ai_cache_get(_ai_cache_key(cid, q_clean, model, slice_dict))
    if hit:
        return {**hit, "cached": True}
    return None


def _extract_chart_series_and_card(
    chart_id: str,
    *,
    scope_mode: str,
    from_year: int,
    to_year: int,
    document_types: Sequence[str],
    orientation: str,
    domain_code: str,
    method_code: str,
    perspective: str,
    counting: str,
    geography_scheme: str,
    metric: str,
    sort_by: str,
    social_mode: str = "refined",
    exclude_publications: bool,
    exclude_book_history: bool,
    exclude_l3_comm: bool,
    exclude_latam: bool,
    exclude_africa: bool,
) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """Extract ONLY the plotted series for the specified primary chart, plus a deterministic non-AI research card."""
    spec = PRIMARY_CHARTS[chart_id]
    series_lines: List[str] = []
    meta_stats: Dict[str, Any] = {}
    conclusion = "当前切片下该图暂无足够数据形成稳定对比。"
    key_numbers: List[str] = []

    if chart_id == "overview_annual":
        ov = get_overview(
            scope_mode, from_year, to_year, document_types, orientation,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        annual = ov.get("annual") or []
        totals = ov.get("totals") or {}
        meta_stats = {"works": totals.get("works", 0), "years": len(annual)}
        series_lines.append("【主图序列：年度发文量与全局被引（year | works | citations）】")
        for r in annual:
            series_lines.append(f"- {r['year']}年：发文 {r['works']} 篇，累计全局被引 {r['citations']} 次")
        series_lines.append(
            f"窗口合计：发文 {totals.get('works', 0)} 篇，总被引 {totals.get('citations', 0)} 次，篇均被引 {totals.get('mean_citations', 0)}。"
        )
        series_lines.append(
            "【L1+L2 主体样本双盲人工效度基准】在 240 篇分层双盲审计（双人一致率 92.1%，Cohen's κ=0.842）中，L1+L2 主体 16 刊（N=150）抽样精确率 78.8%、召回率 85.9%、F1=82.2%、准确率 80.7%；四条负向学科边界门漏检率 0.0%。"
        )
        if annual:
            peak_w = max(annual, key=lambda x: x["works"])
            peak_c = max(annual, key=lambda x: x["citations"])
            first_y, last_y = annual[0], annual[-1]
            conclusion = (
                f"{first_y['year']}–{last_y['year']} 年间出版学核心产出在 {peak_w['year']} 年达到峰值（{peak_w['works']} 篇），"
                f"累计全局被引高峰则出现在 {peak_c['year']} 年发表批次（{peak_c['citations']} 次）。"
            )
            key_numbers = [
                f"窗口累计核心论文 {totals.get('works', 0)} 篇，篇均被引 {totals.get('mean_citations', 0)} 次",
                f"年度发文峰值：{peak_w['year']} 年 {peak_w['works']} 篇（起点 {first_y['year']} 年为 {first_y['works']} 篇）",
                f"年度累计被引峰值：{peak_c['year']} 年批次 {peak_c['citations']} 次",
            ]

    elif chart_id == "journals_quadrant":
        t_items = get_topic_stats(
            scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        meta_stats = {"topics": len(t_items)}
        series_lines.append("【主图序列：前沿议题动量四象限（topic | quadrant | works | share | growth_rate | mean_citations）】")
        for tp in t_items[:20]:
            series_lines.append(
                f"- {tp['topic_name']}（{tp['quadrant']}）：{tp['works']} 篇，占比 {_PCT(tp.get('share'))}，"
                f"近2年增速 {_SPCT(tp.get('growth_rate'))}，篇均被引 {tp.get('mean_citations', 0)}"
            )
        if t_items:
            top_vol = max(t_items, key=lambda x: x["works"])
            valid_fast = [x for x in t_items if x.get("works", 0) >= 15] or t_items
            top_fast = max(valid_fast, key=lambda x: x.get("growth_rate") or -999)
            hot_cnt = sum(1 for x in t_items if x.get("quadrant") in ("主流热点", "新兴前沿"))
            conclusion = (
                f"当前议题格局以「{top_vol['topic_name']}」体量最大（占比 {_PCT(top_vol.get('share'))}），"
                f"具规模议题中近两年升温最快的是「{top_fast['topic_name']}」（增速 {_SPCT(top_fast.get('growth_rate'))}）。"
            )
            key_numbers = [
                f"体量居首：{top_vol['topic_name']} {top_vol['works']} 篇（占比 {_PCT(top_vol.get('share'))}，{top_vol['quadrant']}）",
                f"高增速代表：{top_fast['topic_name']} 增速 {_SPCT(top_fast.get('growth_rate'))}（{top_fast['works']} 篇）",
                f"高动量象限（主流热点/新兴前沿）共包含 {hot_cnt}/{len(t_items)} 个议题",
            ]

    elif chart_id == "countries_rca":
        c = get_country_analytics(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, perspective=perspective, counting=counting, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        hm = c.get("rca_heatmap") or {}
        cells = hm.get("cells") or []
        p_lbl = "作者所在国（谁在写）" if perspective == "producer" else "研究对象国（在写谁）"
        meta_stats = {"cells": len(cells), "coverage_rate": c.get("coverage_rate", 0)}
        series_lines.append(
            f"【主图序列：国家 × 出版议题 RCA 热力图（视角：{p_lbl}；计数：{counting}；国家标注覆盖率 {_PCT(c.get('coverage_rate'))}）】"
        )
        qualified = sorted([x for x in cells if x.get("works", 0) >= 3], key=lambda x: x.get("rca", 0), reverse=True)
        for x in qualified[:24]:
            cname = x.get("country_zh") or x.get("country_name_zh") or x.get("country")
            series_lines.append(
                f"- {cname} × {x.get('topic_name')}：RCA={x.get('rca')}，文献 {x.get('works')} 篇"
            )
        top_c = (c.get("top_countries") or [])[:8]
        if top_c:
            series_lines.append(
                "发文规模前8国（含同年标准化被引 MNCS）："
                + "；".join(
                    f"{r['name_zh']} {r['works']} 篇（篇均被引 {r.get('mean_citations', 0)}，MNCS {r.get('mncs', 0)}）"
                    for r in top_c
                )
            )
        outlier = c.get("mncs_outlier")
        if outlier:
            shifts = "；".join(
                f"{s['name_zh']} MNCS {s['mncs']}→{s['mncs_ex_outlier']}"
                for s in (outlier.get("country_shifts") or [])
            )
            series_lines.append(
                f"【极端值稳健性提示】当前切片包含高被引极端论文《{outlier.get('title', '')[:70]}》（{outlier.get('year')}，{outlier.get('journal_name')}，被引 {outlier.get('cited_by_count')} 次）；剔除该单篇后：{shifts or '高被引国均值显著回落'}。"
            )
        if qualified:
            first_q = qualified[0]
            second_q = qualified[1] if len(qualified) > 1 else qualified[0]
            first_name = first_q.get("country_zh") or first_q.get("country_name_zh") or first_q.get("country")
            second_name = second_q.get("country_zh") or second_q.get("country_name_zh") or second_q.get("country")
            above_one = sum(1 for x in qualified if (x.get("rca") or 0) > 1.0)
            conclusion = (
                f"在「{p_lbl}」口径下，不同国家在议题投入上呈现明显专业化分工，其中{first_name}"
                f"在「{first_q.get('topic_name')}」的相对专长最为突出（RCA={first_q.get('rca')}）。"
            )
            key_numbers = [
                f"最高相对专长（≥3篇）：{first_name} × {first_q.get('topic_name')}，RCA={first_q.get('rca')}（{first_q.get('works')} 篇）",
                f"次高相对专长：{second_name} × {second_q.get('topic_name')}，RCA={second_q.get('rca')}（{second_q.get('works')} 篇）",
                f"当前切片国家标注覆盖率 {_PCT(c.get('coverage_rate'))}，共 {above_one} 个国家×议题格点高于全球均值（RCA > 1）",
            ]

    elif chart_id == "authors_graph":
        top_authors = get_author_stats(
            scope_mode, from_year, to_year, document_types, sort_by,
            exclude_publications, exclude_book_history, domain_code, limit=45,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        graph = get_author_coauthorship_graph(
            scope_mode, from_year, to_year, document_types, sort_by,
            exclude_publications, exclude_book_history, domain_code, top_authors=top_authors,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        nodes = graph.get("nodes") or []
        links = graph.get("links") or []
        id_to_name = {n["id"]: n["name"] for n in nodes}
        deg: Dict[str, int] = {}
        for lk in links:
            deg[lk["source"]] = deg.get(lk["source"], 0) + 1
            deg[lk["target"]] = deg.get(lk["target"], 0) + 1
        meta_stats = {"nodes": len(nodes), "links": len(links), "sort_by": sort_by}
        series_lines.append(f"【主图序列：核心学者合著网络图谱（排序口径：{sort_by}；节点 {len(nodes)} 位，连线 {len(links)} 条）】")
        grp_counts: Dict[str, int] = {}
        for n in nodes:
            grp_counts[n.get("group", "other")] = grp_counts.get(n.get("group", "other"), 0) + 1
        grp_labels = {"global_north": "全球北方", "china": "中国", "global_south_ex_china": "全球南方(不含中国)", "other_or_unspecified": "其他/未知"}
        series_lines.append("节点阵营构成：" + "；".join(f"{grp_labels.get(k, k)} {v} 人" for k, v in sorted(grp_counts.items(), key=lambda x: x[1], reverse=True)))
        for n in sorted(nodes, key=lambda x: (deg.get(x["id"], 0), x["works"]), reverse=True)[:15]:
            series_lines.append(
                f"- {n['name']}（{n.get('country') or '未知'} · {n.get('institution') or '机构未详'}）："
                f"核心论文 {n['works']} 篇，LCS {n['local_citations']}，网内合著伙伴 {deg.get(n['id'], 0)} 人"
            )
        for lk in links[:10]:
            series_lines.append(
                f"- 合著连线：{id_to_name.get(lk['source'], lk['source'])} ↔ {id_to_name.get(lk['target'], lk['target'])}（合作 {lk['works']} 篇）"
            )
        if nodes:
            top_hub = max(nodes, key=lambda x: (deg.get(x["id"], 0), x["works"]))
            top_pair = links[0] if links else None
            conclusion = (
                f"当前合著子网包含 {len(nodes)} 位核心学者与 {len(links)} 条合作连线，"
                f"以 {top_hub['name']} 为代表的节点在网内连接最密集（直接合著伙伴 {deg.get(top_hub['id'], 0)} 人）。"
            )
            key_numbers = [
                f"网络规模：{len(nodes)} 位入网学者，{len(links)} 条合著连线",
                f"最高连接节点：{top_hub['name']}（核心论文 {top_hub['works']} 篇，网内合作者 {deg.get(top_hub['id'], 0)} 人）",
                (
                    f"最强合著对：{id_to_name.get(top_pair['source'], '')} 与 {id_to_name.get(top_pair['target'], '')}（合作 {top_pair['works']} 篇）"
                    if top_pair
                    else "当前筛选范围内头部学者之间尚未形成显著合著连线"
                ),
            ]

    elif chart_id == "cited_scatter":
        hc = get_highly_cited(
            metric, scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code, limit=25,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        scatter = hc.get("scatter") or []
        meta_stats = {"points": len(scatter), "metric": metric}
        series_lines.append(f"【主图序列：GCS vs LCS 定位散点图（共 {len(scatter)} 个代表点；当前列表排序口径：{metric}）】")
        top_lcs = sorted(scatter, key=lambda x: x.get("lcs", 0), reverse=True)[:10]
        top_gcs = sorted(scatter, key=lambda x: x.get("gcs", 0), reverse=True)[:10]
        seen = set()
        merged = []
        for it in top_lcs + top_gcs:
            if it["id"] not in seen:
                seen.add(it["id"])
                merged.append(it)
        for it in merged[:18]:
            series_lines.append(
                f"- [{it.get('publication_year') or '-'}] {it.get('title')}（{it.get('journal_name') or ''}）：GCS={it.get('gcs', 0)}，LCS={it.get('lcs', 0)}"
            )
        if scatter:
            best_lcs = top_lcs[0]
            best_gcs = top_gcs[0]
            dual_cnt = sum(1 for x in scatter if x.get("lcs", 0) >= 10 and x.get("gcs", 0) >= 50)
            conclusion = (
                f"散点图中的全库高被引与学科内高频互引并非完全重合：学科内共识度最高文献 LCS 达 {best_lcs['lcs']} 次，"
                f"跨学科总被引最高文献 GCS 达 {best_gcs['gcs']} 次。"
            )
            key_numbers = [
                f"语料内互引（LCS）居首：{best_lcs['title'][:36]}…（LCS={best_lcs['lcs']}，GCS={best_lcs['gcs']}）",
                f"全局被引（GCS）居首：{best_gcs['title'][:36]}…（GCS={best_gcs['gcs']}，LCS={best_gcs['lcs']}）",
                f"双高区间（LCS≥10 且 GCS≥50）文献共 {dual_cnt}/{len(scatter)} 篇",
            ]

    elif chart_id == "flow_sankey":
        fl = get_knowledge_flow(
            scope_mode, from_year, to_year, document_types, orientation,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code, social_mode=social_mode,
        )
        sankey = fl.get("sankey") or {}
        links = sankey.get("links") or []
        nodes = sankey.get("nodes") or []
        center = nodes[0]["name"] if nodes else "出版学核心语料"
        inflows = sorted([l for l in links if l.get("target") == center], key=lambda x: x.get("value", 0), reverse=True)
        outflows = sorted([l for l in links if l.get("source") == center], key=lambda x: x.get("value", 0), reverse=True)
        in_tot = sum(l.get("value", 0) for l in inflows)
        out_tot = sum(l.get("value", 0) for l in outflows)
        ssb = fl.get("social_sciences_breakdown") or {}
        mode_labels = {
            "refined": "细化社会科学（含图书情报学）",
            "refined_no_lis": "细化社会科学（不含图书情报学）",
            "macro": "宏观学科（社会科学合并）",
        }
        meta_stats = {"inflow_links": len(inflows), "outflow_links": len(outflows), "in_total": in_tot, "out_total": out_tot, "social_mode": social_mode}
        series_lines.append(f"【主图序列：学科知识流入 / 外溢桑基图（口径：{mode_labels.get(social_mode, social_mode)}；中心节点：{center}）】")
        series_lines.append(f"引用流入（外部学科 → 出版学，展示前12条，合计 {in_tot} 条引文边）：")
        for l in inflows[:12]:
            series_lines.append(f"- {l['source']} → {center}：{l['value']} 次")
        series_lines.append(f"施引外溢（出版学 → 外部学科，展示前12条，合计 {out_tot} 篇去重施引文献）：")
        for l in outflows[:12]:
            series_lines.append(f"- {center} → {l['target']}：{l['value']} 次")
        if ssb.get("subfields"):
            series_lines.append(
                f"【社会科学内部二级学科拆解（输入共 {ssb.get('inflow_total_edges', 0)} 条引文边，图情占 {_PCT(ssb.get('lis_inflow_share'))}；外溢共 {ssb.get('outflow_total_works', 0)} 篇施引文献，图情占 {_PCT(ssb.get('lis_outflow_share'))}）】"
            )
            for sf in (ssb.get("subfields") or [])[:10]:
                series_lines.append(
                    f"- {sf['label_zh']}（{sf['subfield']}）：输入 {sf['inflow_edges']} 次（占社科 {_PCT(sf['inflow_share'])}），外溢 {sf['outflow_works']} 篇（占社科 {_PCT(sf['outflow_share'])}）"
                )
        if inflows or outflows:
            top_in = inflows[0] if inflows else None
            top_out = outflows[0] if outflows else None
            in_str = f"输入侧以「{top_in['source']}」最大（{top_in['value']} 次）" if top_in else "输入侧暂无显著连线"
            out_str = f"外溢侧流向「{top_out['target']}」最多（{top_out['value']} 次）" if top_out else "外溢侧暂无显著连线"
            conclusion = f"按{mode_labels.get(social_mode, social_mode)}口径观察，出版学与外部学科呈现清晰的双向引文往来：{in_str}，{out_str}。"
            key_numbers = [
                f"最大引用流入来源：{top_in['source']}（{top_in['value']} 条引文边，占输入侧 {_PCT(top_in['value'] / max(in_tot, 1))}）" if top_in else "引用流入总量：0",
                f"最大施引外溢去向：{top_out['target']}（{top_out['value']} 篇去重施引文献，占外溢侧 {_PCT(top_out['value'] / max(out_tot, 1))}）" if top_out else "施引外溢总量：0",
                f"社科内部图情占比：输入 {_PCT(ssb.get('lis_inflow_share'))} / 外溢 {_PCT(ssb.get('lis_outflow_share'))}（二级学科共 {ssb.get('subfields_total', 0)} 类）",
            ]

    elif chart_id == "ns_divergence":
        ns = get_north_south_comparison(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        td = ns.get("topic_divergence") or []
        groups = ns.get("groups") or []
        meta_stats = {"topics": len(td), "scheme": geography_scheme, "total_works": ns.get("total_works", 0)}
        series_lines.append(f"【主图序列：南北议题偏好镜像差（地理口径：{geography_scheme}；总论文 {ns.get('total_works', 0)} 篇）】")
        for g in groups:
            series_lines.append(f"- 阵营规模：{g['label']} {g['works']} 篇（占全切片 {_PCT(g.get('share'))}）")
        for r in td[:16]:
            diff_pp = float(r.get("diff_south_minus_north") or 0) * 100
            extra_cn = f"，中国占比 {_PCT(r.get('china_share'))}" if r.get("china_share") is not None else ""
            series_lines.append(
                f"- {r['topic_name']}：南方 {_PCT(r.get('south_share'))}（{r.get('south_works', 0)} 篇） vs "
                f"北方 {_PCT(r.get('north_share'))}（{r.get('north_works', 0)} 篇），差值 {diff_pp:+.1f} 个百分点{extra_cn}"
            )
        if td:
            south_bias = max(td, key=lambda x: x.get("diff_south_minus_north", 0))
            north_bias = min(td, key=lambda x: x.get("diff_south_minus_north", 0))
            s_pp = float(south_bias.get("diff_south_minus_north") or 0) * 100
            n_pp = float(north_bias.get("diff_south_minus_north") or 0) * 100
            conclusion = (
                f"南北阵营的议题侧重存在明显分流：全球南方在「{south_bias['topic_name']}」上相对比重更高（{s_pp:+.1f} 个百分点），"
                f"全球北方则在「{north_bias['topic_name']}」上更为集中（{n_pp:+.1f} 个百分点）。"
            )
            key_numbers = [
                f"南方相对最突出：{south_bias['topic_name']}（南方 {_PCT(south_bias.get('south_share'))} vs 北方 {_PCT(south_bias.get('north_share'))}，{s_pp:+.1f} pp）",
                f"北方相对最突出：{north_bias['topic_name']}（北方 {_PCT(north_bias.get('north_share'))} vs 南方 {_PCT(north_bias.get('south_share'))}，{n_pp:+.1f} pp）",
                f"当前分组口径 {geography_scheme}，共纳入 {ns.get('total_works', 0)} 篇核心文献参与对比",
            ]

    elif chart_id == "methods_country":
        m = get_methods_analytics(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        t = m.get("totals") or {}
        cm = (m.get("country_methods") or [])[:15]
        meta_stats = {"countries": len(cm), "works": t.get("works", 0), "tagged_works": t.get("tagged_works", 0)}
        series_lines.append(
            f"【主图序列：国家 × 研究方法分布（Top 15 发文国；总论文 {t.get('works', 0)} 篇，方法识别 {t.get('tagged_works', 0)} 篇，覆盖率 {_PCT(t.get('coverage_rate'))}，混合方法占比 {_PCT(t.get('mixed_rate'))}）】"
        )
        series_lines.append(
            "【人工效度核查约束】240 篇双盲审计中的 110 篇人工共识核心论文同步检验显示，自动方法标签覆盖率仅 40.9%（45/110），与单人人工编码重合率 57.8%–62.2%；解读时必须强调当前结果仅作探索性分布参考，不得用于细粒度方法演变推断。"
        )
        series_lines.append("方法代码对照：" + "；".join(f"{k}={v}" for k, v in _METHOD_NAMES.items()))
        for c in cm:
            shares = c.get("shares") or {}
            ordered = sorted(((k, v) for k, v in shares.items() if v > 0), key=lambda x: x[1], reverse=True)
            dom_code = c.get("dominant_method_code") or (ordered[0][0] if ordered else "")
            top_str = " / ".join(f"{k} {_PCT(v)}" for k, v in ordered[:4])
            series_lines.append(
                f"- {c['name_zh']}({c['country']})：总计 {c['total_works']} 篇，识别 {c['tagged_works']} 篇（覆盖率 {_PCT(c.get('coverage_rate'))}），"
                f"主导 {dom_code}（{_METHOD_NAMES.get(dom_code, dom_code)}）；分布：{top_str}"
            )
        if cm:
            lead = cm[0]
            lead_dom = lead.get("dominant_method_code") or ""
            lead_share = (lead.get("shares") or {}).get(lead_dom, 0)
            distinct_doms = {c.get("dominant_method_code") for c in cm if c.get("dominant_method_code")}
            high_cov = max(cm, key=lambda x: x.get("coverage_rate") or 0)
            low_cov = min(cm, key=lambda x: x.get("coverage_rate") or 1)
            conclusion = (
                f"前 15 大发文国的主导方法并非单一模式（共分化出 {len(distinct_doms)} 类主导方法），"
                f"体量居首的{lead['name_zh']}以{_METHOD_NAMES.get(lead_dom, lead_dom)}（{lead_dom}）占比最高（{_PCT(lead_share)}）。"
            )
            key_numbers = [
                f"整体方法识别率 {_PCT(t.get('coverage_rate'))}（{t.get('tagged_works', 0)}/{t.get('works', 0)} 篇），混合方法占识别论文 {_PCT(t.get('mixed_rate'))}",
                f"发文居首国：{lead['name_zh']} 识别 {lead['tagged_works']}/{lead['total_works']} 篇，主导方法 {lead_dom}（{_PCT(lead_share)}）",
                f"国家识别率区间：{low_cov['name_zh']} {_PCT(low_cov.get('coverage_rate'))} 至 {high_cov['name_zh']} {_PCT(high_cov.get('coverage_rate'))}",
            ]

    card = {
        "chart_id": chart_id,
        "view": spec["view"],
        "view_label": spec["view_label"],
        "title": spec["title"],
        "one_line_conclusion": conclusion,
        "key_numbers": key_numbers,
        "how_to_read": spec["how_to_read"],
        "limitation": spec["limitation"],
    }
    return "\n".join(series_lines), card, meta_stats


def _format_structured_fallback_md(card: Dict[str, Any], slice_summary: str, reason: str = "") -> str:
    nums = "\n".join(f"- {n}" for n in (card.get("key_numbers") or []))
    note = f"（{reason}，以下展示基于当前切片序列生成的非 AI 结构化解读）\n\n" if reason else ""
    return (
        f"{note}"
        f"**核心结论**：{card['one_line_conclusion']}\n\n"
        f"**关键数字（{slice_summary}）**：\n{nums}\n\n"
        f"**如何读这张图**：{card['how_to_read']}\n\n"
        f"**口径与局限**：{card['limitation']}"
    )


async def ask_frontier_section_ai(
    *,
    view: str = "",
    chart_id: str = "",
    question: str = "",
    target_chart: str = "",
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    domain_code: str = "",
    method_code: str = "",
    perspective: str = "producer",
    counting: str = "full",
    geography_scheme: str = "china_separate",
    metric: str = "lcs",
    sort_by: str = "prolific",
    social_mode: str = "refined",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
) -> Dict[str, Any]:
    cid = resolve_chart_id(chart_id, view)
    spec = PRIMARY_CHARTS[cid]
    view_key = spec["view"]
    q_clean = (question or "").strip()[:400] or spec["default_question"]

    doc_types = list(document_types) if document_types is not None else ["article", "review"]
    slice_summary = _build_slice_summary(
        scope_mode, from_year, to_year, domain_code, method_code, orientation,
        exclude_publications, exclude_book_history, exclude_l3_comm, exclude_latam, exclude_africa,
    )
    cfg = get_llm_config()
    api_key = cfg.get("api_key", "")
    base_url = cfg.get("base_url", "")
    model = cfg.get("model", "deepseek-chat")
    source_label = f"本站 API ({model})"

    slice_dict = {
        "scope_mode": scope_mode,
        "from_year": from_year,
        "to_year": to_year,
        "types": sorted(doc_types),
        "orientation": orientation,
        "domain_code": domain_code,
        "method_code": method_code,
        "perspective": perspective if cid == "countries_rca" else "",
        "counting": counting if cid == "countries_rca" else "",
        "geography_scheme": geography_scheme if cid in ("ns_divergence", "methods_country") else "",
        "metric": metric if cid == "cited_scatter" else "",
        "sort_by": sort_by if cid == "authors_graph" else "",
        "ex_pub": bool(exclude_publications),
        "ex_bh": bool(exclude_book_history),
        "ex_l3": bool(exclude_l3_comm),
        "ex_l4": bool(exclude_latam),
        "ex_l5": bool(exclude_africa),
    }
    if cid == "flow_sankey":
        slice_dict["social_mode"] = social_mode
    cache_key = _ai_cache_key(cid, q_clean, model, slice_dict)
    cached = _ai_cache_get(cache_key)
    if cached:
        return {**cached, "cached": True}

    series_text, card, meta_stats = _extract_chart_series_and_card(
        cid,
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=doc_types,
        orientation=orientation,
        domain_code=domain_code,
        method_code=method_code,
        perspective=perspective,
        counting=counting,
        geography_scheme=geography_scheme,
        metric=metric,
        sort_by=sort_by,
        social_mode=social_mode,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
    )

    if not api_key or not base_url:
        return {
            "chart_id": cid,
            "chart_title": spec["title"],
            "view": view_key,
            "view_label": spec["view_label"],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "local_evidence",
            "model": "非 AI 结构化回退（本站未配置 API）",
            "cached": False,
            "card": card,
            "meta": meta_stats,
            "answer_markdown": _format_structured_fallback_md(card, slice_summary, "后台尚未配置大模型 API"),
        }

    system_prompt = (
        "你是出版学与学术出版研究领域的学者，正在针对单张统计图表的原始序列数据撰写深读说明。\n"
        "以下六条规则必须严格遵守：\n"
        "1. 先给一句结论：第一段第一句直接给出对这张图最核心的观察结论。\n"
        "2. 引用 2 到 3 个图中的关键数字：所有数字必须完全来自下方提供的「主图序列数据」，自然融进叙述。\n"
        "3. 明确区分「数据事实」和「可能解释」：先陈述图表直接显示的结构或差异，再另起或过渡到审慎的可能解释，并用「从出版实践看，一种可能的解释是……」「这可能与……有关，但仅凭本图无法验证」等措辞把推测与事实区分开。\n"
        "4. 最后补一句局限：结尾单独用一句话交代本图在统计口径、覆盖率、样本量或观测窗口上的主要局限。\n"
        "5. 严禁编造：不得提及序列数据中未出现的国家、作者、期刊、议题或任何数值。\n"
        "6. 严禁强因果词：本图属于观察性文献计量数据，没有因果识别设计，禁止使用「导致」「造成」「引发」「决定」「驱动……产生」等强因果词，改用「伴随」「同步出现」「在结构上对应」「相关」「与……并存」等审慎表达。\n"
        "7. 若序列中同时出现「输入引文边」与「外溢施引文献」，必须说明两者单位、样本范围和统计方式不同，不得比较绝对量、计算净差、净外溢或倍数关系，只能分别解释各侧内部占比与排序。\n"
        "写作风格：用自然克制的 2 到 3 个中文短段落完成（约 280–450 字），首次提到方法或领域代码时带出中文全称；不要使用破折号「——」，不要用「直接判断：」「值得注意的是」「总而言之」「不仅……更……」「这充分说明」等常见套话，也不要给每一行硬加粗小标题。"
    )
    user_prompt = (
        f"主图：{spec['title']}（所属板块：{spec['view_label']}）\n"
        f"当前筛选切片：{slice_summary}\n"
        f"阅读口径参考：{spec['how_to_read']}\n"
        f"已知口径局限：{spec['limitation']}\n"
        f"用户问题：{q_clean}\n\n"
        f"{series_text[:4800]}"
    )

    try:
        status_code, _, body = await safe_post_json(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json_body={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
            },
            timeout=90.0,
        )
        if status_code >= 400:
            raise RuntimeError(f"LLM HTTP {status_code}")
        data = json.loads(body.decode("utf-8", errors="ignore"))
        answer = (data["choices"][0]["message"]["content"] or "").strip()
        if not answer:
            raise RuntimeError("Empty LLM response")
        result = {
            "chart_id": cid,
            "chart_title": spec["title"],
            "view": view_key,
            "view_label": spec["view_label"],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "llm",
            "model": source_label,
            "cached": False,
            "card": card,
            "meta": meta_stats,
            "answer_markdown": answer,
        }
        _ai_cache_set(cache_key, result)
        return result
    except (UnsafeURLError, Exception) as exc:
        return {
            "chart_id": cid,
            "chart_title": spec["title"],
            "view": view_key,
            "view_label": spec["view_label"],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "local_evidence",
            "model": f"非 AI 结构化回退（API 暂不可用：{type(exc).__name__}）",
            "cached": False,
            "card": card,
            "meta": meta_stats,
            "answer_markdown": _format_structured_fallback_md(card, slice_summary, f"本站 API 暂时不可用：{type(exc).__name__}"),
        }
