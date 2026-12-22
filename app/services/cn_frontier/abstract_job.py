"""Resumable, low-volume backfill. One active worker across blue/green slots."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import Counter, defaultdict
from pathlib import Path

import httpx

from .abstract_feeds import DAILY, FRIEND, OPENALEX, PORTALS, TARGETS, PauseSource, daily_pages
from .abstract_sources import CROSSREF, EDITOR, JOURNALS, MAGTECH, PRINT, SCIENCE, TECH, Reader
from .abstracts import apply_candidates, apply_records, batch_id, matches
from .db import _now, get_cn_frontier_db
from .importer import _norm_title_for_dedup

LOG = logging.getLogger(__name__)
STATE_KEY = "cn_abstract_job_v1"
SAMPLE = Path(__file__).with_name("seeds") / "abstract_ccby.json"
LIMITS = {TECH: 40, SCIENCE: 40}
ISSUES_PER_RUN = 2
TRANSIENT = {"ReadTimeout", "ConnectTimeout", "ConnectError", "ReadError", "RemoteProtocolError",
             "TimeoutError", "http_500", "http_502", "http_503", "http_504"}


def _load(conn):
    row = conn.execute("SELECT value FROM cn_meta WHERE key=?", (STATE_KEY,)).fetchone()
    return json.loads(row[0]) if row else {"sources": {}}


def _save(conn, state):
    conn.execute("INSERT OR REPLACE INTO cn_meta(key,value) VALUES (?,?)",
                 (STATE_KEY, json.dumps(state, ensure_ascii=False)))


def _active(state):
    return state.get("running", False) and state.get("expires", 0) > time.time()


def claim():
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        state = _load(conn)
        if _active(state):
            return None
        if not state.get("archive_fixes_v1"):
            # One retry for failures attributable to the old date and URL parsers.
            # Leave opt-outs, source pauses and all successful records intact.
            conn.execute("""UPDATE cn_abstract_attempts AS a SET retry_at=0 WHERE a.retry_at>?
                AND EXISTS (SELECT 1 FROM cn_works w WHERE w.id=a.work_id
                    AND w.journal_name=a.source AND trim(coalesce(w.abstract,''))=''
                    AND ((a.source=? AND a.reason='mismatch' AND w.pub_year BETWEEN 2006 AND 2016)
                      OR (a.source=? AND a.reason='no_title' AND w.pub_year BETWEEN 2010 AND 2020)))""",
                         (int(time.time()), EDITOR, TECH))
            state["archive_fixes_v1"] = True
        state.update(running=True, batch=batch_id(), started_at=_now(), finished_at="",
                     current="", expires=time.time() + 900)
        _save(conn, state)
        return state


def _checkpoint(state):
    with get_cn_frontier_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if _load(conn).get("batch") != state["batch"]:
            return False
        state["expires"] = time.time() + 900
        _save(conn, state)
        return True


def progress(admin=False):
    with get_cn_frontier_db() as conn:
        state = _load(conn)
        counts = conn.execute("""SELECT count(*) AS total,coalesce(sum(display_ok),0) AS public
                                  FROM cn_abstract_fills""").fetchone()
        result = dict(counts, running=_active(state), started_at=state.get("started_at", ""),
                      finished_at=state.get("finished_at", ""), current=state.get("current", ""),
                      sources=state["sources"])
        result["by_journal"] = dict(conn.execute("""
            SELECT w.journal_name,count(*) FROM cn_abstract_fills f JOIN cn_works w ON w.id=f.work_id
            GROUP BY w.journal_name ORDER BY count(*) DESC"""))
        if admin:
            result["batches"] = [dict(r) for r in conn.execute("""
                SELECT batch,max(filled_at) AS filled_at,count(*) AS total,sum(display_ok) AS public,
                       group_concat(distinct source) AS sources FROM cn_abstract_fills
                GROUP BY batch ORDER BY filled_at DESC LIMIT 10""")]
        return result


def _queue(source):
    if source == CROSSREF:
        extra, params = "j.layer='cn_l1_core' AND w.doi LIKE '10.%/%'", []
    else:
        extra, params = "w.journal_name=? AND CAST(w.issue AS INTEGER) BETWEEN 1 AND 12", [source]
        if source in MAGTECH:
            extra += " AND w.pages GLOB '[0-9]*'"
    with get_cn_frontier_db() as conn:
        rows = conn.execute(f"""
            SELECT w.id,w.title,w.journal_name,w.pub_year,coalesce(w.issue,'') AS issue,
                   coalesce(w.pages,'') AS pages,w.doi,j.issn
            FROM cn_visible_works w JOIN cn_journals j ON w.journal_id=j.id
            WHERE {extra} AND j.enabled=1 AND trim(coalesce(w.abstract,''))=''
              AND w.pub_year BETWEEN 2006 AND cast(strftime('%Y','now') AS INTEGER)
              AND w.pub_relevance<>'noise'
              AND NOT EXISTS(SELECT 1 FROM cn_abstract_attempts a WHERE a.work_id=w.id
                             AND a.source IN (?, '*') AND a.retry_at>?)
            ORDER BY (w.title LIKE '%AIGC%' OR w.title LIKE '%ChatGPT%' OR w.title LIKE '%生成式人工智能%'
                      OR w.title LIKE '%大模型%' OR w.title LIKE '%DeepSeek%') DESC,
                     w.pub_year DESC,cast(w.issue AS INTEGER) DESC,w.id
            LIMIT ?""", (*params, source, int(time.time()), -1 if source in PORTALS else LIMITS.get(source, 20)))
        if source not in PORTALS:
            return [dict(r) for r in rows]
        # Take the highest-priority issues, including non-AI papers on those same pages.
        issues = {}
        for row in rows:
            issue = row["issue"].strip().lstrip("0")
            if not issue.isdigit():
                continue
            key = (row["pub_year"], issue)
            if key in issues or len(issues) < ISSUES_PER_RUN:
                issues.setdefault(key, []).append(dict(row))
        return [row for group in issues.values() for row in group]


def _needs_feed(source):
    names = (FRIEND,) if source == FRIEND else TARGETS
    with get_cn_frontier_db() as conn:
        return bool(conn.execute(f"""SELECT 1 FROM cn_visible_works w JOIN cn_journals j ON w.journal_id=j.id
            WHERE w.journal_name IN ({','.join('?' for _ in names)}) AND w.pub_year>=2016
            AND j.enabled=1 AND w.pub_relevance<>'noise' AND trim(coalesce(w.abstract,''))='' LIMIT 1""",
                                 names).fetchone())


def _feed_candidates(source, papers):
    """Match each feed record uniquely without probing unrelated records or creating new papers."""
    groups = defaultdict(list)
    for paper in papers:
        groups[paper["journal_name"], paper["pub_year"]].append(paper)
    result = []
    with get_cn_frontier_db() as conn:
        for key, group in groups.items():
            index = defaultdict(list)
            for row in conn.execute("""SELECT w.id,w.title,w.journal_name,w.pub_year,w.issue,w.pages,w.doi,
                    w.authors_json FROM cn_visible_works w JOIN cn_journals j ON w.journal_id=j.id
                    WHERE w.journal_name=? AND w.pub_year=? AND j.enabled=1 AND w.pub_relevance<>'noise'
                    AND trim(coalesce(w.abstract,''))='' AND NOT EXISTS (
                        SELECT 1 FROM cn_abstract_attempts a WHERE a.work_id=w.id AND a.source IN (?, '*')
                        AND a.retry_at>?)""", (*key, source, int(time.time()))):
                index[_norm_title_for_dedup(row["title"])].append(row)
            for paper in group:
                hits = [r for r in index[_norm_title_for_dedup(paper["title"])] if matches(r, paper)]
                if len(hits) == 1:
                    result.append((hits[0]["id"], source, paper, paper["cnki_url"], "", ""))
    return result


async def _batches(reader, active, status):
    source = reader.source
    if source in DAILY:
        if await asyncio.to_thread(_needs_feed, source):
            await reader.start()
            async for records in daily_pages(reader):
                if not active():
                    return
                status["records"] = status.get("records", 0) + len(records)
                yield await asyncio.to_thread(_feed_candidates, source, records)
        return
    rows = await asyncio.to_thread(_queue, source)
    if rows:
        await reader.start()
    for row in rows:
        if not active():
            return
        paper, url, reason = await reader.find(row)
        yield [(row["id"], source, paper, url, paper.get("license_url", ""), reason)]


async def _collect(client, source, state, active):
    reader = Reader(client, source)
    pending = []
    stats = Counter()
    status = state["sources"][source]
    try:
        async for candidates in _batches(reader, active, status):
            pending.extend(candidates)
            status["attempted"] += len(candidates)
            if len(pending) >= 10:
                stats.update(await asyncio.to_thread(apply_candidates, state["batch"], pending))
                pending.clear()
                status.update(stats)
                if not _checkpoint(state):
                    return
    except PauseSource as exc:
        status["error"] = str(exc)
    except httpx.HTTPError as exc:
        status["error"] = type(exc).__name__
    if pending:
        stats.update(await asyncio.to_thread(apply_candidates, state["batch"], pending))
        status.update(stats)


async def _sequence(client, sources, state, active, running):
    for source in sources:
        previous = state["sources"].get(source, {})
        if previous.get("retry_at", 0) > time.time():
            continue
        running.append(source)
        state["current"] = "、".join(running)
        status = state["sources"][source] = dict(attempted=0, updated=0, error="", retry_at=0)
        if not active() or not _checkpoint(state):
            return
        try:
            await asyncio.wait_for(_collect(client, source, state, active), timeout=300)
        except TimeoutError:
            status["error"] = "TimeoutError"
        except Exception:
            LOG.exception("Publisher collection interrupted for %s", source)
            status["error"] = "internal_error"
        if status["error"] in TRANSIENT:
            status["failures"] = min(6, previous.get("failures", 0) + 1)
            status["retry_at"] = int(time.time()) + 3600 * min(24, 2 ** (status["failures"] - 1))
        elif status["error"] or source in DAILY:
            status["retry_at"] = int(time.time()) + 86400
        status["checked_at"] = _now()
        running.remove(source)
        state["current"] = "、".join(running)
        if not _checkpoint(state):
            return


async def run(state, active=lambda: True, transport=None):
    try:
        if not active():
            return
        if not state.get("sample_checked") and SAMPLE.is_file():
            papers = json.loads(SAMPLE.read_text(encoding="utf-8"))
            sample = await asyncio.to_thread(apply_records, papers, state["batch"], official=True)
            state["sample_checked"] = bool(sample.get("updated") or sample.get("occupied"))
            _checkpoint(state)
        async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=8), transport=transport,
                                     follow_redirects=False) as client:
            # Keep the CBPT portals in a single sequence, and let independent publishers
            # wait for their crawl delays concurrently.
            running = []
            async with asyncio.TaskGroup() as tasks:
                for sources in (tuple(PORTALS), (TECH,), (SCIENCE, CROSSREF, PRINT, JOURNALS),
                                (EDITOR, OPENALEX, FRIEND)):
                    tasks.create_task(_sequence(client, sources, state, active, running))
    finally:
        state.update(running=False, current="", finished_at=_now())
        _checkpoint(state)


async def scheduled(active):
    if active():
        state = await asyncio.to_thread(claim)
        if state:
            await run(state, active)
