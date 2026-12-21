"""Fill missing Chinese abstracts on existing papers, preserving evidence and reversible edits."""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from collections import Counter
from urllib.parse import urlsplit

from .config import infer_fund_level
from .db import _now, get_cn_frontier_db
from .importer import (
    _norm_title_for_dedup, classify_cn_work, normalize_journal_name, parse_uploaded_file, sanitize_keywords,
)

_LINKS = ("keywords", "domains", "topics", "methods", "disciplines", "theories")
_DERIVED = ("pub_relevance", "article_type", "research_object", "research_orientation", "scope_class", "scope_reason")
_FIELDS = ("abstract", "keywords_json", "doi", "cnki_url", "data_tier", "fund_level",
           "disciplines_json", "theories_json", *_DERIVED, "updated_at")
_IDENTITY = ("title", "authors_json", "journal_name", "layer", "pub_year", "issue", "pages", "column_name")
_DOI = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I)


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def batch_id():
    return uuid.uuid4().hex


def doi(value):
    raw = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)", "", (value or "").strip(), flags=re.I)
    return raw.lower() if _DOI.fullmatch(raw) and len(raw) <= 200 else ""


def _issue(value):
    return str(value or "").strip().strip("第期").lstrip("0")


def _page(value):
    return re.split(r"[-—–,，+]", str(value or "").strip())[0].strip().lstrip("0")


def _author(value):
    return re.sub(r"[\s\d*＊,，]+", "", value or "").lower()


def matches(row, paper):
    if (row["journal_name"] != normalize_journal_name(paper.get("journal_name", "")) or
            row["pub_year"] != paper.get("pub_year") or not row["pub_year"]):
        return False
    title = _norm_title_for_dedup(row["title"])
    actual = _norm_title_for_dedup(paper.get("title", ""))
    if len(actual) < 5:
        return False
    for field, norm in (("issue", _issue), ("pages", _page), ("doi", doi)):
        if row[field] and paper.get(field) and norm(row[field]) != norm(paper[field]):
            return False
    old = json.loads(row["authors_json"] or "[]")
    new = paper.get("authors") or []
    if title != actual:
        # Some publisher pages omit the subtitle. Require the full author list and both pages.
        main = re.split(r"——|—{1,2}|--", row["title"], maxsplit=1)[0]
        pages = paper.get("pages", "")
        if not (paper.get("verified_print_issue") and len(actual) >= 10 and
                _norm_title_for_dedup(main) == actual and _issue(row["issue"]) and
                re.fullmatch(r"\d+-\d+", pages) and row["pages"] == pages and old and
                list(map(_author, old)) == list(map(_author, new))):
            return False
    if old and new and _author(old[0]) != _author(new[0]):
        return False
    return bool((doi(row["doi"]) and doi(row["doi"]) == doi(paper.get("doi"))) or
                (old and new and _author(old[0]) and _author(old[0]) == _author(new[0])))


def _snapshot(conn, row):
    links = {}
    for key in _LINKS:
        links[key] = sorted(r[1] for r in conn.execute("SELECT * FROM cn_work_" + key + " WHERE work_id=?", (row["id"],)))
    return {"values": {k: row[k] for k in _FIELDS}, "links": links,
            "identity": {k: row[k] for k in _IDENTITY}}


def _digest(data):
    return hashlib.sha256(_json(data).encode()).hexdigest()


def _write(conn, wid, values, links):
    conn.execute("UPDATE cn_works SET " + ",".join(k + "=?" for k in _FIELDS) + " WHERE id=?",
                 [values[k] for k in _FIELDS] + [wid])
    for key in _LINKS:
        conn.execute("DELETE FROM cn_work_" + key + " WHERE work_id=?", (wid,))
        conn.executemany("INSERT OR IGNORE INTO cn_work_" + key + " VALUES(?,?)",
                         [(wid, value) for value in links[key]])


def valid_abstract(value):
    return (40 <= len(value) <= 6000 and len(re.findall(r"[\u4e00-\u9fff]", value)) >= 15
            and not re.search(r"本刊创刊于|本刊是由|期刊简介|暂无摘要|无摘要|安全验证|<[^>]+>|\{\{|\ufffd", value)
            and not value.endswith(("…", "...", "…更多", "...更多")))


def _apply(conn, row, paper, batch, source, url="", license_url=""):
    abstract = (paper.get("abstract") or "").strip()
    if not valid_abstract(abstract):
        return "no_abstract"
    if not row or not matches(row, paper):
        return "mismatch"
    wid = row["id"]
    if (row["abstract"] or "").strip() or conn.execute(
            "SELECT 1 FROM cn_abstract_fills WHERE work_id=?", (wid,)).fetchone():
        return "occupied"
    public = bool(re.fullmatch(r"https://creativecommons\.org/(?:licenses/by/[34]\.0|publicdomain/zero/1\.0)/", license_url))
    before = _snapshot(conn, row)
    names = json.loads(row["keywords_json"] or "[]") or sanitize_keywords(paper.get("keywords") or [])
    cls = classify_cn_work(row["title"], names, abstract, row["layer"], journal_name=row["journal_name"],
                           column_name=row["column_name"], data_tier="full_meta")
    values = {key: cls[key] for key in _DERIVED}
    values.update(abstract=abstract, keywords_json=_json(names), data_tier="full_meta",
                  fund_level=infer_fund_level(row["fund_raw"], bool(row["fund_checked"]), "full_meta", abstract),
                  doi=row["doi"] or doi(paper.get("doi")), cnki_url=row["cnki_url"] or url,
                  disciplines_json=_json(cls["disciplines"]), theories_json=_json(cls["theories"]), updated_at=_now())
    links = {key: cls[key] for key in _LINKS if key != "keywords"}
    links["keywords"] = names[:15]
    _write(conn, wid, values, links)
    after = _snapshot(conn, conn.execute("SELECT * FROM cn_works WHERE id=?", (wid,)).fetchone())
    conn.execute("""INSERT INTO cn_abstract_fills
        (work_id,batch,source,source_url,license_url,display_ok,filled_at,before_json,after_hash)
        VALUES(?,?,?,?,?,?,?,?,?)""",
        (wid, batch, source, url, license_url, int(public), _now(), _json(before), _digest(after)))
    conn.execute("DELETE FROM cn_abstract_attempts WHERE work_id=?", (wid,))
    return "updated"


def apply_candidates(batch, candidates):
    """Re-read under the write lock, keeping all network I/O outside the transaction."""
    counts = Counter()
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for wid, source, paper, url, license_url, reason in candidates:
            row = conn.execute("""SELECT w.* FROM cn_visible_works w JOIN cn_journals j ON j.id=w.journal_id
                                  WHERE w.id=? AND j.enabled=1 AND NOT EXISTS (
                                      SELECT 1 FROM cn_abstract_attempts a WHERE a.work_id=w.id
                                      AND a.source='*' AND a.retry_at>?)""", (wid, int(time.time()))).fetchone()
            if not row:
                continue
            result = reason or _apply(conn, row, paper, batch, source, url, license_url)
            counts[result] += 1
            if result not in ("updated", "occupied"):
                conn.execute("INSERT OR REPLACE INTO cn_abstract_attempts VALUES (?,?,?,?)",
                             (wid, source, result, int(time.time()) + 30 * 86400))
        if counts["updated"]:
            conn.execute("DELETE FROM cn_analysis_cache")
    return dict(counts)


def apply_records(records, batch, *, official=False):
    """Exact-match approved imports and the curated CC sample. Never create a paper."""
    counts = Counter()
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for paper in records:
            name = normalize_journal_name(paper.get("journal_name", ""))
            rows = conn.execute("""SELECT w.* FROM cn_visible_works w JOIN cn_journals j ON j.id=w.journal_id
                    WHERE j.enabled=1 AND w.journal_name=? AND w.pub_year=?""",
                                (name, paper.get("pub_year")))
            hits = [r for r in rows if matches(r, paper)]
            if len(hits) != 1:
                counts["mismatch"] += 1
                continue
            row = hits[0]
            if official and conn.execute("SELECT 1 FROM cn_abstract_attempts WHERE work_id=? AND reason='rollback'",
                                         (row["id"],)).fetchone():
                continue
            url = paper.get("cnki_url") or ""
            if not official:
                # Uploaded links can contain personal identifiers or temporary library access tokens.
                url = "https://doi.org/" + doi(paper.get("doi")) if doi(paper.get("doi")) else ""
            elif urlsplit(url).hostname != "cbyys.sppc.edu.cn":
                raise ValueError("Invalid sample URL")
            result = _apply(conn, row, paper, batch, "官网" if official else "授权导入", url,
                            paper.get("license_url", "") if official else "")
            counts[result] += 1
        if counts["updated"]:
            conn.execute("DELETE FROM cn_analysis_cache")
    return dict(counts)


def import_missing_abstracts(filename, data):
    if not filename.lower().endswith((".csv", ".xlsx", ".txt", ".ris", ".bib")):
        raise ValueError("仅补摘要支持 CSV、Excel、TXT、RIS 或 BibTeX")
    _, records = parse_uploaded_file(filename, data)
    if len(records) > 500:
        raise ValueError("仅补摘要每个文件最多 500 条，请分批处理")
    batch = batch_id()
    counts = Counter()
    for offset in range(0, len(records), 25):
        counts.update(apply_records(records[offset:offset + 25], batch))
    updated = counts.get("updated", 0)
    return dict(batch=batch, total_parsed=len(records), updated=updated, inserted=0,
                skipped=len(records) - updated, reasons=counts)


def rollback(batch):
    """Revert only rows and labels still identical to this batch's writes."""
    restored = skipped = 0
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for fill in conn.execute("SELECT * FROM cn_abstract_fills WHERE batch=?", (batch,)).fetchall():
            wid = fill["work_id"]
            row = conn.execute("SELECT * FROM cn_works WHERE id=?", (wid,)).fetchone()
            if not row or _digest(_snapshot(conn, row)) != fill["after_hash"]:
                skipped += 1
                continue
            before = json.loads(fill["before_json"])
            _write(conn, wid, before["values"], before["links"])
            conn.execute("DELETE FROM cn_abstract_fills WHERE work_id=?", (wid,))
            conn.execute("INSERT OR REPLACE INTO cn_abstract_attempts VALUES(?,?,?,?)",
                         (wid, "*", "rollback", 253402300799))
            restored += 1
        if restored:
            conn.execute("DELETE FROM cn_analysis_cache")
    return dict(restored=restored, skipped=skipped)
