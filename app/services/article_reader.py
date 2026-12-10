import asyncio
import base64
from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse
import httpx

from ..database import get_db
from .safe_http import UnsafeURLError, build_safe_async_client, is_safe_public_url, safe_fetch_get

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

NOISE_TAGS = {"script", "style", "noscript", "svg", "iframe", "nav", "header", "footer", "aside", "form", "button", "select", "option", "menu"}
BLOCK_TAGS = {"p", "div", "article", "section", "h1", "h2", "h3", "h4", "li", "blockquote", "td", "br"}
BOILERPLATE_RE = re.compile(
    r"(copyright|all rights reserved|版权所有|未经许可|违者必究|ICP备|公网安备|扫码关注|微信扫一扫|下载客户端|责任编辑|分享到微信|点击关注|返回首页|上一篇|下一篇|相关阅读|延伸阅读|推荐阅读|热门评论|登录|注册账号|隐私政策|免责声明|cookie policy|subscribe now|sign in to read)",
    re.I,
)


# Re-export unified SSRF-safe public URL validator from safe_http.py (keeps backward-compatible import path).
def _is_safe_decoded_article_url(url: str) -> bool:
    return is_safe_public_url(url, allow_http=True, allowed_ports={80, 443})


async def decode_google_news_url(client: httpx.AsyncClient, url: str) -> str:
    """Decode Google News RSS wrapper URLs into the real direct publisher/media URL."""
    u = (url or "").strip()
    if "news.google.com" not in u:
        return u

    m = re.search(r"/articles/([^?&#/]+)", u)
    if not m:
        return u
    article_id = m.group(1)

    # 1. Fast offline base64 decode (legacy CBMi format)
    try:
        b64 = article_id + "=" * (-len(article_id) % 4)
        raw = base64.urlsafe_b64decode(b64)
        um = re.search(rb"https?://[^\x00-\x20\x7f-\xff\"'<>]+", raw)
        if um:
            decoded = um.group(0).decode("utf-8", errors="ignore").strip()
            if decoded.startswith(("http://", "https://")) and "news.google.com" not in decoded and "google.com" not in urllib.parse.urlparse(decoded).netloc and _is_safe_decoded_article_url(decoded):
                return decoded
    except Exception:
        pass

    # 2. Modern AU_yqL format via Google News batchexecute
    try:
        r = await client.get(f"https://news.google.com/rss/articles/{article_id}", timeout=10.0)
        sg = re.search(r'data-n-a-sg="([^"]+)"', r.text)
        ts = re.search(r'data-n-a-ts="([^"]+)"', r.text)
        if sg and ts:
            payload = [
                "Fbv4je",
                f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{article_id}",{ts.group(1)},"{sg.group(1)}"]',
            ]
            body = "f.req=" + urllib.parse.quote(json.dumps([[payload]]))
            r2 = await client.post(
                "https://news.google.com/_/DotsSplashUi/data/batchexecute",
                content=body,
                headers={
                    **BROWSER_HEADERS,
                    "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                    "Referer": "https://news.google.com/",
                },
                timeout=10.0,
            )
            m2 = re.search(r'garturlres\\",\\"(https?://[^\\"]+)', r2.text)
            if m2:
                real = m2.group(1).replace("\\u003d", "=").replace("\\u0026", "&").strip()
                if real.startswith(("http://", "https://")) and "news.google.com" not in real and _is_safe_decoded_article_url(real):
                    return real
    except Exception:
        pass

    return u


def _decode_html_bytes(raw_bytes: bytes, content_type: str = "") -> str:
    """Decode HTML bytes accurately across UTF-8, GB18030/GBK (common on Chinese press sites)."""
    ct_m = re.search(r"charset=([A-Za-z0-9_\-]+)", content_type or "", re.I)
    candidates: List[str] = []
    if ct_m:
        candidates.append(ct_m.group(1).strip())
    head_ascii = raw_bytes[:4096].decode("ascii", errors="ignore")
    meta_m = re.search(r'charset=["\']?\s*([A-Za-z0-9_\-]+)', head_ascii, re.I)
    if meta_m:
        candidates.append(meta_m.group(1).strip())
    candidates.extend(["utf-8", "gb18030", "gbk", "latin-1"])

    seen = set()
    for enc in candidates:
        e = enc.lower()
        if e in ("gb2312", "gbk"):
            e = "gb18030"
        if e in seen:
            continue
        seen.add(e)
        try:
            return raw_bytes.decode(e)
        except Exception:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


class _ArticleParagraphExtractor(HTMLParser):
    """Lightweight stdlib HTML readability extractor tuned for Chinese & English news/scholarly articles."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.noise_depth = 0
        self.in_a_depth = 0
        self.in_title = False
        self.page_title = ""
        self.meta_desc = ""
        self.stack: List[Tuple[str, bool, bool]] = []  # (tag, is_article_hint, is_noise_box)
        self.article_depth = 0
        self.current_buf: List[str] = []
        self.current_link_chars = 0
        self.current_total_chars = 0
        self.current_in_article = False
        self.current_tag = ""
        self.candidates: List[Tuple[bool, str, str]] = []  # (in_article_container, tag, text)

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self.current_buf)).strip()
        if text:
            # Skip link-dense menu/nav lines
            link_ratio = (self.current_link_chars / max(1, self.current_total_chars))
            if link_ratio < 0.55 or len(text) >= 80:
                self.candidates.append((self.current_in_article, self.current_tag, text))
        self.current_buf = []
        self.current_link_chars = 0
        self.current_total_chars = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "meta":
            name = (attr_map.get("name") or attr_map.get("property") or "").lower()
            if name in ("description", "og:description") and not self.meta_desc:
                self.meta_desc = attr_map.get("content", "").strip()
            return
        if t == "title":
            self.in_title = True
            return

        cls_id = f"{attr_map.get('class', '')} {attr_map.get('id', '')}".lower()
        is_noise_box = t in NOISE_TAGS or bool(
            re.search(r"(^|[\s_-])(nav|menu|footer|header|sidebar|comment|related|recommend|breadcrumb|share|copyright|advert|ad-|banner|modal|popup|qrcode|toolbar|pagination)($|[\s_-])", cls_id)
        )
        is_article_hint = t == "article" or bool(
            re.search(r"(article|content|post-body|entry-content|news_txt|news-text|detail|text_box|main-text|zoom|TRS_Editor|rich_media_content|index_cententWrap)", cls_id, re.I)
        )

        self.stack.append((t, is_article_hint, is_noise_box))
        if is_noise_box:
            self.noise_depth += 1
        if is_article_hint and self.noise_depth == 0:
            self.article_depth += 1
        if t == "a":
            self.in_a_depth += 1
        if t in BLOCK_TAGS and self.noise_depth == 0:
            self._flush()
            self.current_in_article = self.article_depth > 0
            self.current_tag = t

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
            return
        if t in BLOCK_TAGS and self.noise_depth == 0:
            self._flush()
        if t == "a" and self.in_a_depth > 0:
            self.in_a_depth -= 1

        # Pop matching tag safely
        for idx in range(len(self.stack) - 1, -1, -1):
            st_tag, is_art, is_noise = self.stack[idx]
            if st_tag == t:
                for _, a_flag, n_flag in self.stack[idx:]:
                    if n_flag and self.noise_depth > 0:
                        self.noise_depth -= 1
                    if a_flag and self.article_depth > 0:
                        self.article_depth -= 1
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.page_title += data
            return
        if self.noise_depth > 0:
            return
        if not data or not data.strip():
            return
        cleaned = data
        self.current_buf.append(cleaned)
        n = len(cleaned.strip())
        self.current_total_chars += n
        if self.in_a_depth > 0:
            self.current_link_chars += n


def extract_clean_article(html_text: str) -> Tuple[str, List[str]]:
    """Extract clean title and ordered body paragraphs from raw HTML."""
    # Pre-strip HTML comments & script/style blocks for speed and resilience against malformed tags
    cleaned_html = re.sub(r"<!--[\s\S]*?-->", " ", html_text)
    cleaned_html = re.sub(r"<(script|style|noscript|svg)[^>]*>[\s\S]*?</\1>", " ", cleaned_html, flags=re.I)

    parser = _ArticleParagraphExtractor()
    parser.feed(cleaned_html)
    parser._flush()

    def _filter_paras(items: List[Tuple[bool, str, str]], only_article: bool) -> List[str]:
        out: List[str] = []
        seen = set()
        for in_art, tag, txt in items:
            if only_article and not in_art:
                continue
            # Minimum meaningful length (Chinese sentences are compact; English words are longer)
            has_cjk = bool(re.search(r"[\u4e00-\u9fff]", txt))
            min_len = 16 if has_cjk else 45
            if tag in ("h2", "h3") and len(txt) >= 6:
                min_len = 6
            if len(txt) < min_len:
                continue
            if len(txt) > 3500:
                continue
            if BOILERPLATE_RE.search(txt) and len(txt) < 140:
                continue
            key = re.sub(r"\s+", "", txt)[:90]
            if key in seen:
                continue
            seen.add(key)
            out.append(txt)
        return out

    # Prefer paragraphs inside semantic article/content containers if enough text found
    art_paras = _filter_paras(parser.candidates, only_article=True)
    art_chars = sum(len(p) for p in art_paras)
    if art_chars >= 180 and len(art_paras) >= 2:
        paras = art_paras
    else:
        paras = _filter_paras(parser.candidates, only_article=False)

    # Also check Next.js / SSR JSON blobs (e.g. ThePaper.cn __NEXT_DATA__) when HTML body is sparse
    if sum(len(p) for p in paras) < 180:
        nd = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>([\s\S]*?)</script>', html_text, re.I)
        if nd:
            try:
                blob = nd.group(1)
                # Extract HTML content fields like "content":"<p>...</p>"
                m_cont = re.search(r'"content"\s*:\s*"((?:\\.|[^"\\]){120,})"', blob)
                if m_cont:
                    unescaped = json.loads(f'"{m_cont.group(1)}"')
                    sub_p = _ArticleParagraphExtractor()
                    sub_p.feed(unescaped)
                    sub_p._flush()
                    sub_paras = _filter_paras(sub_p.candidates, only_article=False)
                    if sum(len(p) for p in sub_paras) > sum(len(p) for p in paras):
                        paras = sub_paras
            except Exception:
                pass

    if not paras and parser.meta_desc and len(parser.meta_desc) >= 20:
        paras = [parser.meta_desc]

    return parser.page_title.strip(), paras[:60]


def _is_mostly_english(title: str, paragraphs: List[str], summary: str = "") -> bool:
    sample = " ".join([title or "", summary or "", *paragraphs[:4]])
    non_space = re.sub(r"\s+", "", sample)
    if not non_space:
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", non_space))
    latin = len(re.findall(r"[A-Za-z]", non_space))
    return latin >= 20 and (cjk / max(1, len(non_space))) < 0.15


def _load_zh_map(raw_json: str) -> Dict[str, str]:
    try:
        data = json.loads(raw_json or "{}")
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if v}
    except Exception:
        pass
    return {}


async def fetch_and_cache_intel_article(intel_id: int, force: bool = False) -> Dict[str, Any]:
    """Resolve direct URL and extract/cache clean full-text paragraphs for an intelligence item."""
    with get_db() as conn:
        item_row = conn.execute(
            """
            SELECT i.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh
            FROM intelligence_items i
            JOIN publishers p ON p.id = i.publisher_id
            WHERE i.id = ?
            """,
            (intel_id,),
        ).fetchone()
        if not item_row:
            return {"error": "not_found"}
        item = dict(item_row)

        if not force:
            cached = conn.execute("SELECT * FROM article_cache WHERE intel_id = ?", (intel_id,)).fetchone()
            if cached:
                c = dict(cached)
                try:
                    paras = json.loads(c.get("paragraphs_json") or "[]")
                except Exception:
                    paras = []
                zh_map = _load_zh_map(c.get("paragraphs_zh_json") or "{}")
                is_en = _is_mostly_english(item["title"], paras, item.get("summary") or "")
                return {
                    "intel_id": intel_id,
                    "title": item["title"],
                    "title_zh": c.get("title_zh") or "",
                    "publisher_name": item["publisher_name_zh"] or item["publisher_name"],
                    "event_date": item["event_date"],
                    "source_title": item["source_title"] or item["source_type"],
                    "resolved_url": c.get("resolved_url") or item["source_url"],
                    "summary": item["summary"],
                    "evidence_quote": item["evidence_quote"],
                    "paragraphs": paras,
                    "paragraphs_zh": zh_map,
                    "translated_count": sum(1 for i in range(len(paras)) if str(i) in zh_map),
                    "translate_engine": c.get("translate_engine") or "",
                    "is_english": is_en,
                    "word_count": c.get("word_count") or 0,
                    "fetch_status": c.get("fetch_status") or "ok",
                    "fetched_at": c.get("fetched_at") or "",
                    "cached": True,
                }

    raw_url = (item.get("source_url") or "").strip()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    resolved_url = raw_url
    paragraphs: List[str] = []
    fetch_status = "no_url"

    if raw_url:
        if "news.google.com" in raw_url:
            async with build_safe_async_client(timeout=15.0, headers=BROWSER_HEADERS, allow_http=True) as client:
                resolved_url = await decode_google_news_url(client, raw_url)

        if resolved_url and resolved_url != raw_url and "news.google.com" not in resolved_url and is_safe_public_url(resolved_url, allow_http=True):
            with get_db() as conn:
                conn.execute("UPDATE intelligence_items SET source_url = ? WHERE id = ?", (resolved_url, intel_id))

        if resolved_url and "news.google.com" not in resolved_url and is_safe_public_url(resolved_url, allow_http=True):
            try:
                status_code, resp_headers, raw_body, final_url = await safe_fetch_get(
                    resolved_url,
                    timeout=14.0,
                    headers=BROWSER_HEADERS,
                    allow_http=True,
                    max_redirects=5,
                    max_bytes=5_000_000,
                )
                if final_url and is_safe_public_url(final_url, allow_http=True):
                    resolved_url = final_url
                ct = next((v for k, v in resp_headers.items() if k.lower() == "content-type"), "")
                if status_code == 200 and ("html" in ct.lower() or "xml" in ct.lower() or not ct):
                    html_text = _decode_html_bytes(raw_body, ct)
                    _, paragraphs = extract_clean_article(html_text)
                    fetch_status = "ok" if sum(len(p) for p in paragraphs) >= 120 else "partial"
                else:
                    fetch_status = f"http_{status_code}"
            except UnsafeURLError:
                fetch_status = "blocked_url"
            except Exception as exc:
                fetch_status = f"error_{type(exc).__name__}"
        elif "news.google.com" in resolved_url:
            fetch_status = "decode_pending"
        else:
            fetch_status = "blocked_url"

    word_count = sum(len(p) for p in paragraphs)
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO article_cache (intel_id, resolved_url, title, title_zh, paragraphs_json, paragraphs_zh_json, translate_engine, word_count, fetch_status, fetched_at)
            VALUES (?, ?, ?, '', ?, '{}', '', ?, ?, ?)
            ON CONFLICT(intel_id) DO UPDATE SET
                resolved_url = excluded.resolved_url,
                title = excluded.title,
                title_zh = '',
                paragraphs_json = excluded.paragraphs_json,
                paragraphs_zh_json = '{}',
                translate_engine = '',
                word_count = excluded.word_count,
                fetch_status = excluded.fetch_status,
                fetched_at = excluded.fetched_at
            """,
            (intel_id, resolved_url, item["title"], json.dumps(paragraphs, ensure_ascii=False), word_count, fetch_status, now_str),
        )

    is_en = _is_mostly_english(item["title"], paragraphs, item.get("summary") or "")
    return {
        "intel_id": intel_id,
        "title": item["title"],
        "title_zh": "",
        "publisher_name": item["publisher_name_zh"] or item["publisher_name"],
        "event_date": item["event_date"],
        "source_title": item["source_title"] or item["source_type"],
        "resolved_url": resolved_url,
        "summary": item["summary"],
        "evidence_quote": item["evidence_quote"],
        "paragraphs": paragraphs,
        "paragraphs_zh": {},
        "translated_count": 0,
        "translate_engine": "",
        "is_english": is_en,
        "word_count": word_count,
        "fetch_status": fetch_status,
        "fetched_at": now_str,
        "cached": False,
    }


async def translate_cached_article_batch(
    intel_id: int,
    start_idx: int = 0,
    batch_size: int = 6,
    force: bool = False,
    translate_mode: str = "site",
    custom_base_url: str = "",
    custom_model: str = "",
    custom_api_key: str = "",
    custom_deepl_key: str = "",
    custom_deepl_endpoint: str = "",
) -> Dict[str, Any]:
    """Progressively translate an English article's title + paragraph slice and cache shared-engine results."""
    from .paper_analyzer import translate_simple_text

    article = await fetch_and_cache_intel_article(intel_id, force=False)
    if article.get("error") == "not_found":
        return {"error": "not_found"}

    paras: List[str] = article.get("paragraphs") or []
    total = len(paras)
    start = max(0, int(start_idx))
    size = max(1, min(10, int(batch_size)))
    end = min(total, start + size)
    allow_shared_cache = translate_mode in ("site", "builtin")

    zh_map: Dict[str, str] = dict(article.get("paragraphs_zh") or {}) if (allow_shared_cache and not force) else {}
    title_zh = (article.get("title_zh") or "") if (allow_shared_cache and not force) else ""
    engine_label = article.get("translate_engine") or ""

    async def _tr_one(text: str, ctx: str) -> Tuple[str, str]:
        res = await translate_simple_text(
            text=text,
            context=ctx,
            translate_mode=translate_mode,
            custom_base_url=custom_base_url,
            custom_model=custom_model,
            custom_api_key=custom_api_key,
            custom_deepl_key=custom_deepl_key,
            custom_deepl_endpoint=custom_deepl_endpoint,
        )
        return (res.get("translated") or text).strip(), (res.get("engine_label") or "")

    sem = asyncio.Semaphore(4)
    batch_out: Dict[str, str] = {}
    summary_zh = ""

    async def _run_job(key: str, text: str, ctx: str) -> None:
        nonlocal title_zh, summary_zh, engine_label
        async with sem:
            translated, lbl = await _tr_one(text, ctx)
            if lbl:
                engine_label = lbl
            if key == "__title__":
                title_zh = translated
            elif key == "__summary__":
                summary_zh = translated
            else:
                batch_out[key] = translated
                zh_map[key] = translated

    jobs = []
    if start == 0 and (not title_zh) and article.get("title"):
        if not re.search(r"[\u4e00-\u9fff]{4,}", article["title"]):
            jobs.append(_run_job("__title__", article["title"], "国际出版业与学术传播报道标题"))
        else:
            title_zh = article["title"]

    if total == 0 and start == 0 and article.get("summary"):
        jobs.append(_run_job("__summary__", article["summary"], "国际出版业报道摘要"))

    for idx in range(start, end):
        k = str(idx)
        if k in zh_map and not force:
            batch_out[k] = zh_map[k]
            continue
        txt = (paras[idx] or "").strip()
        if not txt:
            continue
        cjk_ratio = len(re.findall(r"[\u4e00-\u9fff]", txt)) / max(1, len(txt))
        if cjk_ratio > 0.35:
            batch_out[k] = txt
            zh_map[k] = txt
        else:
            jobs.append(_run_job(k, txt, "国际出版业与学术传播正文段落"))

    if jobs:
        await asyncio.gather(*jobs)

    if allow_shared_cache and (title_zh or zh_map):
        with get_db() as conn:
            # Merge with latest DB zh_map to stay safe across concurrent batch calls
            row = conn.execute("SELECT title_zh, paragraphs_zh_json FROM article_cache WHERE intel_id = ?", (intel_id,)).fetchone()
            merged = _load_zh_map(row["paragraphs_zh_json"]) if (row and not force) else {}
            merged.update(zh_map)
            final_title_zh = title_zh or (row["title_zh"] if row else "")
            conn.execute(
                """
                UPDATE article_cache
                SET title_zh = ?, paragraphs_zh_json = ?, translate_engine = ?
                WHERE intel_id = ?
                """,
                (final_title_zh, json.dumps(merged, ensure_ascii=False), engine_label, intel_id),
            )
            zh_map = merged
            title_zh = final_title_zh

    translated_count = sum(1 for i in range(total) if str(i) in zh_map)
    return {
        "intel_id": intel_id,
        "title_zh": title_zh,
        "summary_zh": summary_zh,
        "batch_translations": batch_out,
        "start_idx": start,
        "end_idx": end,
        "next_idx": end if end < total else None,
        "done": end >= total,
        "translated_count": translated_count,
        "total_count": total,
        "engine_label": engine_label or "本站翻译",
    }


async def repair_existing_google_news_urls(limit: int = 120) -> int:
    """Decode any legacy Google News redirect URLs already saved in intelligence_items."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, source_url FROM intelligence_items WHERE source_url LIKE '%news.google.com%' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    if not rows:
        return 0

    sem = asyncio.Semaphore(4)
    updates: List[Tuple[str, int]] = []
    async with build_safe_async_client(timeout=12.0, headers=BROWSER_HEADERS, allow_http=True) as client:
        async def _one(rid: int, url: str) -> None:
            async with sem:
                real = await decode_google_news_url(client, url)
                if real and real != url and "news.google.com" not in real and is_safe_public_url(real, allow_http=True):
                    updates.append((real, rid))

        await asyncio.gather(*(_one(r["id"], r["source_url"]) for r in rows))

    if updates:
        with get_db() as conn:
            conn.executemany("UPDATE intelligence_items SET source_url = ? WHERE id = ?", updates)
    return len(updates)
