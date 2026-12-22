"""J-STAGE (Japan Science and Technology Agency) public Web API client, storage, classifier, and analytics.

Uses the open public J-STAGE Search API (`https://api.jstage.jst.go.jp/searchapi/do`) which requires
no user account, API key, or password. Credentials are never stored or transmitted.
"""

from __future__ import annotations

import asyncio
import csv
import html
import io
import json
import logging
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .db import FRONTIER_DB_PATH, get_frontier_db

logger = logging.getLogger(__name__)

JSTAGE_API_URL = "https://api.jstage.jst.go.jp/searchapi/do"
JSTAGE_ATOM_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "p": "http://prismstandard.org/namespaces/basic/2.0/",
    "os": "http://a9.com/-/spec/opensearch/1.1/",
}

JSTAGE_GROUP_LABELS: Dict[str, str] = {
    "publishing_core": "出版学核心",
    "copyright_law": "版权与法制",
    "lis_scholarly": "图情与学术信息",
    "media_comm": "传媒与新闻",
}

# Verified against live J-STAGE Web API (service=1 & service=3, 2026-12-22).
JSTAGE_JOURNALS: List[Dict[str, Any]] = [
    {
        "jstage_code": "jshuppan",
        "issn": "0385-3659",
        "eissn": "2434-1398",
        "name_en": "Journal of the Japan Society of Publishing Studies",
        "name_ja": "出版研究",
        "name_zh": "出版研究（日本出版学会）",
        "publisher": "The Japan Society of Publishing Studies",
        "group_code": "publishing_core",
        "range_from": 1970,
        "range_to": 2024,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jshuppan/",
        "note": "日本出版学会会刊，出版学理论、出版史、版权合同与数字出版核心专业刊",
    },
    {
        "jstage_code": "alaijapan",
        "issn": "2758-5182",
        "eissn": "",
        "name_en": "The International Literary and Artistic Association of Japan",
        "name_ja": "国際著作権法研究",
        "name_zh": "国际著作权法研究（ALAI 日本）",
        "publisher": "ALAI Japan",
        "group_code": "copyright_law",
        "range_from": 2023,
        "range_to": 2025,
        "browse_url": "https://www.jstage.jst.go.jp/browse/alaijapan/",
        "note": "国际文学艺术协会日本分会主办，聚焦著作权、出版授权与 AI 版权治理",
    },
    {
        "jstage_code": "jslis",
        "issn": "1344-8668",
        "eissn": "2432-4027",
        "name_en": "Journal of Japan Society of Library and Information Science",
        "name_ja": "日本図書館情報学会誌",
        "name_zh": "日本图书馆信息学会志",
        "publisher": "Japan Society of Library and Information Science",
        "group_code": "lis_scholarly",
        "range_from": 1999,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jslis/",
        "note": "日本图书馆信息学会核心期刊，涵盖电子书、学术交流与高校出版",
    },
    {
        "jstage_code": "jkg",
        "issn": "0913-3801",
        "eissn": "",
        "name_en": "The Journal of Information Science and Technology Association",
        "name_ja": "情報の科学と技術",
        "name_zh": "信息科学与技术（INFOSTA）",
        "publisher": "Information Science and Technology Association, Japan (INFOSTA)",
        "group_code": "lis_scholarly",
        "range_from": 1987,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jkg/",
        "note": "覆盖开放获取、学术出版、文献计量、同行评审与信息服务",
    },
    {
        "jstage_code": "johokanri",
        "issn": "0021-7298",
        "eissn": "1347-1597",
        "name_en": "Journal of Information Processing and Management",
        "name_ja": "情報管理",
        "name_zh": "情报管理（JST）",
        "publisher": "Japan Science and Technology Agency (JST)",
        "group_code": "lis_scholarly",
        "range_from": 1958,
        "range_to": 2018,
        "browse_url": "https://www.jstage.jst.go.jp/browse/johokanri/",
        "note": "JST 旗舰刊（归档至 2018 年），深耕开放科学、机构库、编辑与出版政策",
    },
    {
        "jstage_code": "jsik",
        "issn": "0917-1436",
        "eissn": "1881-7661",
        "name_en": "Joho Chishiki Gakkaishi",
        "name_ja": "情報知識学会誌",
        "name_zh": "信息知识学会志",
        "publisher": "Japan Society of Information and Knowledge",
        "group_code": "lis_scholarly",
        "range_from": 1991,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jsik/",
        "note": "知识组织、元数据标准、XML/语义出版与数字学术基础设施",
    },
    {
        "jstage_code": "jcul",
        "issn": "0386-0507",
        "eissn": "2186-103X",
        "name_en": "Journal of College and University Libraries",
        "name_ja": "大学図書館研究",
        "name_zh": "大学图书馆研究",
        "publisher": "Japanese Coordinating Committee for University Libraries",
        "group_code": "lis_scholarly",
        "range_from": 1972,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jcul/",
        "note": "聚焦大学图书馆采购、转换协议、APC、机构知识库与学术出版合作",
    },
    {
        "jstage_code": "jims",
        "issn": "1348-5857",
        "eissn": "1349-3302",
        "name_en": "Journal of Information and Media Studies",
        "name_ja": "情報メディア研究",
        "name_zh": "信息与传媒研究",
        "publisher": "Japan Society for Information and Media Studies",
        "group_code": "media_comm",
        "range_from": 2003,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jims/",
        "note": "日本信息与传媒研究学会刊，涉及媒介生态、阅读与数字内容传播",
    },
    {
        "jstage_code": "mscom",
        "issn": "1341-1306",
        "eissn": "2432-0838",
        "name_en": "Journal of Mass Communication Studies",
        "name_ja": "マス・コミュニケーション研究",
        "name_zh": "大众传播研究（归档至 2022）",
        "publisher": "Japan Association for Media, Journalism and Communication Studies",
        "group_code": "media_comm",
        "range_from": 1993,
        "range_to": 2022,
        "browse_url": "https://www.jstage.jst.go.jp/browse/mscom/",
        "note": "日本大众传播学会原会刊（2022 年起接续为《メディア研究》）",
    },
    {
        "jstage_code": "jamsmedia",
        "issn": "2758-1047",
        "eissn": "2758-3368",
        "name_en": "Japan Journal of Media, Journalism and Communication Studies",
        "name_ja": "メディア研究",
        "name_zh": "传媒研究（日本传媒新闻学会）",
        "publisher": "Japan Association for Media, Journalism and Communication Studies",
        "group_code": "media_comm",
        "range_from": 2022,
        "range_to": 2026,
        "browse_url": "https://www.jstage.jst.go.jp/browse/jamsmedia/",
        "note": "日本传媒新闻传播学会现行会刊，接续《マス・コミュニケーション研究》",
    },
]

_JSTAGE_PARATEXT_RE = re.compile(
    r"(?:^(?:目次|表紙|奥付|編集後記|協会だより|事務局だより|会告|お知らせ|投稿規定|執筆要領|正誤表|"
    r"table\s+of\s+contents|front\s+matter|back\s+matter|erratum|corrigendum|"
    r"editorial\s+note|notes\s+from\s+the\s+editor|instructions\s+for\s+authors|"
    r"infosta\s+news\s*/\s*editor'?s\s+note)\b|"
    r"(?:[／/]\s*)(?:編集後記|editor'?s\s+note|erratum|corrigendum)\s*$)",
    re.IGNORECASE,
)

_JSTAGE_PUB_RE = re.compile(
    r"(?:出版|編集|査読|レフェリー|オープンアクセス|ダイヤモンドOA|電子書籍|電子ジャーナル|電子出版|"
    r"学術雑誌|学術出版|学術情報|学術コミュニケーション|著作権|著作隣接権|版権|出版契約|ライセンス|"
    r"印刷|組版|製本|書店|取次|流通|読書|読者|書評|書誌|文献計量|計量書誌|引用|インパクトファクター|"
    r"プレプリント|機関リポジトリ|転換契約|APC|DOI|XML|JATS|メタデータ|撤回|不正|ハゲタカ|研究公正|"
    r"オープンサイエンス|翻訳権|雑誌|単行本|専門書|教科書|漫画|マンガ|コミック|文芸|文庫|新書|"
    r"\b(?:publish(?:ing|er|ers|ed)?|editorial|peer\s+review|open\s+access|diamond\s+oa|"
    r"e-?book|e-?journal|audiobook|scholarly\s+(?:publishing|communication)|academic\s+(?:publishing|journal)|"
    r"copyright|licensing|preprint|repository|retraction|predatory|research\s+integrity|plagiarism|"
    r"transformative\s+agreement|apc|bibliometric|scientometric|citation|impact\s+factor|"
    r"metadata|jats|xml|doi|bookstore|bookseller|printing|typesetting|monograph|textbook|translation\s+rights|"
    r"book\s+(?:market|trade|history|culture|industry))\b)",
    re.IGNORECASE,
)

_JSTAGE_DOMAIN_RULES: List[Tuple[str, str, re.Pattern[str]]] = [
    ("D01", "出版基础理论", re.compile(r"出版学|出版理論|学術コミュニケーション|知識流通|出版生態|bibliodivers|scholarly\s+communication|publishing\s+studies", re.I)),
    ("D02", "编辑与内容生产", re.compile(r"編集|査読|レフェリー|投稿|校閲|校正|peer\s+review|editorial|copyedit|manuscript", re.I)),
    ("D03", "出版物制作与复制", re.compile(r"印刷|組版|製本|XML|JATS|EPUB|DOI|メタデータ|metadata|printing|typesetting|production", re.I)),
    ("D04", "发行与市场营销", re.compile(r"書店|取次|流通|販売|市場|読書|読者|booksell|bookstore|book\s+market|book\s+trade|readership|reading", re.I)),
    ("D05", "出版经营与管理", re.compile(r"出版社|経営|価格|転換契約|APC|購読|雑誌運営|ビジネスモデル|publisher|pricing|business\s+model|transformative|journal\s+management|subscription", re.I)),
    ("D06", "出版史与出版文化", re.compile(r"出版史|書誌|印刷史|近世|近代|明治|大正|昭和|江戸|歴史|book\s+history|publishing\s+history|print\s+culture|early\s+modern", re.I)),
    ("D07", "出版法规与伦理", re.compile(r"著作権|著作隣接権|版権|契約|ライセンス|検閲|表現の自由|撤回|研究公正|不正|盗用|ハゲタカ|copyright|licens|retraction|integrity|plagiarism|predatory|ethics|censorship", re.I)),
    ("D08", "数字出版与融合出版", re.compile(r"デジタル|電子書籍|電子ジャーナル|電子出版|オープンアクセス|プレプリント|リポジトリ|AI|生成AI|LLM|プラットフォーム|digital|e-?book|open\s+access|preprint|repository|generative\s+ai|platform", re.I)),
    ("D09", "出版教育与人才培养", re.compile(r"出版教育|編集者養成|人材育成|カリキュラム|研修|publishing\s+education|editorial\s+training|curriculum", re.I)),
]

_JSTAGE_SYNC_LOCK = asyncio.Lock()
_LIVE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_LIVE_CACHE_TTL = 600.0

JSTAGE_RUNTIME_STATE: Dict[str, Any] = {
    "running": False,
    "current_journal": "",
    "journals_done": 0,
    "journals_total": len(JSTAGE_JOURNALS),
    "fetched_total": 0,
    "started_at": "",
    "finished_at": "",
    "last_error": "",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def get_jstage_runtime_status() -> Dict[str, Any]:
    return dict(JSTAGE_RUNTIME_STATE)


def init_jstage_schema_and_seed(conn: sqlite3.Connection) -> None:
    """Create J-STAGE tables inside frontier.db and idempotently seed the 10 verified Japanese journals."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS jstage_journals (
            jstage_code TEXT PRIMARY KEY,
            issn TEXT NOT NULL DEFAULT '',
            eissn TEXT NOT NULL DEFAULT '',
            name_en TEXT NOT NULL DEFAULT '',
            name_ja TEXT NOT NULL DEFAULT '',
            name_zh TEXT NOT NULL DEFAULT '',
            publisher TEXT NOT NULL DEFAULT '',
            group_code TEXT NOT NULL DEFAULT 'lis_scholarly',
            range_from INTEGER,
            range_to INTEGER,
            browse_url TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS jstage_works (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_key TEXT NOT NULL UNIQUE,
            jstage_code TEXT NOT NULL,
            title_ja TEXT NOT NULL DEFAULT '',
            title_en TEXT NOT NULL DEFAULT '',
            authors_ja TEXT NOT NULL DEFAULT '',
            authors_en TEXT NOT NULL DEFAULT '',
            journal_name_ja TEXT NOT NULL DEFAULT '',
            journal_name_en TEXT NOT NULL DEFAULT '',
            issn TEXT NOT NULL DEFAULT '',
            eissn TEXT NOT NULL DEFAULT '',
            volume TEXT NOT NULL DEFAULT '',
            number TEXT NOT NULL DEFAULT '',
            starting_page TEXT NOT NULL DEFAULT '',
            ending_page TEXT NOT NULL DEFAULT '',
            pub_year INTEGER,
            doi TEXT NOT NULL DEFAULT '',
            article_url_en TEXT NOT NULL DEFAULT '',
            article_url_ja TEXT NOT NULL DEFAULT '',
            group_code TEXT NOT NULL DEFAULT 'lis_scholarly',
            pub_relevant INTEGER NOT NULL DEFAULT 0,
            is_paratext INTEGER NOT NULL DEFAULT 0,
            domains_json TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL,
            FOREIGN KEY (jstage_code) REFERENCES jstage_journals(jstage_code) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_jstage_works_code_year
            ON jstage_works(jstage_code, pub_year);
        CREATE INDEX IF NOT EXISTS idx_jstage_works_year
            ON jstage_works(pub_year);
        CREATE INDEX IF NOT EXISTS idx_jstage_works_rel
            ON jstage_works(pub_relevant, is_paratext);
        """
    )
    now = _now()
    for j in JSTAGE_JOURNALS:
        conn.execute(
            """
            INSERT INTO jstage_journals
                (jstage_code, issn, eissn, name_en, name_ja, name_zh, publisher, group_code,
                 range_from, range_to, browse_url, note, enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(jstage_code) DO UPDATE SET
                issn = excluded.issn,
                eissn = excluded.eissn,
                name_en = excluded.name_en,
                name_ja = excluded.name_ja,
                name_zh = excluded.name_zh,
                publisher = excluded.publisher,
                group_code = excluded.group_code,
                range_from = excluded.range_from,
                range_to = excluded.range_to,
                browse_url = excluded.browse_url,
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (
                j["jstage_code"],
                j["issn"],
                j["eissn"],
                j["name_en"],
                j["name_ja"],
                j["name_zh"],
                j["publisher"],
                j["group_code"],
                j["range_from"],
                j["range_to"],
                j["browse_url"],
                j["note"],
                now,
            ),
        )


def classify_jstage_work(title_ja: str, title_en: str, group_code: str) -> Dict[str, Any]:
    """Classify a J-STAGE work for publishing relevance and D01-D09 domains."""
    t_ja = (title_ja or "").strip()
    t_en = (title_en or "").strip()
    combined = f"{t_ja}\n{t_en}".strip()
    if not combined:
        return {"pub_relevant": 0, "is_paratext": 1, "domains": []}
    is_para = int(bool(_JSTAGE_PARATEXT_RE.search(t_ja) or _JSTAGE_PARATEXT_RE.search(t_en)))
    if is_para:
        return {"pub_relevant": 0, "is_paratext": 1, "domains": []}
    domains = [code for code, _, pat in _JSTAGE_DOMAIN_RULES if pat.search(combined)]
    if group_code == "publishing_core":
        pub_rel = 1
    elif group_code == "copyright_law":
        pub_rel = 1
    else:
        pub_rel = int(bool(_JSTAGE_PUB_RE.search(combined)))
    return {"pub_relevant": pub_rel, "is_paratext": 0, "domains": domains}


def _clean_text(val: Optional[str]) -> str:
    cleaned = html.unescape(val or "")
    cleaned = re.sub(r"<br\s*/?>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</?(?:i|em|b|strong|sub|sup|u|small|italic)>", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned.strip())


def parse_jstage_atom_xml(xml_bytes: bytes) -> Dict[str, Any]:
    """Parse J-STAGE Search API Atom/OpenSearch XML safely into structured metadata."""
    if not xml_bytes or len(xml_bytes) > 15 * 1024 * 1024:
        raise ValueError("J-STAGE XML 响应为空或超出大小限制")
    head = xml_bytes[:4096].lower()
    if b"<!entity" in head or b"<!doctype" in head:
        raise ValueError("拒绝包含 DTD/ENTITY 声明的 XML 响应")
    root = ET.fromstring(xml_bytes)
    status_code = _clean_text(root.findtext("a:result/a:status", "", JSTAGE_ATOM_NS))
    message = _clean_text(root.findtext("a:result/a:message", "", JSTAGE_ATOM_NS))
    total_raw = _clean_text(root.findtext("os:totalResults", "0", JSTAGE_ATOM_NS))
    try:
        total = int(total_raw) if total_raw.isdigit() else 0
    except ValueError:
        total = 0

    items: List[Dict[str, Any]] = []
    for entry in root.findall("a:entry", JSTAGE_ATOM_NS):
        title_en = _clean_text(entry.findtext("a:article_title/a:en", "", JSTAGE_ATOM_NS))
        title_ja = _clean_text(entry.findtext("a:article_title/a:ja", "", JSTAGE_ATOM_NS))
        fallback_title = _clean_text(entry.findtext("a:title", "", JSTAGE_ATOM_NS))
        if not title_ja and not title_en:
            title_ja = fallback_title
        authors_en = [
            _clean_text(n.text)
            for n in entry.findall("a:author/a:en/a:name", JSTAGE_ATOM_NS)
            if _clean_text(n.text)
        ]
        authors_ja = [
            _clean_text(n.text)
            for n in entry.findall("a:author/a:ja/a:name", JSTAGE_ATOM_NS)
            if _clean_text(n.text)
        ]
        url_en = _clean_text(entry.findtext("a:article_link/a:en", "", JSTAGE_ATOM_NS))
        url_ja = _clean_text(entry.findtext("a:article_link/a:ja", "", JSTAGE_ATOM_NS))
        if not url_ja:
            link_el = entry.find("a:link", JSTAGE_ATOM_NS)
            url_ja = _clean_text(link_el.attrib.get("href") if link_el is not None else "")
        doi = _clean_text(entry.findtext("p:doi", "", JSTAGE_ATOM_NS))
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.I)
        yr_raw = _clean_text(entry.findtext("a:pubyear", "", JSTAGE_ATOM_NS))
        pub_year = int(yr_raw) if yr_raw.isdigit() else None
        cdjournal = _clean_text(entry.findtext("a:cdjournal", "", JSTAGE_ATOM_NS))
        entry_id = _clean_text(entry.findtext("a:id", "", JSTAGE_ATOM_NS))
        entry_key = f"doi:{doi.lower()}" if doi else (url_en or url_ja or entry_id)
        if not entry_key:
            continue
        items.append(
            {
                "entry_key": entry_key,
                "jstage_code": cdjournal,
                "title_ja": title_ja,
                "title_en": title_en,
                "authors_ja": "; ".join(authors_ja),
                "authors_en": "; ".join(authors_en),
                "journal_name_ja": _clean_text(entry.findtext("a:material_title/a:ja", "", JSTAGE_ATOM_NS)),
                "journal_name_en": _clean_text(entry.findtext("a:material_title/a:en", "", JSTAGE_ATOM_NS)),
                "issn": _clean_text(entry.findtext("p:issn", "", JSTAGE_ATOM_NS)),
                "eissn": _clean_text(entry.findtext("p:eIssn", "", JSTAGE_ATOM_NS)),
                "volume": _clean_text(entry.findtext("p:volume", "", JSTAGE_ATOM_NS)),
                "number": _clean_text(entry.findtext("p:number", "", JSTAGE_ATOM_NS)),
                "starting_page": _clean_text(entry.findtext("p:startingPage", "", JSTAGE_ATOM_NS)),
                "ending_page": _clean_text(entry.findtext("p:endingPage", "", JSTAGE_ATOM_NS)),
                "pub_year": pub_year,
                "doi": doi,
                "article_url_en": url_en,
                "article_url_ja": url_ja,
            }
        )
    return {"status": status_code, "message": message, "total": total, "items": items}


async def _fetch_jstage_window(
    client: httpx.AsyncClient,
    cdjournal: str,
    from_year: int,
    to_year: int,
    count_per_page: int = 1000,
) -> List[Dict[str, Any]]:
    """Fetch all entries in a year window, splitting recursively by year if WARN_002 (>1000 hits)."""
    params = {
        "service": "3",
        "cdjournal": cdjournal,
        "pubyearfrom": str(from_year),
        "pubyearto": str(to_year),
        "start": "1",
        "count": str(count_per_page),
    }
    resp = await client.get(JSTAGE_API_URL, params=params)
    resp.raise_for_status()
    parsed = parse_jstage_atom_xml(resp.content)
    total = int(parsed["total"] or 0)
    if (total > 1000 or parsed["status"] == "WARN_002") and from_year < to_year:
        mid = (from_year + to_year) // 2
        left = await _fetch_jstage_window(client, cdjournal, from_year, mid, count_per_page)
        await asyncio.sleep(0.25)
        right = await _fetch_jstage_window(client, cdjournal, mid + 1, to_year, count_per_page)
        return left + right
    items = list(parsed["items"])
    # Handle edge case where a single year exceeds count_per_page within 1000 cap
    if total > len(items) and len(items) > 0 and total <= 1000:
        start = len(items) + 1
        while start <= total and start <= 1000:
            await asyncio.sleep(0.2)
            p2 = {**params, "start": str(start), "count": str(min(count_per_page, total - start + 1))}
            r2 = await client.get(JSTAGE_API_URL, params=p2)
            r2.raise_for_status()
            parsed2 = parse_jstage_atom_xml(r2.content)
            if not parsed2["items"]:
                break
            items.extend(parsed2["items"])
            start += len(parsed2["items"])
    return items


async def sync_jstage_corpus(
    from_year: int = 2016,
    to_year: int = 2026,
    codes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Harvest verified Japanese J-STAGE journals into frontier.db (guarded, polite rate limit)."""
    if _JSTAGE_SYNC_LOCK.locked():
        return {"status": "already_running", "runtime": get_jstage_runtime_status()}

    lock_path = FRONTIER_DB_PATH.parent / "jstage_sync.lock"
    lock_fh = None
    async with _JSTAGE_SYNC_LOCK:
        try:
            lock_fh = open(lock_path, "w", encoding="utf-8")
            try:
                import fcntl

                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except ImportError:
                pass
            except BlockingIOError:
                return {"status": "already_running_other_process", "runtime": get_jstage_runtime_status()}

            with get_frontier_db() as conn:
                init_jstage_schema_and_seed(conn)
                if codes:
                    ph = ",".join("?" for _ in codes)
                    rows = conn.execute(
                        f"SELECT jstage_code, group_code FROM jstage_journals WHERE enabled = 1 AND jstage_code IN ({ph})",
                        tuple(codes),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT jstage_code, group_code FROM jstage_journals WHERE enabled = 1 ORDER BY jstage_code"
                    ).fetchall()
                targets = [(r[0], r[1]) for r in rows]

            JSTAGE_RUNTIME_STATE.update(
                {
                    "running": True,
                    "current_journal": "",
                    "journals_done": 0,
                    "journals_total": len(targets),
                    "fetched_total": 0,
                    "started_at": _now(),
                    "finished_at": "",
                    "last_error": "",
                }
            )

            summary: List[Dict[str, Any]] = []
            headers = {"User-Agent": "GlobalJournalIntelHub/2.13 (J-STAGE public Web API)"}
            async with httpx.AsyncClient(headers=headers, timeout=30.0) as client:
                for idx, (code, grp) in enumerate(targets, 1):
                    JSTAGE_RUNTIME_STATE["current_journal"] = code
                    try:
                        raw_items = await _fetch_jstage_window(client, code, from_year, to_year)
                        now = _now()
                        inserted = 0
                        with get_frontier_db() as conn:
                            for it in raw_items:
                                cls = classify_jstage_work(it["title_ja"], it["title_en"], grp)
                                conn.execute(
                                    """
                                    INSERT INTO jstage_works
                                        (entry_key, jstage_code, title_ja, title_en, authors_ja, authors_en,
                                         journal_name_ja, journal_name_en, issn, eissn, volume, number,
                                         starting_page, ending_page, pub_year, doi, article_url_en, article_url_ja,
                                         group_code, pub_relevant, is_paratext, domains_json, updated_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                    ON CONFLICT(entry_key) DO UPDATE SET
                                        title_ja = excluded.title_ja,
                                        title_en = excluded.title_en,
                                        authors_ja = excluded.authors_ja,
                                        authors_en = excluded.authors_en,
                                        journal_name_ja = excluded.journal_name_ja,
                                        journal_name_en = excluded.journal_name_en,
                                        issn = excluded.issn,
                                        eissn = excluded.eissn,
                                        volume = excluded.volume,
                                        number = excluded.number,
                                        starting_page = excluded.starting_page,
                                        ending_page = excluded.ending_page,
                                        pub_year = excluded.pub_year,
                                        doi = excluded.doi,
                                        article_url_en = excluded.article_url_en,
                                        article_url_ja = excluded.article_url_ja,
                                        group_code = excluded.group_code,
                                        pub_relevant = excluded.pub_relevant,
                                        is_paratext = excluded.is_paratext,
                                        domains_json = excluded.domains_json,
                                        updated_at = excluded.updated_at
                                    """,
                                    (
                                        it["entry_key"],
                                        code,
                                        it["title_ja"],
                                        it["title_en"],
                                        it["authors_ja"],
                                        it["authors_en"],
                                        it["journal_name_ja"],
                                        it["journal_name_en"],
                                        it["issn"],
                                        it["eissn"],
                                        it["volume"],
                                        it["number"],
                                        it["starting_page"],
                                        it["ending_page"],
                                        it["pub_year"],
                                        it["doi"],
                                        it["article_url_en"],
                                        it["article_url_ja"],
                                        grp,
                                        cls["pub_relevant"],
                                        cls["is_paratext"],
                                        json.dumps(cls["domains"], ensure_ascii=False),
                                        now,
                                    ),
                                )
                                inserted += 1
                        JSTAGE_RUNTIME_STATE["fetched_total"] += inserted
                        summary.append({"jstage_code": code, "fetched": inserted})
                    except Exception as exc:
                        msg = str(exc)[:400]
                        logger.warning("J-STAGE sync failed for %s: %s", code, msg)
                        JSTAGE_RUNTIME_STATE["last_error"] = f"{code}: {msg}"
                        summary.append({"jstage_code": code, "fetched": 0, "error": msg})
                    JSTAGE_RUNTIME_STATE["journals_done"] = idx
                    await asyncio.sleep(0.3)

            with get_frontier_db() as conn:
                total_stored = conn.execute("SELECT COUNT(*) FROM jstage_works").fetchone()[0]
            JSTAGE_RUNTIME_STATE.update(
                {"running": False, "current_journal": "", "finished_at": _now()}
            )
            return {
                "status": "done",
                "total_stored": total_stored,
                "journals": summary,
                "runtime": get_jstage_runtime_status(),
            }
        except Exception as exc:
            JSTAGE_RUNTIME_STATE.update(
                {"running": False, "last_error": str(exc)[:400], "finished_at": _now()}
            )
            raise
        finally:
            if lock_fh is not None:
                try:
                    import fcntl

                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
                except Exception:
                    pass
                try:
                    lock_fh.close()
                except Exception:
                    pass


def reclean_and_reclassify_jstage_works() -> int:
    """Idempotently unescape HTML entities/tags and refresh paratext/domain classification for stored rows."""
    updated = 0
    with get_frontier_db() as conn:
        rows = conn.execute(
            """
            SELECT id, title_ja, title_en, authors_ja, authors_en, journal_name_ja, journal_name_en,
                   group_code, pub_relevant, is_paratext, domains_json
            FROM jstage_works
            """
        ).fetchall()
        for r in rows:
            t_ja = _clean_text(r[1])
            t_en = _clean_text(r[2])
            a_ja = _clean_text(r[3])
            a_en = _clean_text(r[4])
            j_ja = _clean_text(r[5])
            j_en = _clean_text(r[6])
            cls = classify_jstage_work(t_ja, t_en, r[7])
            d_json = json.dumps(cls["domains"], ensure_ascii=False)
            if (
                t_ja != r[1]
                or t_en != r[2]
                or a_ja != r[3]
                or a_en != r[4]
                or j_ja != r[5]
                or j_en != r[6]
                or cls["pub_relevant"] != r[8]
                or cls["is_paratext"] != r[9]
                or d_json != r[10]
            ):
                conn.execute(
                    """
                    UPDATE jstage_works
                    SET title_ja = ?, title_en = ?, authors_ja = ?, authors_en = ?,
                        journal_name_ja = ?, journal_name_en = ?,
                        pub_relevant = ?, is_paratext = ?, domains_json = ?
                    WHERE id = ?
                    """,
                    (t_ja, t_en, a_ja, a_en, j_ja, j_en, cls["pub_relevant"], cls["is_paratext"], d_json, r[0]),
                )
                updated += 1
    return updated


async def search_jstage_live(
    q: str = "",
    cdjournal: str = "",
    from_year: Optional[int] = None,
    to_year: Optional[int] = None,
    page: int = 1,
    per_page: int = 20,
) -> Dict[str, Any]:
    """Live query against the official public J-STAGE Search API (`service=3`)."""
    q_clean = (q or "").strip()
    cd_clean = re.sub(r"[^A-Za-z0-9_-]", "", (cdjournal or "").strip())
    cur_page = max(1, int(page or 1))
    cnt = min(max(int(per_page or 20), 1), 50)
    start_idx = (cur_page - 1) * cnt + 1
    if start_idx > 1000:
        start_idx = 1000 - cnt + 1
        cur_page = max(1, (start_idx - 1) // cnt + 1)

    cache_key = f"jstage_live|{q_clean.lower()}|{cd_clean}|{from_year}|{to_year}|{cur_page}|{cnt}"
    now_ts = time.time()
    cached = _LIVE_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < _LIVE_CACHE_TTL:
        return cached[1]

    params: Dict[str, str] = {"service": "3", "start": str(start_idx), "count": str(cnt)}
    if q_clean:
        params["text"] = q_clean
    if cd_clean:
        params["cdjournal"] = cd_clean
    if from_year:
        params["pubyearfrom"] = str(int(from_year))
    if to_year:
        params["pubyearto"] = str(int(to_year))
    if not q_clean and not cd_clean:
        params["text"] = "publishing"

    headers = {"User-Agent": "GlobalJournalIntelHub/2.13 (J-STAGE public Web API)"}
    async with httpx.AsyncClient(headers=headers, timeout=20.0) as client:
        resp = await client.get(JSTAGE_API_URL, params=params)
        resp.raise_for_status()
    parsed = parse_jstage_atom_xml(resp.content)
    total = int(parsed["total"] or 0)
    capped_total = min(total, 1000)
    max_pages = max(1, (capped_total + cnt - 1) // cnt) if capped_total else 1
    payload = {
        "total": total,
        "capped_at_1000": total > 1000 or parsed["status"] == "WARN_002",
        "page": cur_page,
        "per_page": cnt,
        "max_pages": max_pages,
        "items": parsed["items"],
    }
    if len(_LIVE_CACHE) > 200:
        oldest = sorted(_LIVE_CACHE.items(), key=lambda kv: kv[1][0])[:50]
        for k, _ in oldest:
            _LIVE_CACHE.pop(k, None)
    _LIVE_CACHE[cache_key] = (now_ts, payload)
    return payload


def _jstage_where(
    from_year: int = 2016,
    to_year: int = 2026,
    group_code: str = "",
    jstage_code: str = "",
    pub_only: bool = False,
    q: str = "",
) -> Tuple[str, List[Any]]:
    clauses = ["w.pub_year BETWEEN ? AND ?", "w.is_paratext = 0"]
    params: List[Any] = [int(from_year), int(to_year)]
    if group_code and group_code in JSTAGE_GROUP_LABELS:
        clauses.append("w.group_code = ?")
        params.append(group_code)
    if jstage_code:
        clauses.append("w.jstage_code = ?")
        params.append(jstage_code.strip())
    if pub_only:
        clauses.append("w.pub_relevant = 1")
    q_clean = (q or "").strip()
    if q_clean:
        like = f"%{q_clean}%"
        clauses.append(
            "(w.title_ja LIKE ? OR w.title_en LIKE ? OR w.authors_ja LIKE ? OR w.authors_en LIKE ? "
            "OR w.journal_name_ja LIKE ? OR w.journal_name_en LIKE ? OR w.doi LIKE ?)"
        )
        params.extend([like] * 7)
    return " AND ".join(clauses), params


def get_jstage_overview(
    from_year: int = 2016,
    to_year: int = 2026,
    group_code: str = "",
    jstage_code: str = "",
    pub_only: bool = False,
    q: str = "",
    page: int = 1,
    per_page: int = 25,
) -> Dict[str, Any]:
    """Return J-STAGE KPIs, annual/journal/domain distributions, journal catalog, and paginated works."""
    where, params = _jstage_where(from_year, to_year, group_code, jstage_code, pub_only, q)
    cur_page = max(1, int(page or 1))
    pp = min(max(int(per_page or 25), 1), 25000)

    with get_frontier_db() as conn:
        init_jstage_schema_and_seed(conn)
        totals_row = conn.execute(
            f"""
            SELECT COUNT(*) AS works,
                   SUM(CASE WHEN w.pub_relevant = 1 THEN 1 ELSE 0 END) AS pub_relevant_works,
                   SUM(CASE WHEN w.doi != '' THEN 1 ELSE 0 END) AS doi_works,
                   SUM(CASE WHEN w.title_ja != '' AND w.title_en != '' THEN 1 ELSE 0 END) AS bilingual_works,
                   COUNT(DISTINCT w.jstage_code) AS active_journals
            FROM jstage_works w
            WHERE {where}
            """,
            params,
        ).fetchone()
        raw_total = conn.execute("SELECT COUNT(*) FROM jstage_works").fetchone()[0]
        annual_rows = conn.execute(
            f"""
            SELECT w.pub_year AS year,
                   SUM(CASE WHEN w.group_code = 'publishing_core' THEN 1 ELSE 0 END) AS publishing_core,
                   SUM(CASE WHEN w.group_code = 'copyright_law' THEN 1 ELSE 0 END) AS copyright_law,
                   SUM(CASE WHEN w.group_code = 'lis_scholarly' THEN 1 ELSE 0 END) AS lis_scholarly,
                   SUM(CASE WHEN w.group_code = 'media_comm' THEN 1 ELSE 0 END) AS media_comm,
                   COUNT(*) AS total
            FROM jstage_works w
            WHERE {where}
            GROUP BY w.pub_year
            ORDER BY w.pub_year
            """,
            params,
        ).fetchall()
        journal_counts = {
            r[0]: (int(r[1]), int(r[2] or 0))
            for r in conn.execute(
                f"""
                SELECT w.jstage_code, COUNT(*), SUM(CASE WHEN w.pub_relevant = 1 THEN 1 ELSE 0 END)
                FROM jstage_works w
                WHERE {where}
                GROUP BY w.jstage_code
                """,
                params,
            ).fetchall()
        }
        journals_raw = [
            dict(r)
            for r in conn.execute("SELECT * FROM jstage_journals WHERE enabled = 1 ORDER BY group_code, jstage_code").fetchall()
        ]
        domain_rows = conn.execute(
            f"SELECT w.domains_json FROM jstage_works w WHERE {where} AND w.domains_json != '[]'",
            params,
        ).fetchall()
        items = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT w.*
                FROM jstage_works w
                WHERE {where}
                ORDER BY w.pub_year DESC, w.pub_relevant DESC, w.id ASC
                LIMIT ? OFFSET ?
                """,
                params + [pp, (cur_page - 1) * pp],
            ).fetchall()
        ]

    domain_counts: Dict[str, int] = {}
    for (dj,) in domain_rows:
        try:
            for code in json.loads(dj or "[]"):
                domain_counts[code] = domain_counts.get(code, 0) + 1
        except Exception:
            pass
    domains = [
        {"code": code, "name": name, "works": domain_counts.get(code, 0)}
        for code, name, _ in _JSTAGE_DOMAIN_RULES
    ]
    domains.sort(key=lambda x: x["works"], reverse=True)

    group_order = {"publishing_core": 0, "copyright_law": 1, "lis_scholarly": 2, "media_comm": 3}
    journals_out = []
    for j in journals_raw:
        cnt, rel_cnt = journal_counts.get(j["jstage_code"], (0, 0))
        journals_out.append(
            {
                **j,
                "group_label": JSTAGE_GROUP_LABELS.get(j["group_code"], j["group_code"]),
                "works": cnt,
                "pub_relevant_works": rel_cnt,
            }
        )
    journals_out.sort(key=lambda x: (group_order.get(x["group_code"], 9), -x["works"], x["jstage_code"]))

    for it in items:
        try:
            it["domains"] = json.loads(it.pop("domains_json", "[]") or "[]")
        except Exception:
            it["domains"] = []
        it["group_label"] = JSTAGE_GROUP_LABELS.get(it["group_code"], it["group_code"])

    total_matched = int(totals_row["works"] or 0) if totals_row else 0
    return {
        "totals": {
            "works": total_matched,
            "raw_stored": int(raw_total or 0),
            "pub_relevant_works": int(totals_row["pub_relevant_works"] or 0) if totals_row else 0,
            "doi_works": int(totals_row["doi_works"] or 0) if totals_row else 0,
            "bilingual_works": int(totals_row["bilingual_works"] or 0) if totals_row else 0,
            "active_journals": int(totals_row["active_journals"] or 0) if totals_row else 0,
            "configured_journals": len(journals_out),
        },
        "group_labels": JSTAGE_GROUP_LABELS,
        "annual": [dict(r) for r in annual_rows],
        "domains": domains,
        "journals": journals_out,
        "page": cur_page,
        "per_page": pp,
        "total": total_matched,
        "items": items,
        "sync_status": get_jstage_runtime_status(),
    }


def build_jstage_csv(
    from_year: int = 2016,
    to_year: int = 2026,
    group_code: str = "",
    jstage_code: str = "",
    pub_only: bool = False,
    q: str = "",
) -> bytes:
    data = get_jstage_overview(
        from_year=from_year,
        to_year=to_year,
        group_code=group_code,
        jstage_code=jstage_code,
        pub_only=pub_only,
        q=q,
        page=1,
        per_page=25000,
    )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["jstage_code", "group", "pub_relevant", "title_ja", "title_en", "authors_ja", "authors_en", "journal_name_ja", "journal_name_en", "issn", "eissn", "pub_year", "volume", "number", "pages", "doi", "article_url_en", "article_url_ja", "domains"])
    for it in data["items"]:
        pages = f"{it['starting_page']}-{it['ending_page']}" if it["starting_page"] and it["ending_page"] else it["starting_page"]
        w.writerow([
            it["jstage_code"],
            it["group_label"],
            it["pub_relevant"],
            it["title_ja"],
            it["title_en"],
            it["authors_ja"],
            it["authors_en"],
            it["journal_name_ja"],
            it["journal_name_en"],
            it["issn"],
            it["eissn"],
            it["pub_year"] or "",
            it["volume"],
            it["number"],
            pages,
            it["doi"],
            it["article_url_en"],
            it["article_url_ja"],
            "; ".join(it["domains"]),
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _bib_esc(val: str) -> str:
    return (val or "").replace("{", "\\{").replace("}", "\\}").replace("\n", " ").strip()


def build_jstage_bibtex(
    from_year: int = 2016,
    to_year: int = 2026,
    group_code: str = "",
    jstage_code: str = "",
    pub_only: bool = False,
    q: str = "",
) -> bytes:
    data = get_jstage_overview(
        from_year=from_year,
        to_year=to_year,
        group_code=group_code,
        jstage_code=jstage_code,
        pub_only=pub_only,
        q=q,
        page=1,
        per_page=25000,
    )
    entries: List[str] = []
    for it in data["items"]:
        title = it["title_en"] or it["title_ja"]
        auths = (it["authors_en"] or it["authors_ja"] or "Unknown").replace("; ", " and ")
        journal = it["journal_name_en"] or it["journal_name_ja"]
        pages = f"{it['starting_page']}--{it['ending_page']}" if it["starting_page"] and it["ending_page"] else it["starting_page"]
        lines = [
            f"@article{{jstage_{it['jstage_code']}_{it['id']},",
            f"  author = {{{_bib_esc(auths)}}},",
            f"  title = {{{{{_bib_esc(title)}}}}},",
            f"  journal = {{{_bib_esc(journal)}}},",
            f"  year = {{{it['pub_year'] or ''}}},",
        ]
        if it["volume"]:
            lines.append(f"  volume = {{{_bib_esc(it['volume'])}}},")
        if it["number"]:
            lines.append(f"  number = {{{_bib_esc(it['number'])}}},")
        if pages:
            lines.append(f"  pages = {{{_bib_esc(pages)}}},")
        if it["doi"]:
            lines.append(f"  doi = {{{_bib_esc(it['doi'])}}},")
        url = it["article_url_en"] or it["article_url_ja"]
        if url:
            lines.append(f"  url = {{{_bib_esc(url)}}},")
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries).encode("utf-8")
