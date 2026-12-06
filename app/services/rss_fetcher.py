from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, Any
import feedparser
import httpx

from ..database import get_db
from .classifier import classify_text, strip_html, summarize_with_llm


def _parse_entry_date(entry: Any) -> str:
    for field in ("published", "updated"):
        val = entry.get(field)
        if val:
            try:
                dt = parsedate_to_datetime(val)
                return dt.strftime("%Y-%m-%d")
            except Exception:
                pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def run_rss_fetch(trigger_type: str = "MANUAL", max_per_source: int = 8) -> Dict[str, Any]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    sources_checked = 0
    new_items = 0
    errors = []

    with get_db() as conn:
        sources = [dict(r) for r in conn.execute("SELECT * FROM rss_sources WHERE enabled = 1").fetchall()]
        publishers = [dict(r) for r in conn.execute("SELECT * FROM publishers").fetchall()]
        existing_urls = {
            r[0] for r in conn.execute("SELECT source_url FROM intelligence_items WHERE source_url != ''").fetchall()
        }
        existing_titles = {
            r[0] for r in conn.execute("SELECT title FROM intelligence_items").fetchall()
        }

    headers = {
        "User-Agent": "GlobalPublisherIntelHub/1.0 (+Research-Tool)"
    }

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
        for src in sources:
            sources_checked += 1
            try:
                resp = await client.get(src["url"])
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
                entries = parsed.entries[:max_per_source]

                inserted_rows = []
                for entry in entries:
                    link = (entry.get("link") or "").strip()
                    raw_title = strip_html(entry.get("title") or "")
                    if not raw_title:
                        continue
                    if (link and link in existing_urls) or (raw_title in existing_titles):
                        continue

                    raw_summary = strip_html(entry.get("summary") or entry.get("description") or "")
                    pub_id, category, tags = classify_text(
                        raw_title,
                        raw_summary,
                        publishers,
                        fallback_publisher_id=src.get("publisher_id") or "",
                    )

                    title = raw_title
                    summary = raw_summary[:420] + ("..." if len(raw_summary) > 420 else "")
                    if not summary:
                        summary = f"来自 {src['name']} 的行业动态，点击原文链接查看完整报道。"

                    # Optional LLM Chinese summary if LLM_API_KEY is configured
                    llm_result = await summarize_with_llm(raw_title, raw_summary)
                    if llm_result:
                        title = llm_result.get("title_zh") or title
                        summary = llm_result.get("summary_zh") or summary
                        if isinstance(llm_result.get("tags"), list) and llm_result["tags"]:
                            tags = list(dict.fromkeys([str(t) for t in llm_result["tags"]] + tags))[:6]

                    event_date = _parse_entry_date(entry)
                    inserted_rows.append(
                        (
                            pub_id,
                            "",
                            title,
                            summary,
                            category,
                            event_date,
                            ",".join(tags),
                            "RSS",
                            src["name"],
                            link,
                            raw_summary[:320],
                            0,
                            0,
                            now_str,
                        )
                    )
                    if link:
                        existing_urls.add(link)
                    existing_titles.add(raw_title)

                with get_db() as conn:
                    for row in inserted_rows:
                        conn.execute(
                            """
                            INSERT INTO intelligence_items
                            (publisher_id, segment_id, title, summary, category, event_date, tags, source_type, source_title, source_url, evidence_quote, verified, starred, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            row,
                        )
                        new_items += 1
                    conn.execute(
                        "UPDATE rss_sources SET last_fetched_at = ? WHERE id = ?",
                        (now_str, src["id"]),
                    )
            except Exception as exc:
                errors.append(f"{src['name']}: {type(exc).__name__}")

    status = "OK" if not errors else ("PARTIAL" if new_items > 0 or len(errors) < sources_checked else "ERROR")
    message = f"检查 {sources_checked} 个信源，新增 {new_items} 条情报。"
    if errors:
        message += " 异常源: " + "; ".join(errors[:4])

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO fetch_logs (run_at, trigger_type, sources_checked, new_items, status, message)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now_str, trigger_type, sources_checked, new_items, status, message),
        )

    return {
        "run_at": now_str,
        "sources_checked": sources_checked,
        "new_items": new_items,
        "status": status,
        "message": message,
    }
