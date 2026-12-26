import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
from typing import Any, Dict, List, Tuple
import feedparser
import httpx

from ..database import DB_PATH, get_db
from .article_reader import BROWSER_HEADERS, decode_google_news_url, extract_clean_article
from .classifier import classify_text, strip_html, summarize_with_llm
from .safe_http import build_safe_async_client, is_safe_public_url, safe_fetch_get
from .sync_locks import try_exclusive_file_lock

MEDIA_NAME_ALIASES = {
    "thepaper.cn": "澎湃新闻",
    "36kr": "36氪",
    "jiemian": "界面新闻",
    "jiemian.com": "界面新闻",
    "yicai": "第一财经",
    "cls.cn": "财联社",
    "sohu": "搜狐",
}

# Relevance gate for general-interest news aggregators (Google News RSS) so unrelated health/tech/local items never pollute the feed
PUBLISHING_RELEVANCE_RE = re.compile(
    r"(出版|图书|书业|书店|书展|书单|读书|阅读|期刊|知网|短剧|漫剧|网文|网络文学|阅文|掌阅|中文在线|番茄小说|晋江|七猫|咪咕|中信出版|凤凰传媒|凤凰游戏|中文传媒|智明星通|皖新传媒|方块游戏|中南传媒|博集天卷|天闻角川|长江传媒|新华文轩|浙版传媒|磨铁|果麦|读者传媒|三联书店|中华书局|商务印书馆|人教社|人民文学|科学出版社|游戏|版号|黑神话|米哈游|单机|设定集|版权|数字编辑|开卷|融媒体|稿酬|书号|"
    r"publish|publisher|journal|elsevier|springer|wiley|taylor|routledge|penguin|harpercollins|hachette|macmillan|pearson|clarivate|scopus|open access|preprint|peer review|retraction|monograph|scholarly|micro-drama|short drama)",
    re.I,
)


def _normalize_media_name(raw_name: str) -> str:
    s = (raw_name or "").strip()
    if not s:
        return ""
    return MEDIA_NAME_ALIASES.get(s.lower(), s)


def _extract_media_and_clean_title(entry: Any, fallback_source_name: str) -> Tuple[str, str]:
    raw_title = strip_html(entry.get("title") or "")
    media_name = ""
    src_obj = entry.get("source")
    if isinstance(src_obj, dict):
        media_name = _normalize_media_name(src_obj.get("title") or "")
    elif hasattr(src_obj, "get"):
        media_name = _normalize_media_name(src_obj.get("title") or "")

    clean_title = raw_title
    # Google News RSS appends " - MediaName" at end of title
    if " - " in clean_title:
        head, tail = clean_title.rsplit(" - ", 1)
        tail_clean = _normalize_media_name(tail)
        if tail_clean and len(head) >= 8 and len(tail) <= 32:
            if not media_name:
                media_name = tail_clean
            clean_title = head.strip()

    # Clean cbbr.com.cn "_快讯" suffix
    clean_title = re.sub(r"[_｜|]快讯$", "", clean_title).strip()

    if media_name:
        if media_name in fallback_source_name:
            source_label = media_name
        else:
            source_label = f"{media_name} · {fallback_source_name}"
    else:
        source_label = fallback_source_name
    return clean_title, source_label


def _parse_entry_date(entry: Any) -> str:
    for field in ("published", "updated"):
        val = entry.get(field)
        if val:
            try:
                dt = parsedate_to_datetime(val)
                return dt.strftime("%Y-%m-%d")
            except Exception:
                pass
    parsed_tm = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed_tm:
        try:
            return f"{parsed_tm.tm_year:04d}-{parsed_tm.tm_mon:02d}-{parsed_tm.tm_mday:02d}"
        except Exception:
            pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def run_rss_fetch(trigger_type: str = "MANUAL", max_per_source: int = 8) -> Dict[str, Any]:
    """Run RSS sync under the same lock for scheduled and manual callers."""
    with try_exclusive_file_lock(DB_PATH.parent / "rss_fetch.lock") as acquired:
        if not acquired:
            return {
                "status": "SKIPPED",
                "already_running": True,
                "message": "Another RSS sync is already running",
            }
        return await _run_rss_fetch_locked(trigger_type=trigger_type, max_per_source=max_per_source)


async def _run_rss_fetch_locked(trigger_type: str = "MANUAL", max_per_source: int = 8) -> Dict[str, Any]:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    sources_checked = 0
    new_items = 0
    errors: List[str] = []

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
        "User-Agent": "Mozilla/5.0 (compatible; GlobalPublisherIntelHub/1.1; +https://qikanpublishing.bond)"
    }
    sem = asyncio.Semaphore(5)

    async def fetch_feed(src: Dict[str, Any], delay: float = 0.0) -> Tuple[Dict[str, Any], Any, str]:
        async with sem:
            if delay > 0:
                await asyncio.sleep(delay)
            last_exc: Exception = RuntimeError("fetch failed")
            for attempt in range(2):
                try:
                    status_code, _, body, _ = await safe_fetch_get(
                        src["url"],
                        timeout=15.0,
                        headers=BROWSER_HEADERS,
                        allow_http=True,
                        max_redirects=5,
                        max_bytes=4_000_000,
                    )
                    if status_code in (429, 503) and attempt == 0:
                        await asyncio.sleep(1.2)
                        continue
                    if status_code >= 400:
                        raise httpx.HTTPStatusError(f"RSS HTTP {status_code}", request=None, response=None)
                    return src, feedparser.parse(body.decode("utf-8", errors="ignore")), ""
                except Exception as exc:
                    last_exc = exc
                    if attempt == 0:
                        await asyncio.sleep(0.8)
            return src, None, f"{src['name']}: {type(last_exc).__name__}"

    async with build_safe_async_client(timeout=15.0, headers=BROWSER_HEADERS, allow_http=True) as client:
        tasks = []
        gn_idx = 0
        for s in sources:
            d = 0.0
            if "news.google.com" in (s.get("url") or ""):
                d = gn_idx * 0.35
                gn_idx += 1
            tasks.append(fetch_feed(s, d))
        fetched = await asyncio.gather(*tasks)

        llm_budget = 6  # Cap LLM translation/summarization per fetch batch to prevent timeouts
        for src, parsed, err in fetched:
            sources_checked += 1
            if err or parsed is None or (getattr(parsed, "bozo", False) and not parsed.entries):
                errors.append(err or f"{src['name']}: ParseError")
                continue

            # Sort entries newest-first (Google News RSS defaults to relevance order)
            raw_entries = list(parsed.entries or [])
            raw_entries.sort(key=_parse_entry_date, reverse=True)
            is_broad_news = "news.google.com/rss" in (src.get("url") or "") and "site%3Acbbr.com.cn" not in (src.get("url") or "")

            inserted_rows = []
            for entry in raw_entries:
                if len(inserted_rows) >= max_per_source:
                    break
                link = (entry.get("link") or "").strip()
                clean_title, source_label = _extract_media_and_clean_title(entry, src["name"])
                if not clean_title or re.search(r"_(最新|首页|频道)", clean_title):
                    continue
                if is_broad_news and not PUBLISHING_RELEVANCE_RE.search(clean_title):
                    continue
                if (link and link in existing_urls) or (clean_title in existing_titles):
                    continue

                # Decode Google News redirect URL directly into the real media URL so mainland China users can open directly!
                if link and "news.google.com" in link:
                    decoded_link = await decode_google_news_url(client, link)
                    if decoded_link and "news.google.com" not in decoded_link:
                        link = decoded_link
                        if link in existing_urls:
                            continue

                # Reject non-http(s) or private/internal links before persisting RSS entries
                if link and not is_safe_public_url(link, allow_http=True):
                    link = ""

                # Check if RSS feed itself already ships full HTML body (<content:encoded>)
                full_html = ""
                content_list = entry.get("content")
                if isinstance(content_list, list) and content_list:
                    full_html = content_list[0].get("value") or ""
                raw_desc_html = entry.get("summary") or entry.get("description") or ""
                if not full_html and len(raw_desc_html) >= 400:
                    full_html = raw_desc_html

                rss_paras: List[str] = []
                if full_html and "<" in full_html:
                    _, rss_paras = extract_clean_article(full_html)
                elif full_html and len(full_html.strip()) >= 260:
                    rss_paras = [p.strip() for p in re.split(r"\n{2,}", strip_html(full_html)) if len(p.strip()) >= 20]

                raw_summary = strip_html(raw_desc_html)
                # Google News RSS summary typically repeats the title + media name; detect & avoid ugly duplication
                summary_norm = re.sub(r"\s+", "", raw_summary)
                title_norm = re.sub(r"\s+", "", clean_title)
                is_duplicate_summary = (
                    not raw_summary
                    or (title_norm and title_norm in summary_norm and len(summary_norm) <= len(title_norm) + 45)
                )

                pub_id, category, tags = classify_text(
                    clean_title,
                    "" if is_duplicate_summary else raw_summary,
                    publishers,
                    fallback_publisher_id=src.get("publisher_id") or "",
                )

                title = clean_title
                if is_duplicate_summary:
                    summary = f"【{source_label}】{clean_title}。支持站内「阅读全文」或点击标题直达原网页。"
                    evidence_quote = ""
                else:
                    summary = raw_summary[:420] + ("..." if len(raw_summary) > 420 else "")
                    evidence_quote = raw_summary[:320]

                # Optional LLM Chinese summary only for non-Chinese entries within batch budget
                has_cjk = bool(re.search(r"[\u4e00-\u9fff]", clean_title))
                if not has_cjk and llm_budget > 0 and not is_duplicate_summary:
                    llm_budget -= 1
                    llm_result = await summarize_with_llm(clean_title, raw_summary)
                    if llm_result:
                        title = llm_result.get("title_zh") or title
                        summary = llm_result.get("summary_zh") or summary
                        if isinstance(llm_result.get("tags"), list) and llm_result["tags"]:
                            tags = list(dict.fromkeys([str(t) for t in llm_result["tags"]] + tags))[:6]

                event_date = _parse_entry_date(entry)
                inserted_rows.append(
                    (
                        (
                            pub_id,
                            "",
                            title,
                            summary,
                            category,
                            event_date,
                            ",".join(tags),
                            "RSS",
                            source_label,
                            link,
                            evidence_quote,
                            0,
                            0,
                            now_str,
                        ),
                        rss_paras,
                    )
                )
                if link:
                    existing_urls.add(link)
                existing_titles.add(clean_title)
                existing_titles.add(title)

            with get_db() as conn:
                for row, rss_paras in inserted_rows:
                    cur = conn.execute(
                        """
                        INSERT INTO intelligence_items
                        (publisher_id, segment_id, title, summary, category, event_date, tags, source_type, source_title, source_url, evidence_quote, verified, starred, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        row,
                    )
                    new_id = cur.lastrowid
                    if rss_paras and sum(len(p) for p in rss_paras) >= 240:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO article_cache
                            (intel_id, resolved_url, title, paragraphs_json, word_count, fetch_status, fetched_at)
                            VALUES (?, ?, ?, ?, ?, 'rss_full', ?)
                            """,
                            (new_id, row[9], row[2], json.dumps(rss_paras, ensure_ascii=False), sum(len(p) for p in rss_paras), now_str),
                        )
                    new_items += 1
                conn.execute(
                    "UPDATE rss_sources SET last_fetched_at = ? WHERE id = ?",
                    (now_str, src["id"]),
                )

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
