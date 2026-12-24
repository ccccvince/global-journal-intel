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
    "ownership": ("并购与市场集中", r"并购|兼并|收购|市场集中|垄断|\b(?:mergers?|acquisitions?|consolidation|market concentration|monopol\w*|oligopol\w*)\b"),
    "price": ("开放获取与定价", r"论文处理费|文章处理费|版面费|读写协议|转换协议|出版费|开放获取.{0,10}(?:成本|收费|费用|定价)|\b(?:apcs?|article processing (?:charges?|fees?)|publication fees?|transformative agreements?|journal pric\w*|read and publish)\b"),
    "rights": ("AI 与内容授权", r"^(?=.*(?:人工智能|大模型|生成式|语料|\b(?:ai|genai|artificial intelligence|large language models?)\b))(?=.*(?:授权|版权|许可|著作权|训练数据|copyright|licen[cs]|training data|rights retention))"),
    "platform": ("平台与中介", r"平台化|平台经济|平台治理|出版平台|学术平台|数字中介|互操作|基础设施|\b(?:platformi[sz]ation|publishing platforms?|interoperability|infrastructure|intermediar\w*|switching costs?)\b"),
    "governance": ("质量与激励", r"撤稿|学术不端|论文工厂|科研诚信|学术诚信|出版伦理|发表压力|\b(?:retract\w*|paper mills?|research integrity|publication ethics|publish or perish)\b"),
}
PATTERNS = {key: re.compile(v[1], re.I) for key, v in TOPICS.items()}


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
    kind: Literal["收购", "融资", "授权收入", "内部整合", "费用协议", "解约费", "投资", "经营结果"]
    status: Literal["已完成", "已终止", "已披露", "拟议"]
    currency: Literal["USD", "EUR", "GBP", "CNY", "JPY", "HKD", ""] = ""
    amount: float | None = Field(default=None, gt=0, le=1e10)
    basis: Literal["交易对价", "现金净额", "拟议价格", "授信额度", "收入", "解约费", "未披露", "不适用"]
    detail: str = Field(min_length=4, max_length=1200)
    topic: str
    question: str = Field(min_length=4, max_length=280)
    source: str = Field(min_length=2, max_length=170)
    url: HttpUrl
    steps: list[Step] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def consistent(self):
        if self.topic not in TOPICS:
            raise ValueError("请选择研究议题")
        has_value = self.amount is not None
        if has_value != bool(self.currency) or has_value != (self.basis not in {"未披露", "不适用"}):
            raise ValueError("请同时核对金额、币种与计量口径，未知金额应当留空")
        if self.basis in {"交易对价", "现金净额"} and (self.status != "已完成" or self.kind not in {"收购", "投资"}):
            raise ValueError("仅已完成的收购或投资可计入对价或现金净额")
        if self.kind == "收购" and self.status == "已完成" and self.basis not in {"交易对价", "现金净额", "未披露"}:
            raise ValueError("已完成收购请注明对价、现金净额或未披露")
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


DEAL_TERMS = re.compile(r"并购|重组|收购|股权|融资|出售|授权|年报|营收|涨价|降价|版面费|定价|"
                        r"\b(?:acquir\w*|acquisition\w*|merger|divest\w*|buyout|refinanc\w*|royalties|"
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
