"""Citation & reference parser, journal canonicalizer, external discipline classifier, and local link resolver for CN Workspace."""

from __future__ import annotations

import html as html_mod
import json
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .config import CN_JOURNAL_ALIASES, CN_JOURNALS

_PUA_TRANS = str.maketrans({"\ue010": ".", "\ue011": "-", "\xa0": " ", "\u3000": " "})
_CN_JOURNAL_MAP: Dict[str, str] = {j["name"]: j["layer"] for j in CN_JOURNALS}

# Bilingual English/variant cited source names -> Canonical 50-journal CN names
_CITED_EXTRA_ALIASES: Dict[str, str] = {
    "publishing journal": "出版科学",
    "acta editologica": "编辑学报",
    "chinese journal of scientific and technical periodicals": "中国科技期刊研究",
    "science-technology & publication": "科技与出版",
    "science technology and publication": "科技与出版",
    "science-technology and publication": "科技与出版",
    "modern publishing": "现代出版",
    "china publishing journal": "中国出版",
    "publishing research": "出版发行研究",
    "view on publishing": "出版广角",
    "chinese editors": "中国编辑",
    "china editors": "中国编辑",
    "editorial friend": "编辑之友",
    "publishing and printing": "出版与印刷",
    "journal of library science in china": "中国图书馆学报",
    "journal of the china society for scientific and technical information": "情报学报",
    "library and information service": "图书情报工作",
    "documentation, information & knowledge": "图书情报知识",
    "documentation,informaiton & knowledge": "图书情报知识",
    "documentation information & knowledge": "图书情报知识",
    "journal of academic libraries": "大学图书馆学报",
    "information studies:theory & application": "情报理论与实践",
    "information studies: theory & application": "情报理论与实践",
    "information and documentation services": "情报资料工作",
    "library and information": "图书与情报",
    "data analysis and knowledge discovery": "数据分析与知识发现",
    "new technology of library and information service": "数据分析与知识发现",
    "journal of library and data science": "文献与数据学报",
    "library tribune": "图书馆论坛",
    "library journal": "图书馆杂志",
    "journal of the national library of china": "国家图书馆学刊",
    "journal of national library of china": "国家图书馆学刊",
    "journalism & communication": "新闻与传播研究",
    "journal of international communication": "国际新闻界",
    "chinese journal of journalism & communication": "国际新闻界",
    "modern communication": "现代传播",
    "journalism research": "新闻大学",
    "journalism review": "新闻记者",
    "news and writing": "新闻与写作",
    "contemporary communication": "当代传播",
    "journalism lover": "新闻爱好者",
    "global media journal": "全球传媒学刊",
    "youth journalist": "青年记者",
    "china digital publishing": "中国数字出版",
    "digital publishing research": "数字出版研究",
    "研究与探索": "",
}
for _k, _v in CN_JOURNAL_ALIASES.items():
    _CITED_EXTRA_ALIASES[_k.lower()] = _v
for _name in _CN_JOURNAL_MAP:
    _CITED_EXTRA_ALIASES[_name.lower()] = _name

# Normalized compact lowercase lookup across all known 50 journals + aliases
_COMPACT_TO_CN: Dict[str, str] = {}
for _alias, _canon in _CITED_EXTRA_ALIASES.items():
    if _canon:
        _comp = re.sub(r"[\s《》()（）:：\-—&·,，.。/]+", "", _alias.lower())
        if _comp:
            _COMPACT_TO_CN[_comp] = _canon

# External discipline rules for non-50-journal citations (inflow knowledge structure)
_EXT_DISC_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    (
        "出版与编辑国际外刊",
        (
            "learned publishing",
            "scientometrics",
            "journal of scholarly publishing",
            "publishing research quarterly",
            "research evaluation",
            "research integrity",
            "peer review",
            "quantitative science studies",
            "science editing",
            "journal of informetrics",
            "book history",
            "publishing",
            "editorial",
            "logos",
            "serials",
            "insights",
            "college & research libraries",
        ),
    ),
    (
        "图书情报与科学计量",
        (
            "情报",
            "图书馆",
            "图书情报",
            "文献",
            "档案",
            "科学学",
            "科研管理",
            "科技进步与对策",
            "科技管理研究",
            "科技与经济",
            "知识管理",
            "信息资源",
            "数字人文",
            "信息系统",
            "jasist",
            "journal of documentation",
            "journal of the association for information science",
            "journal of the american society for information science",
            "information processing & management",
            "informetrics",
            "bibliometrics",
            "library",
            "archive",
        ),
    ),
    (
        "新闻传播与媒介文化",
        (
            "新闻",
            "传播",
            "传媒",
            "媒介",
            "记者",
            "舆情",
            "广告",
            "电视",
            "电影",
            "journalism",
            "communication",
            "new media",
            "media, culture",
            "media culture",
            "poetics",
            "cultural sociology",
            "convergence",
            "digital journalism",
        ),
    ),
    (
        "计算机与人工智能",
        (
            "计算机",
            "软件学报",
            "自动化",
            "模式识别",
            "中文信息学报",
            "人工智能",
            "机器学习",
            "深度学习",
            "电子学报",
            "ieee",
            "acm ",
            "acm.",
            "arxiv",
            "neurips",
            "icml",
            "aaai",
            "ijcai",
            "proceedings of the",
            "acl",
            "emnlp",
            "naacl",
            "computational linguistics",
            "expert systems",
            "artificial intelligence",
        ),
    ),
    (
        "法学与知识产权",
        (
            "法学",
            "法律",
            "知识产权",
            "著作权",
            "版权",
            "政法",
            "司法",
            "检察",
            "law review",
            "copyright",
            "intellectual property",
            "legal",
        ),
    ),
    (
        "经济与管理学",
        (
            "管理世界",
            "经济研究",
            "经济管理",
            "财贸",
            "产业经济",
            "商业经济",
            "南开管理",
            "管理科学",
            "技术经济",
            "软科学",
            "technological forecasting",
            "research policy",
            "management",
            "economics",
            "business",
            "marketing",
            "innovation",
        ),
    ),
    (
        "历史、文学与文化研究",
        (
            "历史",
            "史学",
            "近代史",
            "文学",
            "文艺",
            "读书",
            "文物",
            "考古",
            "敦煌",
            "红楼梦",
            "古典文献",
            "典籍",
            "民俗",
            "chinese social sciences",
            "中国社会科学",
            "学术月刊",
            "江海学刊",
            "文史哲",
            "history",
            "literature",
        ),
    ),
    (
        "教育、社会与哲学",
        (
            "教育",
            "高等教育",
            "开放教育",
            "社会学",
            "社会科学",
            "哲学",
            "心理",
            "伦理",
            "education",
            "sociology",
            "philosophy",
            "psychology",
            "ethics",
        ),
    ),
]

_DOC_TYPE_MAP: Dict[str, str] = {
    "j": "journal",
    "j/ol": "journal",
    "journal": "journal",
    "m": "book",
    "m/ol": "book",
    "book": "book",
    "monograph": "book",
    "d": "thesis",
    "thesis": "thesis",
    "dissertation": "thesis",
    "c": "conference",
    "c/ol": "conference",
    "conference": "conference",
    "proceedings": "conference",
    "a": "book",
    "a/ol": "policy_web",
    "n": "policy_web",
    "n/ol": "policy_web",
    "r": "policy_web",
    "r/ol": "policy_web",
    "s": "policy_web",
    "eb/ol": "policy_web",
    "db/ol": "policy_web",
    "z": "policy_web",
    "p": "policy_web",
    "report": "policy_web",
    "web": "policy_web",
    "newspaper": "policy_web",
    "standard": "policy_web",
}

_J_GARBAGE_RE = re.compile(
    r"^(?:https?://|www\.|et\s*al\.?|pp?\.?\s*\d+|\d+|anonymous|anon|none|unknown|null|[\W_]+)$",
    re.I,
)
_REF_TYPE_TAG_RE = re.compile(
    r"[\[［]\s*(J/OL|M/OL|C/OL|N/OL|R/OL|A/OL|EB/OL|DB/OL|J|M|D|C|R|S|P|N|Z|A)\s*[\]］]",
    re.I,
)
_TRAILING_BILINGUAL_RE = re.compile(
    r"\s*[\(（]([A-Z][A-Za-z\s,.'\-]+(?:\[(?:J|M|C|D|R|N|EB/OL)\]|\b(?:19|20)\d{2}\b)[\s\S]{8,})[\)）]\s*$"
)


def _clean_ref_text(text: str) -> str:
    if not text:
        return ""
    s = html_mod.unescape(str(text))
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.translate(_PUA_TRANS)
    s = re.sub(r"[\ue000-\uf8ff]+", "", s)
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_cited_title(title: str, fallback_raw: str = "") -> str:
    base = unicodedata.normalize("NFKC", title or "")
    base = base.lower()
    base = re.sub(r"[\s《》〈〉「」『』“”\"'‘’()（）\[\]【】,:;.?!/\\\-—–_+~·`]+", "", base)
    if len(base) >= 4:
        return base[:96]
    fb = unicodedata.normalize("NFKC", fallback_raw or "").lower()
    fb = re.sub(r"[\s,:;.?!/\\\-—–_+~·`\[\]()（）]+", "", fb)
    return fb[:64] if fb else base


def normalize_cited_journal(raw_name: str, ref_type: str = "journal") -> Tuple[str, str, str]:
    """Return (display_name, norm_key, cn_layer) for a cited journal/source/publisher."""
    s = _clean_ref_text(raw_name).replace("出版杜", "出版社")
    s = re.sub(r"^[\s《\"']+|[\s》\"'.,;:/]+$", "", s)
    # Strip trailing year/vol attached by imperfect OCR/delimiter
    s = re.sub(r"[,，;；\s]+(?:19|20)\d{2}(?:[,，\s(（].*)?$", "", s).strip()
    s = re.sub(r"\s*\.\s*$", "", s).strip()
    if not s or len(s) < 2 or _J_GARBAGE_RE.match(s):
        return "", "", ""
    # Do not map pure URLs / domains
    if re.match(r"^(?:[a-z0-9\-]+\.)+[a-z]{2,6}$", s, re.I):
        return "", "", ""

    low = s.lower()
    comp = re.sub(r"[\s《》()（）:：\-—&·,，.。/]+", "", low)
    canon = _CITED_EXTRA_ALIASES.get(low) or _COMPACT_TO_CN.get(comp)
    if not canon and re.search(r"[(（](?:上旬|中旬|下旬|学术版|理论版|上半月|下半月|月刊|双月刊|旬刊)[)）]$", s):
        stripped = re.sub(r"[(（][^()（）]+[)）]$", "", s).strip()
        canon = _CITED_EXTRA_ALIASES.get(stripped.lower())
    if canon and canon in _CN_JOURNAL_MAP and ref_type in ("journal", "conference", ""):
        return canon, canon.lower(), _CN_JOURNAL_MAP[canon]

    # Truncate overly verbose strings or obvious full sentences accidentally captured
    if len(s) > 72:
        s = s[:72].strip()
    norm_key = comp[:64] if comp else low[:64]
    return s, norm_key, ""


def classify_external_ref_discipline(
    cited_title: str = "",
    cited_journal: str = "",
    cited_raw: str = "",
    ref_type: str = "journal",
    cited_layer: str = "",
) -> str:
    """Classify non-50-journal citations into broad external knowledge source disciplines."""
    if cited_layer:
        return ""
    if ref_type == "policy_web":
        return "政策法规与新闻报告"
    if ref_type == "thesis":
        # Still check keywords so LIS/Comm/Pub theses are attributed meaningfully
        hay_t = f"{cited_title} {cited_journal}".lower()
        if any(k in hay_t for k in ("出版", "编辑", "书店", "图书", "期刊", "阅读")):
            return "出版与编辑外部研究"
        if any(k in hay_t for k in ("新闻", "传播", "媒介", "网络文学", "短视频")):
            return "新闻传播与媒介文化"
        if any(k in hay_t for k in ("图书情报", "信息资源", "科学计量", "文献")):
            return "图书情报与科学计量"
        return "博硕士学位论文"

    j_low = (cited_journal or "").strip().lower()
    if j_low in ("science", "science advances", "nature", "plos one", "elife", "scientific reports", "proceedings of the national academy of sciences", "pnas") or j_low.startswith(("nature ", "proceedings of the national academy")):
        return "综合科学国际顶刊"
    for disc, needles in _EXT_DISC_RULES:
        if j_low and any(n in j_low for n in needles):
            return disc
    t_low = (cited_title or "").strip().lower()
    for disc, needles in _EXT_DISC_RULES:
        if t_low and any(n in t_low for n in needles):
            return disc
    if ref_type == "book":
        return "学术专著与教材"
    return "其他外部期刊文献"


def _strip_bilingual_tail(text: str) -> str:
    m = _TRAILING_BILINGUAL_RE.search(text)
    if m and re.search(r"[\u4e00-\u9fa5]", text[: m.start()]):
        return text[: m.start()].strip()
    return text


def _extract_doi(text: str) -> str:
    m = re.search(r"\b(10\.\d{4,9}/[^\s,;；，)\]）>\"']+)", text, re.I)
    if not m:
        return ""
    return m.group(1).rstrip(".,;。]").lower()[:120]


def _extract_year(text: str) -> int:
    # Prefer publication years (handle 2023(4), 2024, 34(2), [2024-04-10])
    for m in re.finditer(r"(?:^|[,，.\s(（\[])((?:19|20)\d{2})(?=[,，.\s(（)）\]:：\-]|$)", text):
        y = int(m.group(1))
        if 1900 <= y <= 2027:
            return y
    return 0


def parse_cn_reference_line(raw_line: str) -> Optional[Dict[str, Any]]:
    """Parse a single GB/T 7714 / CSSCI / Magtech Chinese or English citation string into structured edge fields."""
    cleaned = _clean_ref_text(raw_line)
    # Strip leading sequence markers: [1], [12], 1., 1、, (1)
    cleaned = re.sub(r"^(?:\[\s*\d{1,3}\s*\]|\(\s*\d{1,3}\s*\)|\d{1,3}\s*[.、])\s*", "", cleaned)
    # Also handle "12 Author..." where Magtech omits brackets cleanly (e.g. 情报学报: "1 马费成. 信息...")
    cleaned = re.sub(r"^\d{1,3}\s+(?=[^\d\s])", "", cleaned).strip()
    if len(cleaned) < 10:
        return None
    if "{{article" in cleaned or "查看全文" in cleaned or "下一篇" in cleaned:
        return None

    doi = _extract_doi(cleaned)
    body = _strip_bilingual_tail(cleaned)

    ref_type = "journal"
    authors = ""
    title = ""
    journal_raw = ""
    yr = 0

    tm = _REF_TYPE_TAG_RE.search(body)
    if tm:
        tag = tm.group(1).lower()
        ref_type = _DOC_TYPE_MAP.get(tag, "journal")
        pre = body[: tm.start()].strip().rstrip(".。")
        post = body[tm.end() :].strip().lstrip(".。,:：")

        # Split authors & title in `pre`
        # Handle corporate or CJK periods carefully: look for `. ` or `.` after >=2 chars author prefix
        m_at = re.match(r"^([^.。]{1,80}?)\s*[.。]\s*(.{3,})$", pre)
        if m_at:
            authors = re.sub(r"[\s,，;；]+等$", "", m_at.group(1)).strip(" ,，;；")
            title = m_at.group(2).strip()
        else:
            title = pre

        # Special cleanups in post depending on ref_type
        yr = _extract_year(post) or _extract_year(body)
        if ref_type in ("journal", "conference"):
            # Typically: "<JournalName>, 2024, 34(2): 12-18." or "<JournalName>,2024(2):12."
            post_clean = re.sub(r"https?://\S+", "", post).strip()
            m_j = re.match(r"^([^,，\d(（]+?)(?:[,，\s]+(?:19|20)\d{2}\b|\s*\d+\s*[,，(（]|$)", post_clean)
            if m_j:
                journal_raw = m_j.group(1).strip()
            elif post_clean:
                # English periods after journal abbreviations e.g. "Scientometrics, 2023"
                parts = re.split(r"[,，](?=\s*(?:19|20)?\d{2,4}\b)", post_clean, maxsplit=1)
                journal_raw = parts[0].strip()
        elif ref_type == "book":
            # Typically: "北京: 商务印书馆, 2019: 45." -> extract publisher
            post_clean = re.sub(r"//.*", "", post).strip()
            m_pub = re.search(r"[:：]\s*([^,，\d:：]{2,45}?)\s*[,，\s]+(?:19|20)\d{2}", post_clean)
            if m_pub:
                journal_raw = m_pub.group(1).strip()
        elif ref_type == "thesis":
            # Typically: "武汉: 武汉大学, 2023."
            m_sch = re.search(r"(?:^|[:：])\s*([^,，\d:：]{2,45}?)\s*[,，\s]+(?:19|20)\d{2}", post)
            if m_sch:
                journal_raw = m_sch.group(1).strip()
        elif ref_type == "policy_web":
            if tag.startswith("n"):
                m_news = re.match(r"^([^,，\d(（]{2,40}?)(?:[,，\s]+(?:19|20)\d{2}|$)", post)
                if m_news:
                    journal_raw = m_news.group(1).strip()
            else:
                # Check if cited host name or corporate author acts as publisher
                m_host = re.search(r"https?://(?:www\.)?([a-z0-9.-]+\.[a-z]{2,6})", post, re.I)
                if m_host:
                    journal_raw = m_host.group(1).lower()
    else:
        # Untagged citation fallback: APA "(2024). Title. 《Journal》, ..." OR "Author.Title.Journal,Year,Vol"
        yr = _extract_year(body)
        m_apa = re.match(
            r"^([^.。(（]{2,80}?)\s*[\(（]\s*((?:19|20)\d{2})\s*[\)）]\s*[.。]\s*(.+?)\s*[.。]\s*([^,，\d(（]{2,60}?)\s*[,，]\s*(?:[(（]?\d+|vol\.|pp\.|\b(?:19|20)\d{2}\b|$)",
            body,
            re.I,
        )
        m_fb = re.match(
            r"^([^.。]{2,70}?)\s*[.。]\s*([^.。]{4,160}?)\s*[.。]\s*([^,，\d(（]{2,50}?)\s*[,，]\s*(?:19|20)\d{2}",
            body,
        )
        if m_apa:
            authors = m_apa.group(1).strip()
            yr = int(m_apa.group(2))
            title = m_apa.group(3).strip()
            journal_raw = m_apa.group(4).strip()
            ref_type = "journal"
        elif m_fb:
            authors = m_fb.group(1).strip()
            title = m_fb.group(2).strip()
            journal_raw = m_fb.group(3).strip()
            ref_type = "journal"
        else:
            # Strip trailing APA author year if present without clean split
            m_apa_head = re.match(r"^([^.。(（]{2,80}?)\s*[\(（]\s*((?:19|20)\d{2})\s*[\)）]\s*[.。]\s*(.+)$", body)
            if m_apa_head:
                authors = m_apa_head.group(1).strip()
                yr = int(m_apa_head.group(2))
                rest_apa = m_apa_head.group(3).strip()
                # Check if 《Journal》 appears near end
                m_guil = re.search(r"[.。]\s*(《[^》]{2,35}》)(?:\s*[,，(（]|$)", rest_apa)
                if m_guil:
                    title = rest_apa[: m_guil.start()].strip()
                    journal_raw = m_guil.group(1)
                else:
                    title = rest_apa[:180]
            else:
                m_t = re.match(r"^([^.。]{2,70}?)\s*[.。]\s*(.{4,180})", body)
                if m_t:
                    authors = m_t.group(1).strip()
                    title = m_t.group(2).strip()
                else:
                    title = body[:180]
            if any(k in body for k in ("出版社", "Press", "书局", "出版集团", "ISBN")):
                ref_type = "book"
                m_pub = re.search(r"[:：]\s*([^,，\d:：]{2,38}?(?:出版社|出版集团|书局|Press))(?:\s*[,，\s]+(?:19|20)\d{2}|$)", body, re.I)
                if m_pub:
                    journal_raw = m_pub.group(1).strip()
            elif "http" in body.lower():
                ref_type = "policy_web"

    title = re.sub(r"\s*[.。,，]+$", "", title).strip("《》 ").strip()[:240]
    authors = authors[:120]
    if not title and len(cleaned) >= 10:
        title = cleaned[:180]

    j_disp, j_norm, c_layer = normalize_cited_journal(journal_raw, ref_type=ref_type)
    ext_disc = classify_external_ref_discipline(
        cited_title=title,
        cited_journal=j_disp or journal_raw,
        cited_raw=cleaned,
        ref_type=ref_type,
        cited_layer=c_layer,
    )
    ntitle = norm_cited_title(title, cleaned)
    if not ntitle:
        return None

    return {
        "cited_raw": cleaned[:500],
        "cited_title": title,
        "cited_norm_title": ntitle,
        "cited_authors": authors,
        "cited_journal_name": j_disp,
        "cited_journal_norm": j_norm,
        "cited_layer": c_layer,
        "cited_year": int(yr or 0),
        "cited_doi": doi,
        "ref_type": ref_type,
        "external_discipline": ext_disc,
    }


def _dict_to_parsed_ref(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Convert Magtech rich `referenceList` JSON dict into unified parsed reference edge dict."""
    if not isinstance(item, dict):
        return None
    cits = item.get("citationList") or []
    first_cit = cits[0] if isinstance(cits, list) and cits and isinstance(cits[0], dict) else {}

    raw_content = (
        first_cit.get("content")
        or item.get("content")
        or item.get("refText")
        or ""
    )
    pub_type = str(item.get("publicationType") or first_cit.get("publicationType") or "").strip().lower()
    source_cn = str(item.get("sourceCn") or first_cit.get("sourceCn") or "").strip()
    source_en = str(item.get("sourceEn") or first_cit.get("sourceEn") or "").strip()
    art_title = str(
        first_cit.get("articleTitle")
        or item.get("articleTitle")
        or first_cit.get("title")
        or ""
    ).strip()
    doi = _extract_doi(str(item.get("doi") or first_cit.get("doi") or raw_content or ""))

    yr = 0
    for y_cand in (item.get("nian"), first_cit.get("nian"), item.get("year")):
        if y_cand is not None and str(y_cand).strip().isdigit():
            yv = int(str(y_cand).strip())
            if 1900 <= yv <= 2027:
                yr = yv
                break

    persons = first_cit.get("personList") or item.get("personList") or []
    auth_names = [str(p.get("name") or "").strip() for p in persons if isinstance(p, dict) and str(p.get("name") or "").strip()]
    authors = "; ".join(auth_names[:8])[:120]

    # Always also try parsing raw content if key fields are missing
    if raw_content and (not art_title or not (source_cn or source_en)):
        parsed_raw = parse_cn_reference_line(raw_content)
        if parsed_raw:
            if source_cn or source_en:
                j_src = source_cn or source_en
                jd, jn, cl = normalize_cited_journal(j_src, ref_type=parsed_raw["ref_type"])
                if jd:
                    parsed_raw["cited_journal_name"] = jd
                    parsed_raw["cited_journal_norm"] = jn
                    parsed_raw["cited_layer"] = cl
                    parsed_raw["external_discipline"] = classify_external_ref_discipline(
                        parsed_raw["cited_title"], jd, parsed_raw["cited_raw"], parsed_raw["ref_type"], cl
                    )
            if yr and not parsed_raw["cited_year"]:
                parsed_raw["cited_year"] = yr
            if doi and not parsed_raw["cited_doi"]:
                parsed_raw["cited_doi"] = doi
            if authors and not parsed_raw["cited_authors"]:
                parsed_raw["cited_authors"] = authors
            return parsed_raw

    ref_type = _DOC_TYPE_MAP.get(pub_type, "journal")
    title = _clean_ref_text(art_title)[:240]
    journal_raw = source_cn or source_en
    if not title and not raw_content:
        return None
    raw_clean = _clean_ref_text(raw_content or f"{authors}. {title}. {journal_raw}, {yr}.")[:500]
    if not title:
        title = raw_clean[:180]
    j_disp, j_norm, c_layer = normalize_cited_journal(journal_raw, ref_type=ref_type)
    ntitle = norm_cited_title(title, raw_clean)
    if not ntitle:
        return None
    return {
        "cited_raw": raw_clean,
        "cited_title": title,
        "cited_norm_title": ntitle,
        "cited_authors": authors,
        "cited_journal_name": j_disp,
        "cited_journal_norm": j_norm,
        "cited_layer": c_layer,
        "cited_year": int(yr or 0),
        "cited_doi": doi,
        "ref_type": ref_type,
        "external_discipline": classify_external_ref_discipline(title, j_disp or journal_raw, raw_clean, ref_type, c_layer),
    }


def _dedup_parsed_refs(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str, int]] = set()
    for it in items:
        if not it:
            continue
        sig = (it.get("cited_norm_title") or "", it.get("cited_journal_norm") or "", int(it.get("cited_year") or 0))
        if not sig[0] or sig in seen:
            continue
        seen.add(sig)
        out.append(it)
    return out


def parse_numbered_reference_block(text: str) -> List[Dict[str, Any]]:
    """Split a numbered bibliography block (`[1] ...` or `［1］...` or line-per-ref) and parse every item."""
    if not text:
        return []
    t = text.translate(_PUA_TRANS)
    t = html_mod.unescape(t)
    # Normalize inline adjacent markers ` [2] ` / ` ［2］ ` into newline-separated items
    t = re.sub(r"(?<!\n)\s*(?=[\[［]\s*\d{1,3}\s*[\]］])", "\n", t)
    raw_lines = [ln.strip() for ln in t.splitlines()]
    # Join wrapped continuation lines that don't start with a citation number
    merged: List[str] = []
    for ln in raw_lines:
        if not ln:
            continue
        if re.match(r"^(?:[\[［]\s*\d{1,3}\s*[\]］]|\d{1,3}[.、\s])", ln) or not merged:
            merged.append(ln)
        elif merged[-1].endswith((".", "。", "https://", "http://", "-", "/", "：")):
            merged[-1] = merged[-1] + (" " if re.search(r"[a-zA-Z0-9]$", merged[-1]) and re.match(r"^[a-zA-Z0-9]", ln) else "") + ln
        else:
            merged[-1] = merged[-1] + " " + ln

    out: List[Dict[str, Any]] = []
    for entry in merged:
        p = parse_cn_reference_line(entry)
        if p:
            out.append(p)
    return _dedup_parsed_refs(out)


def parse_magtech_references(html_text: str) -> List[Dict[str, Any]]:
    """Extract & parse references from all known Magtech v3/v4 HTML and Rich JSON structures."""
    if not html_text:
        return []

    candidates: List[List[Dict[str, Any]]] = []
    un = html_mod.unescape(html_text)

    # 1. Magtech v4 Rich JSON `referenceList`
    m_rl = re.search(r'"referenceList"\s*:\s*\[', un)
    if m_rl:
        start = un.find("[", m_rl.start())
        try:
            arr, _ = json.JSONDecoder().raw_decode(un, start)
            if isinstance(arr, list) and arr:
                parsed = _dedup_parsed_refs([_dict_to_parsed_ref(x) for x in arr if isinstance(x, dict)])
                if parsed:
                    candidates.append(parsed)
        except Exception:
            pass

    # 2. Magtech `magtech_ref_source` spans (matched via <tr> or span end; handles nested sourceStyle spans!)
    spans = re.findall(r"<span[^>]*class=['\"]magtech_ref_source['\"][^>]*>([\s\S]*?)</td>", html_text, re.I)
    if not spans:
        spans = re.findall(r"<span[^>]*class=['\"]magtech_ref_source['\"][^>]*>((?:(?!</td>)[\s\S])*?)</span>", html_text, re.I)
    if spans:
        parsed = _dedup_parsed_refs([parse_cn_reference_line(s) for s in spans])
        if parsed:
            candidates.append(parsed)

    # 3. Magtech v4 `"reference": "[1] ...<br/>..."` JSON string field (ignore empty `<table...>`)
    m_ref = re.search(r'"reference"\s*:\s*"', html_text)
    if m_ref:
        start = html_text.find('"', m_ref.start() + 11)
        try:
            val, _ = json.JSONDecoder().raw_decode(html_text, start)
            if isinstance(val, str) and len(val.strip()) > 20 and "</table>" not in val[:120].lower():
                block = re.sub(r"<br\s*/?>|</tr>|</p>|</li>", "\n", val, flags=re.I)
                block = re.sub(r"<[^>]+>", " ", block)
                parsed = parse_numbered_reference_block(block)
                if parsed:
                    candidates.append(parsed)
        except Exception:
            pass

    # 4. Magtech `collapseThree` accordion (`出版科学` / `图书情报知识`)
    m_c3 = re.search(r'<div[^>]+id=["\']collapseThree["\'][^>]*>([\s\S]*?)</table>', html_text, re.I)
    if m_c3:
        block = re.sub(r"<br\s*/?>|</tr>|</p>|</li>", "\n", m_c3.group(1), flags=re.I)
        block = re.sub(r"<[^>]+>", " ", block)
        parsed = parse_numbered_reference_block(block)
        if parsed:
            candidates.append(parsed)

    # 5. Inline GB/T 7714 bibliography lines in body HTML (`情报学报` etc.)
    cleaned = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", html_text, flags=re.I)
    cleaned = html_mod.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<br\s*/?>|</tr>|</li>|</p>|</div>", "\n", cleaned, flags=re.I)))
    bib_lines = []
    for raw_ln in cleaned.splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip().translate(_PUA_TRANS)
        if re.match(r"^(?:[\[［]\s*\d{1,3}\s*[\]］]|\d{1,3}\s+[^\d\s]).{15,}", ln) and _REF_TYPE_TAG_RE.search(ln):
            if "{{article" not in ln and "查看全文" not in ln and "上一篇" not in ln:
                bib_lines.append(ln)
    if bib_lines:
        parsed = _dedup_parsed_refs([parse_cn_reference_line(ln) for ln in bib_lines])
        if parsed:
            candidates.append(parsed)

    if not candidates:
        return []
    # Return whichever extractor yielded the richest structured set
    candidates.sort(key=len, reverse=True)
    return candidates[0]


def parse_founder_reference_url(html_text: str, base_url: str) -> Optional[str]:
    """Extract `search_reference.aspx?...` full URL from a Founder CMS `view_abstract.aspx` page."""
    m = re.search(r'(search_reference\.aspx\?[^"\'\s>]+)', html_text, re.I)
    return urljoin(base_url, m.group(1)) if m else None


def parse_founder_reference_list_url(search_ref_html: str, search_ref_url: str) -> Optional[str]:
    """Extract `/ch/reader/reference_list.aspx?...` URL from Founder `search_reference.aspx` script."""
    m = re.search(r'(/ch/reader/reference_list\.aspx\?[^"\']+)', search_ref_html, re.I)
    return urljoin(search_ref_url, m.group(1)) if m else None


def parse_founder_reference_list_html(ref_list_html: str) -> List[Dict[str, Any]]:
    """Parse references from Founder `reference_list.aspx` HTML response."""
    if not ref_list_html:
        return []
    block = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", ref_list_html, flags=re.I)
    block = re.sub(r"<br\s*/?>|</tr>|</li>|</p>|</div>", "\n", block, flags=re.I)
    block = re.sub(r"<[^>]+>", " ", block)
    block = re.sub(r"^.*?参考文献\s*[（(]共\d+条[)）]\s*[:：]?", "", block, flags=re.S)
    return parse_numbered_reference_block(block)


def parse_cssci_references(raw_refs: Any) -> List[Dict[str, Any]]:
    """Parse CSSCI `【参考文献】` multiline block or pre-split list into unified edge dicts."""
    if not raw_refs:
        return []
    if isinstance(raw_refs, list):
        out = []
        for item in raw_refs:
            if isinstance(item, dict) and item.get("cited_norm_title"):
                out.append(item)
            elif isinstance(item, str):
                p = parse_cn_reference_line(item)
                if p:
                    out.append(p)
        return _dedup_parsed_refs(out)
    if isinstance(raw_refs, str):
        return parse_numbered_reference_block(raw_refs)
    return []
