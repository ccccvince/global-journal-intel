"""Automated legal dual-source sync for Chinese Domestic Publishing Studies Workspace (CN-L1~CN-L4).

Sources (100% public, no login, no CAPTCHA bypass):
1. OpenAlex official public REST API (`https://api.openalex.org/works`) across 43 verified CN-L1~CN-L4 journals.
2. Official open-access Chinese journal publisher archives (Magtech `showOldVolumn.do` & Founder `issue_browser.aspx`)
   across 12 verified open journals covering live 2016-2026 issues with Chinese keywords, abstracts, institutions & funds.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin

import httpx

from ..frontier.sync import _get_openalex_api_key
from ..sync_locks import try_exclusive_file_lock
from .citations import parse_magtech_references
from .config import CN_JOURNALS, CN_PUB_ANCHOR_RE
from .db import CN_FRONTIER_DB_PATH, get_cn_frontier_db
from .importer import (
    _dedup_key,
    _parse_year,
    _split_authors,
    _split_keywords,
    normalize_journal_name,
    persist_cn_records,
    sanitize_keywords,
)

OPENALEX_BASE = "https://api.openalex.org"
OA_WORK_SELECT = (
    "id,doi,title,display_name,publication_year,publication_date,type,authorships,"
    "abstract_inverted_index,cited_by_count,primary_location,keywords"
)

_CN_SYNC_LOCK = asyncio.Lock()

CN_RUNTIME_SYNC_STATE: Dict[str, Any] = {
    "running": False,
    "mode": "idle",
    "phase": "idle",
    "status": "IDLE",
    "current_journal": "",
    "journals_done": 0,
    "journals_total": 0,
    "openalex_fetched": 0,
    "oa_fetched": 0,
    "inserted": 0,
    "updated": 0,
    "skipped": 0,
    "errors": [],
    "started_at": "",
    "finished_at": "",
    "last_error": "",
}


def get_cn_sync_status() -> Dict[str, Any]:
    out = dict(CN_RUNTIME_SYNC_STATE)
    out["errors"] = list(CN_RUNTIME_SYNC_STATE.get("errors") or [])[:20]
    return out


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _oa_headers() -> Dict[str, str]:
    mailto = (os.getenv("OPENALEX_MAILTO") or "global-journal-intel@qikanpublishing.bond").strip()
    return {
        "User-Agent": f"GlobalJournalIntelHub/2.4 (mailto:{mailto})",
        "Accept": "application/json",
    }


def _portal_headers() -> Dict[str, str]:
    return {
        "User-Agent": "Mozilla/5.0 (compatible; GlobalJournalIntelHub/2.4; +https://qikanpublishing.bond)",
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
    }


# Common English -> Chinese university/academy names returned by OpenAlex for Chinese journals
EN_TO_CN_INSTITUTION_MAP: Dict[str, str] = {
    "wuhan university": "武汉大学",
    "nanjing university": "南京大学",
    "peking university": "北京大学",
    "tsinghua university": "清华大学",
    "renmin university of china": "中国人民大学",
    "fudan university": "复旦大学",
    "communication university of china": "中国传媒大学",
    "chinese academy of sciences": "中国科学院",
    "university of chinese academy of sciences": "中国科学院大学",
    "chinese academy of social sciences": "中国社会科学院",
    "university of chinese academy of social sciences": "中国社会科学院大学",
    "sun yat-sen university": "中山大学",
    "zhejiang university": "浙江大学",
    "sichuan university": "四川大学",
    "shanghai jiao tong university": "上海交通大学",
    "beijing normal university": "北京师范大学",
    "east china normal university": "华东师范大学",
    "huazhong university of science and technology": "华中科技大学",
    "central china normal university": "华中师范大学",
    "nankai university": "南开大学",
    "shandong university": "山东大学",
    "jilin university": "吉林大学",
    "xiamen university": "厦门大学",
    "xi'an jiaotong university": "西安交通大学",
    "central south university": "中南大学",
    "hunan university": "湖南大学",
    "hunan normal university": "湖南师范大学",
    "nanjing normal university": "南京师范大学",
    "nanjing agricultural university": "南京农业大学",
    "nanjing university of science and technology": "南京理工大学",
    "southeast university": "东南大学",
    "hohai university": "河海大学",
    "soochow university": "苏州大学",
    "south china normal university": "华南师范大学",
    "south china university of technology": "华南理工大学",
    "jinan university": "暨南大学",
    "shenzhen university": "深圳大学",
    "zhengzhou university": "郑州大学",
    "henan university": "河南大学",
    "anhui university": "安徽大学",
    "university of science and technology of china": "中国科学技术大学",
    "chongqing university": "重庆大学",
    "southwest university": "西南大学",
    "lanzhou university": "兰州大学",
    "northwest university": "西北大学",
    "shaanxi normal university": "陕西师范大学",
    "shanxi university": "山西大学",
    "hebei university": "河北大学",
    "hubei university": "湖北大学",
    "heilongjiang university": "黑龙江大学",
    "harbin institute of technology": "哈尔滨工业大学",
    "dalian university of technology": "大连理工大学",
    "northeastern university": "东北大学",
    "liaoning university": "辽宁大学",
    "shanghai university": "上海大学",
    "tongji university": "同济大学",
    "beijing institute of graphic communication": "北京印刷学院",
    "national library of china": "国家图书馆",
    "institute of scientific and technical information of china": "中国科学技术信息研究所",
    "national science library": "中国科学院文献情报中心",
    "chinese academy of press and publication": "中国新闻出版研究院",
    "tsinghua university press": "清华大学出版社",
    "science press": "科学出版社",
    "higher education press": "高等教育出版社",
    "guangxi normal university": "广西师范大学",
    "yunnan university": "云南大学",
    "fujian normal university": "福建师范大学",
    "jiangxi normal university": "江西师范大学",
    "nanchang university": "南昌大学",
    "xiangtan university": "湘潭大学",
    "tianjin normal university": "天津师范大学",
    "capital normal university": "首都师范大学",
    "beijing foreign studies university": "北京外国语大学",
    "guangdong university of foreign studies": "广东外语外贸大学",
    "university of electronic science and technology of china": "电子科技大学",
    "ocean university of china": "中国海洋大学",
    "zhejiang normal university": "浙江师范大学",
    "zhejiang university of media and communications": "浙江传媒学院",
    "shanghai publishing and printing college": "上海出版印刷高等专科学校",
    "university of hong kong": "香港大学",
    "chinese university of hong kong": "香港中文大学",
    "city university of hong kong": "香港城市大学",
    "university of macau": "澳门大学",
}

_GENERIC_EN_KW_STOP = {
    "china", "chinese", "research", "study", "analysis", "development", "model",
    "system", "content", "form", "strategy", "path", "practice", "theory",
    "application", "issue", "problem", "context", "perspective", "era", "new era",
    "construction", "reform", "innovation", "transformation", "service", "services",
    "management", "evaluation", "quality", "process", "mechanism", "framework",
    "future research directions", "case study", "empirical analysis",
}


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    s = re.sub(r"<script[^>]*>.*?</script>", " ", raw, flags=re.I | re.S)
    s = re.sub(r"<style[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"#br#", " ", s, flags=re.I)
    s = s.replace("\ue551", " ").replace("\u3000", " ").replace("\xa0", " ").replace("\x04", " ")
    return re.sub(r"\s+", " ", s).strip()


def _is_blocked_or_captcha(resp: httpx.Response) -> bool:
    if resp.status_code != 200:
        return True
    url_low = str(resp.url).lower()
    if any(k in url_low for k in ("captcha", "verify", "waf", "block", "login", "quit.aspx", "weihu.htm")):
        return True
    text_head = (resp.text or "")[:2500].lower()
    if any(k in text_head for k in ("human-captcha", "tianai-captcha", "recaptcha", "turnstile", "hcaptcha", "403 forbidden", "<title>安全验证</title>")):
        return True
    return False


def _reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pairs: List[Tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions or []:
            pairs.append((pos, word))
    pairs.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pairs).strip()


def _extract_cn_inst_from_raw(raw_aff: str) -> str:
    s = (raw_aff or "").strip()
    if not s:
        return ""
    if re.search(r"[\u4e00-\u9fa5]", s):
        m = re.search(
            r"([\u4e00-\u9fa5]{2,26}(?:大学|学院|研究院|研究所|科学院|出版社|出版集团|出版传媒|图书馆|编辑部|杂志社|报社|学会|协会|书局|中心))",
            s,
        )
        if m:
            return m.group(1)
    low = s.lower()
    for en, zh in EN_TO_CN_INSTITUTION_MAP.items():
        if en in low:
            return zh
    return ""


def map_openalex_work_to_cn_record(item: Dict[str, Any], journal_name: str) -> Optional[Dict[str, Any]]:
    """Convert an OpenAlex work JSON object into a normalized cn_frontier record."""
    title = _clean_html_text(item.get("display_name") or item.get("title") or "")
    if not title or len(title) < 2:
        return None
    pub_year = int(item.get("publication_year") or 0)
    pub_date = str(item.get("publication_date") or str(pub_year or ""))[:24]

    authors: List[str] = []
    seen_a: Set[str] = set()
    institutions: List[str] = []
    seen_i: Set[str] = set()

    for auth in item.get("authorships") or []:
        aname = (auth.get("raw_author_name") or (auth.get("author") or {}).get("display_name") or "").strip()
        if aname and len(aname) <= 40 and aname not in seen_a:
            seen_a.add(aname)
            authors.append(aname)
        # Prefer Chinese raw affiliation strings; fallback to mapped English institution name
        matched_raw = False
        for raw_aff in auth.get("raw_affiliation_strings") or []:
            cn_inst = _extract_cn_inst_from_raw(raw_aff)
            if cn_inst and cn_inst not in seen_i:
                seen_i.add(cn_inst)
                institutions.append(cn_inst)
                matched_raw = True
        if not matched_raw:
            for inst in auth.get("institutions") or []:
                dn = (inst.get("display_name") or "").strip()
                if not dn:
                    continue
                mapped = EN_TO_CN_INSTITUTION_MAP.get(dn.lower()) or _extract_cn_inst_from_raw(dn) or dn
                if mapped and mapped not in seen_i:
                    seen_i.add(mapped)
                    institutions.append(mapped)

    keywords: List[str] = []
    seen_k: Set[str] = set()
    for kw in item.get("keywords") or []:
        kname = (kw.get("display_name") or "").strip()
        if not kname:
            continue
        if kname.lower() in _GENERIC_EN_KW_STOP:
            continue
        if 2 <= len(kname) <= 36 and kname not in seen_k:
            seen_k.add(kname)
            keywords.append(kname)

    abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
    doi = (item.get("doi") or "").replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
    pl = item.get("primary_location") or {}
    landing_url = (pl.get("landing_page_url") or item.get("id") or "").strip()

    return {
        "title": title,
        "journal_name": journal_name,
        "pub_year": pub_year,
        "pub_date": pub_date,
        "authors": authors[:20],
        "institutions": institutions[:10],
        "keywords": keywords[:12],
        "abstract": abstract[:3000],
        "fund_raw": "",
        "citations": int(item.get("cited_by_count") or 0),
        "downloads": 0,
        "doi": doi[:120],
        "cnki_url": landing_url[:300],
    }


# ---------------------------------------------------------------------------
# Official Open-Access Publisher Portal Parsers (Magtech + Founder/Renhe)
# ---------------------------------------------------------------------------

def parse_magtech_index(html_text: str, base_url: str, from_year: int, to_year: int) -> List[Tuple[int, str]]:
    """Parse Magtech showOldVolumn.do into deduplicated (year, issue_url) sorted newest-first."""
    issues: List[Tuple[int, str]] = []
    seen: Set[str] = set()

    # Pattern A: direct year-encoded issue URLs (/CN/Y2025/V47/I12 or /CN/Y2026/V10/I7-8)
    for m in re.finditer(r'href=["\']([^"\']*/CN/Y(\d{4})/V\d+/I[\w-]+)["\']', html_text, re.I):
        href, yr_s = m.group(1), m.group(2)
        yr = int(yr_s)
        if from_year <= yr <= to_year:
            full = urljoin(base_url, href)
            if full not in seen:
                seen.add(full)
                issues.append((yr, full))

    if issues:
        issues.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return issues

    # Pattern B: table rows <tr><th>2025 Vol.44</th><td><a href="../volumn/volumn_4637.shtml">...
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html_text, re.I | re.S):
        ym = re.search(r"\b(19[89]\d|20[0-3]\d)\b", _clean_html_text(row))
        if not ym:
            continue
        yr = int(ym.group(1))
        if not (from_year <= yr <= to_year):
            continue
        for href in re.findall(r'href=["\']([^"\']*volumn_\d+\.shtml)["\']', row, re.I):
            full = urljoin(base_url, href)
            if full not in seen:
                seen.add(full)
                issues.append((yr, full))

    # Fallback: linear scan tracking last seen year before volumn_XXX.shtml
    if not issues:
        cur_year = 0
        for tok in re.finditer(r'(?:(19[89]\d|20[0-3]\d)\s*(?:年|Vol\.))|href=["\']([^"\']*volumn_\d+\.shtml)["\']', html_text, re.I):
            if tok.group(1):
                cur_year = int(tok.group(1))
            elif tok.group(2) and from_year <= cur_year <= to_year:
                full = urljoin(base_url, tok.group(2))
                if full not in seen:
                    seen.add(full)
                    issues.append((cur_year, full))

    issues.sort(key=lambda x: x[0], reverse=True)
    return issues


def _split_cn_authors(raw: str) -> List[str]:
    """Split author string, including space-separated Chinese names like '王凯山 曾雷霄' without breaking English names."""
    s = (raw or "").replace("　", ";").strip()
    if not s:
        return []
    # If there are no standard delimiters and all tokens are 2-4 CJK chars separated by spaces, split on space
    if not re.search(r"[;；,，、\n]", s) and re.search(r"[\u4e00-\u9fa5]\s+[\u4e00-\u9fa5]", s):
        toks = [t.strip() for t in re.split(r"\s+", s) if t.strip()]
        if toks and all(re.fullmatch(r"[\u4e00-\u9fa5·]{2,5}", t) for t in toks):
            s = ";".join(toks)
    return _split_authors(s)


def parse_magtech_issue(html_text: str, issue_url: str, journal_name: str, fallback_year: int) -> List[Dict[str, Any]]:
    """Parse a Magtech issue TOC page into article stubs with article_url."""
    articles: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()

    # Match article links (/CN/Y2026/V45/I9/6, /CN/10.xxxx/..., or ../abstract/abstract123.shtml)
    link_re = re.compile(
        r'<a[^>]+href=["\']([^"\']*(?:/CN/Y\d{4}/V\d+/I[\w-]+/\d+|/CN/10\.\d{4,}/[^"\']+|(?:\.\./|/CN/)?abstract/abstract\d+\.shtml))["\'][^>]*>(.*?)</a>',
        re.I | re.S,
    )
    matches = list(link_re.finditer(html_text))
    for idx, m in enumerate(matches):
        href = m.group(1).strip()
        title = _clean_html_text(m.group(2))
        if len(title) < 4 or title in ("摘要", "HTML", "PDF", "全文", "查看摘要", "Abstract"):
            continue
        full_url = urljoin(issue_url, href)
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        # Look between this match and the next match for author line & year
        end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else min(len(html_text), m.end() + 1000)
        seg = html_text[m.end() : min(end_pos, m.end() + 1000)]
        authors: List[str] = []
        # Magtech commonly renders authors in <span style="color:#666;"> or <div class="zuozhe"> or <dd class="zuozhe">
        am = re.search(
            r'<(?:span|div|dd|p|td)[^>]*(?:class=["\'][^"\']*(?:zuozhe|author|J_author)[^"\']*["\']|style=["\'][^"\']*color\s*:\s*#666[^"\']*["\'])[^>]*>(.*?)</(?:span|div|dd|p|td)>',
            seg,
            re.I | re.S,
        )
        if am:
            authors = _split_cn_authors(_clean_html_text(am.group(1)))

        ym = re.search(r"/Y(20[0-2]\d)/", full_url) or re.search(r"\b(20(?:0\d|1\d|2[0-6]))\b", seg)
        cand_yr = int(ym.group(1)) if ym else fallback_year
        yr = cand_yr if 1980 <= cand_yr <= 2026 else fallback_year

        articles.append(
            {
                "title": title,
                "journal_name": journal_name,
                "pub_year": yr,
                "pub_date": str(yr or ""),
                "authors": authors,
                "institutions": [],
                "keywords": [],
                "abstract": "",
                "fund_raw": "",
                "citations": 0,
                "downloads": 0,
                "doi": "",
                "cnki_url": full_url,
                "_detail_url": full_url,
            }
        )
    return articles


def _extract_meta_tags(html_text: str) -> List[Tuple[str, str, str]]:
    """Return list of (name_lower, lang_lower, content) from HTML <meta> tags (quote-aware for nested HTML)."""
    out: List[Tuple[str, str, str]] = []
    for tag in re.findall(r'<meta\b(?:\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*)*/?>', html_text, re.I | re.S):
        nm = re.search(r'\bname\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag, re.I)
        cm = re.search(r'\bcontent\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag, re.I | re.S)
        if not (nm and cm):
            continue
        name = (nm.group(1) or nm.group(2) or "").strip().lower()
        content = html.unescape((cm.group(1) or cm.group(2) or "").strip())
        lm = re.search(r'\b(?:xml:)?lang\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag, re.I)
        lang = (lm.group(1) or lm.group(2) or "").strip().lower() if lm else ""
        if name and content:
            out.append((name, lang, content))
    return out


def _extract_fund_from_text(text: str) -> str:
    """Extract Chinese funding project description if present (preserves multi-grant chains without over-truncating)."""
    for pat in (
        r"(?:基金项目|基金资助|项目来源|资助项目)\s*[:：]\s*([^\n]{4,300})",
        r"((?:国家社会科学基金|国家社科基金|国家自然科学基金|教育部人文社会科学研究)[^\n。]{2,200})",
    ):
        m = re.search(pat, text)
        if m:
            val = m.group(1)
            val = re.split(r"(?:\s{2,}(?:中图分类号|作者简介|收稿日期|修回日期|网络首发|参考文献|References|引用本文)|\[\s*1\s*\])", val)[0]
            val = val.strip(" .。;；,，")
            if len(val) >= 4 and "参考文献" not in val:
                return val[:300]
    return ""


def _extract_magtech_v4_json_list(html_text: str, field_name: str) -> List[str]:
    """Extract string array from Magtech v4 embedded JSON (escaped or raw) safely using JSONDecoder."""
    decoder = json.JSONDecoder()
    for m in re.finditer(rf'(?:&quot;|"){re.escape(field_name)}(?:&quot;|")\s*:\s*\[', html_text):
        arr_start = m.end() - 1
        snippet = html_text[arr_start : arr_start + 12000]
        # Handle both HTML-escaped JSON (&quot;...&quot;) and raw inline JSON ("...")
        candidate = html.unescape(snippet) if "&quot;" in snippet[:200] else snippet
        try:
            vals, _ = decoder.raw_decode(candidate)
            if isinstance(vals, list):
                cleaned = []
                for x in vals:
                    txt = _clean_html_text(str(x))
                    if txt and txt not in cleaned:
                        cleaned.append(txt)
                if cleaned:
                    return cleaned
        except Exception:
            continue
    return []


def _extract_magtech_v4_json_string(html_text: str, field_name: str) -> str:
    """Extract string field from Magtech v4 embedded JSON (escaped or raw) safely using JSONDecoder."""
    decoder = json.JSONDecoder()
    for m in re.finditer(rf'(?:&quot;|"){re.escape(field_name)}(?:&quot;|")\s*:\s*(?:&quot;|")', html_text):
        str_start = m.end() - (6 if html_text[m.end() - 6 : m.end()] == "&quot;" else 1)
        snippet = html_text[str_start : str_start + 12000]
        candidate = html.unescape(snippet) if snippet.startswith("&quot;") else snippet
        try:
            val, _ = decoder.raw_decode(candidate)
            if isinstance(val, str):
                cleaned = _clean_html_text(val)
                if cleaned:
                    return cleaned
        except Exception:
            continue
    return ""


def _clean_cn_affil_entry(raw: str) -> List[str]:
    """Clean numbered Chinese affiliation lines like '（1.北京大学信息管理系 北京 100871；2.华中师范大学信息管理学院武汉430079）'."""
    s = _clean_html_text(raw).strip("（）()[]【】 ")
    if not s:
        return []
    parts = re.split(r"[;；\n]+|(?=\d+[\.、])", s)
    out: List[str] = []
    for part in parts:
        p = re.sub(r"^\d+[\.、\s]+", "", part.strip()).strip("（）() ,，;；.")
        # Strip city + 6-digit postcode attached directly after an institution suffix (keeping the suffix intact!)
        p = re.sub(r"(大学|学院|研究院|研究所|科学院|图书馆|出版社|出版集团|编辑部|杂志社|中心|系|室)[,，\s]*[\u4e00-\u9fa5]{2,5}\s*\d{6}.*$", r"\1", p).strip(" ,，;；.")
        # Also strip separated postal code / trailing city
        p = re.sub(r"[,，\s]+\d{6}.*$", "", p).strip(" ,，;；.")
        p = re.sub(r"[,，\s]+[\u4e00-\u9fa5]{2,5}$", "", p).strip(" ,，;；.")
        if p and len(p) >= 2 and re.search(r"[\u4e00-\u9fa5]", p):
            out.append(p)
    return out


def parse_magtech_article(html_text: str, stub: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich a Magtech article stub using <meta> tags (incl. dc.description), Magtech v4 JSON, and body HTML."""
    rec = dict(stub)
    metas = _extract_meta_tags(html_text)

    title_cn = ""
    authors_cn: List[str] = []
    kws_cn: List[str] = []
    pub_date = ""
    doi = ""
    meta_desc_cn = ""

    for name, lang, content in metas:
        if not content:
            continue
        if name == "citation_title" and (lang in ("cn", "zh", "") or not title_cn):
            if lang in ("cn", "zh") or not title_cn:
                title_cn = content
        elif name == "dc.title" and not title_cn:
            title_cn = content
        elif name in ("citation_authors", "citation_author", "dc.contributor", "authors") and lang in ("cn", "zh", ""):
            if re.search(r"[\u4e00-\u9fa5]", content) or not authors_cn:
                for a in _split_cn_authors(content):
                    if a not in authors_cn:
                        authors_cn.append(a)
        elif name in ("dc.keywords", "dc.subject") and lang in ("cn", "zh", ""):
            if re.search(r"[\u4e00-\u9fa5]", content):
                kws_cn.extend(_split_keywords(content))
        elif name == "keywords" and not kws_cn and re.search(r"[\u4e00-\u9fa5]", content):
            kws_cn.extend(_split_keywords(content))
        elif name in ("dc.description", "citation_abstract", "description") and re.search(r"[\u4e00-\u9fa5]", content):
            cleaned_d = _clean_html_text(content)
            if len(cleaned_d) > len(meta_desc_cn) and len(cleaned_d) >= 25:
                meta_desc_cn = cleaned_d[:3000]
        elif name in ("citation_date", "dc.date") and not pub_date:
            pub_date = content[:24]
        elif name in ("citation_doi", "dc.identifier", "doi") and "10." in content and not doi:
            doi = re.sub(r"^doi:\s*", "", content.strip(), flags=re.I)

    body = html_text.split("</head>", 1)[-1] if "</head>" in html_text.lower() else html_text

    # Keywords fallback from Magtech v4 JSON or body searchKeyword links
    if not kws_cn:
        for k in _extract_magtech_v4_json_list(html_text, "keywordList_cn"):
            if re.search(r"[\u4e00-\u9fa5]", k) and k not in kws_cn:
                kws_cn.append(k)
    if not kws_cn:
        body_kws = re.findall(r"searchKeyword\([^,]+,\s*['\"]([^'\"]{2,32})['\"]\)", body)
        for k in body_kws:
            k_clean = _clean_html_text(k)
            if k_clean and re.search(r"[\u4e00-\u9fa5]", k_clean) and k_clean not in kws_cn:
                kws_cn.append(k_clean)
    if not kws_cn:
        km = re.search(r"(?:关键词|关键字)\s*[：:]\s*(.*?)</(?:td|p|div|li)>", body, re.I | re.S)
        if km:
            kws_cn.extend(_split_keywords(_clean_html_text(km.group(1))))

    # Chinese abstract extraction (prefer body full text; fall back to dc.description / zhaiyao_cn!)
    abstract = ""
    for pat in (
        r"<strong[^>]*>\s*摘要[：:]?\s*</strong>(.*?)</(?:p|div|td)>",
        r"<b[^>]*>\s*摘要\s*[:：]?\s*</b>(.*?)(?:<span[^>]*class=[\"'][^\"']*J_zhaiyao_en|<div|</td)",
        r'class=["\'][^"\']*\b(?:J_zhaiyao|abstract_cn|zhaiyao)\b[^"\']*["\'][^>]*>(.*?)(?:<span[^>]*class=["\'][^"\']*J_zhaiyao_en|</span>\s*<|</(?:td|div)>)',
    ):
        am = re.search(pat, body, re.I | re.S)
        if am:
            cand = _clean_html_text(am.group(1))
            cand = re.sub(r"^摘要\s*[：:]\s*", "", cand)
            if len(cand) >= 20 and re.search(r"[\u4e00-\u9fa5]", cand):
                abstract = cand[:3000]
                break
    if len(meta_desc_cn) > len(abstract):
        abstract = meta_desc_cn
    if len(abstract) < 40:
        v4_abs = _extract_magtech_v4_json_string(html_text, "zhaiyao_cn")
        if len(v4_abs) > len(abstract) and re.search(r"[\u4e00-\u9fa5]", v4_abs):
            abstract = v4_abs[:3000]

    # Institutions extraction (Magtech v4 affList_cn JSON -> J_author_dizhi -> 作者简介)
    insts: List[str] = []
    seen_i: Set[str] = set()
    for raw_aff in _extract_magtech_v4_json_list(html_text, "affList_cn"):
        for part in _clean_cn_affil_entry(raw_aff):
            if part not in seen_i:
                seen_i.add(part)
                insts.append(part)
    if not insts:
        for m in re.finditer(
            r'class=["\'][^"\']*(?:J_author_dizhi|author_dizhi|address|affil)[^"\']*["\'][^>]*>(.*?)</(?:span|div|td|li|p)>',
            body,
            re.I | re.S,
        ):
            for part in _clean_cn_affil_entry(m.group(1)):
                if part not in seen_i:
                    seen_i.add(part)
                    insts.append(part)
    if not insts:
        bm = re.search(r"作者简介[：:]?\s*</[^>]+>(.*?)</(?:li|p|div|td)>", body, re.I | re.S)
        if not bm:
            bm = re.search(r"作者简介[：:]\s*(.*?)</(?:li|p|div|td)>", body, re.I | re.S)
        if bm:
            bio_txt = _clean_html_text(bm.group(1))
            for im in re.finditer(
                r"([\u4e00-\u9fa5]{2,24}(?:大学|学院|研究院|研究所|科学院|出版社|出版集团|图书馆|编辑部|杂志社|报社|学会))",
                bio_txt,
            ):
                val = im.group(1)
                if val not in seen_i:
                    seen_i.add(val)
                    insts.append(val)

    # Fund extraction:
    # 1) Magtech v4 fundList_cn JSON
    # 2) Wuhan Univ / Magtech bootstrap block: 基金资助:</code><div class="pull-left">...</div>
    # 3) Classic Magtech J_content table cell: <td class="J_content"><STRONG>基金资助:</STRONG>...</td>
    # 4) Fallback plain-text regex (stripping actual bibliography sections, NOT header nav tabs named 参考文献!)
    fund_raw = ""
    v4_funds = _extract_magtech_v4_json_list(html_text, "fundList_cn")
    if v4_funds:
        fund_raw = "; ".join(f.lstrip("*＊ ").strip() for f in v4_funds if len(f.strip()) >= 4)[:300]
    if not fund_raw:
        pl_m = re.search(
            r'(?:基金资助|基金项目)\s*[:：]\s*(?:</(?:code|span|strong|b)>)?\s*<div[^>]*class=["\'][^"\']*pull-left[^"\']*["\'][^>]*>(.*?)</div>',
            body,
            re.I | re.S,
        )
        if pl_m:
            cand = _clean_html_text(pl_m.group(1)).lstrip("*＊ ").strip(" .。;；,，")
            if len(cand) >= 4:
                fund_raw = cand[:300]
    if not fund_raw:
        jc_m = re.search(
            r'<(?:td|p|li)[^>]*>\s*(?:<(?:strong|b|span)[^>]*>\s*)?(?:基金资助|基金项目|资助项目)\s*[:：]?\s*(?:</(?:strong|b|span)>\s*)?(?:[:：]\s*)?((?:(?!</?(?:table|tr|tbody|thead)\b).){4,1200}?)</(?:td|p|li)>',
            body,
            re.I | re.S,
        )
        if jc_m:
            cand = _clean_html_text(jc_m.group(1)).lstrip("*＊:： ").strip(" .。;；,，")
            if len(cand) >= 4 and not re.fullmatch(r"(?:无|暂无|无基金)", cand) and "length>0" not in cand and "custom_fund" not in cand:
                fund_raw = cand[:300]
    if not fund_raw:
        body_no_ref = re.sub(
            r'<div[^>]+(?:id|class)=["\'][^"\']*(?:refer|cankaowenxian|bib)[^"\']*["\'][^>]*>.*?</div>',
            " ",
            body,
            flags=re.I | re.S,
        )
        fund_raw = _extract_fund_from_text(_clean_html_text(body_no_ref))

    if title_cn:
        rec["title"] = title_cn
    if authors_cn:
        rec["authors"] = authors_cn[:20]
    if kws_cn:
        rec["keywords"] = sanitize_keywords(kws_cn)[:15]
    if abstract:
        rec["abstract"] = abstract
    if insts:
        rec["institutions"] = insts[:10]
    rec["fund_raw"] = fund_raw or ""
    rec["fund_checked"] = True
    if pub_date:
        rec["pub_date"] = pub_date
        yr = _parse_year(pub_date)
        if yr:
            rec["pub_year"] = yr
    if doi:
        rec["doi"] = doi[:120]
    refs = parse_magtech_references(html_text)
    if refs:
        rec["references"] = refs
    return rec


def parse_founder_index(html_text: str, base_url: str, from_year: int, to_year: int) -> List[Tuple[int, str]]:
    """Parse Founder/Renhe issue_browser.aspx into deduplicated (year, issue_list_url)."""
    issues: List[Tuple[int, str]] = []
    seen: Set[str] = set()
    for m in re.finditer(r'href=["\']([^"\']*issue_list\.aspx\?[^"\']*year_id=(\d{4})[^"\']*)["\']', html_text, re.I):
        href, yr = html.unescape(m.group(1)), int(m.group(2))
        if from_year <= yr <= to_year:
            full = urljoin(base_url, href)
            if full not in seen:
                seen.add(full)
                issues.append((yr, full))
    issues.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return issues


def parse_founder_issue(html_text: str, issue_url: str, journal_name: str, fallback_year: int) -> List[Dict[str, Any]]:
    """Parse Founder/Renhe issue_list.aspx into article stubs (including PDF download counts when shown)."""
    articles: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()

    link_re = re.compile(
        r'<a[^>]+href=["\']?([^"\'\s>]*view_abstract\.aspx\?[^"\'\s>]+)["\']?[^>]*>(.*?)</a>',
        re.I | re.S,
    )
    matches = list(link_re.finditer(html_text))
    for idx, m in enumerate(matches):
        href = html.unescape(m.group(1).strip())
        title = _clean_html_text(m.group(2))
        # Skip the secondary "[摘要(1537)]" link pointing to the same file_no
        if len(title) < 4 or title.startswith("摘要") or title.startswith("Abstract"):
            continue
        full_url = urljoin(issue_url, href)
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        # Advance past secondary "摘要" link pointing to the same article so we capture its PDF download count
        next_pos = min(len(html_text), m.end() + 1400)
        for nxt in matches[idx + 1 :]:
            ntitle = _clean_html_text(nxt.group(2))
            if len(ntitle) >= 4 and not ntitle.startswith("摘要") and not ntitle.startswith("Abstract"):
                next_pos = min(next_pos, nxt.start())
                break
        seg = html_text[m.end() : next_pos]
        # Founder TOC typically puts authors in the next <tr><td>...</td><td>AUTHORS</td></tr>
        authors: List[str] = []
        td_hits = re.findall(r"<td[^>]*>(.*?)</td>", seg, re.I | re.S)
        for td in td_hits[:4]:
            txt = _clean_html_text(td)
            if txt and not re.search(r"20\d{2}|PDF|摘要|下载|HTML|^\d+$", txt) and 2 <= len(txt) <= 80:
                authors = _split_cn_authors(txt)
                break

        downloads = 0
        dlm = re.search(
            r"下载\s*PDF\s*(?:</[^>]+>)?\s*(?:\([^)]*K\))?\s*\((\d+)\)|PDF\s*(?:</[^>]+>)?\s*\([^)]*\)\s*\((\d+)\)",
            seg,
            re.I,
        )
        if dlm:
            downloads = int(dlm.group(1) or dlm.group(2) or 0)

        articles.append(
            {
                "title": title,
                "journal_name": journal_name,
                "pub_year": fallback_year,
                "pub_date": str(fallback_year or ""),
                "authors": authors,
                "institutions": [],
                "keywords": [],
                "abstract": "",
                "fund_raw": "",
                "citations": 0,
                "downloads": downloads,
                "doi": "",
                "cnki_url": full_url,
                "_detail_url": full_url,
            }
        )
    return articles


def parse_founder_article(html_text: str, stub: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich a Founder/Renhe view_abstract.aspx article stub with title, authors, institutions, keywords, abstract, fund & DOI."""
    rec = dict(stub)
    metas = _extract_meta_tags(html_text)

    def _span(sid: str) -> str:
        m = re.search(rf'<span[^>]+id=["\']{sid}["\'][^>]*>(.*?)</span>', html_text, re.I | re.S)
        return _clean_html_text(m.group(1)) if m else ""

    title = _span("FileTitle")
    if title:
        rec["title"] = title

    kw_m = re.search(r'<span[^>]+id=["\']KeyWord["\'][^>]*>(.*?)</span>', html_text, re.I | re.S)
    if kw_m:
        raw_kw = re.sub(r"<[^>]+>", " ", kw_m.group(1))
        raw_kw = re.sub(r"(?:&nbsp;|\xa0|\u3000|\s){2,}", ";", raw_kw)
        raw_kw = _clean_html_text(raw_kw)
        # If Founder rendered single-space separated Chinese keywords without punctuation, split on space
        if raw_kw and not re.search(r"[;；,，、/]", raw_kw) and re.search(r"[\u4e00-\u9fa5]\s+[\u4e00-\u9fa5]", raw_kw):
            raw_kw = re.sub(r"\s+", ";", raw_kw)
        kws = sanitize_keywords(_split_keywords(raw_kw))
        if kws:
            rec["keywords"] = kws[:15]

    abstract = _span("Abstract")
    if abstract and len(abstract) >= 12:
        rec["abstract"] = abstract[:3000]

    fund_raw = _span("FundProject")
    if fund_raw and len(fund_raw) >= 4:
        rec["fund_raw"] = fund_raw.lstrip("*＊ ").strip()[:300]
    else:
        rec["fund_raw"] = ""
    rec["fund_checked"] = True

    # Parse <span id="Author"><table><tr><td>Author</td><td>Institution</td></tr>...
    auth_m = re.search(r'<span[^>]+id=["\']Author["\'][^>]*>(.*?)</span>', html_text, re.I | re.S)
    if auth_m:
        authors: List[str] = []
        insts: List[str] = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", auth_m.group(1), re.I | re.S):
            tds = [_clean_html_text(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.I | re.S)]
            if len(tds) >= 2 and tds[0] not in ("作者", "Author", ""):
                if tds[0] not in authors:
                    authors.append(tds[0])
                inst_clean = re.sub(r"[,，]\s*\d{6}.*$", "", tds[1]).strip(" ,，;；")
                if inst_clean and inst_clean not in ("单位", "Institution") and inst_clean not in insts:
                    insts.append(inst_clean)
        if authors:
            rec["authors"] = authors[:20]
        if insts:
            rec["institutions"] = insts[:10]

    for name, _, content in metas:
        if not content:
            continue
        if name in ("dc.identifier", "citation_doi") and "10." in content and not rec.get("doi"):
            rec["doi"] = content.strip()[:120]
        elif name in ("citation_date", "dc.date") and len(content) >= 4:
            # Convert YYYYMMDD -> YYYY-MM-DD
            if re.fullmatch(r"\d{8}", content):
                rec["pub_date"] = f"{content[:4]}-{content[4:6]}-{content[6:8]}"
            else:
                rec["pub_date"] = content[:24]
            yr = _parse_year(content)
            if yr:
                rec["pub_year"] = yr
        elif name == "citation_author" and not rec.get("authors"):
            rec["authors"] = _split_authors(content)

    return rec


def parse_ajcass_index(html_text: str, base_url: str, from_year: int, to_year: int) -> List[Tuple[int, str]]:
    """Parse CASS AJCASS homepage/archive into deduplicated (year, GetIssueContentList URL) sorted newest-first."""
    issues: List[Tuple[int, str]] = []
    seen: Set[str] = set()
    for m in re.finditer(r'href=["\']([^"\']*GetIssueContentList\?[^"\']*year=(\d{4})[^"\']*issue=(\d+)[^"\']*)["\']', html_text, re.I):
        href, yr_s, iss_s = html.unescape(m.group(1)), m.group(2), m.group(3)
        yr = int(yr_s)
        if from_year <= yr <= to_year:
            full = urljoin(base_url, href)
            if full not in seen:
                seen.add(full)
                issues.append((yr, full))
    issues.sort(key=lambda x: (x[0], int(re.search(r"issue=(\d+)", x[1]).group(1)) if re.search(r"issue=(\d+)", x[1]) else 0), reverse=True)
    return issues


def parse_ajcass_issue(html_text: str, issue_url: str, journal_name: str, fallback_year: int) -> List[Dict[str, Any]]:
    """Parse CASS AJCASS GetIssueContentList page into article stubs."""
    articles: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()
    iss_m = re.search(r"issue=(\d+)", issue_url, re.I)
    issue_no = iss_m.group(1) if iss_m else ""

    for blk in re.findall(r'<div[^>]+class=["\'][^"\']*\barticle\b[^"\']*["\'][^>]*>(.*?)</div>', html_text, re.I | re.S):
        lm = re.search(r'<a[^>]+href=["\']([^"\']*/Magazine/Show\?id=\d+[^"\']*)["\'][^>]*>(.*?)</a>', blk, re.I | re.S)
        if not lm:
            continue
        href = html.unescape(lm.group(1).strip())
        # Strip inline author <span class="hod ..."> embedded inside AJCASS title anchor
        title_html = re.sub(r'<span[^>]*class=["\'][^"\']*hod[^"\']*["\'][^>]*>.*?</span>', " ", lm.group(2), flags=re.I | re.S)
        title = _clean_html_text(title_html)
        if len(title) < 4 or title in ("[摘要]", "摘要"):
            continue
        full_url = urljoin(issue_url, href)
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        txt = _clean_html_text(blk)
        ym = re.search(r"\b(20(?:0\d|1\d|2[0-6]))\b", txt)
        yr = int(ym.group(1)) if ym else fallback_year
        pm = re.search(r"Vol\.\s*\d+\s*:\s*([0-9\-]+)", txt, re.I)
        pages = pm.group(1) if pm else ""
        dm = re.search(r"\[PDF[^\]]*\]\s*\((\d+)\)", txt, re.I)
        downloads = int(dm.group(1)) if dm else 0
        pdate = f"{yr}-{issue_no.zfill(2)}" if (yr and issue_no.isdigit()) else str(yr or "")

        articles.append(
            {
                "title": title,
                "journal_name": journal_name,
                "pub_year": yr,
                "pub_date": pdate,
                "issue": issue_no[:24],
                "pages": pages[:32],
                "authors": [],
                "institutions": [],
                "keywords": [],
                "abstract": "",
                "fund_raw": "",
                "citations": 0,
                "downloads": downloads,
                "doi": "",
                "cnki_url": full_url,
                "_detail_url": full_url,
            }
        )
    return articles


def parse_ajcass_article(html_text: str, stub: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich a CASS AJCASS article stub from /Magazine/Show?id=... detail table."""
    rec = dict(stub)
    rows = re.findall(r"<tr[^>]*>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>", html_text, re.I | re.S)
    for k_raw, v_raw in rows:
        k = _clean_html_text(k_raw).rstrip("：: ")
        v = _clean_html_text(v_raw)
        if not v:
            continue
        if k == "摘要" and len(v) >= 15:
            rec["abstract"] = v[:3000]
        elif k == "作者":
            clean_a = re.sub(r"[\d\*＊]+", " ", v)
            auths = _split_cn_authors(clean_a)
            if auths:
                rec["authors"] = auths[:20]
        elif k in ("作者单位", "单位"):
            insts = _clean_cn_affil_entry(v)
            if insts:
                rec["institutions"] = insts[:10]
        elif k in ("关键词", "关键字"):
            raw_parts = re.split(r"[;；,，/、\s]+", v)
            kws = sanitize_keywords(raw_parts)
            if kws:
                rec["keywords"] = kws[:15]
        elif k.upper() == "DOI" and "10." in v:
            rec["doi"] = re.sub(r"^doi:\s*", "", v.strip(), flags=re.I)[:120]
        elif "年.(期)" in k:
            ym = re.search(r"(20(?:0\d|1\d|2[0-6]))\.\((\d+)\):([0-9\-]+)", v)
            if ym:
                rec["pub_year"] = int(ym.group(1))
                rec["issue"] = ym.group(2)
                rec["pages"] = ym.group(3)[:32]
                rec["pub_date"] = f"{ym.group(1)}-{ym.group(2).zfill(2)}"
    if not rec.get("fund_raw"):
        fund = _extract_fund_from_text(_clean_html_text(html_text))
        if fund:
            rec["fund_raw"] = fund
    return rec


# ---------------------------------------------------------------------------
# Async Network Fetchers
# ---------------------------------------------------------------------------

class _OpenAlexBudgetExhausted(Exception):
    """Raised when OpenAlex returns 429 daily budget exhaustion so we fail fast instead of looping 43 sources."""


async def _resolve_openalex_source_id(client: httpx.AsyncClient, journal_name: str, issn: str = "") -> str:
    """Resolve OpenAlex source ID by exact Chinese display name or ISSN for newly added journals."""
    api_key = _get_openalex_api_key()
    params: Dict[str, Any] = {"search": journal_name, "per-page": "5"}
    if api_key:
        params["api_key"] = api_key
    try:
        r = await client.get(f"{OPENALEX_BASE}/sources", params=params, timeout=12.0)
        if r.status_code == 429 and "budget" in (r.text or "").lower():
            raise _OpenAlexBudgetExhausted(r.text[:160])
        if r.status_code != 200:
            return ""
        best_sid = ""
        best_wc = -1
        for s in r.json().get("results") or []:
            dn = (s.get("display_name") or "").strip()
            s_issns = set(s.get("issn") or [])
            if s.get("issn_l"):
                s_issns.add(s["issn_l"])
            exact_name = dn == journal_name or dn.startswith(journal_name + "（") or dn.startswith(journal_name + "(")
            exact_issn = bool(issn and issn in s_issns)
            if exact_name or exact_issn:
                wc = int(s.get("works_count") or 0)
                if wc > best_wc:
                    best_wc = wc
                    best_sid = (s.get("id") or "").rstrip("/").split("/")[-1]
        return best_sid
    except _OpenAlexBudgetExhausted:
        raise
    except Exception:
        return ""


async def _fetch_openalex_one_source(
    client: httpx.AsyncClient,
    journal: Dict[str, Any],
    from_year: int,
    to_year: int,
    max_works: int,
) -> List[Dict[str, Any]]:
    """Fetch OpenAlex works fairly per journal (preventing high-volume journals from starving peers in shared batches)."""
    jname = journal["name"]
    sid = (journal.get("openalex_source_id") or "").strip()
    if not sid:
        sid = await _resolve_openalex_source_id(client, jname, journal.get("issn") or "")
        if not sid:
            return []
    api_key = _get_openalex_api_key()
    use_cursor = bool(api_key)

    records: List[Dict[str, Any]] = []
    cursor: Optional[str] = "*"
    page = 1

    while len(records) < max_works:
        params: Dict[str, Any] = {
            "filter": f"primary_location.source.id:{sid},publication_year:{from_year}-{to_year}",
            "per-page": "200",
            "select": OA_WORK_SELECT,
            "sort": "publication_year:desc",
        }
        if api_key:
            params["api_key"] = api_key
        if use_cursor:
            if not cursor:
                break
            params["cursor"] = cursor
        else:
            if page > 10:
                break
            params["page"] = str(page)

        resp = None
        for attempt in range(3):
            try:
                resp = await client.get(f"{OPENALEX_BASE}/works", params=params)
                if resp.status_code == 200:
                    break
                if resp.status_code == 429:
                    body_low = (resp.text or "").lower()
                    if "insufficient budget" in body_low or "daily budget" in body_low:
                        raise _OpenAlexBudgetExhausted(resp.text[:200])
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                if resp.status_code in (500, 502, 503, 504):
                    await asyncio.sleep(1.0 * (attempt + 1))
                    continue
                return records
            except _OpenAlexBudgetExhausted:
                raise
            except Exception:
                await asyncio.sleep(0.6 * (attempt + 1))

        if resp is None or resp.status_code != 200:
            break
        data = resp.json()
        results = data.get("results") or []
        if not results:
            break
        for item in results:
            rec = map_openalex_work_to_cn_record(item, jname)
            if rec:
                records.append(rec)
                if len(records) >= max_works:
                    break
        if len(results) < 200:
            break
        if use_cursor:
            cursor = (data.get("meta") or {}).get("next_cursor")
        else:
            page += 1
        await asyncio.sleep(0.06)
    return records


def _get_already_enriched_keys(journal_name: str) -> Set[str]:
    """Return dedup_keys already having Chinese abstract + keywords + institution so incremental sync skips refetching."""
    with get_cn_frontier_db() as conn:
        rows = conn.execute(
            """
            SELECT dedup_key FROM cn_works
            WHERE journal_name = ?
              AND length(abstract) >= 20
              AND keywords_json != '[]'
              AND first_institution != ''
            """,
            (normalize_journal_name(journal_name),),
        ).fetchall()
    return {r[0] for r in rows}


async def _fetch_oa_portal_journal(
    client: httpx.AsyncClient,
    journal: Dict[str, Any],
    oa_from_year: int,
    to_year: int,
    max_issues: int,
    detail_limit: int,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    cms = journal.get("oa_cms") or ""
    archive_url = journal.get("oa_archive_url") or ""
    if not cms or not archive_url:
        return [], None

    jname = journal["name"]
    layer = journal["layer"]
    is_cross = layer in ("cn_l3_lis", "cn_l4_comm")

    try:
        idx_resp = await client.get(archive_url)
        if _is_blocked_or_captcha(idx_resp):
            return [], f"{jname}: 官网返回状态 {idx_resp.status_code} 或受访问限制，已跳过"
    except Exception as exc:
        return [], f"{jname}: 官网访问超时/失败 ({type(exc).__name__})"

    base_url = str(idx_resp.url)
    if cms == "magtech":
        issue_pairs = parse_magtech_index(idx_resp.text, base_url, oa_from_year, to_year)
    elif cms == "ajcass":
        issue_pairs = parse_ajcass_index(idx_resp.text, base_url, oa_from_year, to_year)
    else:
        issue_pairs = parse_founder_index(idx_resp.text, base_url, oa_from_year, to_year)

    if not issue_pairs:
        return [], f"{jname}: 未从过刊页识别到 {oa_from_year}-{to_year} 期次链接"

    issue_pairs = issue_pairs[:max_issues]
    sem = asyncio.Semaphore(8)
    deadline = time.monotonic() + 35.0
    fail_streak = 0

    async def _get_issue(yr: int, iurl: str) -> List[Dict[str, Any]]:
        nonlocal fail_streak
        if time.monotonic() > deadline or fail_streak >= 6:
            return []
        async with sem:
            if time.monotonic() > deadline or fail_streak >= 6:
                return []
            try:
                r = await client.get(iurl, timeout=8.0)
                if _is_blocked_or_captcha(r):
                    fail_streak += 1
                    return []
                fail_streak = 0
                if cms == "magtech":
                    return parse_magtech_issue(r.text, str(r.url), jname, yr)
                if cms == "ajcass":
                    return parse_ajcass_issue(r.text, str(r.url), jname, yr)
                return parse_founder_issue(r.text, str(r.url), jname, yr)
            except Exception:
                fail_streak += 1
                return []

    issue_results = await asyncio.gather(*[_get_issue(yr, iurl) for yr, iurl in issue_pairs])
    stubs: List[Dict[str, Any]] = []
    seen_dedup: Set[str] = set()
    for batch in issue_results:
        for st in batch:
            dk = _dedup_key(st["title"], jname, st["pub_year"])
            if dk not in seen_dedup:
                seen_dedup.add(dk)
                st["_dkey"] = dk
                stubs.append(st)

    if not stubs:
        return [], None

    enriched_keys = _get_already_enriched_keys(jname)
    # Decide which stubs need detail-page fetch:
    # - CN-L1 / CN-L2: all non-enriched articles up to detail_limit (newest first)
    # - CN-L3 / CN-L4: prioritize publishing-anchored articles FIRST, then fill remaining quota with newest cross/comm articles
    #   so even non-publishing comm papers get abstracts/keywords for open journalism & communication research!
    detail_targets: List[int] = []
    anchor_idxs: List[int] = []
    other_idxs: List[int] = []
    for i, st in enumerate(stubs):
        if st["_dkey"] in enriched_keys or not st.get("_detail_url"):
            continue
        if (not is_cross) or CN_PUB_ANCHOR_RE.search(st["title"]):
            anchor_idxs.append(i)
        else:
            other_idxs.append(i)
    detail_targets = (anchor_idxs + other_idxs)[:detail_limit]

    detail_deadline = time.monotonic() + 28.0
    detail_fails = 0

    async def _enrich_one(stub_idx: int) -> None:
        nonlocal detail_fails
        if time.monotonic() > detail_deadline or detail_fails >= 6:
            return
        st = stubs[stub_idx]
        durl = st.get("_detail_url") or ""
        if not durl:
            return
        async with sem:
            if time.monotonic() > detail_deadline or detail_fails >= 6:
                return
            try:
                r = await client.get(durl, timeout=8.0)
                if _is_blocked_or_captcha(r):
                    detail_fails += 1
                    return
                detail_fails = 0
                if cms == "magtech":
                    stubs[stub_idx] = parse_magtech_article(r.text, st)
                elif cms == "ajcass":
                    stubs[stub_idx] = parse_ajcass_article(r.text, st)
                else:
                    stubs[stub_idx] = parse_founder_article(r.text, st)
            except Exception:
                detail_fails += 1
                return

    if detail_targets:
        await asyncio.gather(*[_enrich_one(i) for i in detail_targets])

    for st in stubs:
        st.pop("_detail_url", None)
        st.pop("_dkey", None)
    return stubs, None


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------

async def sync_cn_frontier(
    mode: str = "all",
    from_year: int = 2016,
    to_year: int = 2026,
    max_openalex_per_source: int = 600,
    oa_from_year: int = 2020,
    oa_max_issues: int = 42,
    oa_detail_limit_l1: int = 320,
    oa_detail_limit_cross: int = 120,
) -> Dict[str, Any]:
    """Run CN sync under one cross-process lock shared by every entry point."""
    if _CN_SYNC_LOCK.locked():
        return {"already_running": True, "status": get_cn_sync_status()}

    with try_exclusive_file_lock(CN_FRONTIER_DB_PATH.parent / "cn_frontier_sync.lock") as acquired:
        if not acquired:
            return {
                "already_running": True,
                "lock_owner": "other_process",
                "status": get_cn_sync_status(),
            }
        async with _CN_SYNC_LOCK:
            return await _sync_cn_frontier_locked(
                mode=mode,
                from_year=from_year,
                to_year=to_year,
                max_openalex_per_source=max_openalex_per_source,
                oa_from_year=oa_from_year,
                oa_max_issues=oa_max_issues,
                oa_detail_limit_l1=oa_detail_limit_l1,
                oa_detail_limit_cross=oa_detail_limit_cross,
            )


async def _sync_cn_frontier_locked(
    mode: str,
    from_year: int,
    to_year: int,
    max_openalex_per_source: int,
    oa_from_year: int,
    oa_max_issues: int,
    oa_detail_limit_l1: int,
    oa_detail_limit_cross: int,
) -> Dict[str, Any]:
    """Run polite, idempotent sync for CN-L1~CN-L4 from OpenAlex + Official OA Journal Archives."""
    if mode not in ("all", "openalex", "oa_official"):
        mode = "all"

    oa_journals = [j for j in CN_JOURNALS if j.get("oa_cms") and j.get("oa_archive_url")]
    openalex_journals = [j for j in CN_JOURNALS if j.get("openalex_source_id") or j["layer"] == "cn_l4_comm"]

    total_steps = (len(openalex_journals) if mode in ("all", "openalex") else 0) + (
        len(oa_journals) if mode in ("all", "oa_official") else 0
    )

    CN_RUNTIME_SYNC_STATE.update(
        {
            "running": True,
            "mode": mode,
            "phase": "starting",
            "current_journal": "",
            "journals_done": 0,
            "journals_total": total_steps,
            "openalex_fetched": 0,
            "oa_fetched": 0,
            "inserted": 0,
            "updated": 0,
            "skipped": 0,
            "errors": [],
            "started_at": _now(),
            "finished_at": "",
            "last_error": "",
        }
    )

    # Create a single audit batch record for this sync run
    with get_cn_frontier_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
            VALUES (?, ?, 0, 0, 0, 0, ?, ?)
            """,
            (
                f"auto_sync_{mode}_{from_year}_{to_year}",
                "auto_sync",
                f"自动同步（OpenAlex 43刊 {from_year}-{to_year} + 官方开放期刊 12刊 {oa_from_year}-{to_year}）",
                _now(),
            ),
        )
        batch_id = int(cur.lastrowid)

    try:
        # Phase 1: OpenAlex Official API — fair per-journal sync (auto-resolves newly added comm journals + fast 429 circuit-breaker)
        if mode in ("all", "openalex"):
            CN_RUNTIME_SYNC_STATE["phase"] = "openalex_api"
            async with httpx.AsyncClient(
                timeout=20.0,
                follow_redirects=True,
                headers=_oa_headers(),
                limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
            ) as oa_client:
                for idx_j, j in enumerate(openalex_journals):
                    CN_RUNTIME_SYNC_STATE["current_journal"] = f"OpenAlex · {j['name']}"
                    try:
                        cap = max_openalex_per_source if j["layer"] in ("cn_l1_core", "cn_l2_general") else min(max_openalex_per_source, 450)
                        recs = await _fetch_openalex_one_source(
                            oa_client, j, from_year=from_year, to_year=to_year, max_works=cap
                        )
                        if recs:
                            res = persist_cn_records(
                                recs,
                                filename=f"openalex:{j['name']}",
                                source_format="openalex_cn",
                                batch_id=batch_id,
                            )
                            CN_RUNTIME_SYNC_STATE["openalex_fetched"] += len(recs)
                            CN_RUNTIME_SYNC_STATE["inserted"] += res["inserted"]
                            CN_RUNTIME_SYNC_STATE["updated"] += res["updated"]
                            CN_RUNTIME_SYNC_STATE["skipped"] += res["skipped"]
                    except _OpenAlexBudgetExhausted:
                        CN_RUNTIME_SYNC_STATE["errors"].append("OpenAlex 当日免费配额已满（建议配置 OPENALEX_API_KEY），已跳过剩余 OpenAlex 期刊并继续抓取官方开放期刊")
                        CN_RUNTIME_SYNC_STATE["journals_done"] += len(openalex_journals) - idx_j
                        break
                    except Exception as exc:
                        CN_RUNTIME_SYNC_STATE["errors"].append(f"OpenAlex {j['name']}: {type(exc).__name__}")
                    CN_RUNTIME_SYNC_STATE["journals_done"] += 1

        # Phase 2: Official Open-Access Publisher Archives (live 2020-2026 Chinese abstracts/keywords/institutions/funds/downloads)
        if mode in ("all", "oa_official"):
            CN_RUNTIME_SYNC_STATE["phase"] = "official_oa_portals"
            async with httpx.AsyncClient(
                timeout=9.0,
                follow_redirects=True,
                verify=False,
                headers=_portal_headers(),
                limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            ) as portal_client:
                for j in oa_journals:
                    CN_RUNTIME_SYNC_STATE["current_journal"] = f"官方开放网 · {j['name']}"
                    limit = oa_detail_limit_l1 if j["layer"] in ("cn_l1_core", "cn_l2_general") else oa_detail_limit_cross
                    try:
                        recs, err = await asyncio.wait_for(
                            _fetch_oa_portal_journal(
                                portal_client, j, oa_from_year=oa_from_year, to_year=to_year, max_issues=oa_max_issues, detail_limit=limit
                            ),
                            timeout=75.0,
                        )
                    except asyncio.TimeoutError:
                        recs, err = [], f"{j['name']}: 官网响应过慢（超 75 秒），已跳过继续下一刊"
                    if err:
                        CN_RUNTIME_SYNC_STATE["errors"].append(err)
                    if recs:
                        res = persist_cn_records(
                            recs,
                            filename=f"oa_portal:{j['name']}",
                            source_format="official_oa",
                            batch_id=batch_id,
                        )
                        CN_RUNTIME_SYNC_STATE["oa_fetched"] += len(recs)
                        CN_RUNTIME_SYNC_STATE["inserted"] += res["inserted"]
                        CN_RUNTIME_SYNC_STATE["updated"] += res["updated"]
                        CN_RUNTIME_SYNC_STATE["skipped"] += res["skipped"]
                    CN_RUNTIME_SYNC_STATE["journals_done"] += 1

        CN_RUNTIME_SYNC_STATE["phase"] = "partial" if CN_RUNTIME_SYNC_STATE["errors"] else "done"
        CN_RUNTIME_SYNC_STATE["status"] = "PARTIAL" if CN_RUNTIME_SYNC_STATE["errors"] else "OK"
        CN_RUNTIME_SYNC_STATE["current_journal"] = ""
    except Exception as exc:
        CN_RUNTIME_SYNC_STATE["phase"] = "error"
        CN_RUNTIME_SYNC_STATE["status"] = "ERROR"
        CN_RUNTIME_SYNC_STATE["last_error"] = str(exc)
        raise
    finally:
        CN_RUNTIME_SYNC_STATE["running"] = False
        CN_RUNTIME_SYNC_STATE["finished_at"] = _now()

    return {"batch_id": batch_id, "status": get_cn_sync_status()}
