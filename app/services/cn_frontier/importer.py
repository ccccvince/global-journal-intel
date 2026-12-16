"""Multi-format Chinese bibliographic importer (CNKI RefWorks/NoteExpress/Excel/CSV, CSSCI, RIS, BibTeX, ZIP) + classifier."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook, load_workbook

from .config import (
    CN_DOMAINS,
    CN_JOURNAL_ALIASES,
    CN_L3_EXCLUDE_RE,
    CN_L4_EXCLUDE_RE,
    CN_METHODS,
    CN_NOISE_TITLE_RE,
    CN_PUB_ANCHOR_RE,
    CN_TOPICS,
    guess_journal_layer,
    infer_fund_level,
    infer_inst_type,
    infer_province,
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
        cleaned = re.sub(r"[\*\d\(\)（）]+$", "", p.strip()).strip()
        if cleaned and len(cleaned) <= 30 and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _split_keywords(val: str) -> List[str]:
    if not val:
        return []
    parts = re.split(r"[;；,，/、\n]+", str(val))
    out: List[str] = []
    seen = set()
    for p in parts:
        cleaned = p.strip(" .。;；,，\"'“”")
        if 1 <= len(cleaned) <= 36 and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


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

def classify_cn_work(title: str, keywords: List[str], abstract: str, layer: str) -> Dict[str, Any]:
    t = (title or "").strip()
    kw_str = " ".join(keywords or [])
    full_text = f"{t} {kw_str} {abstract or ''}"

    # 1. Non-research noise check across all layers
    if len(t) < 4 or CN_NOISE_TITLE_RE.search(t):
        scope_class = "exclude_noise"
        scope_reason = "非研究条目（卷首语/书讯/征稿/目录/简讯）"
    elif layer in ("cn_l1_core", "cn_l2_general"):
        scope_class = "core_publishing"
        scope_reason = "L1/L2 出版专业刊研究论文直接纳入"
    elif layer == "cn_l3_lis":
        has_pub = bool(CN_PUB_ANCHOR_RE.search(f"{t} {kw_str}")) or len(CN_PUB_ANCHOR_RE.findall(full_text)) >= 2
        is_pure_lib = bool(CN_L3_EXCLUDE_RE.search(t)) and not bool(CN_PUB_ANCHOR_RE.search(t))
        if has_pub and not is_pure_lib:
            scope_class = "core_publishing"
            scope_reason = "L3 图情交叉刊命中出版学锚点词"
        else:
            scope_class = "out_of_scope"
            scope_reason = "L3 图情交叉刊未命中出版学核心边界（偏纯馆务/纯档案/纯情报）"
    else:  # cn_l4_comm
        has_pub = bool(CN_PUB_ANCHOR_RE.search(f"{t} {kw_str}")) or len(CN_PUB_ANCHOR_RE.findall(full_text)) >= 2
        is_pure_comm = bool(CN_L4_EXCLUDE_RE.search(t)) and not bool(CN_PUB_ANCHOR_RE.search(t))
        if has_pub and not is_pure_comm:
            scope_class = "core_publishing"
            scope_reason = "L4 新传交叉刊命中出版学锚点词"
        else:
            scope_class = "out_of_scope"
            scope_reason = "L4 新传交叉刊未命中出版学核心边界（偏广电影视/舆情/纯新闻）"

    domains = [code for code, _, _, kws in CN_DOMAINS if any(k.lower() in full_text.lower() for k in kws)]
    topics = [code for code, _, _, kws in CN_TOPICS if any(k.lower() in full_text.lower() for k in kws)]
    methods = [code for code, _, pats in CN_METHODS if any(re.search(p, full_text, re.IGNORECASE) for p in pats)]

    return {
        "scope_class": scope_class,
        "scope_reason": scope_reason,
        "domains": domains,
        "topics": topics,
        "methods": methods,
    }


def _dedup_key(title: str, journal_name: str, pub_year: int) -> str:
    norm_t = re.sub(r"[\s\W_]+", "", (title or "").lower())
    norm_j = re.sub(r"[\s\W_]+", "", (journal_name or "").lower())
    raw = f"{norm_t}|{norm_j}|{pub_year}"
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


def persist_cn_records(
    records: List[Dict[str, Any]],
    filename: str,
    source_format: str,
    default_layer: str = "",
    note: str = "",
    batch_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Persist normalized Chinese paper records with smart non-destructive deduplication & enrichment."""
    now = _now()
    inserted = 0
    updated = 0
    skipped = 0
    layer_counts: Dict[str, int] = {}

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

        for rec in records:
            title = (rec.get("title") or "").strip()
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
            keywords = [k for k in (rec.get("keywords") or []) if k]
            abstract = (rec.get("abstract") or "").strip()
            fund_raw = (rec.get("fund_raw") or "").strip()
            citations = int(rec.get("citations") or 0)
            downloads = int(rec.get("downloads") or 0)
            doi = (rec.get("doi") or "").strip()
            cnki_url = (rec.get("cnki_url") or "").strip()

            dkey = _dedup_key(title, jname, pub_year)

            existing = conn.execute(
                """
                SELECT id, pub_date, authors_json, institutions_json, first_institution, province,
                       keywords_json, abstract, fund_raw, citations, downloads, doi, cnki_url
                FROM cn_works WHERE dedup_key = ?
                """,
                (dkey,),
            ).fetchone()

            if existing:
                wid = int(existing["id"])
                ext_authors = json.loads(existing["authors_json"] or "[]")
                ext_insts = json.loads(existing["institutions_json"] or "[]")
                ext_kws = json.loads(existing["keywords_json"] or "[]")

                best_authors = _prefer_list(ext_authors, authors)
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
                if abstract and (_has_cjk(abstract) and not _has_cjk(ext_abs)):
                    best_abs = abstract
                elif ext_abs and (_has_cjk(ext_abs) and not _has_cjk(abstract)):
                    best_abs = ext_abs
                else:
                    best_abs = abstract if len(abstract) > len(ext_abs) else ext_abs
                best_fund = fund_raw if len(fund_raw) > len(existing["fund_raw"] or "") else (existing["fund_raw"] or "")
                best_doi = doi or (existing["doi"] or "")
                best_url = cnki_url or (existing["cnki_url"] or "")
                best_pub_date = pub_date if len(pub_date) > len(existing["pub_date"] or "") else (existing["pub_date"] or "")

                cls = classify_cn_work(title, best_kws, best_abs, layer)
                conn.execute(
                    """
                    UPDATE cn_works SET
                        journal_id = ?, journal_name = ?, layer = ?, core_tier = ?, pub_date = ?,
                        authors_json = ?, institutions_json = ?, first_institution = ?,
                        province = ?, inst_type = ?, keywords_json = ?,
                        citations = ?, downloads = ?, abstract = ?, fund_raw = ?, fund_level = ?,
                        doi = ?, cnki_url = ?,
                        scope_class = ?, scope_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        jrow["id"], jname, layer, core_tier, best_pub_date,
                        json.dumps(best_authors, ensure_ascii=False),
                        json.dumps(best_insts, ensure_ascii=False), best_first_inst,
                        best_prov, best_inst_type, json.dumps(best_kws, ensure_ascii=False),
                        best_cites, best_dl, best_abs, best_fund, infer_fund_level(best_fund),
                        best_doi, best_url,
                        cls["scope_class"], cls["scope_reason"], now, wid,
                    ),
                )
                authors = best_authors
                norm_insts = best_insts
                keywords = best_kws
                province = best_prov
                updated += 1
            else:
                fund_level = infer_fund_level(fund_raw)
                cls = classify_cn_work(title, keywords, abstract, layer)
                wcur = conn.execute(
                    """
                    INSERT INTO cn_works (
                        dedup_key, title, journal_id, journal_name, layer, core_tier,
                        pub_year, pub_date, authors_json, institutions_json, first_institution,
                        province, inst_type, keywords_json, abstract, fund_raw, fund_level,
                        citations, downloads, doi, cnki_url, doc_type,
                        scope_class, scope_reason, human_final_scope, import_batch_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'article', ?, ?, '', ?, ?, ?)
                    """,
                    (
                        dkey, title, jrow["id"], jname, layer, core_tier,
                        pub_year, pub_date, json.dumps(authors, ensure_ascii=False),
                        json.dumps(norm_insts, ensure_ascii=False), first_inst,
                        province, inst_type, json.dumps(keywords, ensure_ascii=False),
                        abstract, fund_raw, fund_level, citations, downloads, doi, cnki_url,
                        cls["scope_class"], cls["scope_reason"], batch_id, now, now,
                    ),
                )
                wid = int(wcur.lastrowid)
                inserted += 1

            # Sync junction tables cleanly
            conn.execute("DELETE FROM cn_work_authors WHERE work_id = ?", (wid,))
            for idx, a in enumerate(authors[:20], 1):
                conn.execute("INSERT OR IGNORE INTO cn_work_authors (work_id, author_name, author_order) VALUES (?, ?, ?)", (wid, a, idx))

            conn.execute("DELETE FROM cn_work_institutions WHERE work_id = ?", (wid,))
            for idx, inst in enumerate(norm_insts[:10], 1):
                inst_prov = infer_province(inst) or (province if idx == 1 else "")
                conn.execute(
                    "INSERT OR IGNORE INTO cn_work_institutions (work_id, institution_name, province, inst_type, inst_order) VALUES (?, ?, ?, ?, ?)",
                    (wid, inst, inst_prov, infer_inst_type(inst), idx),
                )

            conn.execute("DELETE FROM cn_work_keywords WHERE work_id = ?", (wid,))
            for kw in keywords[:15]:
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

            layer_counts[layer] = layer_counts.get(layer, 0) + 1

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


def reclassify_all_cn_works() -> Dict[str, Any]:
    """Re-apply current journal layers/tiers and boundary/topic rules across all stored CN works."""
    now = _now()
    processed = 0
    with get_cn_frontier_db() as conn:
        jmap = {int(r["id"]): dict(r) for r in conn.execute("SELECT id, name, layer, core_tier FROM cn_journals").fetchall()}
        rows = conn.execute(
            "SELECT id, title, journal_id, layer, keywords_json, abstract, fund_raw, institutions_json FROM cn_works"
        ).fetchall()
        for r in rows:
            wid = int(r["id"])
            jrow = jmap.get(int(r["journal_id"])) if r["journal_id"] else None
            layer = jrow["layer"] if jrow else r["layer"]
            core_tier = jrow["core_tier"] if jrow else ""
            kws = json.loads(r["keywords_json"] or "[]")
            raw_insts = json.loads(r["institutions_json"] or "[]")
            insts: List[str] = []
            seen_ri = set()
            for ri in raw_insts:
                ni = normalize_institution(ri)
                if ni and ni not in seen_ri:
                    seen_ri.add(ni)
                    insts.append(ni)
            cls = classify_cn_work(r["title"], kws, r["abstract"] or "", layer)
            prov = ""
            for inst in insts:
                prov = infer_province(inst)
                if prov:
                    break
            first_inst = insts[0] if insts else ""
            conn.execute(
                """
                UPDATE cn_works SET
                    layer = ?, core_tier = ?, institutions_json = ?, first_institution = ?, province = ?, inst_type = ?,
                    fund_level = ?, scope_class = ?, scope_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    layer, core_tier, json.dumps(insts, ensure_ascii=False), first_inst, prov, infer_inst_type(first_inst),
                    infer_fund_level(r["fund_raw"] or ""), cls["scope_class"], cls["scope_reason"], now, wid,
                ),
            )
            conn.execute("DELETE FROM cn_work_institutions WHERE work_id = ?", (wid,))
            for idx, inst in enumerate(insts[:10], 1):
                inst_prov = infer_province(inst) or (prov if idx == 1 else "")
                conn.execute(
                    "INSERT OR IGNORE INTO cn_work_institutions (work_id, institution_name, province, inst_type, inst_order) VALUES (?, ?, ?, ?, ?)",
                    (wid, inst, inst_prov, infer_inst_type(inst), idx),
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
            processed += 1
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
