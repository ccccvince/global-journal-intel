"""Grounded contextual AI Q&A for all 8 Frontier Observatory sub-views."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..ai_analyst import get_llm_config
from ..safe_http import UnsafeURLError, safe_post_json
from .analytics import (
    get_author_stats,
    get_highly_cited,
    get_journal_stats,
    get_methods_analytics,
    get_overview,
    get_topic_evolution_and_bursts,
    get_topic_stats,
)
from .analytics_phase2 import (
    get_country_analytics,
    get_knowledge_flow,
    get_north_south_comparison,
)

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

_PCT = lambda v: f"{float(v or 0) * 100:.1f}%"
_SPCT = lambda v: f"{float(v or 0) * 100:+.1f}%"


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
    scope_zh = {"filtered": "L1–L5 过滤核心口径", "strict": "严格 L1 核心刊", "reference": "全量 L1–L5 参照"}.get(scope_mode, scope_mode)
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


def _gather_view_evidence(
    view: str,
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
    exclude_publications: bool,
    exclude_book_history: bool,
    exclude_l3_comm: bool,
    exclude_latam: bool,
    exclude_africa: bool,
) -> Tuple[str, Dict[str, Any]]:
    """Reuse cached Frontier read-models to build compact, exact evidence text for the target view."""
    lines: List[str] = []
    meta_stats: Dict[str, Any] = {}

    if view == "overview":
        ov = get_overview(
            scope_mode, from_year, to_year, document_types, orientation,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        t = ov.get("totals") or {}
        meta_stats = {"works": t.get("works", 0), "oa_share": t.get("oa_share", 0)}
        lines.append(
            f"总体规模：核心论文 {t.get('works', 0)} 篇，总被引 {t.get('citations', 0)} 次（篇均 {t.get('mean_citations', 0)}），"
            f"语料内互引 {t.get('local_citations', 0)} 次，OA 占比 {_PCT(t.get('oa_share'))}，覆盖 {t.get('countries', 0)} 个国家/地区、{t.get('authors', 0)} 位作者。"
        )
        lp = ov.get("layer_purity") or []
        if lp:
            lines.append("五层期刊纳入情况：" + "；".join(f"{r['layer']} 纳入 {r['included']}/{r['raw_eligible']}" for r in lp))
        doms = ov.get("domains") or []
        if doms:
            lines.append("九大出版学领域：" + "；".join(f"{d['code']} {d['name']} {d['works']}篇({_PCT(d['share'])})" for d in doms))
        oris = ov.get("orientations") or []
        if oris:
            lines.append("研究取向分布：" + "；".join(f"{o['orientation']} {o['works']}篇" for o in oris))
        ctrys = (ov.get("countries") or [])[:10]
        if ctrys:
            lines.append("发文前10国家：" + "；".join(f"{c['name_zh']}({c['country']}) {c['works']}篇" for c in ctrys))
        ann = (ov.get("annual") or [])[-6:]
        if ann:
            lines.append("近年趋势：" + "；".join(f"{a['year']}年 {a['works']}篇(被引{a['citations']})" for a in ann))
        dom_mat = (ov.get("domain_orientation_matrix") or {}).get("cells") or []
        top_dom_ori = sorted([c for c in dom_mat if c.get("works", 0) > 0], key=lambda x: x["works"], reverse=True)[:8]
        if top_dom_ori:
            lines.append("9大领域×4类取向高频组合：" + "；".join(
                f"{c['domain_name']}×{c['orientation_label']} {c['works']}篇({_PCT(c.get('share'))})" for c in top_dom_ori
            ))

    elif view == "journals":
        j_items = get_journal_stats(
            scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        t_items = get_topic_stats(
            scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        evo = get_topic_evolution_and_bursts(
            scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code,
        )
        meta_stats = {"journals": len(j_items), "topics": len(t_items)}
        lines.append("核心期刊前12位（按入库核心篇数）：")
        for j in j_items[:12]:
            lines.append(
                f"- {j['name']} [{j.get('layer', '')}]：核心 {j['core_works']}篇（纳入率{_PCT(j.get('inclusion_rate'))}），"
                f"篇均被引 {j.get('mean_citations', 0)}，OA {_PCT(j.get('oa_share'))}，近2年增速 {_SPCT(j.get('growth_rate'))}"
            )
        lines.append("二级前沿议题前12位：")
        for tp in t_items[:12]:
            lines.append(
                f"- {tp['topic_code']} {tp['topic_name']}（{tp['quadrant']}）：{tp['works']}篇（占比{_PCT(tp.get('share'))}），"
                f"篇均被引 {tp.get('mean_citations', 0)}，近2年增速 {_SPCT(tp.get('growth_rate'))}"
            )
        bursts = (evo.get("bursts") or [])[:6]
        if bursts:
            lines.append(
                "突现热点主题：" + "；".join(f"{b['topic_name']}（峰值{b.get('peak_year')}年，突现强度{b.get('burst_ratio')}）" for b in bursts)
            )

    elif view == "countries":
        c = get_country_analytics(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, perspective=perspective, counting=counting, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        meta_stats = {"total_works": c.get("total_works", 0), "coverage_rate": c.get("coverage_rate", 0)}
        p_lbl = "作者所在国（谁在写）" if perspective == "producer" else "研究对象国（在写谁）"
        lines.append(
            f"当前视角：{p_lbl}，计数口径：{counting}，覆盖 {c.get('coverage_works', 0)}/{c.get('total_works', 0)} 篇（{_PCT(c.get('coverage_rate'))}）。"
        )
        lines.append("前15国家/地区：")
        for row in (c.get("top_countries") or [])[:15]:
            lines.append(
                f"- {row['name_zh']}({row['code']})：文献 {row['works']}，篇均被引 {row.get('mean_citations', 0)}，"
                f"OA {_PCT(row.get('oa_share'))}，优势议题：{row.get('top_topic') or '—'}"
            )
        se = (c.get("self_vs_external") or [])[:8]
        if se:
            lines.append(
                "本土自研 vs 外部代研前8国："
                + "；".join(f"{r['name_zh']} 本土{r.get('self_studied', 0)}/外部{r.get('externally_studied', 0)}" for r in se)
            )
        pairs = (c.get("coauthorship_pairs") or [])[:8]
        if pairs:
            lines.append(
                "主要跨国合著连线："
                + "；".join(
                    f"{p.get('source_zh') or p.get('source', '')}-{p.get('target_zh') or p.get('target', '')}({p.get('works', 0)}篇)"
                    for p in pairs
                )
            )
        rca_cells = ((c.get("rca_heatmap") or {}).get("cells") or [])
        top_rca = sorted([x for x in rca_cells if x.get("works", 0) >= 3], key=lambda x: x.get("rca", 0), reverse=True)[:8]
        if top_rca:
            lines.append("国家×议题相对优势(RCA)突出项：" + "；".join(
                f"{x.get('country_name_zh') or x.get('country')}×{x.get('topic_name')} RCA={x.get('rca')}({x.get('works')}篇)" for x in top_rca
            ))

    elif view == "authors":
        a_items = get_author_stats(
            scope_mode, from_year, to_year, document_types, sort_by,
            exclude_publications, exclude_book_history, domain_code, limit=25,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        meta_stats = {"authors_shown": len(a_items), "sort_by": sort_by}
        lines.append(f"作者共同体排行（当前排序口径：{sort_by}，前18位核心学者）：")
        for a in a_items[:18]:
            lines.append(
                f"- {a['display_name']} [{a.get('country_zh') or a.get('country_code') or '未知'} · {a.get('institution') or '机构未详'}]："
                f"核心论文 {a['works']}篇，局部被引(LCS) {a.get('local_citations', 0)}，全局被引(GCS) {a.get('citations', 0)}，"
                f"合作者 {a.get('coauthor_count', 0)}人，跨国合作数 {a.get('intl_works', 0)}篇"
            )

    elif view == "cited":
        hc = get_highly_cited(
            metric, scope_mode, from_year, to_year, document_types,
            exclude_publications, exclude_book_history, domain_code, limit=20,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        items = hc.get("items") or []
        meta_stats = {"metric": metric, "items": len(items)}
        lines.append(f"高被引口径：{metric}（共列出前 {min(len(items), 15)} 篇代表文献）：")
        for idx, it in enumerate(items[:15], 1):
            lines.append(
                f"{idx}. [{it.get('publication_year') or '-'}] {it.get('title')}（{it.get('journal_name') or it.get('source_name') or ''}）"
                f" | LCS={it.get('local_citation_count', 0)} | GCS={it.get('cited_by_count', 0)}"
            )

    elif view == "flow":
        fl = get_knowledge_flow(
            scope_mode, from_year, to_year, document_types, orientation,
            exclude_publications, exclude_book_history, domain_code,
            exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa,
            method_code=method_code,
        )
        sankey = fl.get("sankey") or {}
        links = sorted(sankey.get("links") or [], key=lambda x: x.get("value", 0), reverse=True)[:12]
        theories = fl.get("theories") or []
        meta_stats = {"theories": len(theories), "links": len(links)}
        if links:
            lines.append("跨学科知识流入主要路径（来源学科 → 出版学主题）：")
            for lk in links:
                lines.append(f"- {lk['source']} → {lk['target']}：{lk['value']} 次引用")
        if theories:
            lines.append("高频理论框架前12位：")
            for th in theories[:12]:
                lines.append(
                    f"- {th['theory_code']} {th['theory_name']}（来源：{th.get('source_discipline')}）：{th['works']}篇，"
                    f"总被引 {th.get('citations', 0)}，峰值 {th.get('peak_year')}年，近2年增速 {_SPCT(th.get('growth_rate'))}"
                )
        lags = (fl.get("diffusion_lag") or [])[:8]
        if lags:
            lines.append(
                "核心概念扩散时滞（L2 交叉刊 vs L1 核心刊）："
                + "；".join(
                    f"{c.get('name', '')}（L2首现{c.get('l2_first_year') or '-'}/L1首现{c.get('l1_first_year') or '-'}/时滞{c.get('lag_years') if c.get('lag_years') is not None else '-'}年，L1={c.get('l1_total', 0)}篇/L2={c.get('l2_total', 0)}篇）"
                    for c in lags
                )
            )

    elif view == "north_south":
        ns = get_north_south_comparison(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        meta_stats = {"total_works": ns.get("total_works", 0), "scheme": geography_scheme}
        lines.append(f"南北对比（口径：{geography_scheme}，总论文 {ns.get('total_works', 0)} 篇）：")
        for g in ns.get("groups") or []:
            lines.append(
                f"- {g['label']}：参与 {g['works']}篇（占比{_PCT(g.get('share'))}），一作 {g.get('first_author_works', 0)}篇，"
                f"篇均被引 {g.get('mean_citations', 0)}，OA {_PCT(g.get('oa_share'))}，钻石OA {_PCT(g.get('diamond_share'))}，中位APC ${g.get('median_apc_usd') or 0}"
            )
        pr = ns.get("parachute_research") or {}
        b = pr.get("breakdown") or {}
        if pr.get("total_south_studies"):
            lines.append(
                f"降落伞研究（涉及全球南方对象共 {pr['total_south_studies']} 篇）：纯南方团队 {b.get('south_only', 0)}，"
                f"合著南一作 {b.get('collab_south_lead', 0)}，合著北一作 {b.get('collab_north_lead', 0)}，纯北方代写 {b.get('north_only', 0)}。"
            )
        pg = ns.get("publisher_gatekeeping") or []
        if pg:
            lines.append("出版商阵营守门（五大商业集团占比）：" + "；".join(
                f"{r['label']} {_PCT((r.get('big5_commercial', 0)) / max(r.get('total', 1), 1))}" for r in pg
            ))
        td = (ns.get("topic_divergence") or [])[:8]
        if td:
            lines.append("南北议题分歧最显著项：" + "；".join(
                f"{r['topic_name']}（南方{_PCT(r.get('south_share'))} vs 北方{_PCT(r.get('north_share'))}）" for r in td
            ))
        regs = (ns.get("regional_slices") or [])[:8]
        if regs:
            lines.append("UN M49 区域细分：" + "；".join(
                f"{r['label']} {r['works']}篇(OA {_PCT(r.get('oa_share'))}, 篇均引{r.get('mean_citations', 0)})" for r in regs
            ))

    elif view == "methods":
        m = get_methods_analytics(
            scope_mode=scope_mode, from_year=from_year, to_year=to_year, document_types=document_types,
            orientation=orientation, geography_scheme=geography_scheme,
            exclude_publications=exclude_publications, exclude_book_history=exclude_book_history,
            domain_code=domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam,
            exclude_africa=exclude_africa, method_code=method_code,
        )
        t = m.get("totals") or {}
        meta_stats = {"works": t.get("works", 0), "tagged_works": t.get("tagged_works", 0)}
        lines.append(
            f"研究方法总体：切片论文 {t.get('works', 0)} 篇，显式识别方法 {t.get('tagged_works', 0)} 篇（覆盖率{_PCT(t.get('coverage_rate'))}），"
            f"混合方法（2类及以上）{t.get('mixed_method_works', 0)} 篇（占识别论文{_PCT(t.get('mixed_rate'))}）。"
        )
        lines.append("八类研究方法（M01–M08）：")
        for it in m.get("items") or []:
            lines.append(
                f"- {it['code']} {it['name']}：{it['works']}篇（方法内占比{_PCT(it.get('tagged_share'))}），"
                f"篇均被引 {it.get('mean_citations', 0)}，OA {_PCT(it.get('oa_share'))}，近2年增速 {_SPCT(it.get('growth_rate'))}"
            )
        lines.append("主要发文国方法偏好（Top 12）：")
        for c in (m.get("country_methods") or [])[:12]:
            top3 = sorted(((k, v) for k, v in (c.get("shares") or {}).items() if v > 0), key=lambda x: x[1], reverse=True)[:3]
            lines.append(
                f"- {c['name_zh']}({c['country']})：识别 {c['tagged_works']}/{c['total_works']}篇（{_PCT(c.get('coverage_rate'))}），"
                f"主导 {c.get('dominant_method_code')}，" + " / ".join(f"{k} {_PCT(v)}" for k, v in top3)
            )
        grps = m.get("group_comparison") or []
        if grps:
            lines.append("阵营方法结构：" + "；".join(
                f"{g['label']}({g['tagged_works']}篇): M01 {_PCT(g['shares'].get('M01'))}, M02 {_PCT(g['shares'].get('M02'))}, M03 {_PCT(g['shares'].get('M03'))}, M04 {_PCT(g['shares'].get('M04'))}, M06 {_PCT(g['shares'].get('M06'))}, M08 {_PCT(g['shares'].get('M08'))}"
                for g in grps[:3]
            ))
        lyrs = m.get("layer_comparison") or []
        if lyrs:
            lines.append("L1–L5 层级主导方法：" + "；".join(
                f"{l['label']}({l['tagged_works']}篇): "
                + "/".join(f"{k} {_PCT(v)}" for k, v in sorted(l["shares"].items(), key=lambda x: x[1], reverse=True)[:2])
                for l in lyrs
            ))
        dm_cells = ((m.get("domain_method_matrix") or {}).get("cells") or [])
        top_dm = sorted([x for x in dm_cells if x.get("works", 0) > 0], key=lambda x: x["works"], reverse=True)[:10]
        if top_dm:
            lines.append("9大领域×8类方法高频组合：" + "；".join(
                f"{x['domain_name']}×{x['method_code']} {x['works']}篇({_PCT(x.get('share'))})" for x in top_dm
            ))

    return "\n".join(lines), meta_stats


def _local_evidence_answer(view: str, question: str, slice_summary: str, evidence_text: str) -> str:
    label = VIEW_LABELS.get(view, view)
    bullets = [ln for ln in evidence_text.splitlines() if ln.strip()][:12]
    body = "\n".join(bullets)
    return (
        f"当前切片范围为「{slice_summary}」（{label}）。后台大模型 API 暂未配置或上游暂时无响应，先列出这一板块的实时统计数据供参考：\n\n"
        f"{body}"
    )


async def ask_frontier_section_ai(
    *,
    view: str,
    question: str,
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
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
) -> Dict[str, Any]:
    view_key = (view or "").strip().lower()
    if view_key not in VIEW_LABELS:
        raise ValueError("不支持的板块标识")
    q_clean = (question or "").strip()
    if not q_clean:
        raise ValueError("请输入具体研究问题")
    if len(q_clean) > 400:
        q_clean = q_clean[:400]

    doc_types = list(document_types) if document_types is not None else ["article", "review"]
    slice_summary = _build_slice_summary(
        scope_mode, from_year, to_year, domain_code, method_code, orientation,
        exclude_publications, exclude_book_history, exclude_l3_comm, exclude_latam, exclude_africa,
    )
    evidence_text, meta_stats = _gather_view_evidence(
        view_key,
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
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
    )

    cfg = get_llm_config()
    api_key = cfg.get("api_key", "")
    base_url = cfg.get("base_url", "")
    model = cfg.get("model", "deepseek-chat")
    source_label = f"本站 API ({model})"

    if not api_key or not base_url:
        return {
            "view": view_key,
            "view_label": VIEW_LABELS[view_key],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "local_evidence",
            "model": "本站 API 未配置（本地数据摘要）",
            "meta": meta_stats,
            "answer_markdown": _local_evidence_answer(view_key, q_clean, slice_summary, evidence_text),
        }

    system_prompt = (
        "你是一位长期研究出版学与学术出版的学者，正在向同行清晰地说明一张统计图表或一组切片数据。\n"
        "写作原则：\n"
        "1. 严格以提供的统计数据为准，只引用真实出现的数字、国家、期刊、议题、作者与方法，绝不编造或揣测未给出的数据。\n"
        "2. 用自然连贯的中文短段落来写（通常 2 到 3 段，约 300–550 字），像写研究笔记或当面讨论一样把数据脉络讲顺，把数字自然融进句子里，避免机械分条罗列。\n"
        "3. 首次提及领域或方法代码（如 M03、D01）时，请带上对应的中文名称（例如「问卷调查与访谈（M03）」），读起来不要像机器报代码。\n"
        "4. 语言平实克制，长短句自然交替。不要用「直接判断：」「值得注意的是」「总而言之」「不仅……更……」「这充分说明」等常见套话，尽量不用破折号「——」，不要给每一条都加粗小标题，也不要在末尾硬凑「建议在……下钻验证」这类模板结语；只有当识别率或样本量确实影响判断时，顺带交代一句即可。"
    )
    chart_line = f"重点关注图表/表格：{target_chart.strip()[:80]}\n" if target_chart.strip() else ""
    user_prompt = (
        f"板块：{VIEW_LABELS[view_key]}\n"
        f"{chart_line}"
        f"当前筛选范围：{slice_summary}\n"
        f"问题：{q_clean}\n\n"
        f"以下是当前切片的实时统计数据：\n{evidence_text[:5200]}"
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
                "temperature": 0.35,
            },
            timeout=90.0,
        )
        if status_code >= 400:
            raise RuntimeError(f"LLM HTTP {status_code}")
        data = json.loads(body.decode("utf-8", errors="ignore"))
        answer = (data["choices"][0]["message"]["content"] or "").strip()
        if not answer:
            raise RuntimeError("Empty LLM response")
        return {
            "view": view_key,
            "view_label": VIEW_LABELS[view_key],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "llm",
            "model": source_label,
            "meta": meta_stats,
            "answer_markdown": answer,
        }
    except (UnsafeURLError, Exception) as exc:
        return {
            "view": view_key,
            "view_label": VIEW_LABELS[view_key],
            "question": q_clean,
            "slice_summary": slice_summary,
            "mode": "local_evidence",
            "model": f"本站 API 暂不可用，已切本地摘要 ({type(exc).__name__})",
            "meta": meta_stats,
            "answer_markdown": _local_evidence_answer(view_key, q_clean, slice_summary, evidence_text),
        }
