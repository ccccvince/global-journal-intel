import asyncio
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import httpx

from .paper_analyzer import translate_query_to_english

OPENALEX_BASE = "https://api.openalex.org"
DOAJ_BASE = "https://doaj.org/api/search/journals"
HEADERS = {
    "User-Agent": "GlobalJournalIntelHub/2.3 (mailto:global-journal-intel@qikanpublishing.bond)",
    "Accept": "application/json",
}


def _get_openalex_api_key() -> str:
    val = (os.getenv("OPENALEX_API_KEY") or "").strip()
    if val:
        return val
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if env_file.is_file():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("OPENALEX_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def _with_oa_key(params: Dict[str, Any]) -> Dict[str, Any]:
    key = _get_openalex_api_key()
    if key and "api_key" not in params:
        return {**params, "api_key": key}
    return params

ISSN_RE = re.compile(r"^\s*(\d{4})-?(\d{3}[\dXx])\s*$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
DOI_QUERY_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", re.IGNORECASE)
PLACEHOLDER_TITLE_RE = re.compile(
    r"^(title\s+pending\b|\(untitled\)|untitled|front\s+matter|back\s+matter|issue\s+information|table\s+of\s+contents|editorial\s+board|cover\s+image|masthead|erratum|corrigendum)\b",
    re.IGNORECASE,
)
_DOAJ_CACHE: Dict[str, Tuple[float, Optional[Dict[str, Any]]]] = {}
_DOAJ_TTL_SECONDS = 12 * 3600
_SEARCH_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_SEARCH_TTL_SECONDS = 300


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    entry = _SEARCH_CACHE.get(key)
    if entry and (time.time() - entry[0]) < _SEARCH_TTL_SECONDS:
        return entry[1]
    return None


def _cache_set(key: str, value: Dict[str, Any]) -> None:
    if len(_SEARCH_CACHE) > 120:
        oldest = sorted(_SEARCH_CACHE.items(), key=lambda kv: kv[1][0])[:40]
        for k, _ in oldest:
            _SEARCH_CACHE.pop(k, None)
    _SEARCH_CACHE[key] = (time.time(), value)

WORK_TYPE_LABELS = {
    "article": "期刊论文",
    "review": "综述论文",
    "book": "学术图书",
    "book-chapter": "图书章节",
    "preprint": "预印本",
    "proceedings-article": "会议论文",
    "editorial": "社论/编者按",
    "letter": "读者来信",
    "paratext": "刊物前附/目录",
    "dataset": "数据集",
    "dissertation": "学位论文",
    "report": "研究报告",
}

SOURCE_TYPE_LABELS = {
    "journal": "学术期刊",
    "ebook platform": "电子图书平台",
    "book series": "丛书系列",
    "repository": "开放仓储/预印本库",
    "conference": "学术会议",
    "metadata": "元数据集合",
    "other": "其他出版源",
}


def _norm_title(text: str) -> str:
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (text or "").lower()).strip()
    if s.startswith("the "):
        s = s[4:].strip()
    return s


def _reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos_words = []
    for word, positions in inverted_index.items():
        for pos in positions:
            pos_words.append((pos, word))
    if not pos_words:
        return ""
    pos_words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pos_words)


async def _fetch_doaj_apc(issn: str, client: httpx.AsyncClient) -> Optional[Dict[str, Any]]:
    """Fetch DOAJ APC record by ISSN with 12h in-memory TTL cache."""
    if not issn:
        return None
    now = time.time()
    cached = _DOAJ_CACHE.get(issn)
    if cached and (now - cached[0]) < _DOAJ_TTL_SECONDS:
        return cached[1]
    try:
        resp = await client.get(f"{DOAJ_BASE}/issn:{issn}", timeout=3.5)
        if resp.status_code != 200:
            _DOAJ_CACHE[issn] = (now, None)
            return None
        results = resp.json().get("results") or []
        if not results:
            _DOAJ_CACHE[issn] = (now, None)
            return None
        rec = results[0]
        bib = rec.get("bibjson") or {}
        apc = bib.get("apc") or {}
        max_list = apc.get("max") or []
        first_max = max_list[0] if max_list else {}
        parsed = {
            "has_apc": bool(apc.get("has_apc")),
            "amount": first_max.get("price"),
            "currency": (first_max.get("currency") or "").upper(),
            "url": apc.get("url") or "",
            "updated_at": (rec.get("last_updated") or "")[:10],
        }
        _DOAJ_CACHE[issn] = (now, parsed)
        return parsed
    except Exception:
        return None


def _build_apc_info(item: Dict[str, Any], doaj_apc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    apc_prices = item.get("apc_prices") or []
    oa_orig_amt = None
    oa_orig_cur = ""
    if apc_prices and isinstance(apc_prices, list) and isinstance(apc_prices[0], dict):
        oa_orig_amt = apc_prices[0].get("price")
        oa_orig_cur = (apc_prices[0].get("currency") or "").upper()
    oa_usd = item.get("apc_usd")

    info: Dict[str, Any] = {
        "apc_usd": oa_usd,
        "apc_original_amount": oa_orig_amt,
        "apc_original_currency": oa_orig_cur,
        "apc_doaj_amount": doaj_apc["amount"] if doaj_apc else None,
        "apc_doaj_currency": doaj_apc["currency"] if doaj_apc else "",
        "apc_doaj_updated": doaj_apc["updated_at"] if doaj_apc else "",
        "apc_official_url": doaj_apc["url"] if doaj_apc else "",
        "apc_status": "unknown",  # diamond_oa | verified | estimated_fx | openalex_ref | conflict | unknown
        "apc_display": "未公开 / 混合",
        "apc_note": "",
    }

    # Case 1: Cross-checked with DOAJ
    if doaj_apc is not None:
        if not doaj_apc["has_apc"]:
            info["apc_status"] = "diamond_oa"
            info["apc_display"] = "免 APC（DOAJ 钻石 OA）"
            info["apc_note"] = f"DOAJ 核验免费（更新于 {doaj_apc['updated_at'] or '近年'}）"
            return info

        d_amt = doaj_apc["amount"]
        d_cur = doaj_apc["currency"]
        if d_amt is not None and d_cur:
            # Check conflict against OpenAlex original price in same currency
            same_currency = (oa_orig_cur == d_cur) and (oa_orig_amt is not None)
            if same_currency and abs(float(oa_orig_amt) - float(d_amt)) > 1:
                info["apc_status"] = "conflict"
                info["apc_display"] = f"APC 待复核（OpenAlex {oa_orig_cur} {oa_orig_amt:,} / DOAJ {d_cur} {d_amt:,}）"
                info["apc_note"] = f"OpenAlex 与 DOAJ（{doaj_apc['updated_at']}）存在差异，请以出版商官网为准"
                return info
            # Non-USD currency with OpenAlex USD FX estimate
            if d_cur != "USD":
                info["apc_status"] = "estimated_fx"
                est = f"（约 ${int(oa_usd):,}，OpenAlex 汇率换算）" if oa_usd else ""
                info["apc_display"] = f"{d_cur} {d_amt:,}{est}"
                info["apc_note"] = f"原始报价为 {d_cur}，DOAJ 更新于 {doaj_apc['updated_at']}"
                return info
            # USD verified match
            info["apc_status"] = "verified"
            info["apc_display"] = f"USD {d_amt:,}"
            info["apc_note"] = f"OpenAlex 与 DOAJ 核验一致（{doaj_apc['updated_at']}）"
            return info

    # Case 2: OpenAlex only (no DOAJ record)
    if oa_orig_amt is not None and oa_orig_cur:
        if oa_orig_amt == 0:
            info["apc_status"] = "diamond_oa"
            info["apc_display"] = "免 APC（OpenAlex 标注 0）"
            return info
        if oa_orig_cur != "USD":
            info["apc_status"] = "estimated_fx"
            est = f"（约 ${int(oa_usd):,}，汇率换算）" if oa_usd else ""
            info["apc_display"] = f"{oa_orig_cur} {oa_orig_amt:,}{est}"
            info["apc_note"] = "原币种报价，美元值为 OpenAlex 汇率估算"
            return info
        info["apc_status"] = "openalex_ref"
        info["apc_display"] = f"USD {oa_orig_amt:,}"
        info["apc_note"] = "OpenAlex 参考值，请以期刊官网最新报价为准"
        return info

    if oa_usd is not None:
        if oa_usd == 0:
            info["apc_status"] = "diamond_oa"
            info["apc_display"] = "免 APC（钻石 OA）"
        else:
            info["apc_status"] = "openalex_ref"
            info["apc_display"] = f"约 USD {int(oa_usd):,}"
            info["apc_note"] = "OpenAlex 折算参考值"
    return info


def _classify_match(query: str, display_name: str, is_exact_issn: bool) -> Tuple[int, str, str]:
    if is_exact_issn:
        return (0, "exact_issn", "ISSN 精确匹配")
    nq = _norm_title(query)
    nt = _norm_title(display_name)
    if not nq:
        return (2, "browse", "目录浏览")
    if nt == nq:
        return (0, "exact_title", "精确刊名匹配")
    if nq in nt:
        return (1, "title_contains", "刊名包含")
    return (2, "topic_related", "主题相关")


ALLOWED_JOURNAL_SORTS = {
    "cited_by_count:desc",
    "works_count:desc",
    "relevance_score:desc",
    "summary_stats.2yr_mean_citedness:desc",
    "summary_stats.2yr_mean_citedness:asc",
    "summary_stats.h_index:desc",
}


async def search_journals(
    q: str = "",
    oa_only: bool = False,
    doaj_only: bool = False,
    sort: str = "cited_by_count:desc",
    min_if: Optional[float] = None,
    max_if: Optional[float] = None,
    per_page: int = 20,
) -> Dict[str, Any]:
    q_clean = (q or "").strip()
    sort_clean = sort if sort in ALLOWED_JOURNAL_SORTS else "cited_by_count:desc"
    if not q_clean and sort_clean == "relevance_score:desc":
        sort_clean = "cited_by_count:desc"
    cache_key = f"j|{q_clean.lower()}|{oa_only}|{doaj_only}|{sort_clean}|{min_if}|{max_if}|{per_page}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    issn_match = ISSN_RE.match(q_clean)
    is_exact_issn = bool(issn_match)

    filters = ["type:journal"]
    if oa_only:
        filters.append("is_oa:true")
    if doaj_only:
        filters.append("is_in_doaj:true")
    if min_if is not None and max_if is not None:
        lo = 0.01 if min_if <= 0 else round(float(min_if), 2)
        hi = round(float(max_if), 2)
        filters.append(f"summary_stats.2yr_mean_citedness:{lo}-{hi}")
    elif min_if is not None:
        lo = max(round(float(min_if) - 0.001, 3), 0.0)
        filters.append(f"summary_stats.2yr_mean_citedness:>{lo}")
    elif max_if is not None:
        hi = round(float(max_if), 2)
        filters.append(f"summary_stats.2yr_mean_citedness:0.01-{hi}")
    elif sort_clean == "summary_stats.2yr_mean_citedness:asc":
        filters.append("summary_stats.2yr_mean_citedness:>0.01")

    params: Dict[str, Any] = {
        "per-page": min(max(per_page, 1), 50),
        "sort": sort_clean,
    }
    if is_exact_issn:
        norm_issn = f"{issn_match.group(1)}-{issn_match.group(2).upper()}"
        filters.append(f"issn:{norm_issn}")
    elif q_clean:
        params["search"] = q_clean
    params["filter"] = ",".join(filters)

    async with httpx.AsyncClient(timeout=18.0, headers=HEADERS) as client:
        resp = await client.get(f"{OPENALEX_BASE}/sources", params=_with_oa_key(params))
        resp.raise_for_status()
        data = resp.json()
        raw_items = list(data.get("results", []))

        # For text queries, also probe exact display_name match so short titles (e.g. "Publications") aren't buried!
        if q_clean and not is_exact_issn:
            try:
                exact_filters = list(filters) + [f"display_name.search:{q_clean}"]
                r_exact = await client.get(
                    f"{OPENALEX_BASE}/sources",
                    params=_with_oa_key({"filter": ",".join(exact_filters), "per-page": 10}),
                    timeout=6.0,
                )
                if r_exact.status_code == 200:
                    seen_ids = {it.get("id") for it in raw_items}
                    for it in r_exact.json().get("results", []):
                        if it.get("id") not in seen_ids:
                            raw_items.append(it)
                            seen_ids.add(it.get("id"))
            except Exception:
                pass

        # Pre-rank so exact title hits rise to top before trimming to per_page
        ranked_raw: List[Tuple[int, int, Dict[str, Any], str, str]] = []
        for idx, item in enumerate(raw_items):
            tier, m_type, m_label = _classify_match(q_clean, item.get("display_name") or "", is_exact_issn)
            ranked_raw.append((tier, idx, item, m_type, m_label))
        if q_clean and not is_exact_issn:
            ranked_raw.sort(key=lambda x: (x[0], x[1]))
        ranked_raw = ranked_raw[: min(max(per_page, 1), 50)]

        # Fast parallel DOAJ cross-check for DOAJ-indexed journals (cached 12h)
        doaj_tasks = []
        doaj_indices = []
        for pos, (_, _, item, _, _) in enumerate(ranked_raw):
            issn_l = item.get("issn_l") or ((item.get("issn") or [""])[0])
            if item.get("is_in_doaj") and issn_l:
                doaj_indices.append(pos)
                doaj_tasks.append(_fetch_doaj_apc(issn_l, client))
        doaj_map: Dict[int, Optional[Dict[str, Any]]] = {}
        if doaj_tasks:
            doaj_results = await asyncio.gather(*doaj_tasks, return_exceptions=True)
            for pos, res in zip(doaj_indices, doaj_results):
                doaj_map[pos] = res if isinstance(res, dict) else None

    results = []
    for pos, (_, _, item, m_type, m_label) in enumerate(ranked_raw):
        summary_stats = item.get("summary_stats") or {}
        topics = [t.get("display_name", "") for t in (item.get("topics") or [])[:3] if t.get("display_name")]
        counts = sorted(
            item.get("counts_by_year") or [],
            key=lambda c: c.get("year", 0),
            reverse=True,
        )[:5]
        issn_l = item.get("issn_l") or ((item.get("issn") or [""])[0])
        apc_info = _build_apc_info(item, doaj_map.get(pos))
        results.append(
            {
                "id": (item.get("id") or "").split("/")[-1],
                "openalex_url": item.get("id") or "",
                "issn_l": issn_l,
                "name": item.get("display_name") or "",
                "publisher": item.get("host_organization_name") or "未标明出版商",
                "country_code": item.get("country_code") or "",
                "is_oa": bool(item.get("is_oa")),
                "is_in_doaj": bool(item.get("is_in_doaj")),
                **apc_info,
                "works_count": item.get("works_count") or 0,
                "cited_by_count": item.get("cited_by_count") or 0,
                "two_yr_mean_citedness": round(float(summary_stats.get("2yr_mean_citedness") or 0), 2),
                "h_index": summary_stats.get("h_index") or 0,
                "homepage_url": item.get("homepage_url") or "",
                "mjl_url": f"https://mjl.clarivate.com/search-results?issn={issn_l}" if issn_l else "",
                "match_type": m_type,
                "match_label": m_label,
                "topics": topics,
                "counts_by_year": counts,
            }
        )

    payload = {
        "total": (data.get("meta") or {}).get("count", len(results)),
        "results": results,
    }
    _cache_set(cache_key, payload)
    return payload


ALLOWED_PAPER_SORTS = {
    "publication_date:desc",
    "cited_by_count:desc",
    "relevance_score:desc",
}


def _sanitize_filter_text(text: str) -> str:
    """Strip OpenAlex filter delimiter characters (commas, colons, pipes) from search text."""
    s = re.sub(r"[,:|]+", " ", text or "")
    return re.sub(r"\s+", " ", s).strip()


def _build_title_abstract_expr(q: str, relax_cjk: bool = False) -> str:
    """Build precision title_and_abstract.search expression.
    Quotes multi-character Chinese phrases so OpenAlex does not split them into noisy single chars.
    """
    raw = (q or "").strip()
    if not raw:
        return ""
    if '"' in raw or re.search(r"\b(AND|OR|NOT)\b", raw):
        return _sanitize_filter_text(raw)

    if CJK_RE.search(raw):
        cleaned = re.sub(r"[，、；：。？！,;|]+", " ", raw)
        tokens = [t.strip() for t in cleaned.split() if t.strip()]
        if not tokens:
            return ""
        if relax_cjk:
            return _sanitize_filter_text(" ".join(tokens))
        parts: List[str] = []
        for tok in tokens:
            safe_tok = _sanitize_filter_text(tok).replace('"', "")
            if not safe_tok:
                continue
            if CJK_RE.search(safe_tok) and 2 <= len(safe_tok) <= 10:
                parts.append(f'"{safe_tok}"')
            else:
                parts.append(safe_tok)
        return " AND ".join(parts) if parts else ""

    return _sanitize_filter_text(raw)


async def search_papers(
    q: str = "",
    source_id: str = "",
    issn: str = "",
    year_from: Optional[int] = None,
    oa_only: bool = False,
    work_type: str = "",  # article | book | book-chapter | preprint | ""
    sort: str = "relevance_score:desc",
    page: int = 1,
    per_page: int = 20,
    translate_to_en: bool = False,
) -> Dict[str, Any]:
    q_clean = (q or "").strip()
    has_cjk = bool(q_clean and CJK_RE.search(q_clean))
    doi_match = DOI_QUERY_RE.match(q_clean) if q_clean else None
    page_num = max(1, int(page or 1))
    target_count = min(max(per_page, 1), 50)
    if page_num * target_count > 10000:
        page_num = max(1, 10000 // target_count)

    sort_clean = sort if sort in ALLOWED_PAPER_SORTS else "relevance_score:desc"
    if (not q_clean or doi_match) and sort_clean == "relevance_score:desc":
        sort_clean = "publication_date:desc"

    cache_key = (
        f"p3|{q_clean.lower()}|{source_id.strip()}|{issn.strip()}|{year_from}"
        f"|{oa_only}|{work_type.strip()}|{sort_clean}|{page_num}|{target_count}|{translate_to_en}"
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    effective_query = q_clean
    suggested_en_query = ""
    query_mode = "browse"
    if doi_match:
        query_mode = "doi"
    elif has_cjk and translate_to_en:
        en_q = await translate_query_to_english(q_clean)
        if en_q:
            effective_query = en_q
            suggested_en_query = en_q
            query_mode = "cross_en"
        else:
            query_mode = "zh_exact"
    elif has_cjk:
        query_mode = "zh_exact"
    elif q_clean:
        query_mode = "en_title_abs"

    fetch_count = target_count

    base_filters: List[str] = []
    if source_id.strip():
        sid = source_id.strip().split("/")[-1]
        base_filters.append(f"primary_location.source.id:{sid}")
    if issn.strip():
        base_filters.append(f"primary_location.source.issn:{issn.strip()}")
    if year_from:
        base_filters.append(f"from_publication_date:{year_from}-01-01")
    if oa_only:
        base_filters.append("is_oa:true")
    if work_type.strip():
        base_filters.append(f"type:{work_type.strip()}")

    def _make_params(expr: str, use_sort: str) -> Dict[str, Any]:
        f_list = list(base_filters)
        if doi_match:
            f_list.append(f"doi:https://doi.org/{doi_match.group(1)}")
        elif expr:
            f_list.append(f"title_and_abstract.search:{expr}")
        p_out: Dict[str, Any] = {
            "page": page_num,
            "per-page": fetch_count,
            "sort": use_sort,
        }
        if f_list:
            p_out["filter"] = ",".join(f_list)
        return p_out

    search_expr = "" if doi_match else _build_title_abstract_expr(effective_query, relax_cjk=False)
    params = _make_params(search_expr, sort_clean)
    relaxed_fallback = False

    async def _run_oa(p_req: Dict[str, Any]) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=20.0, headers=HEADERS) as client:
            resp = await client.get(f"{OPENALEX_BASE}/works", params=_with_oa_key(p_req))
            resp.raise_for_status()
            return resp.json()

    if query_mode == "zh_exact":
        # Fetch precision Chinese results & compute suggested English academic query concurrently (0ms extra wait)
        oa_task = _run_oa(params)
        tr_task = asyncio.wait_for(translate_query_to_english(q_clean), timeout=5.5)
        data_res, tr_res = await asyncio.gather(oa_task, tr_task, return_exceptions=True)
        if isinstance(data_res, Exception):
            raise data_res
        data = data_res
        if isinstance(tr_res, str):
            suggested_en_query = tr_res
    else:
        data = await _run_oa(params)

    # If strict quoted CJK phrase returned 0 hits, relax quotes once (still strictly title+abstract, never fulltext)
    if query_mode == "zh_exact" and not (data.get("results") or []):
        relaxed_expr = _build_title_abstract_expr(effective_query, relax_cjk=True)
        if relaxed_expr and relaxed_expr != search_expr:
            try:
                data_relaxed = await _run_oa(_make_params(relaxed_expr, "relevance_score:desc"))
                if data_relaxed.get("results"):
                    data = data_relaxed
                    relaxed_fallback = True
            except Exception:
                pass

    results = []
    for w in data.get("results", []):
        title_clean = (w.get("display_name") or w.get("title") or "").strip()
        if not title_clean or PLACEHOLDER_TITLE_RE.match(title_clean):
            continue
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        oa = w.get("open_access") or {}
        best_oa = w.get("best_oa_location") or {}

        auths = [
            (a.get("author") or {}).get("display_name", "")
            for a in (w.get("authorships") or [])[:5]
        ]
        authors_str = ", ".join(a for a in auths if a)
        if len(w.get("authorships") or []) > 5:
            authors_str += " et al."

        abstract = _reconstruct_abstract(w.get("abstract_inverted_index"))
        doi_raw = w.get("doi") or ""
        doi_url = doi_raw if doi_raw.startswith("http") else (f"https://doi.org/{doi_raw}" if doi_raw else "")
        landing_page_url = loc.get("landing_page_url") or ""
        pdf_url = loc.get("pdf_url") or best_oa.get("pdf_url") or ""
        # Strictly OA full-text URL only (NEVER substitute closed landing page or DOI)
        strict_oa_url = oa.get("oa_url") or (best_oa.get("landing_page_url") if oa.get("is_oa") else "") or ""

        w_type = w.get("type") or ""
        s_type = src.get("type") or ""
        source_name = src.get("display_name") or ""

        ref_ids = [
            (rw.split("/")[-1])
            for rw in (w.get("referenced_works") or [])[:120]
            if isinstance(rw, str) and rw.strip()
        ]
        results.append(
            {
                "id": (w.get("id") or "").split("/")[-1],
                "doi": doi_raw,
                "doi_url": doi_url,
                "landing_page_url": landing_page_url,
                "pdf_url": pdf_url,
                "oa_url": strict_oa_url,
                "title": title_clean,
                "publication_year": w.get("publication_year"),
                "publication_date": w.get("publication_date") or "",
                "type": w_type,
                "work_type_zh": WORK_TYPE_LABELS.get(w_type, w_type or "学术文献"),
                "journal_name": source_name,
                "source_name": source_name,
                "source_type": s_type,
                "source_type_zh": SOURCE_TYPE_LABELS.get(s_type, s_type or "出版载体"),
                "journal_id": (src.get("id") or "").split("/")[-1] if src.get("id") else "",
                "publisher_name": src.get("host_organization_name") or "",
                "authors": authors_str,
                "cited_by_count": w.get("cited_by_count") or 0,
                "is_oa": bool(oa.get("is_oa")),
                "oa_status": oa.get("oa_status") or "",
                "abstract": abstract,
                "referenced_works": ref_ids,
            }
        )

        if len(results) >= target_count:
            break

    total_count = (data.get("meta") or {}).get("count", len(results))
    payload = {
        "total": total_count,
        "page": page_num,
        "per_page": target_count,
        "max_pages": max(1, min((total_count + target_count - 1) // target_count, 10000 // target_count)) if total_count else 1,
        "results": results,
        "query_meta": {
            "original_query": q_clean,
            "effective_query": effective_query,
            "query_mode": query_mode,
            "suggested_en_query": suggested_en_query,
            "relaxed_fallback": relaxed_fallback,
        },
    }
    _cache_set(cache_key, payload)
    return payload


_WORK_BRIEF_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_WORK_BRIEF_TTL = 1800


async def fetch_works_references_batch(work_ids: List[str]) -> Dict[str, List[str]]:
    """Batch-fetch OpenAlex referenced_works IDs (up to 50 works per single HTTP call)."""
    clean_ids = [w.strip().split("/")[-1] for w in work_ids if w and re.match(r"^W\d+$", w.strip().split("/")[-1])]
    if not clean_ids:
        return {}
    out: Dict[str, List[str]] = {}
    async with httpx.AsyncClient(timeout=15.0, headers=HEADERS) as client:
        for i in range(0, len(clean_ids), 45):
            chunk = clean_ids[i : i + 45]
            try:
                resp = await client.get(
                    f"{OPENALEX_BASE}/works",
                    params=_with_oa_key({
                        "filter": f"openalex:{'|'.join(chunk)}",
                        "select": "id,referenced_works",
                        "per-page": len(chunk),
                    }),
                )
                if resp.status_code != 200:
                    continue
                for w in resp.json().get("results") or []:
                    wid = (w.get("id") or "").split("/")[-1]
                    if not isinstance(w.get("referenced_works"), list):
                        continue
                    refs = [
                        rw.split("/")[-1]
                        for rw in w["referenced_works"][:150]
                        if isinstance(rw, str) and rw.strip()
                    ]
                    if wid:
                        out[wid] = refs
            except Exception:
                continue
    return out


async def fetch_works_brief_batch(work_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Batch-fetch lightweight metadata for co-cited hub works (cached 30 min)."""
    now = time.time()
    clean_ids = [w.strip().split("/")[-1] for w in work_ids if w and re.match(r"^W\d+$", w.strip().split("/")[-1])]
    result: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []
    for wid in clean_ids:
        cached = _WORK_BRIEF_CACHE.get(wid)
        if cached and (now - cached[0]) < _WORK_BRIEF_TTL:
            result[wid] = cached[1]
        else:
            missing.append(wid)
    if not missing:
        return result

    async with httpx.AsyncClient(timeout=15.0, headers=HEADERS) as client:
        for i in range(0, len(missing), 25):
            chunk = missing[i : i + 25]
            try:
                resp = await client.get(
                    f"{OPENALEX_BASE}/works",
                    params=_with_oa_key({
                        "filter": f"openalex:{'|'.join(chunk)}",
                        "select": "id,display_name,publication_year,publication_date,cited_by_count,doi,primary_location,authorships,open_access,abstract_inverted_index,referenced_works",
                        "per-page": len(chunk),
                    }),
                )
                if resp.status_code != 200:
                    continue
                for w in resp.json().get("results") or []:
                    wid = (w.get("id") or "").split("/")[-1]
                    if not wid:
                        continue
                    loc = w.get("primary_location") or {}
                    src = loc.get("source") or {}
                    oa = w.get("open_access") or {}
                    auths = [
                        (a.get("author") or {}).get("display_name", "")
                        for a in (w.get("authorships") or [])[:5]
                    ]
                    authors_str = ", ".join(a for a in auths if a)
                    if len(w.get("authorships") or []) > 5:
                        authors_str += " et al."
                    doi_raw = w.get("doi") or ""
                    brief = {
                        "id": wid,
                        "title": (w.get("display_name") or wid).strip(),
                        "publication_year": w.get("publication_year"),
                        "publication_date": w.get("publication_date") or "",
                        "journal_name": src.get("display_name") or "",
                        "publisher_name": src.get("host_organization_name") or "",
                        "authors": authors_str,
                        "cited_by_count": w.get("cited_by_count") or 0,
                        "doi": doi_raw,
                        "doi_url": doi_raw if doi_raw.startswith("http") else (f"https://doi.org/{doi_raw}" if doi_raw else ""),
                        "is_oa": bool(oa.get("is_oa")),
                        "oa_status": oa.get("oa_status") or "",
                        "oa_url": oa.get("oa_url") or "",
                        "abstract": _reconstruct_abstract(w.get("abstract_inverted_index")),
                        "referenced_works": [
                            rw.split("/")[-1]
                            for rw in (w.get("referenced_works") or [])[:120]
                            if isinstance(rw, str) and rw.strip()
                        ],
                    }
                    if len(_WORK_BRIEF_CACHE) > 200:
                        oldest = sorted(_WORK_BRIEF_CACHE.items(), key=lambda kv: kv[1][0])[:60]
                        for k, _ in oldest:
                            _WORK_BRIEF_CACHE.pop(k, None)
                    _WORK_BRIEF_CACHE[wid] = (now, brief)
                    result[wid] = brief
            except Exception:
                continue
    return result
