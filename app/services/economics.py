"""Publishing economics: a reviewed event ledger and independent live research signals."""
import json
import re
import sqlite3
import time
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from ..database import get_db
from .cn_frontier import analytics as cn
from .cn_frontier.db import get_cn_frontier_db
from .frontier import analytics as intl
from .frontier.db import get_frontier_db

TOPICS = {
    "ownership": ("并购与市场集中", r"并购|兼并|收购|市场集中|垄断|融资|股权|增资|剥离|回购|募资|\b(?:mergers?|acquisitions?|consolidation|market concentration|monopol\w*|oligopol\w*|equity|financing|ipo|divest\w*|buybacks?|stakes?)\b"),
    "price": ("开放获取与定价", r"论文处理费|文章处理费|版面费|读写协议|转换协议|出版费|开放获取.{0,10}(?:成本|收费|费用|定价)|\b(?:apcs?|article processing (?:charges?|fees?)|publication fees?|transformative agreements?|journal pric\w*|read and publish)\b"),
    "rights": ("AI 与内容授权", r"^(?=.*(?:人工智能|大模型|生成式|语料|\b(?:ai|genai|artificial intelligence|large language models?)\b))(?=.*(?:授权|版权|许可|著作权|训练数据|copyright|licen[cs]|training data|rights retention))"),
    "platform": ("平台与中介", r"平台化|平台经济|平台治理|出版平台|学术平台|数字中介|互操作|基础设施|\b(?:platformi[sz]ation|publishing platforms?|interoperability|infrastructure|intermediar\w*|switching costs?)\b"),
    "governance": ("质量与激励", r"撤稿|学术不端|论文工厂|科研诚信|学术诚信|出版伦理|发表压力|\b(?:retract\w*|paper mills?|research integrity|publication ethics|publish or perish)\b"),
}
PATTERNS = {key: re.compile(v[1], re.I) for key, v in TOPICS.items()}

CAPITAL_COMPLETED_BASES = {
    "收购": {"交易对价", "现金净额"},
    "投资": {"投资额"},
    "增资": {"增资额", "融资净额"},
    "合并": {"合并对价"},
    "剥离": {"剥离对价", "现金净额"},
    "回购": {"回购金额", "现金净额"},
    "IPO": {"融资净额"},
    "融资": {"融资净额", "授信额度"},
}


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    when: str = Field(min_length=4, max_length=32)
    note: str = Field(min_length=1, max_length=600)
    url: HttpUrl


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,59}$")
    day: date
    group: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=100)
    party: str = Field(min_length=1, max_length=140)
    sector: Literal["学术出版", "大众出版", "教育出版", "科研与技术平台"]
    kind: Literal["收购", "增资", "投资", "合并", "剥离", "回购", "IPO", "融资", "授权收入", "内部整合", "费用协议", "解约费", "经营结果"]
    status: Literal["已完成", "已终止", "已披露", "拟议"]
    group_country: str = Field(default="", pattern=r"^[A-Z]{2}$|^$")
    target_country: str = Field(default="", pattern=r"^[A-Z]{2}$|^$")
    themes: list[Literal["concentration", "open-access", "research-infrastructure", "private-equity", "generative-ai", "divestiture", "china-outbound"]] = Field(default_factory=list)
    currency: Literal["USD", "EUR", "GBP", "CNY", "JPY", "HKD", ""] = ""
    amount: float | None = Field(default=None, gt=0, le=1e10)
    basis: Literal["交易对价", "现金净额", "拟议价格", "融资净额", "授信额度", "投资额", "增资额", "合并对价", "剥离对价", "回购金额", "收入", "解约费", "未披露", "不适用"]
    consideration_type: Literal["cash", "stock", "mixed", "unknown"] = "unknown"
    investment_type: Literal["majority", "minority", "unknown", "not_applicable"] = "not_applicable"
    divestiture_type: Literal["equity", "asset", "unknown", "not_applicable"] = "not_applicable"
    amount_status: Literal["disclosed", "undisclosed", "not_applicable"] = "undisclosed"
    detail: str = Field(min_length=4, max_length=1200)
    topic: str
    question: str = Field(min_length=4, max_length=280)
    source: str = Field(min_length=2, max_length=170)
    url: HttpUrl
    steps: list[Step] = Field(default_factory=list, max_length=30)

    @model_validator(mode="before")
    @classmethod
    def infer_classification_defaults(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        basis = value.get("basis")
        if "amount_status" not in value:
            if basis == "不适用":
                value["amount_status"] = "not_applicable"
            elif value.get("amount") is not None:
                value["amount_status"] = "disclosed"
            else:
                value["amount_status"] = "undisclosed"
        if "investment_type" not in value:
            value["investment_type"] = "unknown" if value.get("kind") in {"投资", "增资", "收购"} else "not_applicable"
        if "divestiture_type" not in value:
            value["divestiture_type"] = "unknown" if value.get("kind") == "剥离" else "not_applicable"
        return value

    @model_validator(mode="after")
    def consistent(self):
        if self.topic not in TOPICS:
            raise ValueError("请选择研究议题")
        expected_amount_status = (
            "not_applicable" if self.basis == "不适用"
            else "disclosed" if self.amount is not None
            else "undisclosed"
        )
        if self.amount_status != expected_amount_status:
            raise ValueError("金额状态必须与金额及计量口径一致")
        if self.investment_type != "not_applicable" and self.kind not in {"投资", "增资", "收购"}:
            raise ValueError("投资类型仅用于投资、增资或收购事件")
        if self.kind in {"投资", "增资", "收购"} and self.investment_type == "not_applicable":
            raise ValueError("投资、增资或收购事件必须注明多数、少数或未确认")
        if self.divestiture_type != "not_applicable" and self.kind != "剥离":
            raise ValueError("剥离类型仅用于剥离事件")
        if self.kind == "剥离" and self.divestiture_type == "not_applicable":
            raise ValueError("剥离事件必须注明股权、资产或未确认")
        has_value = self.amount is not None
        if has_value != bool(self.currency) or has_value != (self.basis not in {"未披露", "不适用"}):
            raise ValueError("请同时核对金额、币种与计量口径，未知金额应当留空")
        if self.basis in {"交易对价", "现金净额", "投资额", "增资额", "合并对价", "剥离对价", "回购金额"} and (
            self.status != "已完成" or self.kind not in {"收购", "投资", "增资", "合并", "剥离", "回购"}
        ):
            raise ValueError("仅已完成的股权或资产交易可计入交易对价、投资额或回购金额")
        if self.basis == "融资净额" and (self.status != "已完成" or self.kind not in {"IPO", "增资", "融资"}):
            raise ValueError("仅已完成的 IPO、增资或融资可计入融资净额")
        if self.basis == "授信额度" and self.kind != "融资":
            raise ValueError("授信额度仅用于融资事件")
        if self.kind == "IPO" and self.status == "已完成" and self.basis not in {"融资净额", "未披露"}:
            raise ValueError("已完成的 IPO 请注明融资净额或未披露")
        if self.kind == "收购" and self.status == "已完成" and self.basis not in {"交易对价", "现金净额", "未披露"}:
            raise ValueError("已完成收购请注明对价、现金净额或未披露")
        if self.kind in CAPITAL_COMPLETED_BASES:
            allowed = CAPITAL_COMPLETED_BASES[self.kind] | {"未披露"} if self.status == "已完成" else {"拟议价格", "未披露"}
            if self.status != "已完成" and self.kind == "融资":
                allowed.add("授信额度")
            if self.basis not in allowed:
                raise ValueError(f"{self.kind}事件在当前状态下不能使用「{self.basis}」口径")
        return self


class Revision(BaseModel):
    event: Event
    version: int = Field(ge=0)
    withdrawn: bool = False


DATA = json.loads(Path(__file__).with_name("economics.json").read_text("utf-8"))
SEEDS = {e.id: e.model_dump(mode="json") for e in map(Event.model_validate, DATA["events"])}


def _current(conn, include_withdrawn=False):
    items = {k: dict(v, version=1, withdrawn=False) for k, v in SEEDS.items()}
    for row in conn.execute("""
        SELECT r.* FROM economics_revisions r JOIN
        (SELECT event_id,MAX(version) AS version FROM economics_revisions GROUP BY event_id)
        USING (event_id,version)
    """):
        items[row["event_id"]] = dict(json.loads(row["payload"]), version=row["version"],
                                      withdrawn=bool(row["withdrawn"]), updated=row["updated"])
    # Earlier revisions predate country, theme, and capital-classification metadata.
    for key, item in items.items():
        seed = SEEDS.get(key, {})
        same_entity = seed.get("group") == item["group"] and seed.get("target") == item["target"]
        same_transaction = same_entity and seed.get("kind") == item.get("kind") and seed.get("day") == item.get("day")
        if same_entity:
            for field in ("group_country", "target_country", "themes"):
                item.setdefault(field, seed.get(field))
        # Never inherit a classification across an edited transaction identity.
        # Missing fields are normalized from the revision's own facts instead.
        for field in ("consideration_type", "investment_type", "divestiture_type"):
            if field not in item:
                item[field] = seed.get(field) if same_transaction else None
        if item["investment_type"] is None:
            item["investment_type"] = "unknown" if item.get("kind") in {"投资", "增资", "收购"} else "not_applicable"
        if item["divestiture_type"] is None:
            item["divestiture_type"] = "unknown" if item.get("kind") == "剥离" else "not_applicable"
        if item["consideration_type"] is None:
            item["consideration_type"] = "unknown"
        if "amount_status" not in item:
            item["amount_status"] = (
                "not_applicable" if item.get("basis") == "不适用"
                else "disclosed" if item.get("amount") is not None
                else "undisclosed"
            )
    return sorted((v for v in items.values() if include_withdrawn or not v["withdrawn"]),
                  key=lambda e: (e["day"], e["id"]), reverse=True)


def save_revision(change: Revision):
    item = change.event
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute("SELECT MAX(version) FROM economics_revisions WHERE event_id=?", (item.id,)).fetchone()[0]
        version = old or int(item.id in SEEDS)
        if version != change.version:
            raise HTTPException(409, "编号已存在或版本已更新，请刷新后再编辑")
        if not version and change.withdrawn:
            raise HTTPException(400, "无法撤下尚未发布的条目")
        if not change.withdrawn:
            key = lambda e: (e["day"], e["kind"], e["group"].casefold(), e["target"].casefold())
            current_key = key(item.model_dump(mode="json"))
            if any(e["id"] != item.id and key(e) == current_key for e in _current(conn)):
                raise HTTPException(409, "已有同日、同主体、同标的的同类事件，请修订原记录")
        conn.execute("INSERT INTO economics_revisions (event_id,version,payload,withdrawn,updated) VALUES(?,?,?,?,?)",
                     (item.id, version+1, item.model_dump_json(), int(change.withdrawn),
                      datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return {"version": version+1}


def ledger(admin=False):
    with get_db() as conn:
        events = _current(conn, admin)
    return {"events": events, "market": DATA["market"], "topics": {
        k: {"label": v[0], **DATA["research"][k]} for k, v in TOPICS.items()
    }, "edition": DATA["edition"]}


CAPITAL_THEMES = {
    "concentration": "出版市场集中化",
    "open-access": "开放获取商业化",
    "research-infrastructure": "科研基础设施控制",
    "private-equity": "私募股权进入出版业",
    "generative-ai": "生成式人工智能",
    "divestiture": "出版集团业务剥离",
    "china-outbound": "中国出版资本国际化",
}


# The two corpora use the same reviewed workspaces' inclusion / duplicate rules.
# Only titles are matched, so missing abstracts do not lower one side's counts.
def _sample(domestic, year):
    reader, query = (get_cn_frontier_db, cn) if domestic else (get_frontier_db, intl)
    start = year - 4
    where, params = query._filters(scope_mode="filtered", from_year=start, to_year=year)
    tables = cn._base_from() if domestic else intl._base_joins()
    field = "pub_year" if domestic else "publication_year"
    counts = {key: [0]*5 for key in TOPICS}
    papers = {key: [] for key in TOPICS}
    totals = [0]*5
    with reader() as conn:
        rows = conn.execute(f"""SELECT w.title,w.{field} AS yr,w.doi,w.journal_name
                                {tables} WHERE {where} ORDER BY yr DESC,w.id DESC""", params)
        for row in rows:
            ix = row["yr"]-start
            totals[ix] += 1
            title = re.sub(r"[\s‐‑–—-]+", " ", row["title"])
            for key, pattern in PATTERNS.items():
                if pattern.search(title):
                    counts[key][ix] += 1
                    if len(papers[key]) < 8:
                        papers[key].append(dict(row))
    return {"totals": totals, "counts": counts, "papers": papers}


_lock = Lock()
_cache = {}


def trends():
    with _lock:
        year = date.today().year
        if _cache.get("until", 0) > time.monotonic() and _cache["data"]["years"][-1] == year:
            return _cache["data"]
        result = {"years": list(range(year-4, year+1)), "asof": datetime.now(timezone.utc).isoformat(timespec="minutes")}
        for key in ("cn", "intl"):
            try:
                result[key] = _sample(key == "cn", year)
            except sqlite3.OperationalError:
                result[key] = None
        _cache.update(data=result, until=time.monotonic()+ (1800 if result["cn"] and result["intl"] else 30))
        return result


DEAL_TERMS = re.compile(r"并购|重组|收购|股权|融资|增资|剥离|回购|出售|上市|募资|授权|年报|营收|涨价|降价|版面费|定价|"
                        r"\b(?:acquir\w*|acquisition\w*|merger|divest\w*|buyout|buyback|ipo|equity|financing|stake|refinanc\w*|royalties|"
                        r"licen[cs]ing|price increase|earnings|revenue|open access agreement)\b", re.I)


def leads():
    """Candidate reports never become transactions by keyword match alone."""
    with get_db() as conn:
        rows = conn.execute("""SELECT id,title,event_date,source_title,source_url,verified
                               FROM intelligence_items WHERE source_type='RSS'
                               ORDER BY event_date DESC,id DESC LIMIT 600""").fetchall()
    seen, result = set(), []
    for row in rows:
        title = row["title"].strip()
        key = re.sub(r"[\W_]", "", title.casefold())
        if key in seen or not DEAL_TERMS.search(title) or re.search(r"\bBill Wiley\b", title, re.I):
            continue
        seen.add(key)
        result.append(dict(row))
        if len(result) == 30:
            break
    return result
