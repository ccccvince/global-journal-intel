"""Unit regressions for publisher industrial-economics read models."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.frontier.analytics import UNNAMED_PUBLISHER, _filters
from app.services.frontier.db import _sql_casefold
from app.services.frontier.publisher_economics import _summarize, _summarize_capital_flows, capital_view
from app.services.frontier.routes import _sanitize_publisher_economics_preview


def event(event_id, kind, *, amount=None, currency="USD", basis="交易对价", status="已完成", party="交易对手", **extra):
    return {
        "id": event_id,
        "day": "2026-01-15",
        "group": "收购方",
        "target": "标的公司",
        "party": party,
        "kind": kind,
        "status": status,
        "currency": currency,
        "amount": amount,
        "basis": basis,
        "source": "官方公告",
        "url": "https://example.com/disclosure",
        **extra,
    }


def test_publisher_filter_is_inverse_of_casefold_and_unnamed_buckets():
    conn = sqlite3.connect(":memory:")
    conn.create_function("CASEFOLD", 1, _sql_casefold, deterministic=True)
    conn.execute("CREATE TABLE frontier_works (id INTEGER PRIMARY KEY, publisher_name TEXT, publication_year INTEGER)")
    conn.executemany(
        "INSERT INTO frontier_works (publisher_name, publication_year) VALUES (?, 2024)",
        [("Straße",), ("STRASSE",), ("Other",), (None,), ("   ",)],
    )

    def matches(name):
        where, params = _filters("reference", 2016, 2026, [], include_disabled=True, publisher_name=name)
        return [row[0] for row in conn.execute(f"SELECT id FROM frontier_works w WHERE {where}", params)]

    assert matches("strasse") == [1, 2]
    assert matches(UNNAMED_PUBLISHER) == [4, 5]
    conn.close()


def test_publisher_summary_keeps_missing_apc_distinct_from_zero():
    rows = [
        {"publisher_key": "p", "is_oa": 1, "apc_usd": 0},
        {"publisher_key": "p", "is_oa": 1, "apc_usd": 2000},
        {"publisher_key": "p", "is_oa": 0, "apc_usd": None},
        {"publisher_key": "p", "is_oa": 0, "apc_usd": None},
    ]
    summary = _summarize(rows, {"p": {"T01": 4}})
    assert summary["works"] == 4
    assert summary["oa_works"] == 2
    assert summary["oa_share"] == 0.5
    assert summary["apc_n"] == 2
    assert summary["apc_coverage"] == 0.5
    assert summary["median_apc_usd"] == 1000
    assert summary["top_topic_code"] == "T01"


def test_capital_flow_direction_counterparty_and_instrument_distinctions():
    flows = _summarize_capital_flows(
        [
            event("acquire", "收购", amount=100, party="卖方股东"),
            event("ipo", "IPO", amount=20, basis="融资净额", party="公开市场投资者"),
            event("debt", "融资", amount=500, basis="授信额度", party="贷款银行团"),
            event("buyback", "回购", amount=5, basis="回购金额", party="退股股东"),
            event("divest", "剥离", amount=10, currency="EUR", party="资产买方"),
            event("internal", "内部整合", party="集团内成员"),
            event("proposed", "收购", amount=999, status="拟议", party="尚未交割卖方"),
        ]
    )

    by_id = {flow["event_id"]: flow for flow in flows["flows"]}
    assert by_id["acquire"]["source"] == "收购方"
    assert by_id["acquire"]["destination"] == "标的公司"
    assert by_id["acquire"]["party"] == "卖方股东"
    assert by_id["acquire"]["is_equity"] is True
    assert by_id["ipo"]["source"] == "公开市场投资者"
    assert by_id["ipo"]["destination"] == "收购方"
    assert by_id["ipo"]["is_equity"] is True
    assert by_id["debt"]["is_equity"] is False
    assert by_id["debt"]["cash_transfer_completed"] is False
    assert by_id["debt"]["source"] == "贷款人/债券投资者"
    assert by_id["buyback"]["source"] == "收购方"
    assert by_id["buyback"]["destination"] == "股东"
    assert by_id["divest"]["source"] == "资产买方"
    assert by_id["divest"]["destination"] == "收购方"
    assert by_id["divest"]["is_equity"] is False
    assert by_id["internal"]["direction"] == "集团内部划转"
    assert by_id["internal"]["cash_transfer_completed"] is False
    assert "拟议" in by_id["proposed"]["direction"]

    summary = flows["summary"]
    assert summary["event_count"] == 7
    assert summary["completed_count"] == 6
    assert summary["completed_transfer_count"] == 4
    assert summary["completed_facility_count"] == 1
    assert summary["equity_count"] == 4
    assert summary["debt_count"] == 1
    assert summary["completed_cash_transfer_count"] == 0
    enterprise = flows["enterprises"][0]
    assert enterprise["enterprise"] == "收购方"
    assert enterprise["event_count"] == 7
    assert enterprise["completed_count"] == 6
    assert enterprise["transfer_count"] == 4
    assert enterprise["outbound_count"] == 4
    assert enterprise["inbound_count"] == 3
    assert enterprise["equity_count"] == 4 and enterprise["debt_count"] == 1
    assert enterprise["latest_day"] == "2026-01-15"
    assert "卖方股东" in enterprise["counterparties"]
    assert flows["graph"]["metric"] == "已完成资本或控制权对价事件数（不含授信额度，不是现金金额）"
    assert sum(link["events"] for link in flows["graph"]["links"]) == 4
    assert all(link["source"] != "收购方" or link["destination"] != "标的公司" or link["events"] == 1 for link in flows["graph"]["links"])


def test_amount_totals_never_mix_currency_basis_or_unfinished_events():
    flows = _summarize_capital_flows(
        [
            event("usd-a", "收购", amount=100, currency="USD", basis="交易对价"),
            event("usd-b", "收购", amount=50.25, currency="USD", basis="交易对价"),
            event("usd-net", "收购", amount=25, currency="USD", basis="现金净额"),
            event("usd-ipo", "IPO", amount=20, currency="USD", basis="融资净额"),
            event("usd-credit", "融资", amount=500, currency="USD", basis="授信额度"),
            event("eur", "收购", amount=14.819, currency="EUR", basis="交易对价"),
            event("missing", "收购", amount=None, currency="USD", basis="未披露"),
            event("proposed", "收购", amount=999, currency="USD", basis="交易对价", status="拟议"),
            event("terminated", "收购", amount=999, currency="USD", basis="交易对价", status="已终止"),
        ]
    )

    totals = {(row["currency"], row["basis"]): row for row in flows["amount_totals"]}
    assert totals[("USD", "交易对价")]["total_amount_m"] == 150.25
    assert totals[("USD", "交易对价")]["events"] == 2
    assert totals[("USD", "现金净额")]["total_amount_m"] == 25
    assert totals[("USD", "融资净额")]["total_amount_m"] == 20
    assert totals[("USD", "授信额度")]["total_amount_m"] == 500
    assert totals[("EUR", "交易对价")]["total_amount_m"] == 14.819
    assert all(row["flow_type"] for row in totals.values())
    assert not any(row["basis"] == "未披露" for row in totals.values())
    assert flows["summary"]["disclosure_rate"] == round(8 / 9, 4)


def test_completed_event_may_have_undisclosed_amount():
    from app.services.economics import Event

    item = event("unknown-price", "收购", amount=None, currency="", basis="未披露")
    item.update(group="买方", target="标的", sector="学术出版", topic="ownership", detail="收购已完成但交易对价未公开披露。", question="未披露对价是否影响集中度研究？")
    parsed = Event.model_validate(item)
    assert parsed.amount is None and parsed.basis == "未披露"


def test_capital_classification_and_consideration_are_explicit():
    flows = _summarize_capital_flows([
        event("cash", "收购", amount=100, consideration_type="cash"),
        event("stock", "收购", amount=100, consideration_type="stock"),
        event("mixed", "收购", amount=100, consideration_type="mixed"),
        event("equity-sale", "剥离", amount=20, divestiture_type="equity", consideration_type="cash"),
        event("asset-sale", "剥离", amount=30, divestiture_type="asset", consideration_type="cash"),
        event("facility", "融资", amount=500, basis="授信额度", consideration_type="unknown"),
    ])
    by_id = {flow["event_id"]: flow for flow in flows["flows"]}
    assert by_id["cash"]["cash_transfer_completed"] is True
    assert by_id["stock"]["capital_transfer_completed"] is True
    assert by_id["stock"]["cash_transfer_completed"] is False
    assert by_id["mixed"]["cash_transfer_completed"] is False
    assert by_id["equity-sale"]["is_equity"] is True
    assert by_id["equity-sale"]["divestiture_type"] == "equity"
    assert by_id["asset-sale"]["is_equity"] is False
    assert by_id["facility"]["capital_transfer_completed"] is False
    assert flows["summary"]["consideration_counts"] == {"cash": 3, "stock": 1, "mixed": 1, "unknown": 1}
    assert flows["summary"]["equity_divestiture_count"] == 1
    assert flows["summary"]["completed_cash_transfer_count"] == 3


def test_amount_status_excludes_not_applicable_from_disclosure_rate():
    flows = _summarize_capital_flows([
        event("disclosed", "收购", amount=100, consideration_type="cash"),
        event("missing", "收购", amount=None, currency="", basis="未披露"),
        event("not-applicable", "内部整合", amount=None, currency="", basis="不适用", amount_status="not_applicable"),
    ])
    assert flows["summary"]["amount_status_counts"] == {"disclosed": 1, "undisclosed": 1, "not_applicable": 1}
    assert flows["summary"]["undisclosed_amount_count"] == 1
    assert flows["summary"]["not_applicable_amount_count"] == 1
    assert flows["summary"]["disclosure_rate"] == 0.5


def test_reviewed_dataset_has_specific_capital_semantics():
    from app.services.economics import SEEDS

    flows = _summarize_capital_flows(list(SEEDS.values()))
    by_id = {flow["event_id"]: flow for flow in flows["flows"]}
    assert by_id["stm-npg-frontiers-2013"]["investment_type"] == "majority"
    assert by_id["edtrade-sanoma-clickedu-2019"]["investment_type"] == "majority"
    assert by_id["edtrade-mcgraw-area9-2014"]["investment_type"] == "majority"
    assert by_id["9-story-media-group-20240620"]["investment_type"] == "unknown"
    assert "25% 投票权" in by_id["9-story-media-group-20240620"]["detail"]
    assert by_id["edtrade-prh-sourcebooks-2019"]["investment_type"] == "minority"
    assert by_id["marsilio-editori-94-71-20160726"]["divestiture_type"] == "equity"
    assert by_id["bompiani-20161201"]["divestiture_type"] == "asset"
    assert by_id["edtrade-pearson-gedu-2017"]["divestiture_type"] == "asset"
    assert by_id["edtrade-pearson-powerschool-2015"]["divestiture_type"] == "asset"
    assert by_id["infra-cinven-cpa-global-sale"]["divestiture_type"] == "unknown"
    assert by_id["infra-digital-science-peerwith-investment"]["investment_type"] == "unknown"
    assert by_id["stm-digital-science-writelatex-2014"]["investment_type"] == "unknown"
    assert by_id["clarivate-proquest"]["consideration_type"] == "mixed"
    assert by_id["cpa-global-20201001"]["consideration_type"] == "stock"
    assert by_id["edtrade-pearson-powerschool-2015"]["consideration_type"] == "cash"
    assert by_id["cspm-integration"]["amount_status"] == "not_applicable"
    assert by_id["infra-cas-science-publishing-group-launch"]["amount_status"] == "not_applicable"
    assert all(not flow["completed"] and "尚未确认完成" in flow["direction"] for flow in flows["flows"] if flow["status"] == "已披露")


def test_capital_filters_and_aliases_do_not_conflate_parent_and_subsidiary():
    from app.services.economics import SEEDS

    events = list(SEEDS.values())
    mixed = capital_view(events, consideration_type="mixed")
    assert {flow["event_id"] for flow in mixed["flows"]} == {
        "clarivate-proquest", "decision-resources-group-20200302", "the-learning-house-20181101",
    }
    not_applicable = capital_view(events, amount_status="not_applicable")
    assert {flow["event_id"] for flow in not_applicable["flows"]} == {
        "cspm-integration", "infra-cas-science-publishing-group-launch",
    }
    mondadori = capital_view(events, query="Mondadori")
    assert mondadori["summary"]["event_count"] > 0
    assert all(flow["enterprise"] == "蒙达多利 Mondadori" for flow in mondadori["flows"])
    health = capital_view(events, query="Wolters Kluwer Health")
    assert all(flow["enterprise"] == "Wolters Kluwer Health" for flow in health["flows"])


def test_amount_status_schema_rejects_inconsistent_classification():
    from pydantic import ValidationError
    from app.services.economics import Event

    item = event("bad-status", "收购", amount=100, consideration_type="cash")
    item.update(group="买方", target="标的", sector="学术出版", topic="ownership", detail="金额状态与金额记录不一致的测试。", question="状态校验是否有效？", amount_status="undisclosed")
    try:
        Event.model_validate(item)
    except ValidationError:
        pass
    else:
        raise AssertionError("inconsistent amount_status must fail validation")


def test_capital_export_neutralizes_spreadsheet_formulas():
    from app.services.frontier.routes import _safe_csv_value

    for value in ("=HYPERLINK(\"https://example.com\")", "+SUM(A1)", "-1", "@SUM(A1)", "\t=1"):
        assert _safe_csv_value(value).startswith("'")
    assert _safe_csv_value("正常文本") == "正常文本"


def test_reviewed_capital_dataset_scale_and_profile_coverage():
    from app.services.economics import DATA, Event
    from app.services.frontier.publisher_economics import ENTERPRISE_ALIASES, PROFILES

    events = [Event.model_validate(item).model_dump(mode="json") for item in DATA["events"]]
    assert len(events) >= 100
    assert len({item["id"] for item in events}) == len(events)
    groups = {item["group"] for item in events}
    assert len(groups) >= 30
    assert set(PROFILES) == groups
    assert all(profile["sources"] for profile in PROFILES.values())
    alias_owners = {}
    for name, profile in PROFILES.items():
        for alias in [name, *profile.get("aliases", []), *ENTERPRISE_ALIASES.get(name, [])]:
            assert alias_owners.setdefault(alias.casefold(), name) == name, f"ambiguous profile alias: {alias}"
    assert all(item["url"].startswith(("http://", "https://")) for item in events)


def test_preview_sanitizer_preserves_totals_but_removes_full_aggregates():
    data = {
        "vip_locked": False,
        "publishers": [{"publisher_name": f"P{i}"} for i in range(5)],
        "annual": [{"year": 2026, "total": 100}],
        "events": [{"id": f"E{i}"} for i in range(7)],
        "financials": [{"id": f"F{i}"} for i in range(7)],
        "capital_flows": {
            "enterprises": [{"enterprise": f"E{i}"} for i in range(7)],
            "flows": [{"event_id": f"C{i}"} for i in range(7)],
            "by_year": [{"year": 2026, "events": 7}],
            "amount_totals": [{"currency": "USD", "basis": "交易对价", "total_amount_m": 100}],
            "graph": {"nodes": ["A", "B"], "links": [{"source": "A", "destination": "B", "events": 7}]},
        },
    }

    preview = _sanitize_publisher_economics_preview(data)
    assert preview["vip_locked"] is True
    assert preview["preview_limit"] == 3
    assert preview["publishers_total"] == 5 and len(preview["publishers"]) == 3
    assert preview["events_total"] == 7 and len(preview["events"]) == 5
    assert preview["financials_total"] == 7 and len(preview["financials"]) == 5
    assert preview["annual"] == []
    assert preview["capital_flows"]["enterprises_total"] == 7
    assert len(preview["capital_flows"]["enterprises"]) == 5
    assert preview["capital_flows"]["flows_total"] == 7
    assert len(preview["capital_flows"]["flows"]) == 5
    assert preview["capital_flows"]["by_year"] == []
    assert preview["capital_flows"]["amount_totals"] == []
    assert preview["capital_flows"]["graph"] == {"nodes": [], "links": [], "metric": "已完成资本或控制权对价事件数（不含授信额度，不是现金金额）"}


if __name__ == "__main__":
    for name, value in list(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
    print("publisher economics tests passed")
