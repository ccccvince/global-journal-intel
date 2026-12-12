"""OpenAlex synchronization, resumable checkpoints, external reference enrichment, and outflow sampling."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import httpx

from .config import (
    BOUNDARY_RULES_VERSION,
    L3_COMM_TARGETED_QUERIES,
    L4_LATAM_TARGETED_QUERIES,
    L5_AFRICA_TARGETED_QUERIES,
    QUERY_PACK_VERSION,
    WORKSPACE_VERSION,
    classify_publisher_group,
)
from .db import (
    FRONTIER_DB_PATH,
    FRONTIER_RAW_DIR,
    create_frontier_snapshot,
    get_frontier_db,
)
from .scope import persist_work_classification

OPENALEX_BASE = "https://api.openalex.org"

WORK_SELECT = (
    "id,doi,title,display_name,publication_year,publication_date,type,language,authorships,"
    "abstract_inverted_index,cited_by_count,open_access,apc_list,apc_paid,primary_location,"
    "primary_topic,referenced_works"
)

EXT_WORK_SELECT = (
    "id,doi,title,display_name,publication_year,cited_by_count,primary_location,primary_topic,authorships"
)

_SYNC_ASYNC_LOCK = asyncio.Lock()

RUNTIME_SYNC_STATE: Dict[str, Any] = {
    "running": False,
    "phase": "idle",
    "current_source": "",
    "sources_done": 0,
    "sources_total": 0,
    "fetched_total": 0,
    "outflow_sampled_source_works": 0,
    "outflow_unique_citing_works": 0,
    "started_at": "",
    "finished_at": "",
    "last_error": "",
}


def get_sync_runtime_status() -> Dict[str, Any]:
    return dict(RUNTIME_SYNC_STATE)


def _openalex_headers() -> Dict[str, str]:
    mailto = (os.getenv("OPENALEX_MAILTO") or "global-journal-intel@qikanpublishing.bond").strip()
    return {
        "User-Agent": f"GlobalJournalIntelHub/2.3 (mailto:{mailto})",
        "Accept": "application/json",
    }


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos_words: List[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions or []:
            pos_words.append((pos, word))
    pos_words.sort(key=lambda x: x[0])
    return " ".join(word for _, word in pos_words)


def _short_id(value: str) -> str:
    return (value or "").rstrip("/").split("/")[-1]


def _extract_apc_usd(item: Dict[str, Any]) -> Optional[float]:
    for field in ("apc_paid", "apc_list"):
        raw = item.get(field)
        if isinstance(raw, dict):
            val = raw.get("value_usd")
            if val is None and (raw.get("currency") or "").upper() == "USD":
                val = raw.get("value")
            if val is not None:
                try:
                    return float(val)
                except (TypeError, ValueError):
                    pass
        elif isinstance(raw, (int, float)):
            return float(raw)
    return None


def _upsert_journal(conn, source_id: str) -> Dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM frontier_journals WHERE openalex_source_id = ?",
        (source_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"未配置的 OpenAlex source: {source_id}")
    return dict(row)


def _upsert_author(conn, authorship: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
    author = authorship.get("author") or {}
    openalex_author_id = _short_id(author.get("id") or "")
    display_name = author.get("display_name") or authorship.get("raw_author_name") or "Unknown"
    orcid = author.get("orcid") or ""
    now = _now()
    if openalex_author_id:
        conn.execute(
            """
            INSERT INTO frontier_authors
                (openalex_author_id, orcid, display_name, works_count, cited_by_count, last_synced_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(openalex_author_id) DO UPDATE SET
                orcid = CASE WHEN excluded.orcid != '' THEN excluded.orcid ELSE frontier_authors.orcid END,
                display_name = excluded.display_name,
                works_count = CASE WHEN excluded.works_count > 0 THEN excluded.works_count ELSE frontier_authors.works_count END,
                cited_by_count = CASE WHEN excluded.cited_by_count > 0 THEN excluded.cited_by_count ELSE frontier_authors.cited_by_count END,
                last_synced_at = excluded.last_synced_at
            """,
            (
                openalex_author_id,
                orcid,
                display_name,
                int(author.get("works_count") or 0),
                int(author.get("cited_by_count") or 0),
                now,
            ),
        )
        author_id = conn.execute(
            "SELECT id FROM frontier_authors WHERE openalex_author_id = ?",
            (openalex_author_id,),
        ).fetchone()[0]
    else:
        raw_key = f"raw:{display_name.lower()}"
        conn.execute(
            "INSERT OR IGNORE INTO frontier_authors (openalex_author_id, orcid, display_name, last_synced_at) VALUES (?, ?, ?, ?)",
            (raw_key, orcid, display_name, now),
        )
        author_id = conn.execute(
            "SELECT id FROM frontier_authors WHERE openalex_author_id = ?",
            (raw_key,),
        ).fetchone()[0]
    return author_id, author


def _upsert_work(conn, item: Dict[str, Any], journal: Dict[str, Any], raw_path: str) -> int:
    now = _now()
    openalex_id = _short_id(item.get("id") or "")
    if not openalex_id:
        raise ValueError("OpenAlex work 缺少 id")
    primary_loc = item.get("primary_location") or {}
    source = item.get("source") or primary_loc.get("source") or {}
    source_id = _short_id(source.get("id") or journal["openalex_source_id"])
    journal_name = source.get("display_name") or journal["name"]
    publisher_name = source.get("host_organization_name") or ""
    publisher_group = classify_publisher_group(publisher_name, journal_name)
    journal_country_code = (source.get("country_code") or "").upper()

    primary_topic = item.get("primary_topic") or {}
    pt_name = primary_topic.get("display_name") or ""
    pt_subfield = (primary_topic.get("subfield") or {}).get("display_name") or ""
    pt_field = (primary_topic.get("field") or {}).get("display_name") or ""
    pt_domain = (primary_topic.get("domain") or {}).get("display_name") or ""

    oa = item.get("open_access") or {}
    apc_usd = _extract_apc_usd(item)
    title = item.get("title") or item.get("display_name") or ""
    abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
    doi = (item.get("doi") or "").replace("https://doi.org/", "").replace("http://dx.doi.org/", "").strip()

    conn.execute(
        """
        INSERT INTO frontier_works
            (openalex_id, doi, title, abstract, publication_year, publication_date, type, source_id,
             journal_id, journal_name, publisher_name, publisher_group, journal_country_code,
             primary_topic_name, primary_subfield, primary_field, primary_domain,
             language, is_oa, oa_status, oa_url, apc_usd, cited_by_count,
             citation_snapshot_at, raw_metadata_path, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(openalex_id) DO UPDATE SET
            doi = excluded.doi,
            title = excluded.title,
            abstract = excluded.abstract,
            publication_year = excluded.publication_year,
            publication_date = excluded.publication_date,
            type = excluded.type,
            source_id = excluded.source_id,
            journal_id = excluded.journal_id,
            journal_name = excluded.journal_name,
            publisher_name = excluded.publisher_name,
            publisher_group = excluded.publisher_group,
            journal_country_code = excluded.journal_country_code,
            primary_topic_name = excluded.primary_topic_name,
            primary_subfield = excluded.primary_subfield,
            primary_field = excluded.primary_field,
            primary_domain = excluded.primary_domain,
            language = excluded.language,
            is_oa = excluded.is_oa,
            oa_status = excluded.oa_status,
            oa_url = excluded.oa_url,
            apc_usd = excluded.apc_usd,
            cited_by_count = excluded.cited_by_count,
            citation_snapshot_at = excluded.citation_snapshot_at,
            raw_metadata_path = excluded.raw_metadata_path,
            updated_at = excluded.updated_at
        """,
        (
            openalex_id,
            doi,
            title,
            abstract,
            item.get("publication_year"),
            item.get("publication_date"),
            item.get("type") or "article",
            source_id,
            journal["id"],
            journal_name,
            publisher_name,
            publisher_group,
            journal_country_code,
            pt_name,
            pt_subfield,
            pt_field,
            pt_domain,
            item.get("language") or "",
            int(bool(oa.get("is_oa"))),
            oa.get("oa_status") or "",
            oa.get("oa_url") or "",
            apc_usd,
            int(item.get("cited_by_count") or 0),
            now,
            raw_path,
            now,
            now,
        ),
    )
    work_id = conn.execute("SELECT id FROM frontier_works WHERE openalex_id = ?", (openalex_id,)).fetchone()[0]

    conn.execute("DELETE FROM frontier_work_authors WHERE work_id = ?", (work_id,))
    for authorship in item.get("authorships") or []:
        author_id, _ = _upsert_author(conn, authorship)
        institutions = authorship.get("institutions") or []
        institution = institutions[0] if institutions else {}
        # Fallback to authorship.countries when institutions lacks country_code
        country_code = (institution.get("country_code") or "").strip().upper()
        if not country_code:
            auth_countries = authorship.get("countries") or []
            if auth_countries and isinstance(auth_countries[0], str):
                country_code = auth_countries[0].strip().upper()

        raw_aff_strings = authorship.get("raw_affiliation_strings") or []
        raw_affiliations = authorship.get("raw_affiliations") or []
        raw_affiliation = ""
        if raw_aff_strings and isinstance(raw_aff_strings[0], str):
            raw_affiliation = raw_aff_strings[0][:500]
        elif raw_affiliations and isinstance(raw_affiliations[0], dict):
            raw_affiliation = (raw_affiliations[0].get("raw_affiliation_string") or "")[:500]

        conn.execute(
            """
            INSERT INTO frontier_work_authors
                (work_id, author_id, raw_author_name, author_position, is_corresponding,
                 raw_affiliation, institution_name, institution_country_code, match_confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                work_id,
                author_id,
                authorship.get("raw_author_name") or (authorship.get("author") or {}).get("display_name") or "",
                authorship.get("author_position") or "",
                int(bool(authorship.get("is_corresponding"))),
                raw_affiliation,
                institution.get("display_name") or "",
                country_code,
                authorship.get("match_confidence"),
            ),
        )

    conn.execute("DELETE FROM frontier_citation_edges WHERE citing_work_id = ?", (work_id,))
    for ref in (item.get("referenced_works") or [])[:250]:
        ref_id = _short_id(ref)
        if not ref_id:
            continue
        local = conn.execute("SELECT id FROM frontier_works WHERE openalex_id = ?", (ref_id,)).fetchone()
        conn.execute(
            """
            INSERT OR IGNORE INTO frontier_citation_edges
                (citing_work_id, cited_openalex_id, cited_work_id, citation_snapshot_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (work_id, ref_id, local[0] if local else None, now, now),
        )

    persist_work_classification(
        conn,
        work_id,
        {
            "title": title,
            "abstract": abstract,
            "type": item.get("type") or "article",
            "journal_name": journal_name,
        },
        journal["layer"],
    )
    return work_id


def _write_raw_page(snapshot_id: int, source_id: str, page: int, payload: Dict[str, Any]) -> str:
    folder = FRONTIER_RAW_DIR / f"snapshot_{snapshot_id}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{source_id}_{page:04d}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    return str(path)


def _get_openalex_api_key() -> str:
    val = (os.getenv("OPENALEX_API_KEY") or "").strip()
    if val:
        return val
    from .db import BASE_DIR

    env_file = BASE_DIR / ".env"
    if env_file.is_file():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("OPENALEX_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


async def _get_with_retry(client: httpx.AsyncClient, url: str, params: Dict[str, Any], max_retries: int = 5) -> httpx.Response:
    delay = 2.0
    last_exc: Optional[Exception] = None
    api_key = _get_openalex_api_key()
    req_params = dict(params)
    if api_key and "api_key" not in req_params:
        req_params["api_key"] = api_key

    for attempt in range(max_retries):
        try:
            resp = await client.get(url, params=req_params, timeout=45.0)
            if resp.status_code in (429, 500, 502, 503, 504):
                if attempt == max_retries - 1:
                    resp.raise_for_status()
                await asyncio.sleep(delay)
                delay = min(delay * 2.0, 32.0)
                continue
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            # Never waste retry backoff on permanent 4xx errors (e.g. 400/401/403/404)
            if exc.response is not None and 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                raise
            last_exc = exc
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(delay)
            delay = min(delay * 2.0, 32.0)
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(delay)
            delay = min(delay * 2.0, 32.0)
    raise RuntimeError(f"OpenAlex request failed: {last_exc}")


async def _fetch_source(
    client: httpx.AsyncClient,
    source_id: str,
    max_records: int,
    snapshot_id: int,
    from_year: int = 2016,
    to_year: int = 2026,
    resume: bool = True,
) -> Dict[str, Any]:
    """Fetch works for one OpenAlex source.

    Uses cursor pagination when OPENALEX_API_KEY is configured, and falls back to
    numeric page=1..50 (per-page=200, up to 10,000 works/query) without requiring a key.
    """
    query_key = f"works:{source_id}:{from_year}-{to_year}"
    use_cursor = bool(_get_openalex_api_key())
    start_batch = 0
    first_position = "*" if use_cursor else 1
    position = first_position
    fetched = 0

    with get_frontier_db() as conn:
        journal = _upsert_journal(conn, source_id)
        existing_cp = conn.execute(
            "SELECT cursor, fetched, status FROM frontier_sync_checkpoints WHERE source_id = ? AND query_key = ?",
            (source_id, query_key),
        ).fetchone()
        # Legacy checkpoints don't identify the query. Replay those via idempotent upserts.
        if (
            resume
            and existing_cp
            and existing_cp["status"] in ("running", "error")
            and (existing_cp["cursor"] or "").startswith("{")
        ):
            saved = json.loads(existing_cp["cursor"])
            if saved["limit"] == max_records and (isinstance(saved["position"], int) or use_cursor):
                start_batch = saved["batch"]
                position = saved["position"]
                fetched = existing_cp["fetched"]

        initial_token = json.dumps({"batch": start_batch, "position": position, "limit": max_records})
        conn.execute(
            """
            INSERT INTO frontier_sync_checkpoints (source_id, query_key, cursor, fetched, status, last_run_at, error)
            VALUES (?, ?, ?, ?, 'running', ?, '')
            ON CONFLICT(source_id, query_key) DO UPDATE SET
                cursor = excluded.cursor,
                fetched = excluded.fetched,
                status = 'running',
                last_run_at = excluded.last_run_at,
                error = ''
            """,
            (source_id, query_key, initial_token, fetched, _now()),
        )

    pages_done = 0
    layer = journal.get("layer")
    if layer == "comm_ssci_targeted":
        query_batches = L3_COMM_TARGETED_QUERIES
    elif layer == "latam_ssci_targeted":
        query_batches = L4_LATAM_TARGETED_QUERIES
    elif layer == "africa_ssci_targeted":
        query_batches = L5_AFRICA_TARGETED_QUERIES
    else:
        query_batches = [None]

    per_page = min(200, max_records)
    for batch_idx in range(start_batch, len(query_batches)):
        targeted_q = query_batches[batch_idx]
        if batch_idx != start_batch:
            position = first_position
        while fetched < max_records:
            filt = f"primary_location.source.id:{source_id},from_publication_date:{from_year}-01-01,to_publication_date:{to_year}-12-31"
            if targeted_q:
                filt += f",type:article|review,title_and_abstract.search:{targeted_q}"
            params: Dict[str, Any] = {
                "filter": filt,
                "select": WORK_SELECT,
                "per-page": per_page,
                "sort": "publication_date:desc",
            }
            if isinstance(position, int):
                params["page"] = position
            else:
                params["cursor"] = position

            resp = await _get_with_retry(client, f"{OPENALEX_BASE}/works", params=params)
            payload = resp.json()
            results = payload.get("results") or []
            if not results:
                break
            selected = results[:max_records - fetched]
            meta = payload.get("meta") or {}
            if isinstance(position, int):
                total = int(meta.get("count") or 0)
                has_next_page = (
                    len(results) == per_page and position < 50
                    and (not total or position * per_page < total)
                )
                next_position = position + 1 if has_next_page else None
            else:
                next_position = meta.get("next_cursor")

            next_token = json.dumps({
                "batch": batch_idx if next_position else batch_idx + 1,
                "position": next_position or first_position,
                "limit": max_records,
            })
            raw_path = _write_raw_page(snapshot_id, source_id, pages_done + 1, payload)
            with get_frontier_db() as conn:
                for item in selected:
                    _upsert_work(conn, item, journal, raw_path)
                fetched += len(selected)
                conn.execute(
                    "UPDATE frontier_sync_checkpoints SET cursor = ?, fetched = ?, last_run_at = ? WHERE source_id = ? AND query_key = ?",
                    (next_token, fetched, _now(), source_id, query_key),
                )
            pages_done += 1
            RUNTIME_SYNC_STATE["fetched_total"] += len(selected)
            if not next_position or fetched >= max_records:
                break
            position = next_position
            await asyncio.sleep(0.15)

    with get_frontier_db() as conn:
        conn.execute(
            "UPDATE frontier_sync_checkpoints SET cursor = '', fetched = ?, status = 'done', last_run_at = ?, error = '' WHERE source_id = ? AND query_key = ?",
            (fetched, _now(), source_id, query_key),
        )
    return {"source_id": source_id, "fetched": fetched, "pages": pages_done}


def _refresh_local_citation_counts() -> None:
    with get_frontier_db() as conn:
        conn.execute(
            """
            UPDATE frontier_citation_edges
            SET cited_work_id = (
                SELECT id FROM frontier_works w
                WHERE w.openalex_id = frontier_citation_edges.cited_openalex_id
            )
            """
        )
        conn.execute(
            """
            UPDATE frontier_works
            SET local_citation_count = (
                SELECT COUNT(*) FROM frontier_citation_edges e
                WHERE e.cited_work_id = frontier_works.id
            )
            """
        )


def compute_prisma_live(conn) -> List[Dict[str, Any]]:
    """Compute conservative, side-effect-free PRISMA funnel stages (input == output + excluded)."""
    total = conn.execute(
        """
        SELECT COUNT(*) FROM frontier_works w
        JOIN frontier_journals j ON j.id = w.journal_id
        WHERE j.enabled = 1
        """
    ).fetchone()[0]
    eligible = conn.execute(
        """
        SELECT COUNT(*) FROM frontier_works w
        JOIN frontier_journals j ON j.id = w.journal_id
        WHERE j.enabled = 1 AND w.type IN ('article', 'review')
        """
    ).fetchone()[0]
    non_research = max(total - eligible, 0)

    layer_rows = conn.execute(
        """
        SELECT j.layer,
               CASE
                   WHEN s.human_final_scope IS NOT NULL AND s.human_final_scope != '' THEN s.human_final_scope
                   WHEN s.rule_suggested_scope = 'core_candidate' THEN 'core_publishing'
                   ELSE s.rule_suggested_scope
               END AS eff,
               COUNT(*) AS cnt
        FROM frontier_works w
        JOIN frontier_journals j ON j.id = w.journal_id
        JOIN frontier_scope_classifications s ON s.work_id = w.id
        WHERE j.enabled = 1 AND w.type IN ('article', 'review')
        GROUP BY j.layer, eff
        """
    ).fetchall()

    l1_total = 0
    l1_in = 0
    l2_total = 0
    l2_in = 0
    l3_total = 0
    l3_in = 0
    l4_total = 0
    l4_in = 0
    l5_total = 0
    l5_in = 0
    borderline = 0
    adj_excluded = 0
    for r in layer_rows:
        cnt = int(r["cnt"])
        eff = r["eff"]
        if r["layer"] == "core_seed":
            l1_total += cnt
            if eff == "core_publishing":
                l1_in += cnt
        elif r["layer"] == "comm_ssci_targeted":
            l3_total += cnt
            if eff == "core_publishing":
                l3_in += cnt
        elif r["layer"] == "latam_ssci_targeted":
            l4_total += cnt
            if eff == "core_publishing":
                l4_in += cnt
        elif r["layer"] == "africa_ssci_targeted":
            l5_total += cnt
            if eff == "core_publishing":
                l5_in += cnt
        else:
            l2_total += cnt
            if eff == "core_publishing":
                l2_in += cnt
        if eff == "borderline":
            borderline += cnt
        elif eff != "core_publishing":
            adj_excluded += cnt

    core_total = l1_in + l2_in + l3_in + l4_in + l5_in
    boundary_excluded = max(eligible - core_total, 0)

    stages = [
        (
            1,
            "原始拉取（L1/L2 全量 + L3/L4/L5 定向）",
            total,
            0,
            total,
            {"l1_raw": l1_total, "l2_raw": l2_total, "l3_raw": l3_total, "l4_raw": l4_total, "l5_raw": l5_total},
        ),
        (
            2,
            "文献类型门（Article + Review）",
            total,
            non_research,
            eligible,
            {"non_research_type": non_research},
        ),
        (
            3,
            "L1 核心实践刊纳入",
            l1_total,
            max(l1_total - l1_in, 0),
            l1_in,
            {"l1_excluded_or_borderline": max(l1_total - l1_in, 0)},
        ),
        (
            4,
            "L2 交叉刊 A×B−C 过滤纳入",
            l2_total,
            max(l2_total - l2_in, 0),
            l2_in,
            {"l2_filtered_out": max(l2_total - l2_in, 0)},
        ),
        (
            5,
            "L3 新传/文化 SSCI 定向核查纳入",
            l3_total,
            max(l3_total - l3_in, 0),
            l3_in,
            {"l3_filtered_out": max(l3_total - l3_in, 0)},
        ),
        (
            6,
            "L4 拉美西葡语钻石 OA 刊定向核查纳入",
            l4_total,
            max(l4_total - l4_in, 0),
            l4_in,
            {"l4_filtered_out": max(l4_total - l4_in, 0)},
        ),
        (
            7,
            "L5 非洲出版与学术交流刊定向核查纳入",
            l5_total,
            max(l5_total - l5_in, 0),
            l5_in,
            {"l5_filtered_out": max(l5_total - l5_in, 0)},
        ),
        (
            8,
            "最终核心出版学分析集（含人工复核）",
            eligible,
            boundary_excluded,
            core_total,
            {"borderline_pending": borderline, "out_of_scope": adj_excluded},
        ),
    ]
    return [
        {
            "stage_order": order,
            "stage_name": name,
            "input_count": inp,
            "excluded_count": exc,
            "output_count": out,
            "exclusion_reasons": reasons,
        }
        for order, name, inp, exc, out, reasons in stages
    ]


def persist_prisma(snapshot_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_frontier_db() as conn:
        if snapshot_id is None:
            row = conn.execute("SELECT id FROM frontier_snapshots ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                snapshot_id = int(row[0])
            else:
                total = conn.execute("SELECT COUNT(*) FROM frontier_works").fetchone()[0]
                now = _now()
                snapshot_id = int(
                    conn.execute(
                        """
                        INSERT INTO frontier_snapshots
                            (version, query_pack_version, taxonomy_version, boundary_rules_version, record_count, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (WORKSPACE_VERSION, QUERY_PACK_VERSION, WORKSPACE_VERSION, BOUNDARY_RULES_VERSION, total, now),
                    ).lastrowid
                )
        stages = compute_prisma_live(conn)
        conn.execute("DELETE FROM frontier_prisma_flows WHERE snapshot_id = ?", (snapshot_id,))
        now = _now()
        for st in stages:
            conn.execute(
                """
                INSERT INTO frontier_prisma_flows
                    (snapshot_id, stage_order, stage_name, input_count, excluded_count, output_count, exclusion_reasons_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    st["stage_order"],
                    st["stage_name"],
                    st["input_count"],
                    st["excluded_count"],
                    st["output_count"],
                    json.dumps(st["exclusion_reasons"], ensure_ascii=False),
                    now,
                ),
            )
    return stages


def reclassify_all_works() -> Dict[str, Any]:
    """Re-run rule classification, 9 domains, topics, theories, and study countries on all stored works."""
    from .analytics import clear_analysis_cache

    with get_frontier_db() as conn:
        rows = conn.execute(
            """
            SELECT w.id, w.title, w.abstract, w.type, COALESCE(w.journal_name, j.name, '') AS journal_name,
                   COALESCE(j.layer, 'core_seed') AS layer
            FROM frontier_works w
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            """
        ).fetchall()
        for r in rows:
            persist_work_classification(
                conn,
                int(r["id"]),
                {
                    "title": r["title"],
                    "abstract": r["abstract"],
                    "type": r["type"],
                    "journal_name": r["journal_name"],
                },
                r["layer"],
            )
    clear_analysis_cache()
    flows = persist_prisma()
    return {"reclassified": len(rows), "prisma": flows}


async def enrich_external_references(min_cocite: int = 2, max_works: int = 1000) -> Dict[str, Any]:
    """Batch-enrich top externally cited references for Knowledge Inflow Sankey & External Seminal Works."""
    from .analytics import clear_analysis_cache

    with get_frontier_db() as conn:
        rows = conn.execute(
            """
            SELECT e.cited_openalex_id, COUNT(DISTINCT e.citing_work_id) AS freq
            FROM frontier_citation_edges e
            LEFT JOIN frontier_external_works x ON x.openalex_id = e.cited_openalex_id
            WHERE e.cited_work_id IS NULL AND x.openalex_id IS NULL
            GROUP BY e.cited_openalex_id
            HAVING freq >= ?
            ORDER BY freq DESC
            LIMIT ?
            """,
            (min_cocite, max_works),
        ).fetchall()
    target_ids = [r["cited_openalex_id"] for r in rows]
    if not target_ids:
        return {"enriched": 0, "candidates": 0}

    enriched = 0
    now = _now()
    async with httpx.AsyncClient(headers=_openalex_headers(), timeout=60.0) as client:
        for i in range(0, len(target_ids), 50):
            batch = target_ids[i : i + 50]
            filter_val = "|".join(batch)
            try:
                resp = await _get_with_retry(
                    client,
                    f"{OPENALEX_BASE}/works",
                    params={
                        "filter": f"openalex_id:{filter_val}",
                        "select": EXT_WORK_SELECT,
                        "per-page": 50,
                    },
                )
                items = resp.json().get("results") or []
            except Exception:
                continue

            with get_frontier_db() as conn:
                for it in items:
                    oid = _short_id(it.get("id") or "")
                    if not oid:
                        continue
                    pt = it.get("primary_topic") or {}
                    src = (it.get("primary_location") or {}).get("source") or {}
                    authors = [
                        (a.get("author") or {}).get("display_name") or a.get("raw_author_name") or ""
                        for a in (it.get("authorships") or [])[:3]
                    ]
                    authors_short = ", ".join(x for x in authors if x)
                    if len(it.get("authorships") or []) > 3:
                        authors_short += " et al."
                    doi = (it.get("doi") or "").replace("https://doi.org/", "").strip()
                    conn.execute(
                        """
                        INSERT INTO frontier_external_works
                            (openalex_id, doi, title, publication_year, source_name,
                             primary_topic_name, primary_subfield, primary_field, primary_domain,
                             cited_by_count, authors_short, enriched_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(openalex_id) DO UPDATE SET
                            title = excluded.title,
                            source_name = excluded.source_name,
                            primary_topic_name = excluded.primary_topic_name,
                            primary_subfield = excluded.primary_subfield,
                            primary_field = excluded.primary_field,
                            primary_domain = excluded.primary_domain,
                            cited_by_count = excluded.cited_by_count,
                            authors_short = excluded.authors_short,
                            enriched_at = excluded.enriched_at
                        """,
                        (
                            oid,
                            doi,
                            it.get("title") or it.get("display_name") or "",
                            it.get("publication_year"),
                            src.get("display_name") or "",
                            pt.get("display_name") or "",
                            (pt.get("subfield") or {}).get("display_name") or "",
                            (pt.get("field") or {}).get("display_name") or "",
                            (pt.get("domain") or {}).get("display_name") or "",
                            int(it.get("cited_by_count") or 0),
                            authors_short,
                            now,
                        ),
                    )
                    enriched += 1
            await asyncio.sleep(0.15)
    clear_analysis_cache()
    return {"enriched": enriched, "candidates": len(target_ids)}


def _aggregate_outflow_works(works: Iterable[Dict[str, Any]]) -> Tuple[Dict[str, int], Dict[str, int], int]:
    """Aggregate unique citing works by primary field and Social Sciences subfield.

    OpenAlex batch queries can return the same citing work in multiple batches when
    it cites several sampled source works. Deduplicate globally by work ID before
    counting so outflow totals represent unique citing documents.
    """
    field_totals: Dict[str, int] = {}
    ss_subfield_totals: Dict[str, int] = {}
    seen: set[str] = set()
    for work in works:
        wid = _short_id(work.get("id") or "")
        if not wid or wid in seen:
            continue
        seen.add(wid)
        topic = work.get("primary_topic") or {}
        field = (topic.get("field") or {}).get("display_name") or ""
        subfield = (topic.get("subfield") or {}).get("display_name") or ""
        field = field.strip()
        subfield = subfield.strip()
        if field and field.lower() != "unknown":
            field_totals[field] = field_totals.get(field, 0) + 1
            if field == "Social Sciences" and subfield and subfield.lower() != "unknown":
                ss_subfield_totals[subfield] = ss_subfield_totals.get(subfield, 0) + 1
    return field_totals, ss_subfield_totals, len(seen)


async def sample_knowledge_outflow(sample_size: int = 60) -> Dict[str, Any]:
    """Sample citing disciplines for top core works and deduplicate citing documents globally."""
    from .analytics import clear_analysis_cache

    with get_frontier_db() as conn:
        snap = conn.execute("SELECT id FROM frontier_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        snapshot_id = int(snap[0]) if snap else None
        rows = conn.execute(
            """
            SELECT w.openalex_id
            FROM frontier_works w
            JOIN frontier_journals j ON j.id = w.journal_id
            JOIN frontier_scope_classifications s ON s.work_id = w.id
            WHERE j.enabled = 1
              AND COALESCE(NULLIF(s.human_final_scope, ''), CASE WHEN s.rule_suggested_scope = 'core_candidate' THEN 'core_publishing' ELSE s.rule_suggested_scope END) = 'core_publishing'
              AND w.cited_by_count > 0
            ORDER BY w.cited_by_count DESC
            LIMIT ?
            """,
            (sample_size,),
        ).fetchall()
    work_ids = [r["openalex_id"] for r in rows]
    if not work_ids:
        return {"sampled_works": 0, "unique_citing_works": 0, "fields": 0, "social_sciences_subfields": 0}

    citing_work_rows: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(headers=_openalex_headers(), timeout=45.0) as client:
        for i in range(0, len(work_ids), 20):
            batch = work_ids[i : i + 20]
            batch_filter = f"cites:{'|'.join(batch)}"
            use_cursor = bool(_get_openalex_api_key())
            position: Any = "*" if use_cursor else 1
            seen_positions: set[str] = set()
            try:
                while True:
                    page_params: Dict[str, Any] = {
                        "filter": batch_filter,
                        "select": "id,primary_topic",
                        "per-page": 200,
                    }
                    if use_cursor:
                        page_params["cursor"] = position
                    else:
                        page_params["page"] = position
                    resp = await _get_with_retry(
                        client,
                        f"{OPENALEX_BASE}/works",
                        params=page_params,
                    )
                    payload = resp.json()
                    rows = payload.get("results") or []
                    if not isinstance(rows, list):
                        raise ValueError("Expected OpenAlex results list")
                    citing_work_rows.extend(rows)
                    if use_cursor:
                        next_position = (payload.get("meta") or {}).get("next_cursor")
                        if not next_position or str(next_position) in seen_positions:
                            break
                        seen_positions.add(str(next_position))
                        position = next_position
                    else:
                        if len(rows) < 200 or int(position) >= 50:
                            break
                        position = int(position) + 1
                    await asyncio.sleep(0.05)
            except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                error = f"知识外溢抽样未完成，已保留上次统计（第 {i // 20 + 1} 批，{type(exc).__name__}）"
                RUNTIME_SYNC_STATE["last_error"] = error
                return {"sampled_works": 0, "fields": 0, "error": error}
            await asyncio.sleep(0.12)

    field_totals, ss_subfield_totals, unique_citing_works = _aggregate_outflow_works(citing_work_rows)
    RUNTIME_SYNC_STATE["outflow_sampled_source_works"] = len(work_ids)
    RUNTIME_SYNC_STATE["outflow_unique_citing_works"] = unique_citing_works
    now = _now()
    with get_frontier_db() as conn:
        conn.execute("DELETE FROM frontier_outflow_stats")
        for field_name, cnt in sorted(field_totals.items(), key=lambda x: x[1], reverse=True)[:25]:
            conn.execute(
                """
                INSERT INTO frontier_outflow_stats
                    (snapshot_id, target_field, target_domain, granularity, parent_field, citing_works_count, sampled_source_works, created_at)
                VALUES (?, ?, '', 'field', '', ?, ?, ?)
                """,
                (snapshot_id, field_name, cnt, len(work_ids), now),
            )
        for sf_name, cnt in sorted(ss_subfield_totals.items(), key=lambda x: x[1], reverse=True)[:25]:
            conn.execute(
                """
                INSERT INTO frontier_outflow_stats
                    (snapshot_id, target_field, target_domain, granularity, parent_field, citing_works_count, sampled_source_works, created_at)
                VALUES (?, ?, 'Social Sciences', 'subfield', 'Social Sciences', ?, ?, ?)
                """,
                (snapshot_id, sf_name, cnt, len(work_ids), now),
            )
    clear_analysis_cache()
    return {
        "sampled_works": len(work_ids),
        "unique_citing_works": unique_citing_works,
        "fields": len(field_totals),
        "social_sciences_subfields": len(ss_subfield_totals),
    }


async def sync_frontier(
    source_ids: Optional[Iterable[str]] = None,
    max_per_source: int = 5000,
    from_year: int = 2016,
    to_year: int = 2026,
    resume: bool = True,
    enrich_external: bool = True,
) -> Dict[str, Any]:
    """Guarded full/resumable sync across enabled journals + local citation refresh + Phase 2 enrichment."""
    from .analytics import clear_analysis_cache

    if _SYNC_ASYNC_LOCK.locked():
        return {"status": "already_running", "runtime": get_sync_runtime_status()}

    lock_path = FRONTIER_DB_PATH.parent / "frontier_sync.lock"
    lock_fh = None
    async with _SYNC_ASYNC_LOCK:
        try:
            lock_fh = open(lock_path, "w", encoding="utf-8")
            try:
                import fcntl

                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except ImportError:
                pass
            except BlockingIOError:
                return {"status": "already_running_other_process", "runtime": get_sync_runtime_status()}

            with get_frontier_db() as conn:
                if source_ids:
                    id_list = [s.strip() for s in source_ids if s.strip()]
                    placeholders = ",".join("?" for _ in id_list)
                    rows = conn.execute(
                        f"SELECT openalex_source_id FROM frontier_journals WHERE openalex_source_id IN ({placeholders})",
                        tuple(id_list),
                    ).fetchall()
                else:
                    rows = conn.execute("SELECT openalex_source_id FROM frontier_journals WHERE enabled = 1").fetchall()
                init_journals = [r[0] for r in rows]

            RUNTIME_SYNC_STATE.update(
                {
                    "running": True,
                    "phase": "fetching_sources",
                    "current_source": "",
                    "sources_done": 0,
                    "sources_total": len(init_journals),
                    "fetched_total": 0,
                    "started_at": _now(),
                    "finished_at": "",
                    "last_error": "",
                }
            )

            snapshot_id = create_frontier_snapshot(0)
            results: List[Dict[str, Any]] = []
            async with httpx.AsyncClient(headers=_openalex_headers(), timeout=60.0) as client:
                for idx, source_id in enumerate(init_journals, 1):
                    RUNTIME_SYNC_STATE["current_source"] = source_id
                    try:
                        results.append(
                            await _fetch_source(
                                client,
                                source_id,
                                max_per_source,
                                snapshot_id,
                                from_year=from_year,
                                to_year=to_year,
                                resume=resume,
                            )
                        )
                    except Exception as exc:
                        err_msg = str(exc)[:1000]
                        RUNTIME_SYNC_STATE["last_error"] = f"{source_id}: {err_msg}"
                        with get_frontier_db() as conn:
                            conn.execute(
                                "UPDATE frontier_sync_checkpoints SET status = 'error', error = ?, last_run_at = ? WHERE source_id = ?",
                                (err_msg, _now(), source_id),
                            )
                        results.append({"source_id": source_id, "fetched": 0, "error": err_msg})
                    RUNTIME_SYNC_STATE["sources_done"] = idx

            RUNTIME_SYNC_STATE["phase"] = "refreshing_citations"
            _refresh_local_citation_counts()

            ext_summary: Dict[str, Any] = {}
            outflow_summary: Dict[str, Any] = {}
            if enrich_external:
                RUNTIME_SYNC_STATE["phase"] = "enriching_external_refs"
                ext_summary = await enrich_external_references(min_cocite=2, max_works=800)
                RUNTIME_SYNC_STATE["phase"] = "sampling_outflow"
                outflow_summary = await sample_knowledge_outflow(sample_size=60)

            with get_frontier_db() as conn:
                count = conn.execute("SELECT COUNT(*) FROM frontier_works").fetchone()[0]
                conn.execute("UPDATE frontier_snapshots SET record_count = ? WHERE id = ?", (count, snapshot_id))
            flows = persist_prisma(snapshot_id)
            clear_analysis_cache()
            RUNTIME_SYNC_STATE.update(
                {
                    "running": False,
                    "phase": "done",
                    "current_source": "",
                    "finished_at": _now(),
                }
            )
            return {
                "snapshot_id": snapshot_id,
                "record_count": count,
                "sources": results,
                "external_enrichment": ext_summary,
                "outflow_sampling": outflow_summary,
                "prisma": flows,
                "workspace_version": WORKSPACE_VERSION,
            }
        except Exception as exc:
            RUNTIME_SYNC_STATE.update({"running": False, "phase": "error", "last_error": str(exc)[:1000], "finished_at": _now()})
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
