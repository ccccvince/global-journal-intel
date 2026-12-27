"""Publisher-industry read model for the international publishing-studies workspace.

The module deliberately keeps three units separate: works observed in the
research corpus, reviewed economic events, and reported publisher financials.
None of them is treated as a global market-share estimate.
"""

from __future__ import annotations

import json
from pathlib import Path
from collections import Counter, defaultdict
from statistics import median
from typing import Any, Dict, List, Optional, Sequence

from ...database import get_db
from .analytics import UNNAMED_PUBLISHER, _base_joins, _filters
from .analytics_phase2 import _effective_oa_bucket
from .config import PUBLISHER_GROUP_LABELS
from .db import get_frontier_db

OA_BUCKETS = ("diamond", "gold", "hybrid", "green", "bronze", "closed")

CAPITAL_FLOW_TYPES = {
    "收购": "收购/并购",
    "投资": "股权投资",
    "增资": "增资扩股",
    "合并": "合并",
    "剥离": "出售/剥离",
    "回购": "股份回购",
    "IPO": "IPO 融资",
    "融资": "债务融资",
    "内部整合": "集团内部重组",
}

CONSIDERATION_LABELS = {"cash": "现金", "stock": "股票", "mixed": "现金与股票混合", "unknown": "未披露/未确认"}
INVESTMENT_LABELS = {"majority": "多数股权", "minority": "少数股权", "unknown": "持股比例未确认", "not_applicable": "不适用"}
DIVESTITURE_LABELS = {"equity": "股权出售", "asset": "资产或业务出售", "unknown": "出售标的未确认", "not_applicable": "不适用"}
AMOUNT_STATUS_LABELS = {"disclosed": "已披露", "undisclosed": "未披露", "not_applicable": "不适用"}

# Entity-resolution aliases are deliberately separate from profile narratives.
# In particular, Wolters Kluwer Health must not alias to its parent company.
ENTERPRISE_ALIASES = {
    "威科集团 Wolters Kluwer": ["Wolters Kluwer", "威科集团", "WKL"],
    "蒙达多利 Mondadori": ["Mondadori", "蒙达多利", "Arnoldo Mondadori Editore"],
    "美国化学会 ACS": ["American Chemical Society", "ACS", "美国化学会"],
    "Kortext": ["Kortext Ltd", "Kortext Limited"],
    "麦克米伦 Macmillan": ["Macmillan", "Macmillan Publishers", "麦克米伦出版"],
    "Chegg": ["Chegg, Inc.", "Chegg Inc."],
    "Barnes & Noble Education": ["BNED", "Barnes & Noble Education, Inc."],
}


PROFILE_DATA = json.loads((Path(__file__).parents[1] / "publisher_profiles.json").read_text("utf-8"))
PROFILES = {item["name"]: item for item in PROFILE_DATA["profiles"]}


def _capital_flow(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    kind = event.get("kind", "")
    flow_type = CAPITAL_FLOW_TYPES.get(kind)
    if not flow_type:
        return None
    completed = event.get("status") == "已完成"
    consideration_type = event.get("consideration_type", "unknown")
    investment_type = event.get("investment_type", "unknown" if kind in {"投资", "增资", "收购"} else "not_applicable")
    divestiture_type = event.get("divestiture_type", "unknown" if kind == "剥离" else "not_applicable")
    if kind == "收购" and investment_type == "minority":
        flow_type = "股权投资"
    if kind == "剥离" and divestiture_type == "equity":
        flow_type = "股权剥离"
    amount_status = event.get("amount_status") or (
        "not_applicable" if event.get("basis") == "不适用"
        else "disclosed" if event.get("amount") is not None
        else "undisclosed"
    )
    # A signed credit facility is a completed agreement, not evidence of a drawdown.
    capital_transfer_completed = completed and event.get("basis") != "授信额度" and kind != "内部整合"
    cash_transfer_completed = capital_transfer_completed and consideration_type == "cash"
    group = event.get("group") or "未标注主体"
    target = event.get("target") or "未标注标的"
    party = event.get("party") or "交易对手方"
    if kind == "增资" and (event.get("basis") == "融资净额" or target.startswith(group)):
        source, destination = party, group
        direction = "认购方出资给增资企业"
        is_equity = True
    elif kind in {"收购", "投资", "增资", "合并"}:
        source, destination = group, target
        direction = "出资方 → 标的/被投方"
        is_equity = True
    elif kind == "IPO":
        source, destination = "公开市场投资者", group
        direction = "公开市场投资者 → 融资企业"
        is_equity = True
    elif kind == "融资":
        source, destination = "贷款人/债券投资者", group
        direction = "出资人 → 融资企业"
        if event.get("basis") == "授信额度":
            direction = "贷款人/债券投资者 → 融资企业（授信协议，未证明实际提款）"
        is_equity = False
    elif kind == "回购":
        source, destination = group, "股东"
        direction = "企业 → 股东（资本返还）"
        is_equity = True
    elif kind == "剥离":
        source, destination = party, group
        is_equity = divestiture_type == "equity"
        if divestiture_type == "equity":
            direction = "买方 → 卖方（股权对价）"
        elif divestiture_type == "asset":
            direction = "买方 → 卖方（资产或业务对价）"
        else:
            direction = "买方 → 卖方（出售标的不确认）"
    else:
        source, destination = group, target
        direction = "集团内部划转"
        is_equity = False
    if not completed:
        status_label = {"拟议": "拟议方向", "已披露": "已披露方向（尚未确认完成）", "已终止": "已终止方向"}.get(event.get("status"), "未完成方向")
        direction = f"{status_label}（{event.get('status', '未完成')}，不计为实际转移）"
    return {
        "event_id": event.get("id", ""),
        "enterprise": group,
        "market": event.get("market") or "待核实",
        "target": target,
        "target_market": PROFILE_DATA["countries"].get(event.get("target_country"), ""),
        "themes": event.get("themes") or [],
        "question": event.get("question", ""),
        "steps": event.get("steps") or [],
        "day": event.get("day", ""),
        "year": int(str(event.get("day", ""))[:4]) if event.get("day") else None,
        "flow_type": flow_type,
        "kind": kind,
        "status": event.get("status", ""),
        "completed": completed,
        "capital_transfer_completed": capital_transfer_completed,
        "cash_transfer_completed": cash_transfer_completed,
        "consideration_type": consideration_type,
        "consideration_label": CONSIDERATION_LABELS.get(consideration_type, consideration_type),
        "investment_type": investment_type,
        "investment_label": INVESTMENT_LABELS.get(investment_type, investment_type),
        "divestiture_type": divestiture_type,
        "divestiture_label": DIVESTITURE_LABELS.get(divestiture_type, divestiture_type),
        "amount_status": amount_status,
        "amount_status_label": AMOUNT_STATUS_LABELS.get(amount_status, amount_status),
        "is_equity": is_equity,
        "source": source,
        "destination": destination,
        "party": party,
        "direction": direction,
        "amount": event.get("amount"),
        "currency": event.get("currency", ""),
        "basis": event.get("basis", "未披露"),
        "sector": event.get("sector", ""),
        "topic": event.get("topic", ""),
        "detail": event.get("detail", ""),
        "source_name": event.get("source", ""),
        "url": event.get("url", ""),
    }


def _summarize_enterprises(flows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    enterprises: Dict[str, Dict[str, Any]] = {}
    for flow in flows:
        name = flow["enterprise"]
        if name in {"股东", "交易对手方", "未标注主体", "未标注标的"}:
            continue
        bucket = enterprises.setdefault(name, {
            "enterprise": name,
            "market": flow["market"],
            "profile": PROFILES.get(name),
            "event_count": 0,
            "completed_count": 0,
            "transfer_count": 0,
            "cash_transfer_count": 0,
            "equity_count": 0,
            "debt_count": 0,
            "outbound_count": 0,
            "inbound_count": 0,
            "latest_day": "",
            "instruments": set(),
            "counterparties": set(),
            "amounts": {},
        })
        bucket["event_count"] += 1
        bucket["completed_count"] += int(flow["completed"])
        bucket["transfer_count"] += int(flow["capital_transfer_completed"])
        bucket["cash_transfer_count"] += int(flow["cash_transfer_completed"])
        bucket["equity_count"] += int(flow["is_equity"])
        bucket["debt_count"] += int(flow["flow_type"] == "债务融资")
        bucket["outbound_count"] += int(flow["source"] == name)
        bucket["inbound_count"] += int(flow["destination"] == name)
        bucket["latest_day"] = max(bucket["latest_day"], flow["day"])
        bucket["instruments"].add(flow["flow_type"])
        if flow["party"] not in {"", "交易对手方", "未列明"}:
            bucket["counterparties"].add(flow["party"])
        if flow["completed"] and flow["amount"] is not None and flow["currency"]:
            key = (flow["currency"], flow["flow_type"], flow["basis"], flow["consideration_type"])
            amount = bucket["amounts"].setdefault(key, {"currency": key[0], "flow_type": key[1], "basis": key[2], "consideration_type": key[3], "events": 0, "total_amount_m": 0.0})
            amount["events"] += 1
            amount["total_amount_m"] += float(flow["amount"])

    profiles = []
    for bucket in enterprises.values():
        profiles.append({
            **{key: value for key, value in bucket.items() if key not in {"instruments", "counterparties", "amounts"}},
            "instruments": sorted(bucket["instruments"]),
            "counterparties": sorted(bucket["counterparties"]),
            "amount_totals": [
                {**amount, "total_amount_m": round(amount["total_amount_m"], 6)}
                for amount in sorted(bucket["amounts"].values(), key=lambda item: (item["currency"], item["flow_type"], item["basis"], item["consideration_type"]))
            ],
        })
    profiles.sort(key=lambda item: item["enterprise"])
    profiles.sort(key=lambda item: item["completed_count"], reverse=True)
    profiles.sort(key=lambda item: item["latest_day"], reverse=True)
    return profiles


def _summarize_capital_flows(events: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    flows = [flow for event in events if (flow := _capital_flow(event)) is not None]
    flows.sort(key=lambda item: (item["day"], item["event_id"]), reverse=True)
    completed = [flow for flow in flows if flow["completed"]]
    by_type: Dict[str, Dict[str, Any]] = {}
    for flow in flows:
        bucket = by_type.setdefault(flow["flow_type"], {"flow_type": flow["flow_type"], "events": 0, "completed_events": 0})
        bucket["events"] += 1
        bucket["completed_events"] += int(flow["completed"])

    by_year: Dict[int, Dict[str, Any]] = {}
    for flow in flows:
        if flow["year"] is None:
            continue
        bucket = by_year.setdefault(flow["year"], {"year": flow["year"], "events": 0, "completed_events": 0})
        bucket["events"] += 1
        bucket["completed_events"] += int(flow["completed"])

    # Never add across currencies or accounting bases. A credit facility is not
    # an acquisition price, and gross IPO proceeds are not company net proceeds.
    totals: Dict[tuple[str, str, str, str], Dict[str, Any]] = {}
    for flow in completed:
        if flow["amount"] is None or not flow["currency"]:
            continue
        key = (flow["currency"], flow["flow_type"], flow["basis"], flow["consideration_type"])
        bucket = totals.setdefault(key, {"currency": key[0], "flow_type": key[1], "basis": key[2], "consideration_type": key[3], "events": 0, "total_amount_m": 0.0})
        bucket["events"] += 1
        bucket["total_amount_m"] += float(flow["amount"])

    # The Sankey describes completed capital/control consideration flows, not
    # merely signed agreements and not necessarily cash. Undrawn credit
    # facilities and internal reorganizations do not create external arrows.
    transfers = [flow for flow in completed if flow["capital_transfer_completed"]]
    link_counts: Counter = Counter((flow["source"], flow["destination"]) for flow in transfers)
    top_links = link_counts.most_common(30)
    nodes = sorted({node for (source, destination), _count in top_links for node in (source, destination)})
    graph_links = [
        {"source": source, "destination": destination, "events": count}
        for (source, destination), count in top_links
    ]

    return {
        "flows": flows,
        "enterprises": _summarize_enterprises(flows),
        "by_type": sorted(by_type.values(), key=lambda item: (-item["events"], item["flow_type"])),
        "by_year": [by_year[year] for year in sorted(by_year)],
        "amount_totals": [
            {**bucket, "total_amount_m": round(bucket["total_amount_m"], 6)}
            for bucket in sorted(totals.values(), key=lambda item: (item["currency"], item["flow_type"], item["basis"], item["consideration_type"]))
        ],
        "summary": {
            "event_count": len(flows),
            "completed_count": len(completed),
            "completed_transfer_count": len(transfers),
            "completed_cash_transfer_count": sum(flow["cash_transfer_completed"] for flow in flows),
            "completed_facility_count": sum(flow["completed"] and flow["basis"] == "授信额度" for flow in flows),
            "equity_count": sum(flow["is_equity"] for flow in flows),
            "debt_count": sum(not flow["is_equity"] and flow["flow_type"] == "债务融资" for flow in flows),
            "equity_divestiture_count": sum(flow["divestiture_type"] == "equity" for flow in flows),
            "consideration_counts": {key: sum(flow["consideration_type"] == key for flow in flows) for key in CONSIDERATION_LABELS},
            "investment_counts": {key: sum(flow["investment_type"] == key for flow in flows) for key in INVESTMENT_LABELS},
            "amount_status_counts": {key: sum(flow["amount_status"] == key for flow in flows) for key in AMOUNT_STATUS_LABELS},
            "undisclosed_amount_count": sum(flow["amount_status"] == "undisclosed" for flow in flows),
            "not_applicable_amount_count": sum(flow["amount_status"] == "not_applicable" for flow in flows),
            "disclosure_rate": round(
                sum(flow["amount_status"] == "disclosed" for flow in flows)
                / sum(flow["amount_status"] != "not_applicable" for flow in flows), 4
            ) if any(flow["amount_status"] != "not_applicable" for flow in flows) else 0.0,
        },
        "graph": {
            "nodes": nodes,
            "links": graph_links,
            "metric": "已完成资本或控制权对价事件数（不含授信额度，不是现金金额）",
            "capped": len(link_counts) > len(top_links),
        },
        "methodology": [
            "箭头表示资本或控股权的方向；已终止、拟议和仅披露事件单独标记，不计入已完成流量。",
            "IPO 将公司净融资额与售股股东套现分开；授信额度不等于实际提款或收购支出。",
            "流向图计入已完成的外部资本或控制权对价事件，不要求对价全部为现金；现金、股票与混合对价在台账中分列。",
            "金额按币种、资本工具、会计口径和对价形式分别汇总，不做跨币种换算或总规模排名。",
            "金额披露率以已披露与未披露记录为分母，不适用金额的记录不进入披露率。",
            "事件账本是人工审核的示例集，不是完整市场数据库；集团内部重组不计为对外资本流入。",
        ],
    }


def _entity_aliases(name: str) -> List[str]:
    aliases = set(ENTERPRISE_ALIASES.get(name, []))
    aliases.update(PROFILES.get(name, {}).get("aliases", []))
    return sorted(aliases)


def capital_view(events, *, year=None, market="", enterprise="", sector="", instrument="",
                 status="", currency="", query="", from_year=None, to_year=None, country="", theme="",
                 consideration_type="", investment_type="", divestiture_type="", amount_status=""):
    """Filter the reviewed ledger before computing any totals, independent of the corpus."""
    from .. import economics

    markets = economics.DATA.get("capital_markets", {})
    country = PROFILE_DATA["countries"].get(country.strip().upper(), country.strip())
    needle = query.strip().casefold()
    selected = []
    for event in events:
        flow = _capital_flow(event)
        if flow is None:
            continue
        subject = event["group"]
        region = markets.get(subject, "待核实")
        event_year = int(event["day"][:4])
        if (from_year and event_year < from_year) or (to_year and event_year > to_year):
            continue
        if theme and theme not in (event.get("themes") or []):
            continue
        if country and country not in (region, PROFILE_DATA["countries"].get(event.get("target_country"))):
            continue
        if year and year != event_year:
            continue
        if (market and region != market) or (enterprise and subject != enterprise):
            continue
        if (sector and event["sector"] != sector) or (instrument and event["kind"] != instrument):
            continue
        if (status and event["status"] != status) or (currency and event["currency"] != currency):
            continue
        if consideration_type and flow["consideration_type"] != consideration_type:
            continue
        if investment_type and flow["investment_type"] != investment_type:
            continue
        if divestiture_type and flow["divestiture_type"] != divestiture_type:
            continue
        if amount_status and flow["amount_status"] != amount_status:
            continue
        labels = [subject, event["target"], event["party"], event["detail"]]
        for entity in (subject, event["target"], event["party"]):
            labels.extend(_entity_aliases(entity))
        if needle and not any(needle in label.casefold() for label in labels):
            continue
        selected.append({**event, "market": region})
    result = _summarize_capital_flows(selected)
    result["theme_labels"] = economics.CAPITAL_THEMES
    return result


def _topic_name_map() -> Dict[str, str]:
    from .config import TOPICS

    return {code: name for code, name, _ in TOPICS}


def _summarize(rows: Sequence[Dict[str, Any]], topic_counts: Dict[str, Counter]) -> Dict[str, Any]:
    total = len(rows)
    apcs = [float(row["apc_usd"]) for row in rows if row.get("apc_usd") is not None]
    topic_counter: Counter = Counter()
    for row in rows:
        topic_counter.update(topic_counts.get(str(row["publisher_key"]), {}))
    top_topic = sorted(topic_counter.items(), key=lambda item: (-item[1], item[0]))[:1]
    return {
        "works": total,
        "oa_works": sum(int(row.get("is_oa") or 0) for row in rows),
        "oa_share": round(sum(int(row.get("is_oa") or 0) for row in rows) / total, 4) if total else 0.0,
        "apc_n": len(apcs),
        "apc_coverage": round(len(apcs) / total, 4) if total else 0.0,
        "median_apc_usd": round(median(apcs), 2) if apcs else None,
        "top_topic_code": top_topic[0][0] if top_topic else "",
        "top_topic_works": top_topic[0][1] if top_topic else 0,
    }


def get_publisher_economics(
    scope_mode: str = "filtered",
    from_year: int = 2016,
    to_year: int = 2026,
    document_types: Optional[Sequence[str]] = None,
    orientation: str = "",
    domain_code: str = "",
    method_code: str = "",
    exclude_publications: bool = False,
    exclude_book_history: bool = False,
    exclude_l3_comm: bool = False,
    exclude_latam: bool = False,
    exclude_africa: bool = False,
) -> Dict[str, Any]:
    """Aggregate publisher structure without conflating corpus and market share."""

    where, params = _filters(
        scope_mode,
        from_year,
        to_year,
        document_types,
        orientation,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        domain_code=domain_code,
        method_code=method_code,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
    )
    with get_frontier_db() as conn:
        work_rows = conn.execute(
            f"""
            SELECT w.id, w.publisher_name, w.publisher_group, w.publication_year,
                   w.is_oa, w.oa_status, w.apc_usd
            {_base_joins()}
            WHERE {where}
            ORDER BY w.publisher_name, w.id
            """,
            params,
        ).fetchall()
        topic_rows = conn.execute(
            f"""
            SELECT wt.work_id, wt.topic_code, wt.topic_name
            FROM frontier_work_topics wt
            JOIN (
                SELECT w.id {_base_joins()} WHERE {where}
            ) AS scoped ON scoped.id = wt.work_id
            """,
            params,
        ).fetchall()

    topic_names = _topic_name_map()
    topics_by_work: Dict[int, Counter] = defaultdict(Counter)
    for row in topic_rows:
        topics_by_work[int(row["work_id"])][row["topic_code"]] += 1

    normalized: List[Dict[str, Any]] = []
    topics_by_publisher: Dict[str, Counter] = defaultdict(Counter)
    topics_by_group: Dict[str, Counter] = defaultdict(Counter)
    for row in work_rows:
        name = (row["publisher_name"] or "").strip() or UNNAMED_PUBLISHER
        group = row["publisher_group"] if row["publisher_group"] in PUBLISHER_GROUP_LABELS else "other"
        item = {
            **dict(row),
            "publisher_name": name,
            "publisher_key": name.casefold(),
            "publisher_group": group,
        }
        normalized.append(item)
        topics_by_publisher[item["publisher_key"]].update(topics_by_work.get(int(row["id"]), {}))
        topics_by_group[group].update(topics_by_work.get(int(row["id"]), {}))

    by_publisher: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_group: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    annual: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for row in normalized:
        by_publisher[row["publisher_key"]].append(row)
        by_group[row["publisher_group"]].append(row)
        if row["publication_year"]:
            annual[int(row["publication_year"])].append(row)

    total = len(normalized)
    publishers = []
    for key, rows in by_publisher.items():
        summary = _summarize(rows, topics_by_publisher)
        first = rows[0]
        publishers.append(
            {
                "publisher_name": first["publisher_name"],
                "publisher_group": first["publisher_group"],
                "publisher_group_label": PUBLISHER_GROUP_LABELS[first["publisher_group"]],
                **summary,
                "share": round(summary["works"] / total, 4) if total else 0.0,
                "top_topic_name": topic_names.get(summary["top_topic_code"], ""),
            }
        )
    publishers.sort(key=lambda item: (-item["works"], item["publisher_name"].casefold()))

    groups = []
    for group in PUBLISHER_GROUP_LABELS:
        rows = by_group.get(group, [])
        summary = _summarize(rows, topics_by_group)
        groups.append(
            {
                "publisher_group": group,
                "label": PUBLISHER_GROUP_LABELS[group],
                **summary,
                "share": round(summary["works"] / total, 4) if total else 0.0,
                "top_topic_name": topic_names.get(summary["top_topic_code"], ""),
            }
        )

    annual_rows = []
    for year in sorted(annual):
        rows = annual[year]
        buckets = Counter(_effective_oa_bucket(row["is_oa"], row["oa_status"], row["apc_usd"]) for row in rows)
        apcs = [float(row["apc_usd"]) for row in rows if row.get("apc_usd") is not None]
        annual_rows.append(
            {
                "year": year,
                "total": len(rows),
                **{bucket: round(buckets[bucket] / len(rows), 4) for bucket in OA_BUCKETS},
                "median_apc_usd": round(median(apcs), 2) if apcs else None,
                "apc_n": len(apcs),
            }
        )

    summary = _summarize(normalized, {})
    summary.update(
        {
            "publisher_count": len(publishers),
            "named_publisher_count": sum(1 for item in publishers if item["publisher_name"] != UNNAMED_PUBLISHER),
            "share_denominator": "current_filtered_frontier_works",
        }
    )

    # Reviewed economic events and reported financials remain separate panels.
    from .. import economics

    events = [
        {
            key: event.get(key)
            for key in ("id", "day", "group", "target", "party", "sector", "kind", "status", "currency", "amount", "basis", "consideration_type", "investment_type", "divestiture_type", "amount_status", "detail", "topic", "question", "source", "url", "group_country", "target_country", "themes", "steps")
        }
        for event in economics.ledger()["events"]
    ]
    event_topic_labels = {key: value[0] for key, value in economics.TOPICS.items()}
    capital_flows = capital_view(events)
    for event in events:
        event["topic_label"] = event_topic_labels.get(event["topic"], event["topic"])

    with get_db() as conn:
        financials_total = conn.execute(
            "SELECT COUNT(*) FROM segment_financials f JOIN publishers p ON p.id = f.publisher_id"
        ).fetchone()[0]
        financial_rows = conn.execute(
            """
            SELECT f.publisher_id, p.name AS publisher_name, p.name_zh AS publisher_name_zh,
                   p.sector, f.fiscal_year, f.segment_name, f.revenue_usd_m, f.share_pct,
                   f.margin_pct, f.is_estimate, f.note
            FROM segment_financials f
            JOIN publishers p ON p.id = f.publisher_id
            ORDER BY f.fiscal_year DESC, p.name, f.revenue_usd_m DESC
            LIMIT 300
            """
        ).fetchall()

    return {
        "summary": summary,
        "groups": groups,
        "publishers": publishers,
        "annual": annual_rows,
        "events": events,
        "capital_flows": capital_flows,
        "financials": [dict(row) for row in financial_rows],
        "financials_total": financials_total,
        "financials_capped": financials_total > len(financial_rows),
        "methodology": [
            "出版商份额的分母是当前筛选后的出版学研究论文，不是全球出版市场营收或论文发表份额。",
            "publisher_name 来自 OpenAlex 的 host_organization_name，可能表示发行或托管机构，不等同于期刊所有者。",
            "APC 仅统计元数据中明确提供金额的记录；缺失值不按零处理，跨年比较需同时查看 apc_n。",
            "并购与财务数据来自已审核事件账本和公开报告，财年与论文发表年份不直接对齐。",
        ],
    }
