"""Multi-format Chinese bibliographic importer (CNKI RefWorks/NoteExpress/Excel/CSV, CSSCI, RIS, BibTeX, ZIP) + classifier."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook, load_workbook

from .config import (
    CN_DISCIPLINES,
    CN_DOMAINS,
    CN_JOURNAL_ALIASES,
    CN_L3_EXCLUDE_RE,
    CN_L4_EXCLUDE_RE,
    CN_METHODS,
    CN_NOISE_TITLE_RE,
    CN_PUB_ANCHOR_RE,
    CN_PUB_DIRECT_RE,
    CN_RESEARCH_OBJECTS,
    CN_THEORIES,
    CN_TOPICS,
    HYBRID_FILTER_JOURNALS,
    guess_journal_layer,
    infer_fund_level,
    infer_inst_type,
    infer_province,
)
from .citations import (
    classify_external_ref_discipline,
    norm_cited_title,
    normalize_cited_journal,
    parse_cn_reference_line,
    parse_cssci_references,
)
from .db import get_cn_frontier_db


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def normalize_journal_name(name: str) -> str:
    s = (name or "").strip()
    s = re.sub(r"^[《\[【]+|[》\]】]+$", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    if s in CN_JOURNAL_ALIASES:
        return CN_JOURNAL_ALIASES[s]
    # Strip trailing edition notes like "(社会科学版)" only if alias matches
    base = re.sub(r"[\(（](?:月刊|双月刊|半月刊|季刊|旬刊)[\)）]$", "", s).strip()
    return CN_JOURNAL_ALIASES.get(base, base)


def normalize_institution(raw: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"^\d+[\.、\s]+", "", s)
    s = re.sub(r"^[（\(\[【《「『·\s]+", "", s)
    s = re.sub(r"[;；,，。）\)\]】]+$", "", s).strip()
    # Keep top-level university/organization before secondary department if cleanly structured
    m = re.match(r"^([^;；,，\s（\(\[【]{2,28}?(?:大学|学院|研究院|研究所|科学院|出版社|出版集团|出版传媒集团|图书馆|编辑部|杂志社|报社|学会|协会))", s)
    if m:
        return m.group(1).strip()
    return s[:48].strip()


def _split_multi(val: str) -> List[str]:
    if not val:
        return []
    parts = re.split(r"[;；\n\|]+|(?:\s{2,})", str(val))
    out: List[str] = []
    seen = set()
    for p in parts:
        cleaned = re.sub(r"^\d+[\.、\s]+", "", p.strip()).strip(" ,，;；")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _split_authors(val: str) -> List[str]:
    if not val:
        return []
    # CNKI often separates authors by ; or , or 、
    parts = re.split(r"[;；,，、\n]+", str(val))
    out: List[str] = []
    seen = set()
    for p in parts:
        cleaned = re.sub(r"[\ue000-\uf8ff]+", "", p.strip())
        cleaned = re.sub(r"[\*\d\(\)（）]+$", "", cleaned).strip()
        if cleaned and len(cleaned) <= 30 and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def sanitize_keywords(raw_kws: List[str]) -> List[str]:
    """Strip HTML/typesetting garbage (e.g. ')">, 〖HS) and drop sentence-length junk."""
    out: List[str] = []
    seen = set()
    for raw in raw_kws or []:
        s = str(raw or "").strip()
        if not s:
            continue
        s = re.sub(r"〖[^〗]*〗?", "", s)
        s = re.sub(r"['\"]\s*\)\s*['\"]?\s*>.*$", "", s)
        s = re.sub(r"<[^>]+>", "", s)
        s = s.replace("\u3000", " ").replace("\xa0", " ").strip(" .。;；,，\"'“”‘’()（）[]【】")
        if not s or len(s) < 2 or len(s) > 26:
            continue
        if any(bad in s for bad in ("。 ", "。", "')", '">', "http://", "https://", "随着", "相信在", "最终建成")):
            continue
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _split_keywords(val: str) -> List[str]:
    if not val:
        return []
    parts = re.split(r"[;；,，/、\n\u3000]+", str(val))
    return sanitize_keywords(parts)


def _parse_year(val: Any) -> int:
    m = re.search(r"(19[5-9]\d|20[0-3]\d)", str(val or ""))
    return int(m.group(1)) if m else 0


def _parse_int(val: Any) -> int:
    m = re.search(r"\d+", str(val or "").replace(",", ""))
    return int(m.group(0)) if m else 0


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


# ---------------------------------------------------------------------------
# Format Parsers
# ---------------------------------------------------------------------------

def _parse_refworks_or_noteexpress(text: str) -> List[Dict[str, Any]]:
    """Parse CNKI RefWorks / NoteExpress exported .txt files (RT/T1/A1/AD/JF/YR/K1/AB/FD/LK)."""
    records: List[Dict[str, Any]] = []
    blocks = re.split(r"(?m)^(?=RT\s+|Reference Type:)", text)
    for blk in blocks:
        blk = blk.strip()
        if not blk:
            continue
        fields: Dict[str, List[str]] = {}
        cur_tag = ""
        for line in blk.splitlines():
            m = re.match(r"^([A-Z0-9]{2})\s+(.*)$", line)
            if m:
                cur_tag = m.group(1)
                fields.setdefault(cur_tag, []).append(m.group(2).strip())
            elif cur_tag and line.strip():
                fields[cur_tag][-1] = (fields[cur_tag][-1] + " " + line.strip()).strip()
        title = " ".join(fields.get("T1") or fields.get("TI") or []).strip()
        if not title:
            continue
        journal = " ".join(fields.get("JF") or fields.get("JO") or fields.get("T2") or []).strip()
        authors: List[str] = []
        for a in fields.get("A1") or fields.get("AU") or []:
            authors.extend(_split_authors(a))
        insts: List[str] = []
        for ad in fields.get("AD") or []:
            insts.extend(_split_multi(ad))
        kws: List[str] = []
        for k in fields.get("K1") or fields.get("KW") or []:
            kws.extend(_split_keywords(k))
        year = _parse_year(" ".join(fields.get("YR") or fields.get("PY") or fields.get("FD") or []))
        pub_date = " ".join(fields.get("FD") or fields.get("YR") or []).strip()[:24]
        abstract = " ".join(fields.get("AB") or []).strip()
        fund = " ".join(fields.get("NO") or fields.get("FU") or fields.get("XM") or []).strip()
        # CNKI sometimes stores fund inside NO or DS or custom tag
        if not fund and "CN" in fields:
            fund = ""
        doi = " ".join(fields.get("DO") or []).strip()
        url = " ".join(fields.get("LK") or fields.get("UR") or []).strip()
        records.append(
            {
                "title": title,
                "journal_name": journal,
                "pub_year": year,
                "pub_date": pub_date,
                "authors": authors,
                "institutions": insts,
                "keywords": kws,
                "abstract": abstract,
                "fund_raw": fund,
                "citations": 0,
                "downloads": 0,
                "doi": doi,
                "cnki_url": url,
            }
        )
    return records


def _parse_ris(text: str) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    blocks = re.split(r"(?m)^ER\s*-\s*$", text)
    for blk in blocks:
        blk = blk.strip()
        if not blk:
            continue
        fields: Dict[str, List[str]] = {}
        cur_tag = ""
        for line in blk.splitlines():
            m = re.match(r"^([A-Z0-9]{2})\s+-\s*(.*)$", line)
            if m:
                cur_tag = m.group(1)
                fields.setdefault(cur_tag, []).append(m.group(2).strip())
            elif cur_tag and line.strip():
                fields[cur_tag][-1] = (fields[cur_tag][-1] + " " + line.strip()).strip()
        title = " ".join(fields.get("TI") or fields.get("T1") or []).strip()
        if not title:
            continue
        journal = " ".join(fields.get("JO") or fields.get("JF") or fields.get("T2") or []).strip()
        authors = []
        for a in fields.get("AU") or fields.get("A1") or []:
            authors.extend(_split_authors(a))
        insts = []
        for ad in fields.get("AD") or fields.get("C1") or []:
            insts.extend(_split_multi(ad))
        kws = []
        for k in fields.get("KW") or []:
            kws.extend(_split_keywords(k))
        year = _parse_year(" ".join(fields.get("PY") or fields.get("Y1") or fields.get("DA") or []))
        records.append(
            {
                "title": title,
                "journal_name": journal,
                "pub_year": year,
                "pub_date": " ".join(fields.get("DA") or fields.get("PY") or []).strip()[:24],
                "authors": authors,
                "institutions": insts,
                "keywords": kws,
                "abstract": " ".join(fields.get("AB") or fields.get("N2") or []).strip(),
                "fund_raw": " ".join(fields.get("FU") or []).strip(),
                "citations": 0,
                "downloads": 0,
                "doi": " ".join(fields.get("DO") or []).strip(),
                "cnki_url": " ".join(fields.get("UR") or []).strip(),
            }
        )
    return records


def _parse_cssci_txt(text: str) -> List[Dict[str, Any]]:
    """Parse CSSCI exported plain text (【来源篇名】 / 【来源作者】 / 【机构名称】 / 【期刊】 / 【关键词】)."""
    records: List[Dict[str, Any]] = []
    blocks = re.split(r"(?=【来源篇名】)", text)
    for blk in blocks:
        if "【来源篇名】" not in blk:
            continue
        def _grab(tag: str) -> str:
            m = re.search(rf"【{tag}】([^\n【]*)", blk)
            return m.group(1).strip() if m else ""

        m_ref_blk = re.search(r"【参考文献】\s*([\s\S]*?)(?=\n\s*【|$)", blk)
        parsed_refs = parse_cssci_references(m_ref_blk.group(1)) if m_ref_blk else []

        title = _grab("来源篇名")
        if not title:
            continue
        journal = _grab("期刊")
        authors = _split_authors(_grab("来源作者").replace("/", ";"))
        insts = _split_multi(_grab("机构名称").replace("/", ";"))
        kws = _split_keywords(_grab("关键词").replace("/", ";"))
        year = _parse_year(_grab("年代卷期") or _grab("发表时间"))
        fund = _grab("基金项目")
        records.append(
            {
                "title": title,
                "journal_name": journal,
                "pub_year": year,
                "pub_date": _grab("年代卷期")[:24],
                "authors": authors,
                "institutions": insts,
                "keywords": kws,
                "abstract": _grab("摘要"),
                "fund_raw": fund,
                "citations": 0,
                "downloads": 0,
                "doi": "",
                "cnki_url": "",
                "references": parsed_refs,
            }
        )
    return records


def _parse_cnki_custom_txt(text: str) -> List[Dict[str, Any]]:
    """Parse CNKI '自定义' / '查新' text format with Chinese labels like Title-题名 / Author-作者 / Organ-单位."""
    records: List[Dict[str, Any]] = []
    blocks = re.split(r"(?m)^(?=SrcDatabase-|Title-题名:|题名[:：])", text)
    for blk in blocks:
        blk = blk.strip()
        if not blk:
            continue
        kv: Dict[str, str] = {}
        for line in blk.splitlines():
            m = re.match(r"^(?:[A-Za-z]+-)?([\u4e00-\u9fa5A-Za-z0-9/]+)[:：]\s*(.*)$", line.strip())
            if m:
                kv[m.group(1).strip()] = m.group(2).strip()
        title = kv.get("题名") or kv.get("篇名") or kv.get("Title") or ""
        if not title:
            continue
        journal = kv.get("来源") or kv.get("文献来源") or kv.get("期刊") or kv.get("Source") or ""
        year = _parse_year(kv.get("年") or kv.get("发表时间") or kv.get("PubTime") or "")
        records.append(
            {
                "title": title,
                "journal_name": journal,
                "pub_year": year,
                "pub_date": (kv.get("发表时间") or kv.get("PubTime") or str(year or ""))[:24],
                "authors": _split_authors(kv.get("作者") or kv.get("Author") or ""),
                "institutions": _split_multi(kv.get("单位") or kv.get("机构") or kv.get("Organ") or ""),
                "keywords": _split_keywords(kv.get("关键词") or kv.get("Keyword") or ""),
                "abstract": kv.get("摘要") or kv.get("Summary") or "",
                "fund_raw": kv.get("基金") or kv.get("Fund") or "",
                "citations": _parse_int(kv.get("被引") or kv.get("被引频次") or 0),
                "downloads": _parse_int(kv.get("下载") or kv.get("下载频次") or 0),
                "doi": kv.get("DOI") or kv.get("doi") or "",
                "cnki_url": kv.get("链接") or kv.get("网址") or kv.get("URL") or "",
            }
        )
    return records


def _parse_bibtex(text: str) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    entries = re.split(r"(?m)^@\w+\s*\{", text)
    for ent in entries[1:]:
        def _field(name: str) -> str:
            m = re.search(rf"\b{name}\s*=\s*(?:\{{([^{{}}]*)\}}|\"([^\"]*)\"|(\d+))", ent, re.IGNORECASE)
            if not m:
                return ""
            return (m.group(1) or m.group(2) or m.group(3) or "").strip()

        title = _field("title")
        if not title:
            continue
        records.append(
            {
                "title": title,
                "journal_name": _field("journal") or _field("booktitle"),
                "pub_year": _parse_year(_field("year")),
                "pub_date": _field("year"),
                "authors": _split_authors(_field("author").replace(" and ", ";")),
                "institutions": _split_multi(_field("address") or _field("affiliation") or _field("institution")),
                "keywords": _split_keywords(_field("keywords")),
                "abstract": _field("abstract"),
                "fund_raw": _field("funding") or _field("note"),
                "citations": 0,
                "downloads": 0,
                "doi": _field("doi"),
                "cnki_url": _field("url"),
            }
        )
    return records


_HEADER_ALIASES = {
    "title": ["题名", "篇名", "标题", "论文题目", "title", "来源篇名"],
    "journal": ["来源", "文献来源", "期刊", "刊名", "期刊名称", "journal", "source", "出版物"],
    "authors": ["作者", "来源作者", "第一作者", "author", "authors"],
    "institutions": ["单位", "机构", "作者单位", "机构名称", "第一单位", "institution", "affiliation", "organ"],
    "pub_date": ["发表时间", "发表日期", "出版日期", "日期", "pubtime", "date"],
    "pub_year": ["年", "年份", "出版年", "发表年", "year", "年代卷期"],
    "keywords": ["关键词", "主题词", "keyword", "keywords"],
    "abstract": ["摘要", "summary", "abstract"],
    "fund": ["基金", "基金项目", "资助基金", "fund", "funding"],
    "citations": ["被引", "被引频次", "被引次数", "citation", "citations"],
    "downloads": ["下载", "下载频次", "下载次数", "download", "downloads"],
    "doi": ["doi"],
    "url": ["链接", "网址", "url", "原文链接", "知网链接"],
    "issue": ["期", "期号", "卷期", "issue"],
    "pages": ["页码", "起止页", "pages"],
    "column_name": ["栏目", "专栏", "column"],
}


def _map_tabular_headers(headers: List[str]) -> Dict[str, int]:
    col_map: Dict[str, int] = {}
    norm = [re.sub(r"[\s\-_]+", "", str(h or "").strip()).lower() for h in headers]
    for canon, aliases in _HEADER_ALIASES.items():
        for alias in aliases:
            a_low = alias.lower()
            for idx, h in enumerate(norm):
                if h == a_low or (len(a_low) >= 2 and a_low in h and canon not in col_map):
                    col_map[canon] = idx
                    break
            if canon in col_map:
                break
    return col_map


def _rows_to_records(headers: List[str], rows: List[List[Any]]) -> List[Dict[str, Any]]:
    col = _map_tabular_headers(headers)
    if "title" not in col:
        return []
    out: List[Dict[str, Any]] = []
    for row in rows:
        def _val(key: str) -> str:
            idx = col.get(key)
            if idx is None or idx >= len(row) or row[idx] is None:
                return ""
            return str(row[idx]).strip()

        title = _val("title")
        if not title:
            continue
        pub_date = _val("pub_date")
        year = _parse_year(_val("pub_year") or pub_date)
        out.append(
            {
                "title": title,
                "journal_name": _val("journal"),
                "pub_year": year,
                "pub_date": (pub_date or str(year or ""))[:24],
                "authors": _split_authors(_val("authors")),
                "institutions": _split_multi(_val("institutions")),
                "keywords": _split_keywords(_val("keywords")),
                "abstract": _val("abstract"),
                "fund_raw": _val("fund"),
                "citations": _parse_int(_val("citations")),
                "downloads": _parse_int(_val("downloads")),
                "doi": _val("doi"),
                "cnki_url": _val("url"),
                "issue": _val("issue")[:24],
                "pages": _val("pages")[:32],
                "column_name": _val("column_name")[:80],
            }
        )
    return out


def parse_uploaded_file(filename: str, raw_bytes: bytes) -> Tuple[str, List[Dict[str, Any]]]:
    """Auto-detect and parse CNKI/CSSCI/Excel/CSV/RIS/BibTeX/ZIP bytes into normalized records."""
    fname = (filename or "upload.txt").lower()
    if fname.endswith(".zip"):
        all_recs: List[Dict[str, Any]] = []
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            for info in zf.infolist():
                if info.is_dir() or info.filename.startswith("__MACOSX/"):
                    continue
                if info.file_size > 30 * 1024 * 1024:
                    continue
                _, sub_recs = parse_uploaded_file(info.filename, zf.read(info.filename))
                all_recs.extend(sub_recs)
        return "zip_bundle", all_recs

    if fname.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if len(all_rows) < 2:
            return "xlsx", []
        # Find header row within first 5 rows (CNKI exports sometimes put a banner row at row 1)
        header_idx = 0
        for idx in range(min(5, len(all_rows))):
            if _map_tabular_headers([str(c or "") for c in all_rows[idx]]).get("title") is not None:
                header_idx = idx
                break
        headers = [str(c or "") for c in all_rows[header_idx]]
        data_rows = [list(r) for r in all_rows[header_idx + 1 :]]
        return "xlsx", _rows_to_records(headers, data_rows)

    text = _decode_bytes(raw_bytes)
    if fname.endswith(".csv") or fname.endswith(".tsv"):
        delim = "\t" if fname.endswith(".tsv") or ("\t" in text.splitlines()[0] if text.splitlines() else False) else ","
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        all_rows = list(reader)
        if len(all_rows) < 2:
            return "csv", []
        return "csv", _rows_to_records(all_rows[0], all_rows[1:])

    if fname.endswith(".ris") or re.search(r"(?m)^TY\s+-\s+", text):
        return "ris", _parse_ris(text)
    if fname.endswith(".bib") or re.search(r"(?m)^@\w+\s*\{", text):
        return "bibtex", _parse_bibtex(text)
    if "【来源篇名】" in text:
        return "cssci_txt", _parse_cssci_txt(text)
    if re.search(r"(?m)^RT\s+", text) or re.search(r"(?m)^T1\s+", text):
        return "cnki_refworks", _parse_refworks_or_noteexpress(text)
    if re.search(r"(?m)^(?:Title-)?题名[:：]", text):
        return "cnki_custom_txt", _parse_cnki_custom_txt(text)

    # Fallback: try tab/comma separated text
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) >= 2 and ("\t" in lines[0] or "," in lines[0]):
        delim = "\t" if "\t" in lines[0] else ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        recs = _rows_to_records(rows[0], rows[1:])
        if recs:
            return "delimited_txt", recs
    return "unknown", []


# ---------------------------------------------------------------------------
# Classification & Persistence
# ---------------------------------------------------------------------------

_EMPIRICAL_RE = re.compile(
    r"(?:实证|问卷|访谈|半结构|调研|调查研究|抽样|实验|文献计量|知识图谱|共词|引文分析|回归|结构方程|SEM|面板数据|DID|fsQCA|德尔菲|PMC指数|文本挖掘|内容分析|主题模型|LDA|BERTopic|量化分析|数据挖掘|鉴别效能|效能评价|测度|统计与分析|分布特征)",
    re.IGNORECASE,
)
_THEORY_RE = re.compile(
    r"(?:理论建构|理论逻辑|逻辑机理|研究范式|范式转型|自主知识体系|本质之辨|学理|概念|价值追问|媒介考古|场域|符号互动|行动者网络|传播循环|学科建设|建制化|哲学|思辨|元研究|重构|本体)",
    re.IGNORECASE,
)
_POLICY_RE = re.compile(
    r"(?:十五五|十四五|规划解读|引导政策|产业政策|立法|条例|法规|政策研究|政策文本|出版强国|主题出版|意识形态|社会效益|主流价值|国家创新体系|高质量发展|文化强国|中国式.*现代化|战略|监管|治理转型|多元共治|风险治理)",
    re.IGNORECASE,
)
_EDUCATION_RE = re.compile(
    r"(?:人才培养|专业学位|出版硕士|出版博士|出版教育|高等教育|出版专业|教材建设|数字教材|智慧教材|教学|课程|产教融合|青年编辑.*成长|职业成长|职业发展|人才队伍|编辑人才)",
    re.IGNORECASE,
)
_EDITORIAL_MISC_RE = re.compile(
    r"(?:^(?:专题序|卷首语|编者按|述评|综述|研究综述|年度综述|书单|阅读推荐|补遗|补充|关于《.*》的)|(?:研究综述|论坛综述|会议综述|年度研究综述)$)",
    re.IGNORECASE,
)


_COL_NOISE_RE = re.compile(
    r"(?:书讯|新书推荐|好书推荐|征稿|启事|广告|资讯|简讯|动态|业界动态|卷首语?|编者按|本刊声明|目录)",
    re.IGNORECASE,
)
_COL_PUB_CUE_RE = re.compile(
    r"(?:出版|编辑|版权|著作权|期刊|书业|书店|发行|教材|阅读|印制|印刷|古籍|辞书)",
    re.IGNORECASE,
)


def classify_cn_work(
    title: str,
    keywords: List[str],
    abstract: str,
    layer: str,
    journal_name: str = "",
    column_name: str = "",
    data_tier: str = "full_meta",
) -> Dict[str, Any]:
    t = (title or "").strip()
    col = (column_name or "").strip()
    clean_kws = sanitize_keywords(keywords or [])
    kw_str = " ".join(clean_kws)
    t_kw = f"{t} {kw_str}"
    t_kw_col = f"{t} {kw_str} {col}"
    full_text = f"{t} {kw_str} {col} {abstract or ''}"
    low_full = full_text.lower()
    norm_j = normalize_journal_name(journal_name or "")
    is_hybrid_l2 = (layer == "cn_l2_general") and (norm_j in HYBRID_FILTER_JOURNALS)

    # 1. Paper-level publishing relevance (decoupled from channel tier for hybrid L2, L3, L4!)
    has_direct_anchor = bool(CN_PUB_DIRECT_RE.search(t_kw))
    has_pub_anchor = bool(CN_PUB_ANCHOR_RE.search(t_kw)) or len(CN_PUB_ANCHOR_RE.findall(full_text)) >= 2
    has_col_pub_cue = bool(col and _COL_PUB_CUE_RE.search(col))
    is_pure_lib = bool(CN_L3_EXCLUDE_RE.search(t)) and not bool(CN_PUB_ANCHOR_RE.search(t))
    is_pure_comm = bool(CN_L4_EXCLUDE_RE.search(t)) and not bool(CN_PUB_ANCHOR_RE.search(t))

    if len(t) < 4 or CN_NOISE_TITLE_RE.search(t):
        pub_relevance = "noise"
        scope_class = "exclude_noise"
        scope_reason = "非研究条目（卷首语/专题序/书讯/征稿/目录/书单）"
    elif layer == "cn_l1_core" or (layer == "cn_l2_general" and not is_hybrid_l2):
        # Pure publishing channels: check whether direct publishing or cross-disciplinary publishing
        if is_pure_comm and not has_pub_anchor:
            pub_relevance = "reference"
            scope_class = "out_of_scope"
            scope_reason = "出版刊内纯影视/政务新媒体非出版条目（保留在参照库）"
        elif has_direct_anchor or layer == "cn_l1_core":
            pub_relevance = "direct"
            scope_class = "core_publishing"
            scope_reason = "出版专业刊直接研究论文"
        else:
            pub_relevance = "cross"
            scope_class = "core_publishing"
            scope_reason = "出版专业普刊交叉研究论文"
    elif is_hybrid_l2:
        # Hybrid general media/publishing journals (e.g. 新闻研究导刊 / 今传媒 / 采写编): paper-level boundary filter!
        if (has_pub_anchor or (has_col_pub_cue and not is_pure_comm)) and not is_pure_comm and not is_pure_lib:
            pub_relevance = "direct" if has_direct_anchor else "cross"
            scope_class = "core_publishing"
            scope_reason = "传媒综合普刊按论文级出版锚点纳入"
        else:
            pub_relevance = "reference"
            scope_class = "out_of_scope"
            scope_reason = "传媒综合普刊非出版论文（保留在新传参照库供开放检索，不计入出版核心）"
    elif layer == "cn_l3_lis":
        if has_pub_anchor and not is_pure_lib:
            pub_relevance = "direct" if has_direct_anchor else "cross"
            scope_class = "core_publishing"
            scope_reason = "L3 图情交叉刊按论文级出版锚点纳入"
        else:
            pub_relevance = "reference"
            scope_class = "out_of_scope"
            scope_reason = "L3 图情交叉刊偏馆务/档案/纯情报（保留在全库参照检索）"
    else:  # cn_l4_comm
        if has_pub_anchor and not is_pure_comm:
            pub_relevance = "direct" if has_direct_anchor else "cross"
            scope_class = "core_publishing"
            scope_reason = "L4 新传刊按论文级出版锚点纳入（如书刊/网文/书籍史/版权）"
        else:
            pub_relevance = "reference"
            scope_class = "out_of_scope"
            scope_reason = "L4 新传参照论文（保留在新传开放检索库）"

    # 2. Article Type (separating empirical / theoretical research from policy / industry / education / editorial)
    has_rich_text = bool(len(abstract or "") >= 15 or clean_kws)
    if pub_relevance == "noise" or _EDITORIAL_MISC_RE.search(t) or (col and _COL_NOISE_RE.search(col)):
        article_type = "editorial_misc"
    elif _EMPIRICAL_RE.search(full_text):
        article_type = "empirical"
    elif _EDUCATION_RE.search(t_kw_col):
        article_type = "education"
    elif _POLICY_RE.search(t_kw_col):
        article_type = "policy"
    elif _THEORY_RE.search(full_text):
        article_type = "theoretical"
    elif data_tier == "toc_catalog" and not has_rich_text:
        article_type = "toc_pending"
    else:
        article_type = "industry"

    # 3. Primary Research Object (honest 'general_pub' fallback — never misattribute unmatched titles to 'institution'!)
    research_object = "other_comm"
    if pub_relevance in ("direct", "cross"):
        best_obj = "general_pub"
        best_score = 0
        for ocode, _, okws in CN_RESEARCH_OBJECTS:
            if not okws:
                continue
            # Title hits weighted 2x, keywords/column 1x
            score = sum(2 for k in okws if k.lower() in t.lower()) + sum(1 for k in okws if k.lower() in f"{kw_str} {col}".lower())
            if score == 0:
                score = sum(1 for k in okws if k.lower() in low_full)
            if score > best_score:
                best_score = score
                best_obj = ocode
        research_object = best_obj

    # 4. Research Orientation (aligned 1:1 with International Frontier Workspace; toc_pending excluded from denominator)
    if article_type == "empirical":
        research_orientation = "empirical_publishing_system"
    elif article_type == "policy":
        research_orientation = "policy_industry_governance"
    elif article_type == "theoretical":
        research_orientation = "theory_critique"
    elif article_type == "toc_pending":
        research_orientation = "toc_pending"
    else:
        research_orientation = "practice_workflow"

    # 5. Multi-label Domains, Topics, Methods, Disciplines, Theories
    domains = [code for code, _, _, kws in CN_DOMAINS if any(k.lower() in low_full for k in kws)]
    topics = [code for code, _, _, kws in CN_TOPICS if any(k.lower() in low_full for k in kws)]
    methods = [code for code, _, pats in CN_METHODS if any(re.search(p, full_text, re.IGNORECASE) for p in pats)]
    disciplines = [code for code, _, kws in CN_DISCIPLINES if any(k.lower() in low_full for k in kws)]
    if pub_relevance in ("direct", "cross") and "publishing" not in disciplines:
        disciplines.insert(0, "publishing")
    if layer == "cn_l4_comm" and "communication" not in disciplines:
        disciplines.append("communication")
    if layer == "cn_l3_lis" and "lis" not in disciplines:
        disciplines.append("lis")
    theories = [code for code, _, kws in CN_THEORIES if any(k.lower() in low_full for k in kws)]

    return {
        "pub_relevance": pub_relevance,
        "scope_class": scope_class,
        "scope_reason": scope_reason,
        "article_type": article_type,
        "research_object": research_object,
        "research_orientation": research_orientation,
        "domains": domains,
        "topics": topics,
        "methods": methods,
        "disciplines": disciplines,
        "theories": theories,
    }


_TITLE_FOOTNOTE_SUP_RE = re.compile(
    r"<sup\b[^>]*>\s*(?:<xref\b[^>]*>.*?</xref>|[*†‡§]+|\[?\d{1,2}\]?)\s*</sup>|<xref\b[^>]*>.*?</xref>",
    re.I | re.S,
)
_TITLE_TRUNCATED_TAG_RE = re.compile(
    r"(?:<sup\b[^>]*>\s*)?<(?:sup|xref|bold|b|i|em|strong|span|font|sub|div|p|br)\b[^>]*$|<sup\b[^>]*>\s*<xref\b.*$",
    re.I | re.S,
)
_TITLE_BLOCK_TAG_RE = re.compile(
    r"</?(?:div|p|br)\b[^>]*>|#br#",
    re.I,
)
_TITLE_HTML_TAG_RE = re.compile(
    r"</?(?:bold|b|i|em|strong|span|font|xref|sub|sup|small|u)\b[^>]*>",
    re.I,
)
_TITLE_RETRACT_TAG_RE = re.compile(r"\s*【[^】]*(?:撤稿|学术不端)[^】]*】\s*$")
_TITLE_TRAILING_MARK_RE = re.compile(r"\s*[*†‡]+\s*$")


def clean_cn_title(title: str) -> str:
    """Strip inline OA footnote/formatting HTML tags (including truncated meta-tag tails) and trailing asterisks from CN titles."""
    s = (title or "").strip()
    if not s:
        return ""
    s = _TITLE_FOOTNOTE_SUP_RE.sub("", s)
    s = _TITLE_TRUNCATED_TAG_RE.sub("", s)
    s = _TITLE_BLOCK_TAG_RE.sub(" ", s)
    s = _TITLE_HTML_TAG_RE.sub("", s)
    s = _TITLE_TRAILING_MARK_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_title_for_dedup(title: str) -> str:
    """Canonicalize title for dedup: strip OA HTML tags/retraction suffixes, apply NFKC (fullwidth/Roman numerals), strip punctuation."""
    t = clean_cn_title(title or "")
    t = _TITLE_RETRACT_TAG_RE.sub("", t)
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"[\s\W_]+", "", t.lower())


def _dedup_key(title: str, journal_name: str, pub_year: int, issue_suffix: str = "") -> str:
    norm_t = _norm_title_for_dedup(title)
    norm_j = re.sub(r"[\s\W_]+", "", unicodedata.normalize("NFKC", journal_name or "").lower())
    raw = f"{norm_t}|{norm_j}|{pub_year}"
    if issue_suffix:
        raw += f"|iss:{re.sub(r'[^0-9a-zA-Z]+', '', issue_suffix).lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fa5]", text or ""))


def _prefer_list(existing: List[str], incoming: List[str]) -> List[str]:
    """Merge list metadata non-destructively, preferring CJK-rich and non-empty lists."""
    if not incoming:
        return existing
    if not existing:
        return incoming
    inc_cjk = sum(1 for x in incoming if _has_cjk(x))
    ext_cjk = sum(1 for x in existing if _has_cjk(x))
    if inc_cjk > ext_cjk:
        return incoming
    if ext_cjk > inc_cjk:
        return existing
    return incoming if len(incoming) >= len(existing) else existing


def _norm_author_tokens(authors: List[str]) -> Tuple[set[str], str]:
    toks: set[str] = set()
    parts: List[str] = []
    for x in authors or []:
        cleaned = re.sub(r"[\s\d\.\·\-\*\(\)（）&;#\ue000-\uf8ff]+", "", str(x or "")).lower()
        cleaned = re.sub(r"(?:主编|编译|整理|记者|著|译|编|校|注)$", "", cleaned)
        if cleaned:
            toks.add(cleaned)
            parts.append(cleaned)
    return toks, "".join(parts)


def _prefer_authors(existing: List[str], incoming: List[str]) -> List[str]:
    """Merge author lists cleanly, preferring de-duplicated CJK names without PUA glyphs, single-char splits, or internal spaces."""
    if not incoming:
        return existing
    if not existing:
        return incoming

    def _auth_quality(lst: List[str]) -> Tuple[int, int, int, int, int, int]:
        has_pua = any(re.search(r"[\ue000-\uf8ff]", str(x)) for x in lst)
        single_cjk = sum(1 for x in lst if len(str(x).strip()) == 1 and _has_cjk(str(x)))
        cjk_count = sum(1 for x in lst if _has_cjk(str(x)))
        cjk_with_space = sum(1 for x in lst if _has_cjk(str(x)) and " " in str(x).strip())
        dup_items = len(lst) - len({re.sub(r"\s+", "", str(x)) for x in lst})
        return (
            0 if has_pua else 1,
            -dup_items,
            -single_cjk if cjk_count > 0 else 0,
            -cjk_with_space,
            cjk_count,
            len(lst),
        )

    return incoming if _auth_quality(incoming) > _auth_quality(existing) else existing


def _authors_disjoint(a1: List[str], a2: List[str]) -> bool:
    s1, b1 = _norm_author_tokens(a1)
    s2, b2 = _norm_author_tokens(a2)
    if not (s1 and s2):
        return False
    if not s1.isdisjoint(s2):
        return False
    if b1 and b2 and (b1 == b2 or (min(len(b1), len(b2)) >= 2 and (b1 in b2 or b2 in b1))):
        return False
    return True


_FUND_CAPABLE_FORMATS = {
    "xlsx",
    "csv",
    "delimited_txt",
    "cnki_refworks",
    "cssci_txt",
    "cnki_custom_txt",
    "ris",
    "bibtex",
    "zip_bundle",
    "official_oa",
    "official_oa_v23_seed",
    "official_oa_fund_v26_seed",
}


def _fetch_existing_works_map(conn: Any, dkeys: List[str]) -> Dict[str, Dict[str, Any]]:
    """Batch-load existing cn_works rows keyed by dedup_key to avoid per-row SELECT round-trips."""
    out: Dict[str, Dict[str, Any]] = {}
    uniq = list(dict.fromkeys(k for k in dkeys if k))
    for i in range(0, len(uniq), 450):
        part = uniq[i : i + 450]
        ph = ",".join("?" for _ in part)
        rows = conn.execute(
            f"""
            SELECT id, dedup_key, pub_date, authors_json, institutions_json, first_institution, province,
                   keywords_json, abstract, fund_raw, fund_checked, citations, downloads, doi, cnki_url,
                   issue, pages, column_name, data_tier
            FROM cn_works WHERE dedup_key IN ({ph})
            """,
            part,
        ).fetchall()
        for row in rows:
            out[row["dedup_key"]] = dict(row)
    return out


_JUNCTION_SPECS: List[Tuple[str, str]] = [
    ("cn_work_authors", "INSERT OR IGNORE INTO cn_work_authors (work_id, author_name, author_order) VALUES (?, ?, ?)"),
    ("cn_work_institutions", "INSERT OR IGNORE INTO cn_work_institutions (work_id, institution_name, province, inst_type, inst_order) VALUES (?, ?, ?, ?, ?)"),
    ("cn_work_keywords", "INSERT OR IGNORE INTO cn_work_keywords (work_id, keyword) VALUES (?, ?)"),
    ("cn_work_domains", "INSERT OR IGNORE INTO cn_work_domains (work_id, domain_code) VALUES (?, ?)"),
    ("cn_work_topics", "INSERT OR IGNORE INTO cn_work_topics (work_id, topic_code) VALUES (?, ?)"),
    ("cn_work_methods", "INSERT OR IGNORE INTO cn_work_methods (work_id, method_code) VALUES (?, ?)"),
    ("cn_work_disciplines", "INSERT OR IGNORE INTO cn_work_disciplines (work_id, discipline_code) VALUES (?, ?)"),
    ("cn_work_theories", "INSERT OR IGNORE INTO cn_work_theories (work_id, theory_code) VALUES (?, ?)"),
]


def _flush_junction_batches(conn: Any, updated_wids: List[int], pending_junc: Dict[int, Dict[str, List[Tuple[Any, ...]]]]) -> None:
    """Apply batched DELETEs for updated works and executemany INSERTs across all junction tables."""
    if updated_wids:
        for i in range(0, len(updated_wids), 450):
            part = updated_wids[i : i + 450]
            ph = ",".join("?" for _ in part)
            for tbl, _ in _JUNCTION_SPECS:
                conn.execute(f"DELETE FROM {tbl} WHERE work_id IN ({ph})", part)
    for tbl, ins_sql in _JUNCTION_SPECS:
        rows: List[Tuple[Any, ...]] = []
        for entry in pending_junc.values():
            rows.extend(entry[tbl])
        if rows:
            conn.executemany(ins_sql, rows)


def _normalize_edge_item(raw_item: Any) -> Optional[Dict[str, Any]]:
    """Normalize a compact seed ref, parsed ref dict, or raw citation string into unified DB edge fields."""
    if isinstance(raw_item, str):
        return parse_cn_reference_line(raw_item)
    if not isinstance(raw_item, dict):
        return None
    raw = str(raw_item.get("cited_raw") or raw_item.get("raw") or "").strip()
    title = str(raw_item.get("cited_title") or raw_item.get("t") or "").strip("《》 ").strip()
    ref_type = str(raw_item.get("ref_type") or raw_item.get("rt") or "journal").strip() or "journal"
    j_orig = str(raw_item.get("cited_journal_name") or raw_item.get("j") or "").strip()
    if ref_type == "book" and j_orig and title and j_orig.strip().lower() == title.strip().lower():
        j_orig = ""
    j_disp, j_norm, c_layer = normalize_cited_journal(j_orig, ref_type=ref_type) if j_orig else ("", "", "")
    nt = str(raw_item.get("cited_norm_title") or raw_item.get("nt") or "").strip() or norm_cited_title(title, raw)
    if not nt:
        return None
    ext_disc = classify_external_ref_discipline(title, j_disp or j_orig, raw, ref_type, c_layer)
    return {
        "cited_raw": (raw or title)[:500],
        "cited_title": (title or raw)[:240],
        "cited_norm_title": nt,
        "cited_authors": str(raw_item.get("cited_authors") or raw_item.get("a") or "")[:120],
        "cited_journal_name": j_disp,
        "cited_journal_norm": j_norm,
        "cited_layer": c_layer,
        "cited_year": int(raw_item.get("cited_year") or raw_item.get("y") or 0),
        "cited_doi": str(raw_item.get("cited_doi") or raw_item.get("d") or "").strip().lower()[:120],
        "ref_type": ref_type,
        "external_discipline": ext_disc,
    }


def _persist_pending_citation_edges(
    conn: Any,
    pending_refs: Dict[int, Tuple[str, str, int, List[Any]]],
) -> int:
    """Persist parsed citation edges into cn_citation_edges and mark citing cn_works as parsed."""
    if not pending_refs:
        return 0
    edge_rows: List[Tuple[Any, ...]] = []
    citing_wids: List[int] = []
    for wid, (jname, layer, pub_year, refs) in pending_refs.items():
        citing_wids.append(wid)
        for raw_it in refs:
            ed = _normalize_edge_item(raw_it)
            if not ed:
                continue
            edge_rows.append(
                (
                    wid,
                    jname,
                    layer,
                    int(pub_year or 0),
                    ed["cited_raw"],
                    ed["cited_title"],
                    ed["cited_norm_title"],
                    ed["cited_authors"],
                    ed["cited_journal_name"],
                    ed["cited_journal_norm"],
                    ed["cited_layer"],
                    int(ed["cited_year"] or 0),
                    ed["cited_doi"],
                    ed["ref_type"],
                    ed["external_discipline"],
                )
            )
    if edge_rows:
        conn.executemany(
            """
            INSERT OR IGNORE INTO cn_citation_edges (
                citing_work_id, citing_journal_name, citing_layer, citing_year,
                cited_raw, cited_title, cited_norm_title, cited_authors,
                cited_journal_name, cited_journal_norm, cited_layer, cited_year,
                cited_doi, ref_type, external_discipline
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            edge_rows,
        )
    for i in range(0, len(citing_wids), 400):
        part = citing_wids[i : i + 400]
        ph = ",".join("?" for _ in part)
        conn.execute(
            f"""
            UPDATE cn_works
            SET references_parsed = 1,
                references_count = (SELECT COUNT(*) FROM cn_citation_edges e WHERE e.citing_work_id = cn_works.id)
            WHERE id IN ({ph})
            """,
            part,
        )
    return len(edge_rows)


def resolve_cn_citation_links(conn: Any = None, chunk_size: int = 2000) -> Dict[str, int]:
    """Resolve cited_work_id links on cn_citation_edges against local cn_works (DOI + canonical title/journal/year)."""
    own_conn = conn is None
    cm = get_cn_frontier_db() if own_conn else None
    c = cm.__enter__() if cm is not None else conn
    try:
        pending = c.execute(
            """
            SELECT id, cited_doi, cited_journal_name, cited_year, cited_norm_title, cited_layer
            FROM cn_citation_edges
            WHERE cited_work_id IS NULL AND (cited_doi != '' OR (cited_layer != '' AND cited_norm_title != ''))
            """
        ).fetchall()
        if not pending:
            return {"checked": 0, "resolved": 0}

        wanted_dois = {r["cited_doi"] for r in pending if r["cited_doi"]}
        wanted_tj = {(r["cited_journal_name"], r["cited_norm_title"]) for r in pending if r["cited_layer"] and r["cited_journal_name"] and r["cited_norm_title"]}
        if not wanted_dois and not wanted_tj:
            return {"checked": len(pending), "resolved": 0}

        doi_map: Dict[str, int] = {}
        tj_cands: Dict[Tuple[str, str], List[Tuple[int, int, int]]] = {}
        wanted_journals = {jn for jn, _ in wanted_tj}
        cur = c.execute("SELECT id, journal_name, pub_year, title, LOWER(TRIM(doi)) AS ldoi, data_tier FROM cn_works")
        while True:
            batch = cur.fetchmany(4000)
            if not batch:
                break
            for row in batch:
                wid = int(row["id"])
                ldoi = (row["ldoi"] or "").strip()
                if ldoi and ldoi in wanted_dois and ldoi not in doi_map:
                    doi_map[ldoi] = wid
                if wanted_tj:
                    jn = normalize_journal_name(row["journal_name"] or "")
                    if jn in wanted_journals:
                        nt = norm_cited_title(clean_cn_title(row["title"] or ""))
                        key = (jn, nt)
                        if key in wanted_tj:
                            tier_rank = 1 if row["data_tier"] == "full_meta" else 0
                            tj_cands.setdefault(key, []).append((int(row["pub_year"] or 0), tier_rank, wid))

        updates: List[Tuple[int, int]] = []
        for r in pending:
            matched_id = 0
            doi = r["cited_doi"]
            if doi and doi in doi_map:
                matched_id = doi_map[doi]
            else:
                cands = tj_cands.get((r["cited_journal_name"], r["cited_norm_title"]))
                if cands:
                    cy = int(r["cited_year"] or 0)
                    if cy > 0:
                        exact = [cnd for cnd in cands if cnd[0] == cy]
                        if exact:
                            exact.sort(key=lambda x: (-x[1], x[2]))
                            matched_id = exact[0][2]
                        else:
                            near = [cnd for cnd in cands if abs(cnd[0] - cy) <= 1 and cnd[0] > 0]
                            if near:
                                near.sort(key=lambda x: (abs(x[0] - cy), -x[1], x[2]))
                                matched_id = near[0][2]
                    elif len(cands) == 1:
                        matched_id = cands[0][2]
            if matched_id:
                updates.append((matched_id, int(r["id"])))

        for i in range(0, len(updates), chunk_size):
            c.executemany("UPDATE cn_citation_edges SET cited_work_id = ? WHERE id = ?", updates[i : i + chunk_size])
        return {"checked": len(pending), "resolved": len(updates)}
    finally:
        if cm is not None:
            cm.__exit__(None, None, None)


def persist_cn_records(
    records: List[Dict[str, Any]],
    filename: str,
    source_format: str,
    default_layer: str = "",
    note: str = "",
    batch_id: Optional[int] = None,
    data_tier: str = "full_meta",
) -> Dict[str, Any]:
    """Persist normalized Chinese paper records with smart non-destructive deduplication & enrichment."""
    now = _now()
    inserted = 0
    updated = 0
    skipped = 0
    layer_counts: Dict[str, int] = {}

    prefetch_keys: List[str] = []
    for rec in records:
        t0 = clean_cn_title(rec.get("title") or "")
        j0 = normalize_journal_name(rec.get("journal_name") or "")
        if t0 and j0:
            prefetch_keys.append(_dedup_key(t0, j0, int(rec.get("pub_year") or 0)))

    with get_cn_frontier_db() as conn:
        if batch_id is None:
            cur = conn.execute(
                """
                INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
                VALUES (?, ?, ?, 0, 0, 0, ?, ?)
                """,
                (filename[:180], source_format[:40], len(records), note[:240], now),
            )
            batch_id = int(cur.lastrowid)
        else:
            conn.execute(
                "UPDATE cn_import_batches SET total_parsed = total_parsed + ? WHERE id = ?",
                (len(records), batch_id),
            )

        journal_cache: Dict[str, Dict[str, Any]] = {
            r["name"]: dict(r)
            for r in conn.execute("SELECT id, name, layer, core_tier, enabled FROM cn_journals").fetchall()
        }
        existing_map = _fetch_existing_works_map(conn, prefetch_keys)
        updated_wids: set[int] = set()
        pending_junc: Dict[int, Dict[str, List[Tuple[Any, ...]]]] = {}
        pending_refs: Dict[int, Tuple[str, str, int, List[Any]]] = {}

        for rec in records:
            title = clean_cn_title(rec.get("title") or "")
            jname = normalize_journal_name(rec.get("journal_name") or "")
            if not title or not jname:
                skipped += 1
                continue

            jrow = journal_cache.get(jname)
            if not jrow:
                g_layer, g_tier = (default_layer, "普刊/待核") if default_layer in ("cn_l1_core", "cn_l2_general", "cn_l3_lis", "cn_l4_comm") else guess_journal_layer(jname)
                jcur = conn.execute(
                    """
                    INSERT INTO cn_journals (name, issn, layer, core_tier, publisher, enabled, note, created_at, updated_at)
                    VALUES (?, '', ?, ?, '', 1, '导入时自动识别建档，可在后台调整层级', ?, ?)
                    """,
                    (jname, g_layer, g_tier, now, now),
                )
                jrow = {"id": int(jcur.lastrowid), "name": jname, "layer": g_layer, "core_tier": g_tier, "enabled": 1}
                journal_cache[jname] = jrow

            layer = jrow["layer"]
            core_tier = jrow.get("core_tier") or ""
            pub_year = int(rec.get("pub_year") or 0)
            pub_date = str(rec.get("pub_date") or "")[:24]
            issue = str(rec.get("issue") or "").strip()[:24]
            pages = str(rec.get("pages") or "").strip()[:32]
            column_name = str(rec.get("column_name") or "").strip()[:80]
            rec_tier = str(rec.get("data_tier") or data_tier or "full_meta")
            authors = [a for a in (rec.get("authors") or []) if a]
            raw_insts = [i for i in (rec.get("institutions") or []) if i]
            norm_insts: List[str] = []
            seen_i = set()
            for ri in raw_insts:
                ni = normalize_institution(ri)
                if ni and ni not in seen_i:
                    seen_i.add(ni)
                    norm_insts.append(ni)
            first_inst = norm_insts[0] if norm_insts else ""
            province = (rec.get("province") or "").strip()
            if not province:
                for ri in raw_insts + norm_insts:
                    province = infer_province(ri)
                    if province:
                        break
            inst_type = infer_inst_type(first_inst)
            keywords = sanitize_keywords(rec.get("keywords") or [])
            abstract = (rec.get("abstract") or "").strip()
            fund_raw = (rec.get("fund_raw") or "").strip()
            citations = int(rec.get("citations") or 0)
            downloads = int(rec.get("downloads") or 0)
            doi = (rec.get("doi") or "").strip()
            cnki_url = (rec.get("cnki_url") or "").strip()

            # Upgrade tier automatically if rich metadata is present
            if rec_tier == "toc_catalog" and (len(abstract) >= 15 or norm_insts or keywords):
                rec_tier = "full_meta"
            is_ajcass = "ajcass.com" in cnki_url.lower()
            rec_fund_checked = (
                1
                if (
                    fund_raw
                    or rec.get("fund_checked")
                    or (source_format in _FUND_CAPABLE_FORMATS and rec_tier != "toc_catalog" and len(abstract) >= 15 and not is_ajcass)
                )
                else 0
            )

            dkey = _dedup_key(title, jname, pub_year)
            existing = existing_map.get(dkey)

            # Preserve genuinely distinct same-title-different-author papers in different issues (e.g. 20_同刊同年同题导入冲突)
            if existing and issue:
                ext_authors_chk = json.loads(existing["authors_json"] or "[]")
                ext_issue_chk = (existing["issue"] or "").strip()
                ext_tier_chk = (existing["data_tier"] or "full_meta").strip()
                if _authors_disjoint(ext_authors_chk, authors) and (
                    (ext_issue_chk and ext_issue_chk != issue)
                    or (not ext_issue_chk and ext_tier_chk != "full_meta")
                ):
                    dkey = _dedup_key(title, jname, pub_year, issue_suffix=issue)
                    existing = existing_map.get(dkey)
                    if existing is None:
                        row_iss = conn.execute(
                            """
                            SELECT id, dedup_key, pub_date, authors_json, institutions_json, first_institution, province,
                                   keywords_json, abstract, fund_raw, fund_checked, citations, downloads, doi, cnki_url,
                                   issue, pages, column_name, data_tier
                            FROM cn_works WHERE dedup_key = ?
                            """,
                            (dkey,),
                        ).fetchone()
                        if row_iss:
                            existing = dict(row_iss)
                            existing_map[dkey] = existing

            is_new_insert = existing is None
            if existing:
                wid = int(existing["id"])
                ext_authors = json.loads(existing["authors_json"] or "[]")
                ext_insts = json.loads(existing["institutions_json"] or "[]")
                ext_kws = sanitize_keywords(json.loads(existing["keywords_json"] or "[]"))

                best_authors = _prefer_authors(ext_authors, authors)
                best_insts = _prefer_list(ext_insts, norm_insts)
                best_kws = _prefer_list(ext_kws, keywords)
                best_first_inst = best_insts[0] if best_insts else (existing["first_institution"] or "")
                best_prov = province or (existing["province"] or "")
                if not best_prov:
                    for inst in best_insts:
                        best_prov = infer_province(inst)
                        if best_prov:
                            break
                best_inst_type = infer_inst_type(best_first_inst)
                best_cites = max(int(existing["citations"] or 0), citations)
                best_dl = max(int(existing["downloads"] or 0), downloads)
                ext_abs = existing["abstract"] or ""
                if ext_abs and abstract and conn.execute(
                        "SELECT 1 FROM cn_abstract_fills WHERE work_id=?", (wid,)).fetchone():
                    # A different text cannot inherit a previous source's publication licence.
                    best_abs = ext_abs
                elif abstract and (_has_cjk(abstract) and not _has_cjk(ext_abs)):
                    best_abs = abstract
                elif ext_abs and (_has_cjk(ext_abs) and not _has_cjk(abstract)):
                    best_abs = ext_abs
                else:
                    best_abs = abstract if len(abstract) > len(ext_abs) else ext_abs
                best_fund = fund_raw if len(fund_raw) > len(existing["fund_raw"] or "") else (existing["fund_raw"] or "")
                best_fund_checked = 1 if (int(existing["fund_checked"] or 0) or rec_fund_checked or bool(best_fund)) else 0
                best_doi = doi or (existing["doi"] or "")
                best_url = cnki_url or (existing["cnki_url"] or "")
                best_pub_date = pub_date if len(pub_date) > len(existing["pub_date"] or "") else (existing["pub_date"] or "")
                best_issue = issue or (existing["issue"] or "")
                best_pages = pages or (existing["pages"] or "")
                best_col = column_name or (existing["column_name"] or "")
                best_tier = "full_meta" if (existing["data_tier"] == "full_meta" or rec_tier == "full_meta") else "toc_catalog"

                cls = classify_cn_work(title, best_kws, best_abs, layer, journal_name=jname, column_name=best_col, data_tier=best_tier)
                best_fund_lvl = infer_fund_level(
                    best_fund,
                    fund_checked=bool(best_fund_checked),
                    data_tier=best_tier,
                    abstract=best_abs,
                )
                auth_json = json.dumps(best_authors, ensure_ascii=False)
                inst_json = json.dumps(best_insts, ensure_ascii=False)
                kw_json = json.dumps(best_kws, ensure_ascii=False)
                conn.execute(
                    """
                    UPDATE cn_works SET
                        journal_id = ?, journal_name = ?, layer = ?, core_tier = ?, pub_date = ?,
                        authors_json = ?, institutions_json = ?, first_institution = ?,
                        province = ?, inst_type = ?, keywords_json = ?,
                        citations = ?, downloads = ?, abstract = ?, fund_raw = ?, fund_checked = ?, fund_level = ?,
                        doi = ?, cnki_url = ?, issue = ?, pages = ?, column_name = ?, data_tier = ?,
                        pub_relevance = ?, article_type = ?, research_object = ?, research_orientation = ?,
                        disciplines_json = ?, theories_json = ?,
                        scope_class = ?, scope_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        jrow["id"], jname, layer, core_tier, best_pub_date,
                        auth_json, inst_json, best_first_inst,
                        best_prov, best_inst_type, kw_json,
                        best_cites, best_dl, best_abs, best_fund, best_fund_checked, best_fund_lvl,
                        best_doi, best_url, best_issue, best_pages, best_col, best_tier,
                        cls["pub_relevance"], cls["article_type"], cls["research_object"], cls["research_orientation"],
                        json.dumps(cls["disciplines"], ensure_ascii=False), json.dumps(cls["theories"], ensure_ascii=False),
                        cls["scope_class"], cls["scope_reason"], now, wid,
                    ),
                )
                existing_map[dkey] = {
                    "id": wid, "dedup_key": dkey, "pub_date": best_pub_date,
                    "authors_json": auth_json, "institutions_json": inst_json, "first_institution": best_first_inst,
                    "province": best_prov, "keywords_json": kw_json, "abstract": best_abs,
                    "fund_raw": best_fund, "fund_checked": best_fund_checked, "citations": best_cites, "downloads": best_dl,
                    "doi": best_doi, "cnki_url": best_url, "issue": best_issue, "pages": best_pages, "column_name": best_col,
                    "data_tier": best_tier,
                }
                authors = best_authors
                norm_insts = best_insts
                keywords = best_kws
                province = best_prov
                updated += 1
            else:
                fund_level = infer_fund_level(
                    fund_raw,
                    fund_checked=bool(rec_fund_checked),
                    data_tier=rec_tier,
                    abstract=abstract,
                )
                cls = classify_cn_work(title, keywords, abstract, layer, journal_name=jname, column_name=column_name, data_tier=rec_tier)
                auth_json = json.dumps(authors, ensure_ascii=False)
                inst_json = json.dumps(norm_insts, ensure_ascii=False)
                kw_json = json.dumps(keywords, ensure_ascii=False)
                wcur = conn.execute(
                    """
                    INSERT INTO cn_works (
                        dedup_key, title, journal_id, journal_name, layer, core_tier,
                        pub_year, pub_date, authors_json, institutions_json, first_institution,
                        province, inst_type, keywords_json, abstract, fund_raw, fund_checked, fund_level,
                        citations, downloads, doi, cnki_url, issue, pages, column_name, data_tier, doc_type,
                        pub_relevance, article_type, research_object, research_orientation,
                        disciplines_json, theories_json,
                        scope_class, scope_reason, human_final_scope, import_batch_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'article', ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?)
                    """,
                    (
                        dkey, title, jrow["id"], jname, layer, core_tier,
                        pub_year, pub_date, auth_json, inst_json, first_inst,
                        province, inst_type, kw_json,
                        abstract, fund_raw, rec_fund_checked, fund_level, citations, downloads, doi, cnki_url,
                        issue, pages, column_name, rec_tier,
                        cls["pub_relevance"], cls["article_type"], cls["research_object"], cls["research_orientation"],
                        json.dumps(cls["disciplines"], ensure_ascii=False), json.dumps(cls["theories"], ensure_ascii=False),
                        cls["scope_class"], cls["scope_reason"], batch_id, now, now,
                    ),
                )
                wid = int(wcur.lastrowid)
                existing_map[dkey] = {
                    "id": wid, "dedup_key": dkey, "pub_date": pub_date,
                    "authors_json": auth_json, "institutions_json": inst_json, "first_institution": first_inst,
                    "province": province, "keywords_json": kw_json, "abstract": abstract,
                    "fund_raw": fund_raw, "fund_checked": rec_fund_checked, "citations": citations, "downloads": downloads,
                    "doi": doi, "cnki_url": cnki_url, "issue": issue, "pages": pages, "column_name": column_name,
                    "data_tier": rec_tier,
                }
                inserted += 1

            if not is_new_insert:
                updated_wids.add(wid)

            pending_junc[wid] = {
                "cn_work_authors": [(wid, a, idx) for idx, a in enumerate(authors[:20], 1)],
                "cn_work_institutions": [
                    (wid, inst, infer_province(inst) or (province if idx == 1 else ""), infer_inst_type(inst), idx)
                    for idx, inst in enumerate(norm_insts[:10], 1)
                ],
                "cn_work_keywords": [(wid, kw) for kw in keywords[:15]],
                "cn_work_domains": [(wid, d) for d in cls["domains"]],
                "cn_work_topics": [(wid, tcode) for tcode in cls["topics"]],
                "cn_work_methods": [(wid, mcode) for mcode in cls["methods"]],
                "cn_work_disciplines": [(wid, dcode) for dcode in cls["disciplines"]],
                "cn_work_theories": [(wid, thcode) for thcode in cls["theories"]],
            }

            if rec.get("references"):
                pending_refs[wid] = (jname, layer, pub_year, list(rec.get("references") or []))

            layer_counts[layer] = layer_counts.get(layer, 0) + 1

        _flush_junction_batches(conn, list(updated_wids), pending_junc)
        if pending_refs:
            _persist_pending_citation_edges(conn, pending_refs)
            resolve_cn_citation_links(conn)

        conn.execute(
            "UPDATE cn_import_batches SET inserted_count = inserted_count + ?, updated_count = updated_count + ?, skipped_count = skipped_count + ? WHERE id = ?",
            (inserted, updated, skipped, batch_id),
        )
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "batch_id": batch_id,
        "filename": filename,
        "source_format": source_format,
        "total_parsed": len(records),
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "layer_counts": layer_counts,
    }


def import_cn_records(
    filename: str,
    raw_bytes: bytes,
    default_layer: str = "",
    note: str = "",
) -> Dict[str, Any]:
    fmt, records = parse_uploaded_file(filename, raw_bytes)
    return persist_cn_records(
        records=records,
        filename=filename,
        source_format=fmt,
        default_layer=default_layer,
        note=note,
    )


TOC_SEED_ID = "cnki_toc_20261217"
TOC_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{TOC_SEED_ID}.csv.gz"
TOC_PART2_SEED_ID = "cnki_toc_20261217_part2"
TOC_PART2_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{TOC_PART2_SEED_ID}.csv.gz"
OPEN_HIST_SEED_ID = "cn_open_2006_2023"
OPEN_HIST_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{OPEN_HIST_SEED_ID}.jsonl.gz"
ENRICH_SEED_ID = "cn_enrich_20261217"
ENRICH_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{ENRICH_SEED_ID}.jsonl.gz"
OA_V23_SEED_ID = "cn_oa_v23_20261217"
OA_V23_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{OA_V23_SEED_ID}.jsonl.gz"
OA_FUND_V26_SEED_ID = "cn_oa_fund_v26_20261217"
OA_FUND_V26_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{OA_FUND_V26_SEED_ID}.jsonl.gz"
BACKFILL_2006_2026_V27_SEED_ID = "cn_backfill_2006_2026_v27"
BACKFILL_2006_2026_V27_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{BACKFILL_2006_2026_V27_SEED_ID}.csv.gz"
OA_REFS_V28_SEED_ID = "cn_oa_refs_v28_20261218"
OA_REFS_V28_SEED_PATH = Path(__file__).resolve().parent / "seeds" / f"{OA_REFS_V28_SEED_ID}.jsonl.gz"


def _import_toc_csv_seed(
    seed_id: str,
    seed_path: Path,
    batch_note: str,
    force: bool = False,
    chunk_size: int = 2500,
) -> Dict[str, Any]:
    """Idempotently load a verified gzipped TOC catalog CSV seed in low-RAM chunks."""
    if not seed_path.is_file():
        return {"skipped": True, "reason": "seed_file_missing"}
    meta_key = f"seed_applied_{seed_id}"
    with get_cn_frontier_db() as conn:
        if not force:
            row = conn.execute("SELECT value FROM cn_meta WHERE key = ?", (meta_key,)).fetchone()
            if row and row["value"] == "1":
                return {"skipped": True, "reason": "already_applied"}
        cur = conn.execute(
            """
            INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
            VALUES (?, 'cnki_toc_seed', 0, 0, 0, 0, ?, ?)
            """,
            (f"{seed_id}.csv.gz", batch_note[:240], _now()),
        )
        batch_id = int(cur.lastrowid)

    total_ins = 0
    total_upd = 0
    total_skp = 0
    chunk: List[Dict[str, Any]] = []

    with gzip.open(seed_path, "rt", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yr = _parse_year(row.get("年份") or "")
            iss = (row.get("期号") or "").strip()
            pdate = f"{yr}-{iss.zfill(2)}" if (yr and iss.isdigit()) else (str(yr) if yr else "")
            chunk.append(
                {
                    "title": (row.get("题名") or "").strip(),
                    "journal_name": (row.get("期刊") or "").strip(),
                    "pub_year": yr,
                    "pub_date": pdate,
                    "authors": _split_authors(row.get("作者") or ""),
                    "institutions": [],
                    "keywords": [],
                    "abstract": "",
                    "fund_raw": "",
                    "citations": 0,
                    "downloads": 0,
                    "doi": "",
                    "cnki_url": "",
                    "issue": iss[:24],
                    "pages": (row.get("页码") or "").strip()[:32],
                    "column_name": (row.get("栏目") or "").strip()[:80],
                    "data_tier": "toc_catalog",
                }
            )
            if len(chunk) >= chunk_size:
                res = persist_cn_records(
                    chunk,
                    filename=f"{seed_id}.csv.gz",
                    source_format="cnki_toc_seed",
                    batch_id=batch_id,
                    data_tier="toc_catalog",
                )
                total_ins += res["inserted"]
                total_upd += res["updated"]
                total_skp += res["skipped"]
                chunk = []
    if chunk:
        res = persist_cn_records(
            chunk,
            filename=f"{seed_id}.csv.gz",
            source_format="cnki_toc_seed",
            batch_id=batch_id,
            data_tier="toc_catalog",
        )
        total_ins += res["inserted"]
        total_upd += res["updated"]
        total_skp += res["skipped"]

    with get_cn_frontier_db() as conn:
        conn.execute(
            "INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'",
            (meta_key,),
        )
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "skipped": False,
        "batch_id": batch_id,
        "inserted": total_ins,
        "updated": total_upd,
        "skipped_rows": total_skp,
    }


def import_verified_toc_seed(force: bool = False, chunk_size: int = 2500) -> Dict[str, Any]:
    """Idempotently load the verified 37,317-record CNKI/CQVIP catalog backfill seed (Batch 1)."""
    return _import_toc_csv_seed(
        TOC_SEED_ID,
        TOC_SEED_PATH,
        "公开目录核对补采（第一批：41刊 1,908期 37,317篇候选，标记为 toc_catalog 目录层级）",
        force=force,
        chunk_size=chunk_size,
    )


def import_verified_toc_part2_seed(force: bool = False, chunk_size: int = 2500) -> Dict[str, Any]:
    """Idempotently load the verified 30,601-record continuation TOC catalog backfill seed (Batch 2)."""
    return _import_toc_csv_seed(
        TOC_PART2_SEED_ID,
        TOC_PART2_SEED_PATH,
        "公开目录续采核对补采（第二批：新增 884期 30,601篇历史候选，覆盖 2016–2023 空白刊年）",
        force=force,
        chunk_size=chunk_size,
    )


def _import_jsonl_seed(
    seed_id: str,
    seed_path: Path,
    source_format: str,
    batch_note: str,
    force: bool = False,
    chunk_size: int = 1500,
) -> Dict[str, Any]:
    """Idempotently load a gzipped JSONL seed in low-RAM chunks."""
    if not seed_path.is_file():
        return {"skipped": True, "reason": "seed_file_missing"}
    meta_key = f"seed_applied_{seed_id}"
    with get_cn_frontier_db() as conn:
        if not force:
            row = conn.execute("SELECT value FROM cn_meta WHERE key = ?", (meta_key,)).fetchone()
            if row and row["value"] == "1":
                return {"skipped": True, "reason": "already_applied"}
        cur = conn.execute(
            """
            INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
            VALUES (?, ?, 0, 0, 0, 0, ?, ?)
            """,
            (seed_path.name, source_format[:40], batch_note[:240], _now()),
        )
        batch_id = int(cur.lastrowid)

    total_ins = 0
    total_upd = 0
    total_skp = 0
    chunk: List[Dict[str, Any]] = []
    with gzip.open(seed_path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            chunk.append(rec)
            if len(chunk) >= chunk_size:
                res = persist_cn_records(
                    chunk,
                    filename=seed_path.name,
                    source_format=source_format,
                    batch_id=batch_id,
                    data_tier="full_meta",
                )
                total_ins += res["inserted"]
                total_upd += res["updated"]
                total_skp += res["skipped"]
                chunk = []
    if chunk:
        res = persist_cn_records(
            chunk,
            filename=seed_path.name,
            source_format=source_format,
            batch_id=batch_id,
            data_tier="full_meta",
        )
        total_ins += res["inserted"]
        total_upd += res["updated"]
        total_skp += res["skipped"]

    with get_cn_frontier_db() as conn:
        conn.execute(
            "INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'",
            (meta_key,),
        )
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "skipped": False,
        "batch_id": batch_id,
        "inserted": total_ins,
        "updated": total_upd,
        "skipped_rows": total_skp,
    }


def import_open_2006_2023_seed(force: bool = False, chunk_size: int = 1500) -> Dict[str, Any]:
    """Idempotently load verified 2006–2026 OpenAlex + 12 Official OA Publisher Archive records in low-RAM chunks."""
    return _import_jsonl_seed(
        OPEN_HIST_SEED_ID,
        OPEN_HIST_SEED_PATH,
        "open_2006_2023_seed",
        "2006–2026 公开历史补采（OpenAlex 46 核验刊源 + 12 家官方开放获取期刊过刊库）",
        force=force,
        chunk_size=chunk_size,
    )


def import_oa_v23_seed(force: bool = False, chunk_size: int = 1500) -> Dict[str, Any]:
    """Idempotently load v2.3.0 official OA full-metadata seed (图书与情报 + 文献与数据学报 AJCASS + Magtech v4 富化)."""
    return _import_jsonl_seed(
        OA_V23_SEED_ID,
        OA_V23_SEED_PATH,
        "official_oa_v23_seed",
        "官方开放过刊 v2.3 富化补采（新增《图书与情报》《文献与数据学报》官网 + Magtech v4 摘要/第一机构/基金全量升级）",
        force=force,
        chunk_size=chunk_size,
    )


def import_oa_fund_v26_seed(force: bool = False, chunk_size: int = 1500) -> Dict[str, Any]:
    """Idempotently load v2.6.0 official OA fund & abstract recovery seed across Magtech/Founder portals."""
    return _import_jsonl_seed(
        OA_FUND_V26_SEED_ID,
        OA_FUND_V26_SEED_PATH,
        "official_oa_fund_v26_seed",
        "官方开放期刊 v2.6 基金资助与详情页摘要精准补采（修复 Magtech 参考文献前置截断及多行标签问题）",
        force=force,
        chunk_size=chunk_size,
    )


def import_backfill_2006_2026_v27_seed(force: bool = False, chunk_size: int = 2500) -> Dict[str, Any]:
    """Idempotently load v2.7.0 cleaned 2006-2026 multi-journal TOC backfill seed."""
    return _import_toc_csv_seed(
        BACKFILL_2006_2026_V27_SEED_ID,
        BACKFILL_2006_2026_V27_SEED_PATH,
        "2006—2026 国内期刊补采清洗入库（45刊132,861条有效多页题录：补齐早年/交叉刊目录与期号页码栏目，保持未采摘要记录为未知基金口径）",
        force=force,
        chunk_size=chunk_size,
    )


def import_oa_refs_v28_seed(force: bool = False, chunk_size: int = 800) -> Dict[str, Any]:
    """Idempotently attach v2.8.0 OA/OpenAlex parsed references to existing cn_works in low-RAM chunks."""
    if not OA_REFS_V28_SEED_PATH.is_file():
        return {"skipped": True, "reason": "seed_file_missing"}
    meta_key = f"seed_applied_{OA_REFS_V28_SEED_ID}"
    with get_cn_frontier_db() as conn:
        if not force:
            row = conn.execute("SELECT value FROM cn_meta WHERE key = ?", (meta_key,)).fetchone()
            if row and row["value"] == "1":
                return {"skipped": True, "reason": "already_applied"}

        # First collect target journals present in seed to keep memory footprint tiny on e2-micro
        target_journals: set[str] = set()
        with gzip.open(OA_REFS_V28_SEED_PATH, "rt", encoding="utf-8") as gf:
            for line in gf:
                if not line.strip():
                    continue
                obj = json.loads(line)
                jn = normalize_journal_name(obj.get("journal_name") or "")
                if jn:
                    target_journals.add(jn)

        if not target_journals:
            return {"skipped": True, "reason": "empty_seed"}

        ph_j = ",".join("?" for _ in target_journals)
        title_map: Dict[Tuple[str, str], List[Tuple[int, int, str, int]]] = {}
        doi_map: Dict[str, Tuple[int, str, str, int]] = {}
        cur = conn.execute(
            f"""
            SELECT id, journal_name, layer, pub_year, title, LOWER(TRIM(doi)) AS ldoi, data_tier
            FROM cn_works WHERE journal_name IN ({ph_j})
            """,
            sorted(target_journals),
        )
        while True:
            batch = cur.fetchmany(4000)
            if not batch:
                break
            for r in batch:
                wid = int(r["id"])
                jn = normalize_journal_name(r["journal_name"] or "")
                layer = r["layer"] or "cn_l2_general"
                yr = int(r["pub_year"] or 0)
                nt = _norm_title_for_dedup(r["title"] or "")
                trank = 1 if r["data_tier"] == "full_meta" else 0
                if nt:
                    title_map.setdefault((jn, nt), []).append((yr, trank, layer, wid))
                ldoi = (r["ldoi"] or "").strip()
                if ldoi and ldoi not in doi_map:
                    doi_map[ldoi] = (wid, jn, layer, yr)

        batch_cur = conn.execute(
            """
            INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
            VALUES (?, 'oa_refs_v28_seed', 0, 0, 0, 0, ?, ?)
            """,
            (
                f"{OA_REFS_V28_SEED_ID}.jsonl.gz",
                "官方开放期刊（编辑学报/科技与出版/出版科学/数据分析与知识发现/情报学报/图书馆论坛/情报理论与实践/国际新闻界）及 OpenAlex 引文题录导入",
                _now(),
            ),
        )
        batch_id = int(batch_cur.lastrowid)

        matched_papers = 0
        unmatched_papers = 0
        edges_written = 0
        pending_refs: Dict[int, Tuple[str, str, int, List[Any]]] = {}

        with gzip.open(OA_REFS_V28_SEED_PATH, "rt", encoding="utf-8") as gf:
            for line in gf:
                if not line.strip():
                    continue
                obj = json.loads(line)
                refs = obj.get("refs") or []
                if not refs:
                    continue
                jn = normalize_journal_name(obj.get("journal_name") or "")
                yr = int(obj.get("pub_year") or 0)
                doi = (obj.get("doi") or "").strip().lower()
                nt = _norm_title_for_dedup(obj.get("title") or "")

                target_info = None
                if doi and doi in doi_map:
                    target_info = doi_map[doi]
                elif nt and (jn, nt) in title_map:
                    cands = title_map[(jn, nt)]
                    exact = [c for c in cands if c[0] == yr]
                    if exact:
                        exact.sort(key=lambda x: (-x[1], x[3]))
                        chosen = exact[0]
                    else:
                        near = [c for c in cands if yr and c[0] and abs(c[0] - yr) <= 1]
                        if near:
                            near.sort(key=lambda x: (abs(x[0] - yr), -x[1], x[3]))
                            chosen = near[0]
                        else:
                            cands_sorted = sorted(cands, key=lambda x: (-x[1], x[3]))
                            chosen = cands_sorted[0]
                    target_info = (chosen[3], jn, chosen[2], chosen[0] or yr)

                if not target_info:
                    unmatched_papers += 1
                    continue
                wid, m_j, m_l, m_y = target_info
                matched_papers += 1
                pending_refs[wid] = (m_j, m_l, m_y, refs)
                if len(pending_refs) >= chunk_size:
                    edges_written += _persist_pending_citation_edges(conn, pending_refs)
                    pending_refs.clear()

        if pending_refs:
            edges_written += _persist_pending_citation_edges(conn, pending_refs)
            pending_refs.clear()

        links_res = resolve_cn_citation_links(conn)
        conn.execute(
            "UPDATE cn_import_batches SET total_parsed = ?, updated_count = ?, skipped_count = ? WHERE id = ?",
            (matched_papers + unmatched_papers, matched_papers, unmatched_papers, batch_id),
        )
        conn.execute("INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'", (meta_key,))
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "skipped": False,
        "matched_papers": matched_papers,
        "unmatched_papers": unmatched_papers,
        "edges_written": edges_written,
        "internal_links_resolved": links_res["resolved"],
    }


def _merge_duplicate_group(
    rows: List[Dict[str, Any]],
    journal_cache: Dict[str, Dict[str, Any]],
    now: str,
) -> Dict[str, Any]:
    """Elect authoritative bibliographic identity and non-destructively merge all fields across duplicate rows."""
    id_src = max(
        rows,
        key=lambda r: (
            1 if (r["issue"] or "").strip() else 0,
            1 if (r["pages"] or "").strip() else 0,
            -(int(r["pub_year"] or 0) if int(r["pub_year"] or 0) > 0 else 9999),
            -int(r["id"]),
        ),
    )
    winner = max(
        rows,
        key=lambda r: (
            1 if (r["human_final_scope"] or "").strip() else 0,
            1 if (r["data_tier"] or "") == "full_meta" else 0,
            -int(r["id"]),
        ),
    )
    ordered = [id_src] + [r for r in rows if r["id"] != id_src["id"]]

    def _title_rank(r: Dict[str, Any]) -> Tuple[int, int, int, int, int]:
        raw_t = (r["title"] or "").strip()
        ct = clean_cn_title(raw_t)
        fw_alnum = sum(
            1
            for ch in ct
            if ("\uff10" <= ch <= "\uff19")
            or ("\uff21" <= ch <= "\uff3a")
            or ("\uff41" <= ch <= "\uff5a")
            or ("\u2160" <= ch <= "\u216f")
        )
        return (
            0 if _TITLE_RETRACT_TAG_RE.search(raw_t) else 1,
            0 if "<" in raw_t else 1,
            1 if fw_alnum == 0 else 0,
            1 if raw_t == ct else 0,
            len(ct),
        )

    best_raw_title = max(ordered, key=_title_rank)["title"] or ""
    best_title = _TITLE_RETRACT_TAG_RE.sub("", clean_cn_title(best_raw_title)).strip() or clean_cn_title(best_raw_title) or best_raw_title.strip()

    best_authors: List[str] = []
    best_insts: List[str] = []
    best_kws: List[str] = []
    best_abs = ""
    best_fund = ""
    best_fund_checked = 0
    best_cites = 0
    best_dl = 0
    best_doi = ""
    best_url = ""
    best_human = ""
    best_tier = "toc_catalog"

    for r in ordered:
        r_auth = [re.sub(r"[\ue000-\uf8ff]+", "", str(a)).strip() for a in json.loads(r["authors_json"] or "[]")]
        r_auth = [a for a in r_auth if a]
        best_authors = _prefer_authors(best_authors, r_auth)

        r_inst_raw = json.loads(r["institutions_json"] or "[]")
        r_inst_norm: List[str] = []
        seen_ni = set()
        for ri in r_inst_raw:
            ni = normalize_institution(ri)
            if ni and ni not in seen_ni:
                seen_ni.add(ni)
                r_inst_norm.append(ni)
        best_insts = _prefer_list(best_insts, r_inst_norm)

        r_kws = sanitize_keywords(json.loads(r["keywords_json"] or "[]"))
        best_kws = _prefer_list(best_kws, r_kws)

        r_abs = (r["abstract"] or "").strip()
        if r_abs and (_has_cjk(r_abs) and not _has_cjk(best_abs)):
            best_abs = r_abs
        elif not (best_abs and _has_cjk(best_abs) and not _has_cjk(r_abs)) and len(r_abs) > len(best_abs):
            best_abs = r_abs

        r_fund = (r["fund_raw"] or "").strip()
        if len(r_fund) > len(best_fund):
            best_fund = r_fund
        if int(r["fund_checked"] or 0):
            best_fund_checked = 1

        best_cites = max(best_cites, int(r["citations"] or 0))
        best_dl = max(best_dl, int(r["downloads"] or 0))
        if not best_doi and (r["doi"] or "").strip():
            best_doi = (r["doi"] or "").strip()
        if not best_url and (r["cnki_url"] or "").strip():
            best_url = (r["cnki_url"] or "").strip()
        if not best_human and (r["human_final_scope"] or "").strip():
            best_human = (r["human_final_scope"] or "").strip()
        if (r["data_tier"] or "") == "full_meta":
            best_tier = "full_meta"

    if best_fund:
        best_fund_checked = 1

    best_authors = [re.sub(r"[\ue000-\uf8ff]+", "", str(a)).strip() for a in best_authors if re.sub(r"[\ue000-\uf8ff]+", "", str(a)).strip()]
    best_first_inst = best_insts[0] if best_insts else ""
    best_prov = ""
    for inst in best_insts:
        best_prov = infer_province(inst)
        if best_prov:
            break
    if not best_prov:
        best_prov = next(((r["province"] or "").strip() for r in ordered if (r["province"] or "").strip()), "")
    best_inst_type = infer_inst_type(best_first_inst)

    best_issue = next(((r["issue"] or "").strip() for r in ordered if (r["issue"] or "").strip()), "")[:24]
    best_pages = next(((r["pages"] or "").strip() for r in ordered if (r["pages"] or "").strip()), "")[:32]
    best_col = next(((r["column_name"] or "").strip() for r in ordered if (r["column_name"] or "").strip()), "")[:80]

    best_year = int(id_src["pub_year"] or 0)
    if best_year <= 0:
        pos_years = [int(r["pub_year"] or 0) for r in ordered if int(r["pub_year"] or 0) > 0]
        best_year = min(pos_years) if pos_years else 0
    best_pub_date = (id_src["pub_date"] or "").strip()
    if (not best_pub_date or (best_year and not best_pub_date.startswith(str(best_year)))) and best_year:
        best_pub_date = f"{best_year}-{best_issue.zfill(2)}" if best_issue.isdigit() else str(best_year)

    jname = normalize_journal_name(id_src["journal_name"] or winner["journal_name"] or "")
    jrow = journal_cache.get(jname)
    jid = int(jrow["id"]) if jrow else int(winner["journal_id"])
    layer = jrow["layer"] if jrow else (winner["layer"] or "cn_l2_general")
    core_tier = (jrow.get("core_tier") or "") if jrow else (winner["core_tier"] or "")

    cls = classify_cn_work(best_title, best_kws, best_abs, layer, journal_name=jname, column_name=best_col, data_tier=best_tier)
    fund_lvl = infer_fund_level(best_fund, fund_checked=bool(best_fund_checked), data_tier=best_tier, abstract=best_abs)

    junc = {
        "cn_work_authors": [(int(winner["id"]), a, idx) for idx, a in enumerate(best_authors[:20], 1)],
        "cn_work_institutions": [
            (int(winner["id"]), inst, infer_province(inst) or (best_prov if idx == 1 else ""), infer_inst_type(inst), idx)
            for idx, inst in enumerate(best_insts[:10], 1)
        ],
        "cn_work_keywords": [(int(winner["id"]), kw) for kw in best_kws[:15]],
        "cn_work_domains": [(int(winner["id"]), d) for d in cls["domains"]],
        "cn_work_topics": [(int(winner["id"]), tcode) for tcode in cls["topics"]],
        "cn_work_methods": [(int(winner["id"]), mcode) for mcode in cls["methods"]],
        "cn_work_disciplines": [(int(winner["id"]), dcode) for dcode in cls["disciplines"]],
        "cn_work_theories": [(int(winner["id"]), thcode) for thcode in cls["theories"]],
    }

    return {
        "winner_id": int(winner["id"]),
        "loser_ids": [int(r["id"]) for r in rows if int(r["id"]) != int(winner["id"])],
        "title": best_title,
        "journal_id": jid,
        "journal_name": jname,
        "layer": layer,
        "core_tier": core_tier,
        "pub_year": best_year,
        "pub_date": best_pub_date[:24],
        "authors_json": json.dumps(best_authors, ensure_ascii=False),
        "institutions_json": json.dumps(best_insts, ensure_ascii=False),
        "first_institution": best_first_inst,
        "province": best_prov,
        "inst_type": best_inst_type,
        "keywords_json": json.dumps(best_kws, ensure_ascii=False),
        "abstract": best_abs,
        "fund_raw": best_fund,
        "fund_checked": best_fund_checked,
        "fund_level": fund_lvl,
        "citations": best_cites,
        "downloads": best_dl,
        "doi": best_doi,
        "cnki_url": best_url,
        "issue": best_issue,
        "pages": best_pages,
        "column_name": best_col,
        "data_tier": best_tier,
        "human_final_scope": best_human,
        "cls": cls,
        "junc": junc,
    }


def deduplicate_and_rekey_cn_works(force: bool = False) -> Dict[str, Any]:
    """One-time idempotent migration (v2.7.1): clean inline HTML/footnote tags in titles, apply NFKC dedup keys, and merge cross-source/cross-year duplicates non-destructively."""
    meta_key = "migration_dedup_v271"
    now = _now()

    with get_cn_frontier_db() as conn:
        if not force:
            row = conn.execute("SELECT value FROM cn_meta WHERE key = ?", (meta_key,)).fetchone()
            if row and row["value"] == "1":
                return {"skipped": True, "reason": "already_applied"}

        light_rows = conn.execute(
            "SELECT id, dedup_key, title, journal_name, pub_year, issue, authors_json, data_tier FROM cn_works"
        ).fetchall()
        if not light_rows:
            conn.execute("INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'", (meta_key,))
            return {"skipped": False, "merged_groups": 0, "deleted_rows": 0, "cleaned_titles": 0}

        journal_cache: Dict[str, Dict[str, Any]] = {
            r["name"]: dict(r)
            for r in conn.execute("SELECT id, name, layer, core_tier, enabled FROM cn_journals").fetchall()
        }

        items_by_id: Dict[int, Dict[str, Any]] = {}
        occupied_dkey: Dict[str, int] = {}
        by_jyt: Dict[Tuple[str, int, str], List[int]] = {}

        for r in light_rows:
            wid = int(r["id"])
            nj = normalize_journal_name(r["journal_name"] or "")
            raw_t = (r["title"] or "").strip()
            clean_t = clean_cn_title(raw_t)
            norm_t = _norm_title_for_dedup(raw_t)
            yr = int(r["pub_year"] or 0)
            iss = (r["issue"] or "").strip()
            auths = json.loads(r["authors_json"] or "[]")
            dkey = r["dedup_key"]
            occupied_dkey[dkey] = wid
            items_by_id[wid] = {
                "id": wid,
                "dkey": dkey,
                "raw_title": raw_t,
                "clean_title": clean_t,
                "norm_t": norm_t,
                "nj": nj,
                "year": yr,
                "issue": iss,
                "auths": auths,
            }
            if norm_t and nj:
                by_jyt.setdefault((nj, yr, norm_t), []).append(wid)

        # Pass A: Same (journal, year, clean_norm_title) clustering (keep genuine disjoint-author different-issue rows distinct)
        pass_a_clusters: List[List[int]] = []
        grouped_wids = set()
        for (_, yr, _), wids in by_jyt.items():
            if len(wids) == 1:
                pass_a_clusters.append(wids)
                grouped_wids.add(wids[0])
                continue
            sub_clusters: List[List[int]] = []
            for wid in wids:
                it = items_by_id[wid]
                placed = False
                for cl in sub_clusters:
                    can_merge = True
                    for mid in cl:
                        mit = items_by_id[mid]
                        if (
                            mit["issue"]
                            and it["issue"]
                            and mit["issue"] != it["issue"]
                            and mit["auths"]
                            and it["auths"]
                            and _authors_disjoint(mit["auths"], it["auths"])
                        ):
                            can_merge = False
                            break
                    if can_merge:
                        cl.append(wid)
                        placed = True
                        break
                if not placed:
                    sub_clusters.append([wid])
            for cl in sub_clusters:
                pass_a_clusters.append(cl)
                grouped_wids.update(cl)

        for wid in items_by_id:
            if wid not in grouped_wids:
                pass_a_clusters.append([wid])

        # Pass B: Cross-year (+/-2 yr) clustering across Pass-A canonical clusters (len(norm_t) >= 6)
        by_jt_clusters: Dict[Tuple[str, str], List[int]] = {}
        cl_rep: List[Tuple[str, int, List[str], List[int]]] = []
        for idx, cl in enumerate(pass_a_clusters):
            rep = items_by_id[cl[0]]
            merged_auths: List[str] = []
            for wid in cl:
                merged_auths = _prefer_authors(merged_auths, items_by_id[wid]["auths"])
            cl_rep.append((rep["nj"], rep["year"], merged_auths, cl))
            if len(rep["norm_t"]) >= 6 and rep["year"] > 0 and rep["nj"]:
                by_jt_clusters.setdefault((rep["nj"], rep["norm_t"]), []).append(idx)

        final_groups: List[List[int]] = []
        used_cluster_idx = set()
        for (_, _), cidxs in by_jt_clusters.items():
            if len(cidxs) <= 1:
                continue
            yrs = {cl_rep[ci][1] for ci in cidxs}
            if len(yrs) <= 1:
                continue
            # Union-Find across cross-year pairs
            parent = list(range(len(cidxs)))

            def _find(x: int) -> int:
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            for i in range(len(cidxs)):
                ci = cidxs[i]
                _, yi, ai, _ = cl_rep[ci]
                for j in range(i + 1, len(cidxs)):
                    cj = cidxs[j]
                    _, yj, aj, _ = cl_rep[cj]
                    if 0 < abs(yi - yj) <= 2 and (not ai or not aj or not _authors_disjoint(ai, aj)):
                        ri, rj = _find(i), _find(j)
                        if ri != rj:
                            parent[rj] = ri

            comp_map: Dict[int, List[int]] = {}
            for i, ci in enumerate(cidxs):
                comp_map.setdefault(_find(i), []).extend(cl_rep[ci][3])
                used_cluster_idx.add(ci)
            for wlist in comp_map.values():
                final_groups.append(wlist)

        for idx, cl in enumerate(pass_a_clusters):
            if idx not in used_cluster_idx:
                final_groups.append(cl)

        merge_groups = [g for g in final_groups if len(g) > 1]
        loser_ids: List[int] = []
        merged_payloads: List[Dict[str, Any]] = []

        # Fetch full rows ONLY for merge groups in small batches to stay low-RAM on e2-micro
        for i in range(0, len(merge_groups), 150):
            batch_groups = merge_groups[i : i + 150]
            all_ids = [wid for g in batch_groups for wid in g]
            ph = ",".join("?" for _ in all_ids)
            full_map = {
                int(r["id"]): dict(r)
                for r in conn.execute(f"SELECT * FROM cn_works WHERE id IN ({ph})", all_ids).fetchall()
            }
            for g in batch_groups:
                rows = [full_map[wid] for wid in g if wid in full_map]
                if len(rows) < 2:
                    continue
                mg = _merge_duplicate_group(rows, journal_cache, now)
                merged_payloads.append(mg)
                loser_ids.extend(mg["loser_ids"])

        # Preserve any parsed citation edges pointing to/from loser_ids before ON DELETE CASCADE
        migrated_winners: set[int] = set()
        for mg in merged_payloads:
            win_id = int(mg["winner_id"])
            for lid in mg["loser_ids"]:
                conn.execute("UPDATE OR IGNORE cn_citation_edges SET citing_work_id = ? WHERE citing_work_id = ?", (win_id, lid))
                conn.execute("UPDATE cn_citation_edges SET cited_work_id = ? WHERE cited_work_id = ?", (win_id, lid))
                migrated_winners.add(win_id)
        if migrated_winners:
            win_list = sorted(migrated_winners)
            for i in range(0, len(win_list), 400):
                part = win_list[i : i + 400]
                ph = ",".join("?" for _ in part)
                conn.execute(
                    f"""
                    UPDATE cn_works
                    SET references_count = (SELECT COUNT(*) FROM cn_citation_edges e WHERE e.citing_work_id = cn_works.id),
                        references_parsed = CASE
                            WHEN references_parsed = 1 OR EXISTS (SELECT 1 FROM cn_citation_edges e WHERE e.citing_work_id = cn_works.id) THEN 1
                            ELSE 0
                        END
                    WHERE id IN ({ph})
                    """,
                    part,
                )

        # Step 1 of write phase: DELETE all losers FIRST so target dedup_keys never fail UNIQUE constraint
        for i in range(0, len(loser_ids), 450):
            part = loser_ids[i : i + 450]
            ph = ",".join("?" for _ in part)
            for tbl, _ in _JUNCTION_SPECS:
                conn.execute(f"DELETE FROM {tbl} WHERE work_id IN ({ph})", part)
            conn.execute(f"DELETE FROM cn_works WHERE id IN ({ph})", part)
            for lid in part:
                old_k = items_by_id[lid]["dkey"]
                if occupied_dkey.get(old_k) == lid:
                    occupied_dkey.pop(old_k, None)

        # Step 2: UPDATE winners + rebuild their junction rows
        winner_ids = []
        winner_junc: Dict[int, Dict[str, List[Tuple[Any, ...]]]] = {}
        merged_winner_set = set()
        for mg in merged_payloads:
            wid = mg["winner_id"]
            merged_winner_set.add(wid)
            winner_ids.append(wid)
            winner_junc[wid] = mg["junc"]

            old_k = items_by_id[wid]["dkey"]
            if occupied_dkey.get(old_k) == wid:
                occupied_dkey.pop(old_k, None)
            target_k = _dedup_key(mg["title"], mg["journal_name"], mg["pub_year"])
            if target_k in occupied_dkey and occupied_dkey[target_k] != wid:
                target_k = _dedup_key(mg["title"], mg["journal_name"], mg["pub_year"], issue_suffix=mg["issue"] or str(wid))
            occupied_dkey[target_k] = wid

            cls = mg["cls"]
            conn.execute(
                """
                UPDATE cn_works SET
                    dedup_key = ?, title = ?, journal_id = ?, journal_name = ?, layer = ?, core_tier = ?,
                    pub_year = ?, pub_date = ?, authors_json = ?, institutions_json = ?, first_institution = ?,
                    province = ?, inst_type = ?, keywords_json = ?, abstract = ?, fund_raw = ?, fund_checked = ?, fund_level = ?,
                    citations = ?, downloads = ?, doi = ?, cnki_url = ?, issue = ?, pages = ?, column_name = ?, data_tier = ?,
                    pub_relevance = ?, article_type = ?, research_object = ?, research_orientation = ?,
                    disciplines_json = ?, theories_json = ?, scope_class = ?, scope_reason = ?, human_final_scope = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    target_k, mg["title"], mg["journal_id"], mg["journal_name"], mg["layer"], mg["core_tier"],
                    mg["pub_year"], mg["pub_date"], mg["authors_json"], mg["institutions_json"], mg["first_institution"],
                    mg["province"], mg["inst_type"], mg["keywords_json"], mg["abstract"], mg["fund_raw"], mg["fund_checked"], mg["fund_level"],
                    mg["citations"], mg["downloads"], mg["doi"], mg["cnki_url"], mg["issue"], mg["pages"], mg["column_name"], mg["data_tier"],
                    cls["pub_relevance"], cls["article_type"], cls["research_object"], cls["research_orientation"],
                    json.dumps(cls["disciplines"], ensure_ascii=False), json.dumps(cls["theories"], ensure_ascii=False),
                    cls["scope_class"], cls["scope_reason"], mg["human_final_scope"], now, wid,
                ),
            )
        if winner_ids or winner_junc:
            _flush_junction_batches(conn, winner_ids, winner_junc)

        # Step 3: Clean dirty titles & re-key single survivors whose title or dedup_key changed
        single_updates: List[Tuple[str, str, str, int]] = []
        loser_set = set(loser_ids)
        for wid, it in items_by_id.items():
            if wid in loser_set or wid in merged_winner_set:
                continue
            ct = it["clean_title"] or it["raw_title"]
            base_k = _dedup_key(ct, it["nj"], it["year"])
            need_title = ct != it["raw_title"]
            old_base_like = hashlib.sha1(
                f"{re.sub(r'[\\s\\W_]+', '', it['raw_title'].lower())}|{re.sub(r'[\\s\\W_]+', '', it['nj'].lower())}|{it['year']}".encode("utf-8")
            ).hexdigest()
            had_iss_suffix = it["dkey"] != old_base_like and bool(it["issue"])
            desired_k = (
                _dedup_key(ct, it["nj"], it["year"], issue_suffix=it["issue"])
                if had_iss_suffix
                else base_k
            )
            if desired_k != it["dkey"]:
                if occupied_dkey.get(it["dkey"]) == wid:
                    occupied_dkey.pop(it["dkey"], None)
                if desired_k in occupied_dkey and occupied_dkey[desired_k] != wid:
                    desired_k = _dedup_key(ct, it["nj"], it["year"], issue_suffix=it["issue"] or str(wid))
                occupied_dkey[desired_k] = wid
            if need_title or desired_k != it["dkey"]:
                single_updates.append((ct, desired_k, now, wid))

        if single_updates:
            conn.executemany(
                "UPDATE cn_works SET title = ?, dedup_key = ?, updated_at = ? WHERE id = ?",
                single_updates,
            )
        cleaned_single = len(single_updates)

        conn.execute(
            """
            INSERT INTO cn_import_batches (filename, source_format, total_parsed, inserted_count, updated_count, skipped_count, note, created_at)
            VALUES (?, 'dedup_migration_v271', ?, 0, ?, ?, ?, ?)
            """,
            (
                "dedup_rekey_v271",
                len(light_rows),
                len(merged_payloads) + cleaned_single,
                len(loser_ids),
                f"v2.7.1 跨源智能去重合并：合并 {len(merged_payloads)} 组（清除重复 {len(loser_ids)} 条），清理单条标题/索引键 {cleaned_single} 条",
                now,
            ),
        )
        conn.execute("INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'", (meta_key,))
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "skipped": False,
        "merged_groups": len(merged_payloads),
        "deleted_rows": len(loser_ids),
        "cleaned_titles": cleaned_single,
    }


def apply_verified_enrichment_seed(force: bool = False) -> Dict[str, Any]:
    """Idempotently backfill verified abstracts (901) & first institutions (293) onto existing records without overwriting richer data."""
    if not ENRICH_SEED_PATH.is_file():
        return {"skipped": True, "reason": "seed_file_missing"}
    meta_key = f"seed_applied_{ENRICH_SEED_ID}"
    now = _now()
    matched = 0
    abs_filled = 0
    inst_filled = 0
    unmatched = 0

    with get_cn_frontier_db() as conn:
        if not force:
            row = conn.execute("SELECT value FROM cn_meta WHERE key = ?", (meta_key,)).fetchone()
            if row and row["value"] == "1":
                return {"skipped": True, "reason": "already_applied"}

        with gzip.open(ENRICH_SEED_PATH, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                jname = normalize_journal_name(item.get("journal_name") or "")
                yr = int(item.get("pub_year") or 0)
                title = (item.get("title") or "").strip()
                if not jname or not title:
                    continue

                dkey = _dedup_key(title, jname, yr)
                existing = conn.execute(
                    """
                    SELECT id, title, journal_name, layer, pub_year, abstract, keywords_json,
                           institutions_json, first_institution, province, cnki_url, column_name, data_tier
                    FROM cn_works WHERE dedup_key = ?
                    """,
                    (dkey,),
                ).fetchone()

                if not existing and item.get("orig_id"):
                    cand = conn.execute(
                        """
                        SELECT id, title, journal_name, layer, pub_year, abstract, keywords_json,
                               institutions_json, first_institution, province, cnki_url, column_name, data_tier
                        FROM cn_works WHERE id = ?
                        """,
                        (int(item["orig_id"]),),
                    ).fetchone()
                    if cand and cand["journal_name"] == jname and int(cand["pub_year"] or 0) == yr:
                        existing = cand

                if not existing:
                    unmatched += 1
                    continue

                wid = int(existing["id"])
                ext_abs = (existing["abstract"] or "").strip()
                new_abs = (item.get("abstract") or "").strip()
                best_abs = ext_abs
                abs_changed = False
                if new_abs and (len(ext_abs) < 15 or (len(new_abs) > len(ext_abs) and _has_cjk(new_abs) and not _has_cjk(ext_abs))):
                    best_abs = new_abs
                    abs_changed = True

                ext_insts = json.loads(existing["institutions_json"] or "[]")
                ext_first = (existing["first_institution"] or "").strip()
                raw_first = (item.get("first_institution") or "").strip()
                raw_list = item.get("institutions") or []
                norm_incoming: List[str] = []
                seen_ni = set()
                for ri in ([raw_first] if raw_first else []) + list(raw_list):
                    ni = normalize_institution(ri)
                    if ni and ni not in seen_ni:
                        seen_ni.add(ni)
                        norm_incoming.append(ni)

                best_insts = ext_insts
                best_first = ext_first
                best_prov = (existing["province"] or "").strip()
                inst_changed = False
                if norm_incoming and not ext_first:
                    best_insts = norm_incoming
                    best_first = norm_incoming[0]
                    for ri in ([raw_first] if raw_first else []) + list(raw_list) + norm_incoming:
                        p = infer_province(ri)
                        if p:
                            best_prov = p
                            break
                    inst_changed = True

                best_url = (existing["cnki_url"] or "").strip() or (item.get("source_url") or "").strip()
                if not abs_changed and not inst_changed:
                    matched += 1
                    continue

                kws = sanitize_keywords(json.loads(existing["keywords_json"] or "[]"))
                best_tier = "full_meta"
                cls = classify_cn_work(
                    existing["title"],
                    kws,
                    best_abs,
                    existing["layer"],
                    journal_name=existing["journal_name"],
                    column_name=existing["column_name"] or "",
                    data_tier=best_tier,
                )
                conn.execute(
                    """
                    UPDATE cn_works SET
                        abstract = ?, institutions_json = ?, first_institution = ?,
                        province = ?, inst_type = ?, cnki_url = ?, data_tier = ?,
                        pub_relevance = ?, article_type = ?, research_object = ?, research_orientation = ?,
                        disciplines_json = ?, theories_json = ?,
                        scope_class = ?, scope_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        best_abs,
                        json.dumps(best_insts, ensure_ascii=False),
                        best_first,
                        best_prov,
                        infer_inst_type(best_first),
                        best_url,
                        best_tier,
                        cls["pub_relevance"],
                        cls["article_type"],
                        cls["research_object"],
                        cls["research_orientation"],
                        json.dumps(cls["disciplines"], ensure_ascii=False),
                        json.dumps(cls["theories"], ensure_ascii=False),
                        cls["scope_class"],
                        cls["scope_reason"],
                        now,
                        wid,
                    ),
                )
                if inst_changed:
                    conn.execute("DELETE FROM cn_work_institutions WHERE work_id = ?", (wid,))
                    for idx, inst in enumerate(best_insts[:10], 1):
                        iprov = infer_province(inst) or (best_prov if idx == 1 else "")
                        conn.execute(
                            "INSERT OR IGNORE INTO cn_work_institutions (work_id, institution_name, province, inst_type, inst_order) VALUES (?, ?, ?, ?, ?)",
                            (wid, inst, iprov, infer_inst_type(inst), idx),
                        )
                conn.execute("DELETE FROM cn_work_domains WHERE work_id = ?", (wid,))
                for d in cls["domains"]:
                    conn.execute("INSERT OR IGNORE INTO cn_work_domains (work_id, domain_code) VALUES (?, ?)", (wid, d))
                conn.execute("DELETE FROM cn_work_topics WHERE work_id = ?", (wid,))
                for tcode in cls["topics"]:
                    conn.execute("INSERT OR IGNORE INTO cn_work_topics (work_id, topic_code) VALUES (?, ?)", (wid, tcode))
                conn.execute("DELETE FROM cn_work_methods WHERE work_id = ?", (wid,))
                for mcode in cls["methods"]:
                    conn.execute("INSERT OR IGNORE INTO cn_work_methods (work_id, method_code) VALUES (?, ?)", (wid, mcode))
                conn.execute("DELETE FROM cn_work_disciplines WHERE work_id = ?", (wid,))
                for dcode in cls["disciplines"]:
                    conn.execute("INSERT OR IGNORE INTO cn_work_disciplines (work_id, discipline_code) VALUES (?, ?)", (wid, dcode))
                conn.execute("DELETE FROM cn_work_theories WHERE work_id = ?", (wid,))
                for thcode in cls["theories"]:
                    conn.execute("INSERT OR IGNORE INTO cn_work_theories (work_id, theory_code) VALUES (?, ?)", (wid, thcode))

                matched += 1
                if abs_changed:
                    abs_filled += 1
                if inst_changed:
                    inst_filled += 1

        conn.execute(
            "INSERT INTO cn_meta (key, value) VALUES (?, '1') ON CONFLICT(key) DO UPDATE SET value = '1'",
            (meta_key,),
        )
        conn.execute("DELETE FROM cn_analysis_cache")

    return {
        "skipped": False,
        "matched": matched,
        "abstracts_filled": abs_filled,
        "institutions_filled": inst_filled,
        "unmatched": unmatched,
    }


def reclassify_all_cn_works() -> Dict[str, Any]:
    """Re-apply current journal layers/tiers, institution/keyword cleanup, and v2.1 paper-level rules across all works."""
    now = _now()
    processed = 0
    with get_cn_frontier_db() as conn:
        jmap = {int(r["id"]): dict(r) for r in conn.execute("SELECT id, name, layer, core_tier FROM cn_journals").fetchall()}
        rows = conn.execute(
            """
            SELECT id, title, pub_year, pub_date, cnki_url, journal_id, journal_name, layer,
                   keywords_json, abstract, fund_raw, fund_checked, institutions_json, column_name, data_tier
            FROM cn_works
            """
        ).fetchall()
        for r in rows:
            wid = int(r["id"])
            clean_title = re.sub(r"\s+", " ", re.sub(r"#br#", " ", r["title"] or "", flags=re.I)).strip()
            clean_abs = re.sub(r"\s+", " ", re.sub(r"#br#", " ", r["abstract"] or "", flags=re.I)).strip()
            pub_year = int(r["pub_year"] or 0)
            if pub_year > 2026:
                ym = (
                    re.search(r"/Y(20[0-2]\d)/", r["cnki_url"] or "")
                    or re.search(r"\b(20(?:0\d|1\d|2[0-6]))\b", r["pub_date"] or "")
                    or re.search(r"\b(20(?:0\d|1\d|2[0-6]))\b", r["cnki_url"] or "")
                )
                pub_year = int(ym.group(1)) if ym else 2025
            jrow = jmap.get(int(r["journal_id"])) if r["journal_id"] else None
            layer = jrow["layer"] if jrow else r["layer"]
            jname = jrow["name"] if jrow else (r["journal_name"] or "")
            core_tier = jrow["core_tier"] if jrow else ""
            kws = sanitize_keywords(json.loads(r["keywords_json"] or "[]"))
            raw_insts = json.loads(r["institutions_json"] or "[]")
            insts: List[str] = []
            seen_ri = set()
            for ri in raw_insts:
                ni = normalize_institution(ri)
                if ni and ni not in seen_ri:
                    seen_ri.add(ni)
                    insts.append(ni)
            col_name = r["column_name"] or ""
            dtier = r["data_tier"] or "full_meta"
            f_raw = (r["fund_raw"] or "").strip()
            f_chk = 1 if (f_raw or int(r["fund_checked"] or 0)) else 0
            cls = classify_cn_work(clean_title, kws, clean_abs, layer, journal_name=jname, column_name=col_name, data_tier=dtier)
            prov = ""
            for inst in insts:
                prov = infer_province(inst)
                if prov:
                    break
            first_inst = insts[0] if insts else ""
            f_lvl = infer_fund_level(f_raw, fund_checked=bool(f_chk), data_tier=dtier, abstract=clean_abs)
            conn.execute(
                """
                UPDATE cn_works SET
                    title = ?, abstract = ?, pub_year = ?,
                    layer = ?, core_tier = ?, institutions_json = ?, first_institution = ?, province = ?, inst_type = ?,
                    keywords_json = ?, fund_checked = ?, fund_level = ?,
                    pub_relevance = ?, article_type = ?, research_object = ?, research_orientation = ?,
                    disciplines_json = ?, theories_json = ?,
                    scope_class = ?, scope_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    clean_title, clean_abs, pub_year,
                    layer, core_tier, json.dumps(insts, ensure_ascii=False), first_inst, prov, infer_inst_type(first_inst),
                    json.dumps(kws, ensure_ascii=False), f_chk, f_lvl,
                    cls["pub_relevance"], cls["article_type"], cls["research_object"], cls["research_orientation"],
                    json.dumps(cls["disciplines"], ensure_ascii=False), json.dumps(cls["theories"], ensure_ascii=False),
                    cls["scope_class"], cls["scope_reason"], now, wid,
                ),
            )
            conn.execute("DELETE FROM cn_work_institutions WHERE work_id = ?", (wid,))
            for idx, inst in enumerate(insts[:10], 1):
                inst_prov = infer_province(inst) or (prov if idx == 1 else "")
                conn.execute(
                    "INSERT OR IGNORE INTO cn_work_institutions (work_id, institution_name, province, inst_type, inst_order) VALUES (?, ?, ?, ?, ?)",
                    (wid, inst, inst_prov, infer_inst_type(inst), idx),
                )
            conn.execute("DELETE FROM cn_work_keywords WHERE work_id = ?", (wid,))
            for kw in kws[:15]:
                conn.execute("INSERT OR IGNORE INTO cn_work_keywords (work_id, keyword) VALUES (?, ?)", (wid, kw))
            conn.execute("DELETE FROM cn_work_domains WHERE work_id = ?", (wid,))
            for d in cls["domains"]:
                conn.execute("INSERT OR IGNORE INTO cn_work_domains (work_id, domain_code) VALUES (?, ?)", (wid, d))
            conn.execute("DELETE FROM cn_work_topics WHERE work_id = ?", (wid,))
            for tcode in cls["topics"]:
                conn.execute("INSERT OR IGNORE INTO cn_work_topics (work_id, topic_code) VALUES (?, ?)", (wid, tcode))
            conn.execute("DELETE FROM cn_work_methods WHERE work_id = ?", (wid,))
            for mcode in cls["methods"]:
                conn.execute("INSERT OR IGNORE INTO cn_work_methods (work_id, method_code) VALUES (?, ?)", (wid, mcode))
            conn.execute("DELETE FROM cn_work_disciplines WHERE work_id = ?", (wid,))
            for dcode in cls["disciplines"]:
                conn.execute("INSERT OR IGNORE INTO cn_work_disciplines (work_id, discipline_code) VALUES (?, ?)", (wid, dcode))
            conn.execute("DELETE FROM cn_work_theories WHERE work_id = ?", (wid,))
            for thcode in cls["theories"]:
                conn.execute("INSERT OR IGNORE INTO cn_work_theories (work_id, theory_code) VALUES (?, ?)", (wid, thcode))
            processed += 1
        conn.execute("DELETE FROM cn_meta WHERE key = 'needs_reclassify_v2'")
        conn.execute("DELETE FROM cn_analysis_cache")
    return {"processed": processed}


def build_excel_template_bytes() -> bytes:
    """Build a ready-to-use Excel import template with example headers and instructions."""
    wb = Workbook()
    ws = wb.active
    ws.title = "知网文献导入模板"
    headers = ["题名", "作者", "单位", "文献来源", "发表时间", "关键词", "摘要", "基金", "被引", "下载", "DOI", "链接"]
    ws.append(headers)
    ws.append([
        "示例：生成式人工智能赋能学术期刊同行评议的机理与伦理边界（上传时请删去此示例行）",
        "张三; 李四",
        "武汉大学信息管理学院; 南京大学出版研究院",
        "出版科学",
        "2025-05-15",
        "生成式人工智能; 同行评议; 学术期刊; 出版伦理",
        "本文探讨生成式人工智能在学术期刊审稿流程中的辅助应用及其伦理治理框架。",
        "国家社会科学基金重点项目(24AXW001)",
        12,
        480,
        "10.13363/j.publishingjournal.2025.001",
        "https://kns.cnki.net/",
    ])
    for idx, width in enumerate([44, 18, 32, 18, 14, 28, 48, 28, 8, 8, 22, 26], 1):
        col_letter = chr(64 + idx)
        ws.column_dimensions[col_letter].width = width
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
