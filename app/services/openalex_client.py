from typing import Any, Dict, List, Optional
import httpx

OPENALEX_BASE = "https://api.openalex.org"
HEADERS = {
    "User-Agent": "GlobalJournalIntelHub/1.0 (mailto:research-hub@example.org)",
    "Accept": "application/json",
}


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


async def search_journals(
    q: str = "",
    oa_only: bool = False,
    doaj_only: bool = False,
    sort: str = "cited_by_count:desc",
    per_page: int = 20,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {
        "per-page": min(max(per_page, 1), 50),
        "sort": sort,
    }
    filters = ["type:journal"]
    if oa_only:
        filters.append("is_oa:true")
    if doaj_only:
        filters.append("is_in_doaj:true")
    params["filter"] = ",".join(filters)
    if q.strip():
        params["search"] = q.strip()

    async with httpx.AsyncClient(timeout=18.0, headers=HEADERS) as client:
        resp = await client.get(f"{OPENALEX_BASE}/sources", params=params)
        resp.raise_for_status()
        data = resp.json()

    results = []
    for item in data.get("results", []):
        summary_stats = item.get("summary_stats") or {}
        topics = [t.get("display_name", "") for t in (item.get("topics") or [])[:3] if t.get("display_name")]
        counts = sorted(
            item.get("counts_by_year") or [],
            key=lambda c: c.get("year", 0),
            reverse=True,
        )[:5]
        results.append(
            {
                "id": (item.get("id") or "").split("/")[-1],
                "openalex_url": item.get("id") or "",
                "issn_l": item.get("issn_l") or "",
                "name": item.get("display_name") or "",
                "publisher": item.get("host_organization_name") or "未标明出版商",
                "country_code": item.get("country_code") or "",
                "is_oa": bool(item.get("is_oa")),
                "is_in_doaj": bool(item.get("is_in_doaj")),
                "apc_usd": item.get("apc_usd"),
                "works_count": item.get("works_count") or 0,
                "cited_by_count": item.get("cited_by_count") or 0,
                "two_yr_mean_citedness": round(float(summary_stats.get("2yr_mean_citedness") or 0), 2),
                "h_index": summary_stats.get("h_index") or 0,
                "homepage_url": item.get("homepage_url") or "",
                "topics": topics,
                "counts_by_year": counts,
            }
        )

    return {
        "total": (data.get("meta") or {}).get("count", len(results)),
        "results": results,
    }


async def search_papers(
    q: str = "",
    source_id: str = "",
    issn: str = "",
    year_from: Optional[int] = None,
    oa_only: bool = False,
    sort: str = "publication_date:desc",
    per_page: int = 20,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {
        "per-page": min(max(per_page, 1), 50),
        "sort": sort,
    }
    filters = []
    if source_id.strip():
        sid = source_id.strip().split("/")[-1]
        filters.append(f"primary_location.source.id:{sid}")
    if issn.strip():
        filters.append(f"primary_location.source.issn:{issn.strip()}")
    if year_from:
        filters.append(f"from_publication_date:{year_from}-01-01")
    if oa_only:
        filters.append("is_oa:true")
    if filters:
        params["filter"] = ",".join(filters)
    if q.strip():
        params["search"] = q.strip()

    async with httpx.AsyncClient(timeout=18.0, headers=HEADERS) as client:
        resp = await client.get(f"{OPENALEX_BASE}/works", params=params)
        resp.raise_for_status()
        data = resp.json()

    results = []
    for w in data.get("results", []):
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

        abstract = _reconstruct_abstract(w.get("abstract_inverted_index"))
        doi_raw = w.get("doi") or ""
        results.append(
            {
                "id": (w.get("id") or "").split("/")[-1],
                "doi": doi_raw,
                "title": w.get("display_name") or w.get("title") or "(Untitled)",
                "publication_year": w.get("publication_year"),
                "publication_date": w.get("publication_date") or "",
                "type": w.get("type") or "",
                "journal_name": src.get("display_name") or "",
                "journal_id": (src.get("id") or "").split("/")[-1] if src.get("id") else "",
                "publisher_name": src.get("host_organization_name") or "",
                "authors": authors_str,
                "cited_by_count": w.get("cited_by_count") or 0,
                "is_oa": bool(oa.get("is_oa")),
                "oa_status": oa.get("oa_status") or "",
                "oa_url": oa.get("oa_url") or loc.get("landing_page_url") or doi_raw,
                "abstract": abstract,
            }
        )

    return {
        "total": (data.get("meta") or {}).get("count", len(results)),
        "results": results,
    }
