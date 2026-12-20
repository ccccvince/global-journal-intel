"""Resumable, low-volume backfill. One active worker across blue/green slots."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import Counter
from pathlib import Path

import httpx

from .abstract_sources import CROSSREF, HOSTS, MAGTECH, PauseSource, Reader
from .abstracts import apply_candidates, apply_records, batch_id
from .db import _now, get_cn_frontier_db

LOG = logging.getLogger(__name__)
STATE_KEY = "cn_abstract_job_v1"
SAMPLE = Path(__file__).with_name("seeds") / "abstract_ccby.json"
LIMIT = 20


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
        return [dict(r) for r in conn.execute(f"""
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
            LIMIT ?""", (*params, source, int(time.time()), LIMIT))]


async def _collect(client, source, state, active):
    reader = Reader(client, source)
    rows = await asyncio.to_thread(_queue, source)
    pending = []
    stats = Counter()
    status = state["sources"][source] = {"attempted": 0, "updated": 0, "error": "", "retry_at": 0}
    try:
        if rows:
            await reader.start()
        for row in rows:
            if not active():
                break
            paper, url, reason = await reader.find(row)
            pending.append((row["id"], source, paper, url, paper.get("license_url", ""), reason))
            status["attempted"] += 1
            if len(pending) == 5:
                stats.update(await asyncio.to_thread(apply_candidates, state["batch"], pending))
                pending.clear()
                status.update(stats)
                if not _checkpoint(state):
                    return
    except PauseSource as exc:
        status["error"] = str(exc)
    except httpx.HTTPError as exc:
        status["error"] = type(exc).__name__
    except Exception:
        LOG.exception("Abstract backfill failed for %s", source)
        status["error"] = "internal_error"
    if pending:
        stats.update(await asyncio.to_thread(apply_candidates, state["batch"], pending))
        status.update(stats)
    if status["error"]:
        status["retry_at"] = int(time.time()) + 86400
    status["checked_at"] = _now()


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
            for source in HOSTS:
                if state["sources"].get(source, {}).get("retry_at", 0) > time.time():
                    continue
                state["current"] = source
                if not active() or not _checkpoint(state):
                    break
                try:
                    await asyncio.wait_for(_collect(client, source, state, active), timeout=300)
                except Exception as exc:
                    LOG.exception("Publisher collection interrupted for %s", source)
                    state["sources"][source] = dict(error=type(exc).__name__, checked_at=_now(),
                                                     retry_at=int(time.time()) + 86400)
    finally:
        state.update(running=False, current="", finished_at=_now())
        _checkpoint(state)


async def scheduled(active):
    if active():
        state = await asyncio.to_thread(claim)
        if state:
            await run(state, active)
