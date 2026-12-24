import asyncio
import logging
from collections import Counter
import hashlib
import hmac
import io
import json
import os
import platform
import re
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import BaseModel, Field

from .database import (
    BACKUP_DIR,
    DB_PATH,
    PDF_DIR,
    create_sqlite_backup,
    ensure_dirs,
    get_db,
    init_db,
    list_sqlite_backups,
)
from .seed_data import seed_database
from .services import economics
from .services.ai_analyst import analyze_with_ai, get_llm_config
from .services.auth_service import (
    create_signed_token,
    hash_password,
    verify_admin_password,
    verify_password,
    verify_signed_token,
)
from .services.email_service import get_email_config, is_email_configured, send_email
from .services.openalex_client import (
    fetch_works_brief_batch,
    fetch_works_references_batch,
    search_journals,
    search_papers,
)
from .services.paper_analyzer import (
    analyze_and_translate,
    get_public_translate_status,
    get_translate_config,
    translate_simple_text,
)
from .services.pdf_processor import extract_pdf_pages
from .services.review_generator import generate_literature_review
from .services.rss_fetcher import run_rss_fetch
from .services.frontier.db import create_frontier_backup, init_frontier_db, list_frontier_backups
from .services.frontier.routes import (
    admin_router as frontier_admin_router,
    get_user_vip_status,
    is_frontier_user_allowed,
    router as frontier_router,
)
from .services.frontier.sync import sync_frontier
from .services.cn_frontier.analytics import get_cn_cross_citations, get_cn_funds_and_cited, get_cn_overview, get_cn_quality_matrix
from .services.cn_frontier.db import get_cn_frontier_db, init_cn_frontier_db
from .services.cn_frontier.kg import get_cn_kg_ego
from .services.cn_frontier.importer import (
    apply_verified_enrichment_seed,
    deduplicate_and_rekey_cn_works,
    import_backfill_2006_2026_v27_seed,
    import_oa_fund_v26_seed,
    import_oa_refs_v28_seed,
    import_oa_v23_seed,
    import_open_2006_2023_seed,
    import_verified_toc_part2_seed,
    import_verified_toc_seed,
    reclassify_all_cn_works,
)
from .services.cn_frontier.routes import cn_admin_router, cn_router
from .services.cn_frontier.sync import sync_cn_frontier
from .services.cn_frontier import abstract_job
from .services.article_reader import (
    fetch_and_cache_intel_article,
    repair_existing_google_news_urls,
    translate_cached_article_batch,
)
from .services.safe_http import UnsafeURLError, validate_public_url

STATIC_DIR = Path(__file__).resolve().parent / "static"
APP_STARTED_AT = time.time()
scheduler = AsyncIOScheduler()
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

CATEGORY_LABELS = {
    "RESEARCH_EVAL": "科研评价与工具",
    "OA": "OA与开放科学",
    "AI": "AI与版权治理",
    "INTEGRITY": "学术诚信与治理",
    "MA_REORG": "并购与板块重组",
    "FINANCIAL": "财报与业绩",
    "SHORT_DRAMA": "短剧与IP转化",
    "WEB_FICTION": "网文与数字阅读",
    "GAMING": "游戏与版号/IP",
    "OTHER": "其他动态",
}

VERTICAL_TRACK_LABELS = {
    "SHORT_DRAMA": "短剧业务",
    "WEB_FICTION": "网文业务",
    "GAMING": "游戏业务",
}

SHORT_DRAMA_GROUP_LABELS = {
    "STATE_GROUP": "国有出版集团",
    "TRAD_PRESS": "传统出版社",
    "PRIVATE_BOOK": "民营头部书业",
    "DIGITAL_BENCHMARK": "数字出版标杆",
    "GAME_BENCHMARK": "游戏厂商标杆",
}

SHORT_DRAMA_STAGE_LABELS = {
    "SCALED": "规模化量产",
    "PILOT": "联合试点/破冰",
    "EXPLORING": "IP孵化/探索",
    "WATCHING": "审慎观望",
}

SECTOR_LABELS = {
    "STM": "STM 学术与专业",
    "TRADE": "大众出版",
    "EDUCATION": "教育出版",
}


def require_admin(request: Request) -> Dict[str, Any]:
    token = request.cookies.get("gji_admin_token")
    data = verify_signed_token(token)
    if not data or data.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="需要管理员登录后台（/admin）后操作",
        )
    return data


def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get("gji_user_token")
    data = verify_signed_token(token)
    if not data or data.get("role") != "user":
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, email, nickname, is_active, is_vip, vip_expires_at, vip_note, created_at FROM users WHERE id = ?",
            (data.get("uid"),),
        ).fetchone()
    if not row or not row["is_active"]:
        return None
    return dict(row)


def require_user(request: Request) -> Dict[str, Any]:
    user = get_current_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录账号后再管理个人收藏与文献库",
        )
    return user


def get_current_admin(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get("gji_admin_token")
    data = verify_signed_token(token)
    if data and data.get("role") == "admin":
        return data
    return None


def require_user_or_admin(request: Request) -> Dict[str, Any]:
    admin = get_current_admin(request)
    if admin:
        return {"id": 0, "role": "admin", "email": "admin"}
    user = get_current_user(request)
    if user:
        return {**user, "role": "user"}
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="请先登录账号后再使用 AI 翻译、拆解与研判功能",
    )


def _client_ip(request: Request) -> str:
    return (
        request.headers.get("cf-connecting-ip")
        or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )


def _is_https_request(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto == "https":
        return True
    if '"https"' in (request.headers.get("cf-visitor") or "").lower():
        return True
    return False


def _set_auth_cookie(response: Response, request: Request, name: str, token: str, max_age: int) -> None:
    response.set_cookie(
        name,
        token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        max_age=max_age,
    )


_RATE_BUCKETS: Dict[str, List[float]] = {}
_ADMIN_FAILURES: Dict[str, List[float]] = {}
_ADMIN_LOCK_UNTIL: Dict[str, float] = {}


def _check_rate_limit(key: str, limit: int, window_seconds: int, detail: str) -> None:
    now = time.time()
    if len(_RATE_BUCKETS) > 2000:
        cutoff_global = now - 86400
        for k in list(_RATE_BUCKETS.keys()):
            if not _RATE_BUCKETS[k] or _RATE_BUCKETS[k][-1] < cutoff_global:
                _RATE_BUCKETS.pop(k, None)
    bucket = [t for t in _RATE_BUCKETS.get(key, []) if now - t < window_seconds]
    if len(bucket) >= limit:
        _RATE_BUCKETS[key] = bucket
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket


def _enforce_ai_quota(actor: Dict[str, Any], request: Request, scope: str, user_daily: int, ip_daily: int) -> None:
    if actor.get("role") == "admin":
        return
    ip = _client_ip(request)
    _check_rate_limit(
        f"quota:{scope}:u:{actor['id']}",
        user_daily,
        86400,
        f"今日该 AI/翻译功能调用已达账号上限（{user_daily} 次/日），请明日再试或切换为自定义 API Key",
    )
    _check_rate_limit(
        f"quota:{scope}:ip:{ip}",
        ip_daily,
        86400,
        "当前网络今日 AI/翻译调用次数已达上限，请明日再试或使用个人自定义 API Key",
    )


def _verify_email_code(email: str, input_code: str, now_ts: int) -> Tuple[bool, int, str]:
    """Verify latest unused 6-digit email code; burn code automatically after 5 wrong guesses."""
    code_clean = (input_code or "").strip()
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, code, attempts FROM email_codes
            WHERE email = ? AND used = 0 AND expires_at >= ?
            ORDER BY id DESC LIMIT 1
            """,
            (email, now_ts),
        ).fetchone()
        if not row:
            return (False, 400, "验证码无效或已过期")
        if hmac.compare_digest(str(row["code"]), code_clean):
            conn.execute("UPDATE email_codes SET used = 1 WHERE id = ?", (row["id"],))
            return (True, 200, "")
        next_attempts = int(row["attempts"] or 0) + 1
        if next_attempts >= 5:
            conn.execute("UPDATE email_codes SET attempts = ?, used = 1 WHERE id = ?", (next_attempts, row["id"]))
            return (False, 429, "验证码连续错误 5 次，已自动失效，请重新获取验证码")
        conn.execute("UPDATE email_codes SET attempts = ? WHERE id = ?", (next_attempts, row["id"]))
        return (False, 400, f"验证码错误（还可重试 {5 - next_attempts} 次）")


def _is_active_slot() -> bool:
    """In blue-green mode, only the active Nginx upstream slot should run scheduled jobs."""
    slot = (os.getenv("GPI_SLOT") or "").strip()
    if not slot:
        return True
    upstream_file = DB_PATH.parent / "router" / "active_upstream.inc"
    if not upstream_file.is_file():
        return True
    try:
        return slot in upstream_file.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return True


def _create_all_backups() -> Dict[str, Any]:
    """Back up both the main intelligence DB and the independent frontier DB."""
    result = create_sqlite_backup(keep_count=14)
    result["frontier"] = create_frontier_backup(keep_count=14)
    return result


def _run_guarded_db_backup() -> None:
    if not _is_active_slot():
        return
    lock_path = DB_PATH.parent / "db_backup.lock"
    lock_fh = None
    try:
        lock_fh = open(lock_path, "w", encoding="utf-8")
        try:
            import fcntl

            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            pass
        except BlockingIOError:
            return
        _create_all_backups()
    except Exception:
        pass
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


async def _scheduled_db_backup() -> None:
    _run_guarded_db_backup()


async def _scheduled_frontier_sync() -> None:
    """Weekly incremental OpenAlex sync for the frontier workspace (active slot only)."""
    if not _is_active_slot():
        return
    try:
        await sync_frontier(max_per_source=int(os.getenv("FRONTIER_MAX_WORKS_PER_SOURCE", "5000")))
    except Exception:
        pass


async def _scheduled_cn_frontier_sync() -> None:
    """Weekly legal dual-source sync (OpenAlex 43 CN journals + 12 official OA publisher portals, active slot only)."""
    if not _is_active_slot():
        return
    lock_path = DB_PATH.parent / "cn_frontier_sync.lock"
    lock_fh = None
    try:
        lock_fh = open(lock_path, "w", encoding="utf-8")
        try:
            import fcntl

            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            pass
        except BlockingIOError:
            return
        await sync_cn_frontier(mode="all", from_year=2016, to_year=2026, oa_from_year=2020)
    except Exception:
        pass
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


async def _warmup_cn_frontier_if_empty() -> None:
    """After blue-green cutover, run v2.1 reclassify & apply verified CNKI/CQVIP catalog backfill seed once (active slot only)."""
    if os.getenv("CN_FRONTIER_AUTO_WARMUP", "1").strip() == "0":
        return
    try:
        for _ in range(12):
            await asyncio.sleep(5)
            if _is_active_slot():
                break
        if not _is_active_slot():
            return
        with get_cn_frontier_db() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM cn_works").fetchone()[0]
            needs_re = conn.execute("SELECT value FROM cn_meta WHERE key = 'needs_reclassify_v2'").fetchone()
        if needs_re and cnt > 0:
            await asyncio.to_thread(reclassify_all_cn_works)
        await asyncio.to_thread(import_verified_toc_seed)
        await asyncio.to_thread(import_verified_toc_part2_seed)
        await asyncio.to_thread(import_open_2006_2023_seed)
        await asyncio.to_thread(apply_verified_enrichment_seed)
        await asyncio.to_thread(import_oa_v23_seed)
        await asyncio.to_thread(import_oa_fund_v26_seed)
        await asyncio.to_thread(import_backfill_2006_2026_v27_seed)
        await asyncio.to_thread(deduplicate_and_rekey_cn_works)
        await asyncio.to_thread(import_oa_refs_v28_seed)
        # Pre-warm primary cached views so first visitors get instant responses
        for y1 in (2016, 2006):
            await asyncio.to_thread(get_cn_overview, from_year=y1, to_year=2026)
            await asyncio.to_thread(get_cn_quality_matrix, from_year=y1, to_year=2026)
            await asyncio.to_thread(get_cn_funds_and_cited, from_year=y1, to_year=2026)
            await asyncio.to_thread(get_cn_cross_citations, from_year=y1, to_year=2026)
        await asyncio.to_thread(get_cn_kg_ego, entity_type="concept", entity_value="AIGC", from_year=2016, to_year=2026)
        if cnt == 0:
            await _scheduled_cn_frontier_sync()
    except Exception:
        logging.getLogger(__name__).exception("CN frontier startup import or cache warmup failed")


async def _warmup_jstage_if_empty() -> None:
    """In the active slot, populate J-STAGE Japan publishing/LIS/media corpus on first run."""
    try:
        for _ in range(18):
            await asyncio.sleep(5)
            if _is_active_slot():
                break
        if not _is_active_slot():
            return
        from .services.frontier.db import get_frontier_db
        from .services.frontier.jstage import reclean_and_reclassify_jstage_works, sync_jstage_corpus

        with get_frontier_db() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM jstage_works").fetchone()[0]
        if cnt == 0:
            await sync_jstage_corpus(from_year=2016, to_year=2026)
        else:
            cleaned = await asyncio.to_thread(reclean_and_reclassify_jstage_works)
            if cleaned:
                logging.getLogger(__name__).info("J-STAGE startup reclean updated %s rows", cleaned)
    except Exception:
        logging.getLogger(__name__).exception("J-STAGE startup sync failed")


async def _scheduled_rss_fetch() -> None:
    """Single-active guarded RSS fetch: checks active slot + cross-container POSIX flock."""
    if not _is_active_slot():
        return
    lock_path = DB_PATH.parent / "rss_fetch.lock"
    lock_fh = None
    try:
        lock_fh = open(lock_path, "w", encoding="utf-8")
        try:
            import fcntl

            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            pass
        except BlockingIOError:
            return
        await run_rss_fetch(trigger_type="SCHEDULED")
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


async def _warmup_unfetched_rss() -> None:
    """After blue-green traffic cutover, repair legacy Google News redirect URLs and sync any unfetched RSS feeds."""
    try:
        await asyncio.sleep(15)
        if not _is_active_slot():
            return
        await repair_existing_google_news_urls(limit=150)
        with get_db() as conn:
            pending = conn.execute(
                "SELECT COUNT(*) FROM rss_sources WHERE enabled = 1 AND (last_fetched_at IS NULL OR last_fetched_at = '')"
            ).fetchone()[0]
        if not pending:
            return
        await _scheduled_rss_fetch()
    except Exception:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_dirs()
    init_db()
    init_frontier_db()
    init_cn_frontier_db()
    seed_database()

    hours = int(os.getenv("AUTO_FETCH_HOURS", "24"))
    if hours > 0:
        scheduler.add_job(
            _scheduled_rss_fetch,
            "interval",
            hours=hours,
            id="auto_rss_fetch",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _scheduled_db_backup,
            "interval",
            hours=24,
            id="auto_db_backup",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        frontier_hours = int(os.getenv("FRONTIER_AUTO_SYNC_HOURS", "168"))
        if frontier_hours > 0:
            scheduler.add_job(
                _scheduled_frontier_sync,
                "interval",
                hours=frontier_hours,
                id="auto_frontier_sync",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            scheduler.add_job(
                _scheduled_cn_frontier_sync,
                "interval",
                hours=frontier_hours,
                id="auto_cn_frontier_sync",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
        abs_hours = int(os.getenv("CN_ABSTRACT_INTERVAL_HOURS", "1"))
        if abs_hours > 0:
            scheduler.add_job(
                abstract_job.scheduled, "interval", hours=abs_hours, args=[_is_active_slot],
                next_run_time=datetime.now(timezone.utc) + timedelta(seconds=45),
                id="cn_abstract_backfill", replace_existing=True, max_instances=1, coalesce=True,
                misfire_grace_time=300,
            )
        scheduler.start()
        if not list_sqlite_backups():
            _run_guarded_db_backup()
        asyncio.create_task(_warmup_unfetched_rss())
        asyncio.create_task(_warmup_cn_frontier_if_empty())
        asyncio.create_task(_warmup_jstage_if_empty())
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


def _is_external_plain_http(request: Request) -> bool:
    """Detect plain HTTP requests arriving via Cloudflare / public proxy (never redirect HTTPS or loopback probes)."""
    if _is_https_request(request):
        return False
    host = (request.url.hostname or "").strip().lower()
    if host in ("127.0.0.1", "localhost", "testserver", "publisher-blue", "publisher-green", "router"):
        return False
    cf_visitor = (request.headers.get("cf-visitor") or "").lower()
    if '"http"' in cf_visitor and '"https"' not in cf_visitor:
        return True
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto == "http" and (request.headers.get("cf-ray") or request.headers.get("cf-connecting-ip")):
        return True
    app_domain = (os.getenv("APP_DOMAIN") or "").strip().lower()
    if app_domain and host == app_domain:
        return True
    return False


def _is_internal_probe(request: Request) -> bool:
    if request.headers.get("cf-ray") or request.headers.get("cf-connecting-ip"):
        return False
    host = (request.url.hostname or "").strip().lower()
    if host not in ("127.0.0.1", "localhost", "testserver", "publisher-blue", "publisher-green"):
        return False
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if xff:
        import ipaddress
        try:
            ip = ipaddress.ip_address(xff)
            if not (ip.is_private or ip.is_loopback):
                return False
        except ValueError:
            return False
    return True


def _validate_custom_outbound_endpoints(
    translate_mode: str = "",
    custom_base_url: str = "",
    custom_deepl_endpoint: str = "",
    api_mode: str = "",
) -> None:
    """Validate user-supplied LLM/DeepL URLs against SSRF before dispatching outbound POSTs."""
    try:
        if (translate_mode == "custom_llm" or api_mode == "custom") and custom_base_url.strip():
            validate_public_url(f"{custom_base_url.strip().rstrip('/')}/chat/completions", allow_http=False, allowed_ports={443})
        if translate_mode == "custom_deepl" and custom_deepl_endpoint.strip():
            validate_public_url(custom_deepl_endpoint.strip(), allow_http=False, allowed_ports={443})
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=f"自定义接口地址不安全：{exc}") from exc


_ENABLE_API_DOCS = os.getenv("GPI_ENABLE_DOCS", "").strip().lower() in ("1", "true", "yes")

app = FastAPI(
    title="全球期刊情报库",
    version="2.3.0",
    lifespan=lifespan,
    docs_url="/docs" if _ENABLE_API_DOCS else None,
    redoc_url="/redoc" if _ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if _ENABLE_API_DOCS else None,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(frontier_router)
app.include_router(frontier_admin_router)
app.include_router(cn_router)
app.include_router(cn_admin_router)


@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    if _is_external_plain_http(request):
        https_url = str(request.url.replace(scheme="https"))
        return RedirectResponse(url=https_url, status_code=301)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "frame-ancestors 'none'; frame-src 'none'; object-src 'none'; base-uri 'self'; "
        "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; font-src 'self' data:; connect-src 'self'; form-action 'self'",
    )
    if _is_https_request(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.url.path.startswith("/static/") and "v=" in str(request.url.query):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


# ---------- Pydantic Models ----------

class IntelligenceCreate(BaseModel):
    publisher_id: str
    segment_id: str = ""
    title: str
    summary: str
    category: str = "RESEARCH_EVAL"
    event_date: str = ""
    tags: str = ""
    source_type: str = "MANUAL"
    source_title: str = ""
    source_url: str = ""
    document_id: Optional[int] = None
    page_number: Optional[int] = None
    evidence_quote: str = ""
    verified: int = 1
    starred: int = 0


class IntelligencePatch(BaseModel):
    publisher_id: Optional[str] = None
    segment_id: Optional[str] = None
    title: Optional[str] = None
    summary: Optional[str] = None
    category: Optional[str] = None
    event_date: Optional[str] = None
    tags: Optional[str] = None
    verified: Optional[int] = None
    starred: Optional[int] = None
    evidence_quote: Optional[str] = None


class RssSourceCreate(BaseModel):
    name: str
    url: str
    publisher_id: str = ""
    default_sector: str = "STM"


class SegmentCreate(BaseModel):
    publisher_id: str
    raw_name: str
    standard_category: str
    core_products: str = ""
    revenue_note: str = ""
    strategic_focus: str = ""


class FinancialCreate(BaseModel):
    publisher_id: str
    fiscal_year: str
    segment_name: str
    revenue_usd_m: float
    share_pct: float = 0
    margin_pct: Optional[float] = None
    is_estimate: int = 0
    note: str = ""


class ShortDramaProfileUpsert(BaseModel):
    publisher_id: str
    group_type: str = "STATE_GROUP"  # STATE_GROUP, TRAD_PRESS, PRIVATE_BOOK, DIGITAL_BENCHMARK
    entry_mode: str = ""
    stage: str = "EXPLORING"  # SCALED, PILOT, EXPLORING, WATCHING
    representative_works: str = ""
    platforms: str = ""
    monetization: str = ""
    ai_usage: str = ""
    financial_note: str = ""
    source_note: str = ""


class LlmSettingsUpdate(BaseModel):
    api_key: str = ""
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"


class AiAnalyzeRequest(BaseModel):
    question: str
    publisher_id: str = ""
    sector: str = ""


class SaveJournalRequest(BaseModel):
    id: str
    issn_l: str = ""
    name: str
    publisher: str = ""
    country_code: str = ""
    is_oa: bool = False
    is_in_doaj: bool = False
    apc_usd: Optional[int] = None
    works_count: int = 0
    cited_by_count: int = 0
    two_yr_mean_citedness: float = 0.0
    h_index: int = 0
    homepage_url: str = ""


class SavePaperRequest(BaseModel):
    id: str
    doi: str = ""
    title: str
    publication_year: Optional[int] = None
    publication_date: str = ""
    journal_name: str = ""
    publisher_name: str = ""
    authors: str = ""
    cited_by_count: int = 0
    is_oa: bool = False
    oa_status: str = ""
    oa_url: str = ""
    abstract: str = ""
    folder_id: Optional[int] = None
    user_tags: str = ""
    user_note: str = ""
    referenced_works: List[str] = []


class PaperFolderCreate(BaseModel):
    name: str
    color: str = "#bf462b"


class PaperFolderUpdate(BaseModel):
    name: Optional[str] = None
    color: Optional[str] = None


class SavedPaperUpdate(BaseModel):
    folder_id: Optional[int] = None  # 0 or None clears folder
    user_tags: Optional[str] = None
    user_note: Optional[str] = None


class PaperAnalyzeRequest(BaseModel):
    item_key: str
    title: str
    abstract: str = ""
    journal_name: str = ""
    force: bool = False
    translate_mode: str = "site"  # site | builtin | custom_llm | custom_deepl
    custom_base_url: str = ""
    custom_model: str = ""
    custom_api_key: str = ""
    custom_deepl_key: str = ""
    custom_deepl_endpoint: str = ""


class TranslateTextRequest(BaseModel):
    text: str
    context: str = ""
    translate_mode: str = "site"
    custom_base_url: str = ""
    custom_model: str = ""
    custom_api_key: str = ""
    custom_deepl_key: str = ""
    custom_deepl_endpoint: str = ""


class TranslateSettingsUpdate(BaseModel):
    provider: str = "builtin"  # builtin | index_translate | site_llm | custom_llm | deepl
    index_model: str = "Index-Translate-35B-A3B"
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    api_key: str = ""
    deepl_key: str = ""
    deepl_endpoint: str = "https://api-free.deepl.com/v2/translate"


class CuratedJournalCreate(BaseModel):
    name: str
    name_zh: str = ""
    issn: str = ""
    index_type: str = "ESCI"
    discipline: str = "PUBLISHING"
    publisher: str = ""
    note: str = ""
    columns_info: str = ""
    impact_factor: str = ""
    h_index: int = 0


class SendCodeRequest(BaseModel):
    email: str
    purpose: str = "register"


class UserRegisterRequest(BaseModel):
    email: str
    code: str
    password: str
    nickname: str = ""


class UserLoginRequest(BaseModel):
    email: str
    password: str = ""
    code: str = ""


class AdminLoginRequest(BaseModel):
    password: str


class EmailSettingsUpdate(BaseModel):
    provider: str = "resend"  # resend | brevo | smtp
    resend_api_key: str = ""
    brevo_api_key: str = ""
    from_email: str = "noreply@qikanpublishing.bond"
    from_name: str = "全球期刊情报库"
    smtp_host: str = ""
    smtp_port: str = "587"
    smtp_user: str = ""
    smtp_password: str = ""


class EmailTestRequest(BaseModel):
    to_email: str


class ReviewGenerateRequest(BaseModel):
    topic: str
    style: str = "thematic"
    paper_ids: List[str] = []
    auto_fetch_query: str = ""
    api_mode: str = "default"  # default | custom
    custom_base_url: str = ""
    custom_model: str = ""
    custom_api_key: str = ""


# ---------- Lightweight Privacy-Safe Analytics Tracker ----------

def _visitor_hash(request: Request) -> str:
    ip = (
        request.headers.get("cf-connecting-ip")
        or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    ua = (request.headers.get("user-agent") or "")[:120]
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return hashlib.sha256(f"{day}|{ip}|{ua}".encode("utf-8")).hexdigest()[:16]


def _log_event(request: Optional[Request], event_type: str, detail: str = "", user_id: Optional[int] = None) -> None:
    try:
        uid = user_id
        vhash = ""
        if request is not None:
            vhash = _visitor_hash(request)
            if uid is None:
                u = get_current_user(request)
                if u:
                    uid = u["id"]
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with get_db() as conn:
            conn.execute(
                "INSERT INTO user_events (event_type, user_id, visitor_hash, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (event_type, uid, vhash, (detail or "")[:120], now_str),
            )
    except Exception:
        pass


# ---------- Routes ----------

@app.get("/", include_in_schema=False)
def root(request: Request, background_tasks: BackgroundTasks):
    vhash = _visitor_hash(request)
    u = get_current_user(request)
    uid = u["id"] if u else None
    background_tasks.add_task(_log_event_raw, "page_view", "/", uid, vhash)
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store, must-revalidate"})


def _log_event_raw(event_type: str, detail: str, user_id: Optional[int], visitor_hash: str) -> None:
    try:
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with get_db() as conn:
            conn.execute(
                "INSERT INTO user_events (event_type, user_id, visitor_hash, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (event_type, user_id, visitor_hash, (detail or "")[:120], now_str),
            )
    except Exception:
        pass


@app.get("/api/bootstrap")
def api_bootstrap(request: Request):
    """Single-roundtrip initial payload (replaces 5 separate startup requests)."""
    return {
        "auth": auth_me(request),
        "translate": get_public_translate_status(),
        "overview": get_overview(request),
        "publishers": list_publishers(),
        "curated_publishing": api_curated_journals(discipline="PUBLISHING"),
    }


@app.get("/favicon.ico", include_in_schema=False)
def root_favicon():
    return FileResponse(
        STATIC_DIR / "favicon.ico",
        media_type="image/x-icon",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@app.get("/apple-touch-icon.png", include_in_schema=False)
def root_apple_touch_icon():
    return FileResponse(
        STATIC_DIR / "apple-touch-icon.png",
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@app.get("/admin", include_in_schema=False)
def admin_page():
    return FileResponse(STATIC_DIR / "admin.html", headers={"Cache-Control": "no-store, must-revalidate"})


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin\n"
        "Disallow: /api/admin/\n"
        "Disallow: /api/auth/\n"
    )
    return PlainTextResponse(content=content, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/{verify_file}.txt", include_in_schema=False)
def root_txt_verification(verify_file: str):
    if verify_file == "security":
        return _security_txt_response()
    if ".." in verify_file or not re.fullmatch(r"[A-Za-z0-9._-]+", verify_file):
        raise HTTPException(status_code=404, detail="Not Found")
    target = STATIC_DIR / f"{verify_file}.txt"
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Not Found")
    return PlainTextResponse(
        content=target.read_text(encoding="utf-8").strip(),
        headers={"Cache-Control": "no-store"},
    )


# ---------- Frontend User Auth (Email Verification + Password) ----------

@app.get("/api/auth/me")
def auth_me(request: Request):
    user = get_current_user(request)
    admin = verify_signed_token(request.cookies.get("gji_admin_token"))
    is_admin = bool(admin and admin.get("role") == "admin")
    vip = get_user_vip_status(user, is_admin)
    if user:
        user = {**user, "is_vip": 1 if vip["is_vip"] else 0, "vip_expires_at": vip["expires_at"]}
    return {
        "user": user,
        "is_admin": is_admin,
        "is_vip": bool(vip["is_vip"]),
        "vip_expires_at": vip["expires_at"],
        "vip_source": vip["source"],
        "can_access_frontier": True,
        "email_configured": is_email_configured(),
    }


@app.post("/api/auth/send-code")
async def auth_send_code(payload: SendCodeRequest, request: Request):
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="请输入有效的邮箱地址")

    ip = _client_ip(request)
    _check_rate_limit(f"sendcode_ip:{ip}", 8, 900, "发送验证码过于频繁，请 15 分钟后再试")

    now_ts = int(time.time())
    with get_db() as conn:
        recent = conn.execute(
            "SELECT created_at FROM email_codes WHERE email = ? ORDER BY id DESC LIMIT 1",
            (email,),
        ).fetchone()
        if recent and (now_ts - int(recent["created_at"])) < 60:
            raise HTTPException(status_code=429, detail="发送过于频繁，请 60 秒后再试")

        code = f"{secrets.randbelow(900000) + 100000}"
        cur = conn.execute(
            "INSERT INTO email_codes (email, code, purpose, expires_at, used, attempts, created_at) VALUES (?, ?, ?, ?, 0, 0, ?)",
            (email, code, payload.purpose, now_ts + 600, now_ts),
        )
        code_row_id = cur.lastrowid

    html = (
        "<div style='font-family:sans-serif;max-width:520px;margin:0 auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
        "<h2 style='color:#0f172a;margin:0 0 12px;'>全球期刊情报库 · 邮箱验证码</h2>"
        "<p style='color:#475569;font-size:14px;'>您正在进行邮箱验证操作，本次 6 位验证码为：</p>"
        f"<div style='font-size:28px;font-weight:700;letter-spacing:6px;color:#4f46e5;background:#f8fafc;padding:14px;text-align:center;border-radius:8px;margin:16px 0;'>{code}</div>"
        "<p style='color:#64748b;font-size:12px;'>验证码 10 分钟内有效，如非本人操作请忽略本邮件。</p>"
        "</div>"
    )
    ok, msg = await send_email(email, "【全球期刊情报库】您的邮箱验证码", html)
    if not ok:
        # Clean up failed code row and refund rate-limit slot so transient provider errors don't lock out retries
        with get_db() as conn:
            conn.execute("DELETE FROM email_codes WHERE id = ?", (code_row_id,))
        bucket = _RATE_BUCKETS.get(f"sendcode_ip:{ip}")
        if bucket:
            bucket.pop()
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "sent", "message": "验证码已发送至您的邮箱，10 分钟内有效"}


@app.post("/api/auth/register")
def auth_register(payload: UserRegisterRequest, response: Response, request: Request):
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="请输入有效的邮箱地址")
    if len(payload.password.strip()) < 6:
        raise HTTPException(status_code=400, detail="密码长度至少 6 位")

    now_ts = int(time.time())
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="该邮箱已注册，请直接登录")

    ok_code, code_status, code_err = _verify_email_code(email, payload.code, now_ts)
    if not ok_code:
        raise HTTPException(status_code=code_status, detail=code_err)

    with get_db() as conn:
        nickname = payload.nickname.strip() or email.split("@")[0]
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, nickname, role, is_active, created_at, last_login_at) VALUES (?, ?, ?, 'user', 1, ?, ?)",
            (email, hash_password(payload.password.strip()), nickname, now_str, now_str),
        )
        uid = cur.lastrowid

    token = create_signed_token({"uid": uid, "email": email, "role": "user"})
    _set_auth_cookie(response, request, "gji_user_token", token, 86400 * 14)
    _log_event(request, "user_register", email, user_id=uid)
    return {"status": "registered", "user": {"id": uid, "email": email, "nickname": nickname}}


@app.post("/api/auth/login")
def auth_login(payload: UserLoginRequest, response: Response, request: Request):
    email = payload.email.strip().lower()
    ip = _client_ip(request)
    now_ts = int(time.time())
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    if payload.code.strip():
        ok_code, code_status, code_err = _verify_email_code(email, payload.code, now_ts)
        if not ok_code:
            raise HTTPException(status_code=code_status, detail=code_err)
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user:
                nickname = email.split("@")[0]
                cur = conn.execute(
                    "INSERT INTO users (email, password_hash, nickname, role, is_active, created_at, last_login_at) VALUES (?, ?, ?, 'user', 1, ?, ?)",
                    (email, hash_password(secrets.token_hex(12)), nickname, now_str, now_str),
                )
                uid = cur.lastrowid
            else:
                if not user["is_active"]:
                    raise HTTPException(status_code=403, detail="账号已被停用")
                uid = user["id"]
                nickname = user["nickname"]
                conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_str, uid))
    else:
        _check_rate_limit(f"pw_login:{ip}:{email}", 8, 900, "密码尝试次数过多，请 15 分钟后再试或改用邮箱验证码登录")
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user or not verify_password(payload.password.strip(), user["password_hash"]):
                raise HTTPException(status_code=401, detail="邮箱或密码错误")
            if not user["is_active"]:
                raise HTTPException(status_code=403, detail="账号已被停用")
            uid = user["id"]
            nickname = user["nickname"]
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_str, uid))

    token = create_signed_token({"uid": uid, "email": email, "role": "user"})
    _set_auth_cookie(response, request, "gji_user_token", token, 86400 * 14)
    _log_event(request, "user_login", email, user_id=uid)
    return {"status": "ok", "user": {"id": uid, "email": email, "nickname": nickname}}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie("gji_user_token")
    return {"status": "ok"}


# ---------- Admin Backend Auth & Management ----------

@app.get("/api/admin/status")
def admin_status(request: Request):
    data = verify_signed_token(request.cookies.get("gji_admin_token"))
    return {"authenticated": bool(data and data.get("role") == "admin")}


@app.post("/api/admin/login")
def admin_login(payload: AdminLoginRequest, response: Response, request: Request):
    ip = _client_ip(request)
    now = time.time()
    lock_until = _ADMIN_LOCK_UNTIL.get(ip, 0)
    if now < lock_until:
        remain_min = max(1, int((lock_until - now + 59) // 60))
        raise HTTPException(status_code=429, detail=f"管理员密码连续失败过多，已锁定，请 {remain_min} 分钟后再试")

    if not verify_admin_password(payload.password):
        fails = [t for t in _ADMIN_FAILURES.get(ip, []) if now - t < 900]
        fails.append(now)
        _ADMIN_FAILURES[ip] = fails
        if len(fails) >= 5:
            _ADMIN_LOCK_UNTIL[ip] = now + 900
            _ADMIN_FAILURES.pop(ip, None)
            raise HTTPException(status_code=429, detail="管理员密码连续错误 5 次，已锁定 15 分钟")
        raise HTTPException(status_code=401, detail=f"管理员密码错误（还可重试 {5 - len(fails)} 次）")

    _ADMIN_FAILURES.pop(ip, None)
    _ADMIN_LOCK_UNTIL.pop(ip, None)
    token = create_signed_token({"role": "admin"}, ttl_seconds=86400 * 7)
    _set_auth_cookie(response, request, "gji_admin_token", token, 86400 * 7)
    return {"status": "ok"}


@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie("gji_admin_token")
    return {"status": "ok"}


@app.get("/api/admin/backups", dependencies=[Depends(require_admin)])
def admin_list_backups():
    return {"backups": list_sqlite_backups(), "frontier_backups": list_frontier_backups()}


@app.post("/api/admin/backups/run", dependencies=[Depends(require_admin)])
def admin_run_backup():
    return _create_all_backups()


@app.get("/api/admin/backups/{filename}", dependencies=[Depends(require_admin)])
def admin_download_backup(filename: str):
    if not re.fullmatch(r"intel_\d{8}_\d{6}\.db\.gz", filename):
        raise HTTPException(status_code=400, detail="非法备份文件名")
    target = BACKUP_DIR / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="备份文件不存在")
    return FileResponse(
        target,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class VipGrantPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    expires_at: str = Field("", max_length=32)
    note: str = Field("", max_length=200)


class UserVipUpdatePayload(BaseModel):
    is_vip: int = Field(..., ge=0, le=1)
    vip_expires_at: str = Field("", max_length=32)
    vip_note: str = Field("", max_length=200)


@app.get("/api/admin/users", dependencies=[Depends(require_admin)])
def admin_list_users():
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, email, nickname, is_active, is_vip, vip_expires_at, vip_note, created_at, last_login_at FROM users ORDER BY id DESC"
            ).fetchall()
        ]
    for u in rows:
        vip = get_user_vip_status(u, is_admin=False)
        u["vip_effective"] = bool(vip["is_vip"])
        u["vip_source"] = vip["source"]
        if not u.get("vip_expires_at") and vip["expires_at"]:
            u["vip_expires_at"] = vip["expires_at"]
    return rows


@app.patch("/api/admin/users/{uid}", dependencies=[Depends(require_admin)])
def admin_toggle_user(
    uid: int,
    is_active: Optional[int] = Query(None),
    is_vip: Optional[int] = Query(None),
    vip_expires_at: Optional[str] = Query(None),
    vip_note: Optional[str] = Query(None),
):
    with get_db() as conn:
        row = conn.execute("SELECT email FROM users WHERE id = ?", (uid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="用户不存在")
        email = (row["email"] or "").strip().lower()
        if is_active is not None:
            conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, uid))
        if is_vip is not None:
            exp = (vip_expires_at or "").strip()[:10]
            if exp and not re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
                raise HTTPException(status_code=400, detail="到期日期格式需为 YYYY-MM-DD")
            note = (vip_note or "").strip()[:200]
            if is_vip:
                conn.execute(
                    "UPDATE users SET is_vip = 1, vip_expires_at = ?, vip_note = ? WHERE id = ?",
                    (exp, note, uid),
                )
            else:
                conn.execute(
                    "UPDATE users SET is_vip = 0, vip_expires_at = '', vip_note = '' WHERE id = ?",
                    (uid,),
                )
                conn.execute("DELETE FROM vip_email_grants WHERE email = ?", (email,))
    return {"status": "updated"}


@app.post("/api/admin/users/{uid}/vip", dependencies=[Depends(require_admin)])
def admin_set_user_vip(uid: int, payload: UserVipUpdatePayload):
    return admin_toggle_user(
        uid=uid,
        is_vip=payload.is_vip,
        vip_expires_at=payload.vip_expires_at,
        vip_note=payload.vip_note,
    )


@app.get("/api/admin/vip-grants", dependencies=[Depends(require_admin)])
def admin_list_vip_grants():
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT g.email, g.expires_at, g.note, g.created_at,
                       u.id AS user_id, u.nickname AS user_nickname
                FROM vip_email_grants g
                LEFT JOIN users u ON lower(u.email) = lower(g.email)
                ORDER BY g.created_at DESC
                """
            ).fetchall()
        ]
    return rows


@app.post("/api/admin/vip-grants", dependencies=[Depends(require_admin)])
def admin_grant_vip_email(payload: VipGrantPayload):
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="请输入有效的邮箱地址")
    exp = payload.expires_at.strip()[:10]
    if exp and not re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
        raise HTTPException(status_code=400, detail="到期日期格式需为 YYYY-MM-DD")
    note = payload.note.strip()[:200]
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO vip_email_grants (email, expires_at, note, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET expires_at = excluded.expires_at, note = excluded.note, created_at = excluded.created_at
            """,
            (email, exp, note, now_str),
        )
        conn.execute(
            "UPDATE users SET is_vip = 1, vip_expires_at = ?, vip_note = ? WHERE lower(email) = ?",
            (exp, note, email),
        )
    return {"status": "granted", "email": email, "expires_at": exp}


@app.delete("/api/admin/vip-grants/{email}", dependencies=[Depends(require_admin)])
def admin_revoke_vip_email(email: str):
    clean = email.strip().lower()
    with get_db() as conn:
        conn.execute("DELETE FROM vip_email_grants WHERE lower(email) = ?", (clean,))
        conn.execute("UPDATE users SET is_vip = 0, vip_expires_at = '', vip_note = '' WHERE lower(email) = ?", (clean,))
    return {"status": "revoked", "email": clean}


@app.delete("/api/admin/users/{uid}", dependencies=[Depends(require_admin)])
def admin_delete_user(uid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    return {"status": "deleted"}


@app.get("/api/admin/stats/users", dependencies=[Depends(require_admin)])
def admin_user_stats():
    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")
    d7_str = (now_utc - timedelta(days=6)).strftime("%Y-%m-%d")
    d14_str = (now_utc - timedelta(days=13)).strftime("%Y-%m-%d")
    d30_str = (now_utc - timedelta(days=29)).strftime("%Y-%m-%d")

    with get_db() as conn:
        # Opportunistically prune events older than 90 days
        cutoff_90 = (now_utc - timedelta(days=90)).strftime("%Y-%m-%d 00:00:00")
        conn.execute("DELETE FROM user_events WHERE created_at < ?", (cutoff_90,))

        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_users = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]
        new_today = conn.execute("SELECT COUNT(*) FROM users WHERE substr(created_at, 1, 10) = ?", (today_str,)).fetchone()[0]
        new_7d = conn.execute("SELECT COUNT(*) FROM users WHERE substr(created_at, 1, 10) >= ?", (d7_str,)).fetchone()[0]
        new_30d = conn.execute("SELECT COUNT(*) FROM users WHERE substr(created_at, 1, 10) >= ?", (d30_str,)).fetchone()[0]
        logged_in_7d = conn.execute(
            "SELECT COUNT(*) FROM users WHERE last_login_at != '' AND substr(last_login_at, 1, 10) >= ?",
            (d7_str,),
        ).fetchone()[0]

        pv_today = conn.execute(
            "SELECT COUNT(*) FROM user_events WHERE event_type = 'page_view' AND substr(created_at, 1, 10) = ?",
            (today_str,),
        ).fetchone()[0]
        uv_today = conn.execute(
            "SELECT COUNT(DISTINCT visitor_hash) FROM user_events WHERE visitor_hash != '' AND substr(created_at, 1, 10) = ?",
            (today_str,),
        ).fetchone()[0]
        pv_7d = conn.execute(
            "SELECT COUNT(*) FROM user_events WHERE event_type = 'page_view' AND substr(created_at, 1, 10) >= ?",
            (d7_str,),
        ).fetchone()[0]
        uv_7d = conn.execute(
            "SELECT COUNT(DISTINCT visitor_hash) FROM user_events WHERE visitor_hash != '' AND substr(created_at, 1, 10) >= ?",
            (d7_str,),
        ).fetchone()[0]

        feat_rows = conn.execute(
            """
            SELECT event_type, COUNT(*) AS cnt
            FROM user_events
            WHERE substr(created_at, 1, 10) >= ?
            GROUP BY event_type
            """,
            (d7_str,),
        ).fetchall()
        feat_map = {r["event_type"]: r["cnt"] for r in feat_rows}

        # 14-day daily trend
        user_by_day = {
            r["d"]: r["cnt"]
            for r in conn.execute(
                "SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS cnt FROM users WHERE substr(created_at, 1, 10) >= ? GROUP BY d",
                (d14_str,),
            ).fetchall()
        }
        ev_by_day: Dict[str, Dict[str, int]] = {}
        for r in conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS d,
                   COUNT(DISTINCT CASE WHEN visitor_hash != '' THEN visitor_hash END) AS uv,
                   SUM(CASE WHEN event_type = 'page_view' THEN 1 ELSE 0 END) AS pv,
                   SUM(CASE WHEN event_type IN ('journal_search', 'paper_search') THEN 1 ELSE 0 END) AS searches,
                   SUM(CASE WHEN event_type IN ('paper_translate', 'journal_translate') THEN 1 ELSE 0 END) AS translations,
                   SUM(CASE WHEN event_type = 'review_generate' THEN 1 ELSE 0 END) AS reviews
            FROM user_events
            WHERE substr(created_at, 1, 10) >= ?
            GROUP BY d
            """,
            (d14_str,),
        ).fetchall():
            ev_by_day[r["d"]] = {
                "uv": r["uv"] or 0,
                "pv": r["pv"] or 0,
                "searches": r["searches"] or 0,
                "translations": r["translations"] or 0,
                "reviews": r["reviews"] or 0,
            }

        daily_trend = []
        for i in range(13, -1, -1):
            d = (now_utc - timedelta(days=i)).strftime("%Y-%m-%d")
            ev = ev_by_day.get(d, {})
            daily_trend.append(
                {
                    "date": d[5:],  # MM-DD
                    "full_date": d,
                    "new_users": user_by_day.get(d, 0),
                    "uv": ev.get("uv", 0),
                    "pv": ev.get("pv", 0),
                    "searches": ev.get("searches", 0),
                    "translations": ev.get("translations", 0),
                    "reviews": ev.get("reviews", 0),
                }
            )

        top_queries = [
            {"query": r["detail"], "count": r["cnt"]}
            for r in conn.execute(
                """
                SELECT detail, COUNT(*) AS cnt
                FROM user_events
                WHERE event_type IN ('journal_search', 'paper_search')
                  AND trim(detail) != ''
                  AND substr(created_at, 1, 10) >= ?
                GROUP BY detail
                ORDER BY cnt DESC
                LIMIT 10
                """,
                (d7_str,),
            ).fetchall()
        ]

        saved_j = conn.execute("SELECT COUNT(*) FROM saved_journals").fetchone()[0]
        saved_p = conn.execute("SELECT COUNT(*) FROM saved_papers").fetchone()[0]

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "new_today": new_today,
            "new_7d": new_7d,
            "new_30d": new_30d,
            "logged_in_7d": logged_in_7d,
        },
        "traffic": {
            "pv_today": pv_today,
            "uv_today": uv_today,
            "pv_7d": pv_7d,
            "uv_7d": uv_7d,
        },
        "features_7d": {
            "journal_search": feat_map.get("journal_search", 0),
            "paper_search": feat_map.get("paper_search", 0),
            "translate": feat_map.get("paper_translate", 0) + feat_map.get("journal_translate", 0),
            "review_generate": feat_map.get("review_generate", 0),
        },
        "library": {"saved_journals": saved_j, "saved_papers": saved_p},
        "daily_trend": daily_trend,
        "top_queries_7d": top_queries,
    }


def _read_linux_memory_stats() -> Dict[str, Any]:
    """Zero-dependency host/container RAM, Swap, and process RSS inspection."""
    mem_total_mb = 0.0
    mem_avail_mb = 0.0
    swap_total_mb = 0.0
    swap_free_mb = 0.0
    proc_rss_mb = 0.0

    proc_mem = Path("/proc/meminfo")
    if proc_mem.is_file():
        info: Dict[str, int] = {}
        try:
            for line in proc_mem.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                parts = v.strip().split()
                if parts and parts[0].isdigit():
                    info[k.strip()] = int(parts[0])
            mem_total_mb = info.get("MemTotal", 0) / 1024.0
            mem_avail_mb = info.get("MemAvailable", info.get("MemFree", 0)) / 1024.0
            swap_total_mb = info.get("SwapTotal", 0) / 1024.0
            swap_free_mb = info.get("SwapFree", 0) / 1024.0
        except Exception:
            pass
    elif os.name == "nt":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                mem_total_mb = stat.ullTotalPhys / (1024.0 * 1024.0)
                mem_avail_mb = stat.ullAvailPhys / (1024.0 * 1024.0)
        except Exception:
            pass

    proc_status = Path("/proc/self/status")
    if proc_status.is_file():
        try:
            for line in proc_status.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        proc_rss_mb = int(parts[1]) / 1024.0
                    break
        except Exception:
            pass

    mem_used_mb = max(0.0, mem_total_mb - mem_avail_mb)
    mem_pct = round((mem_used_mb / mem_total_mb) * 100.0, 1) if mem_total_mb > 0 else 0.0
    swap_used_mb = max(0.0, swap_total_mb - swap_free_mb)
    swap_pct = round((swap_used_mb / swap_total_mb) * 100.0, 1) if swap_total_mb > 0 else 0.0
    return {
        "total_mb": round(mem_total_mb, 1),
        "used_mb": round(mem_used_mb, 1),
        "available_mb": round(mem_avail_mb, 1),
        "used_pct": mem_pct,
        "swap_total_mb": round(swap_total_mb, 1),
        "swap_used_mb": round(swap_used_mb, 1),
        "swap_pct": swap_pct,
        "process_rss_mb": round(proc_rss_mb, 1),
    }


@app.get("/api/admin/system/health", dependencies=[Depends(require_admin)])
def admin_system_health():
    mem = _read_linux_memory_stats()

    load_avg = [0.0, 0.0, 0.0]
    try:
        if hasattr(os, "getloadavg"):
            load_avg = [round(x, 2) for x in os.getloadavg()]
        elif Path("/proc/loadavg").is_file():
            parts = Path("/proc/loadavg").read_text(encoding="utf-8").split()
            load_avg = [round(float(x), 2) for x in parts[:3]]
    except Exception:
        pass

    disk_total_gb = disk_used_gb = disk_free_gb = disk_pct = 0.0
    try:
        du = shutil.disk_usage(DB_PATH.parent)
        disk_total_gb = round(du.total / (1024 ** 3), 2)
        disk_used_gb = round(du.used / (1024 ** 3), 2)
        disk_free_gb = round(du.free / (1024 ** 3), 2)
        disk_pct = round((du.used / du.total) * 100.0, 1) if du.total > 0 else 0.0
    except Exception:
        pass

    db_bytes = 0
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(DB_PATH) + suffix)
        if p.is_file():
            try:
                db_bytes += p.stat().st_size
            except Exception:
                pass

    with get_db() as conn:
        tbl_counts = {
            "saved_papers": conn.execute("SELECT COUNT(*) FROM saved_papers").fetchone()[0],
            "paper_folders": conn.execute("SELECT COUNT(*) FROM paper_folders").fetchone()[0],
            "saved_journals": conn.execute("SELECT COUNT(*) FROM saved_journals").fetchone()[0],
            "analysis_cache": conn.execute("SELECT COUNT(*) FROM analysis_cache").fetchone()[0],
            "user_events": conn.execute("SELECT COUNT(*) FROM user_events").fetchone()[0],
            "intelligence_items": conn.execute("SELECT COUNT(*) FROM intelligence_items").fetchone()[0],
        }

    uptime_sec = int(max(0, time.time() - APP_STARTED_AT))
    return {
        "memory": mem,
        "cpu": {
            "cores": os.cpu_count() or 1,
            "load_1m": load_avg[0],
            "load_5m": load_avg[1],
            "load_15m": load_avg[2],
        },
        "disk": {
            "total_gb": disk_total_gb,
            "used_gb": disk_used_gb,
            "free_gb": disk_free_gb,
            "used_pct": disk_pct,
        },
        "database": {
            "size_mb": round(db_bytes / (1024.0 * 1024.0), 2),
            "tables": tbl_counts,
        },
        "runtime": {
            "platform": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "uptime_seconds": uptime_sec,
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
    }


@app.get("/api/admin/settings/email", dependencies=[Depends(require_admin)])
def admin_get_email_settings():
    cfg = get_email_config()
    def _mask(k: str) -> str:
        return f"{k[:5]}...{k[-4:]}" if len(k) > 10 else ("****" if k else "")
    return {
        "provider": cfg["provider"],
        "from_email": cfg["from_email"],
        "from_name": cfg["from_name"],
        "resend_configured": bool(cfg["resend_api_key"]),
        "resend_key_masked": _mask(cfg["resend_api_key"]),
        "brevo_configured": bool(cfg["brevo_api_key"]),
        "brevo_key_masked": _mask(cfg["brevo_api_key"]),
        "smtp_host": cfg["smtp_host"],
        "smtp_port": cfg["smtp_port"],
        "smtp_user": cfg["smtp_user"],
        "smtp_configured": bool(cfg["smtp_password"]),
    }


@app.post("/api/admin/settings/email", dependencies=[Depends(require_admin)])
def admin_save_email_settings(payload: EmailSettingsUpdate):
    pairs = [
        ("email_provider", payload.provider.strip().lower()),
        ("email_from", payload.from_email.strip()),
        ("email_from_name", payload.from_name.strip() or "全球期刊情报库"),
        ("email_smtp_host", payload.smtp_host.strip()),
        ("email_smtp_port", payload.smtp_port.strip() or "587"),
        ("email_smtp_user", payload.smtp_user.strip()),
    ]
    if payload.resend_api_key.strip():
        pairs.append(("email_resend_api_key", payload.resend_api_key.strip()))
    if payload.brevo_api_key.strip():
        pairs.append(("email_brevo_api_key", payload.brevo_api_key.strip()))
    if payload.smtp_password.strip():
        pairs.append(("email_smtp_password", payload.smtp_password.strip()))
    with get_db() as conn:
        for k, v in pairs:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, v),
            )
    return {"status": "saved", "configured": is_email_configured()}


@app.post("/api/admin/settings/email/test", dependencies=[Depends(require_admin)])
async def admin_test_email(payload: EmailTestRequest):
    cfg = get_email_config()
    active_key = (
        cfg["resend_api_key"]
        if cfg["provider"] == "resend"
        else (cfg["brevo_api_key"] if cfg["provider"] == "brevo" else cfg["smtp_password"])
    )
    key_hint = (f"{active_key[:6]}...{active_key[-4:]}" if len(active_key) > 10 else ("(过短或异常)" if active_key else "(未填写)"))
    ok, msg = await send_email(
        payload.to_email.strip(),
        "【全球期刊情报库】邮箱 API 测试邮件",
        "<h3>配置成功！</h3><p>您的全球期刊情报库邮箱验证码服务已正常连通。</p>",
    )
    # Return HTTP 200 with structured ok/message so Cloudflare NEVER intercepts 502/503 and hides the real error!
    return {
        "ok": ok,
        "status": "sent" if ok else "failed",
        "provider": cfg["provider"],
        "from_email": cfg["from_email"],
        "key_hint": key_hint,
        "message": f"测试邮件已发送至 {payload.to_email.strip()}" if ok else msg,
    }


def _security_txt_response() -> PlainTextResponse:
    contact = (os.getenv("SECURITY_CONTACT") or "mailto:vinceyuan@gmail.com").strip()
    domain = (os.getenv("APP_DOMAIN") or "qikanpublishing.bond").strip()
    expires = (datetime.now(timezone.utc) + timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (
        f"Contact: {contact}\n"
        "Preferred-Languages: zh, en\n"
        f"Canonical: https://{domain}/.well-known/security.txt\n"
        f"Expires: {expires}\n"
    )
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")


@app.get("/.well-known/security.txt", include_in_schema=False)
def security_txt():
    return _security_txt_response()


@app.get("/security.txt", include_in_schema=False)
def security_txt_alias():
    return _security_txt_response()


@app.get("/api/health")
def health(request: Request):
    base = {
        "status": "ok",
        "llm_configured": bool(get_llm_config()["api_key"]),
        "translate": get_public_translate_status(),
    }
    if _is_internal_probe(request):
        base.update(
            {
                "slot": os.getenv("GPI_SLOT", "standalone"),
                "git_sha": os.getenv("GPI_GIT_SHA", "dev"),
                "auto_fetch_hours": int(os.getenv("AUTO_FETCH_HOURS", "12")),
                "password_protected": bool(os.getenv("APP_PASSWORD", "").strip()),
            }
        )
    return base


@app.get("/api/translate/status")
def api_translate_status():
    return get_public_translate_status()


@app.post("/api/translate/text")
async def api_translate_text(payload: TranslateTextRequest, request: Request):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="待翻译内容不能为空")
    actor = require_user_or_admin(request)
    mode = payload.translate_mode.strip()
    _validate_custom_outbound_endpoints(
        translate_mode=mode,
        custom_base_url=payload.custom_base_url,
        custom_deepl_endpoint=payload.custom_deepl_endpoint,
    )
    if mode in ("custom_llm", "custom_deepl"):
        _enforce_ai_quota(actor, request, "translate_custom", user_daily=300, ip_daily=450)
    else:
        _enforce_ai_quota(actor, request, "translate", user_daily=150, ip_daily=220)
    _log_event(request, "journal_translate", payload.text.strip()[:80], user_id=actor["id"] if actor["role"] == "user" else None)
    try:
        return await translate_simple_text(
            text=payload.text.strip(),
            context=payload.context.strip(),
            translate_mode=mode,
            custom_base_url=payload.custom_base_url.strip(),
            custom_model=payload.custom_model.strip(),
            custom_api_key=payload.custom_api_key.strip(),
            custom_deepl_key=payload.custom_deepl_key.strip(),
            custom_deepl_endpoint=payload.custom_deepl_endpoint.strip(),
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=f"自定义接口地址不安全：{exc}") from exc


@app.get("/api/admin/settings/translate", dependencies=[Depends(require_admin)])
def admin_get_translate_settings():
    cfg = get_translate_config()
    lcfg = get_llm_config()
    def _mask(k: str) -> str:
        return f"{k[:4]}...{k[-4:]}" if len(k) > 10 else ("****" if k else "")
    return {
        "provider": cfg["provider"],
        "index_model": cfg["index_model"],
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "api_key_configured": bool(cfg["api_key"]),
        "api_key_masked": _mask(cfg["api_key"]),
        "deepl_configured": bool(cfg["deepl_key"]),
        "deepl_key_masked": _mask(cfg["deepl_key"]),
        "deepl_endpoint": cfg["deepl_endpoint"],
        "site_llm_configured": bool(lcfg["api_key"]),
        "site_llm_model": lcfg["model"],
        "public_status": get_public_translate_status(),
    }


@app.post("/api/admin/settings/translate", dependencies=[Depends(require_admin)])
def admin_save_translate_settings(payload: TranslateSettingsUpdate):
    prov = payload.provider.strip().lower()
    if prov not in ("builtin", "index_translate", "site_llm", "custom_llm", "deepl"):
        raise HTTPException(status_code=400, detail="不支持的翻译引擎类型")
    pairs = [
        ("translate_provider", prov),
        ("translate_index_model", payload.index_model.strip() or "Index-Translate-35B-A3B"),
        ("translate_base_url", payload.base_url.strip() or "https://api.deepseek.com/v1"),
        ("translate_model", payload.model.strip() or "deepseek-chat"),
        ("translate_deepl_endpoint", payload.deepl_endpoint.strip() or "https://api-free.deepl.com/v2/translate"),
    ]
    if payload.api_key.strip():
        pairs.append(("translate_api_key", payload.api_key.strip()))
    if payload.deepl_key.strip():
        pairs.append(("translate_deepl_key", payload.deepl_key.strip()))
    with get_db() as conn:
        for k, v in pairs:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, v),
            )
    return {"status": "saved", "public_status": get_public_translate_status()}


@app.post("/api/admin/settings/translate/test", dependencies=[Depends(require_admin)])
async def admin_test_translate():
    sample = "Open access monographs and responsible research evaluation in the humanities and social sciences."
    res = await translate_simple_text(text=sample, context="学术出版期刊主题测试", translate_mode="site")
    return {"sample": sample, **res}


@app.get("/api/overview")
def get_overview(request: Request):
    user = get_current_user(request)
    uid = user["id"] if user else None
    with get_db() as conn:
        pub_count = conn.execute("SELECT COUNT(*) FROM publishers").fetchone()[0]
        seg_count = conn.execute("SELECT COUNT(*) FROM segments").fetchone()[0]
        intel_count = conn.execute("SELECT COUNT(*) FROM intelligence_items").fetchone()[0]
        doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        verified_count = conn.execute("SELECT COUNT(*) FROM intelligence_items WHERE verified = 1").fetchone()[0]
        curated_journals_count = sum(1 for _ in _unique_journals(conn.execute("SELECT issn FROM curated_journals")))

        if uid is not None:
            starred_count = conn.execute("SELECT COUNT(*) FROM user_starred_intel WHERE user_id = ?", (uid,)).fetchone()[0]
            saved_journals_count = conn.execute("SELECT COUNT(*) FROM saved_journals WHERE user_id = ?", (uid,)).fetchone()[0]
            saved_papers_count = conn.execute("SELECT COUNT(*) FROM saved_papers WHERE user_id = ?", (uid,)).fetchone()[0]
            saved_journal_ids = [r[0] for r in conn.execute("SELECT id FROM saved_journals WHERE user_id = ?", (uid,)).fetchall()]
            saved_paper_ids = [r[0] for r in conn.execute("SELECT id FROM saved_papers WHERE user_id = ?", (uid,)).fetchall()]
        else:
            starred_count = 0
            saved_journals_count = 0
            saved_papers_count = 0
            saved_journal_ids = []
            saved_paper_ids = []

        by_sector = [
            dict(r)
            for r in conn.execute(
                """
                SELECT p.sector, COUNT(DISTINCT p.id) AS publishers, COUNT(i.id) AS intel_count
                FROM publishers p
                LEFT JOIN intelligence_items i ON i.publisher_id = p.id
                GROUP BY p.sector
                """
            ).fetchall()
        ]
        by_category = [
            dict(r)
            for r in conn.execute(
                """
                SELECT category, COUNT(*) AS count
                FROM intelligence_items
                GROUP BY category
                ORDER BY count DESC
                """
            ).fetchall()
        ]
        last_log = conn.execute("SELECT * FROM fetch_logs ORDER BY id DESC LIMIT 1").fetchone()

    return {
        "counts": {
            "publishers": pub_count,
            "segments": seg_count,
            "intelligence": intel_count,
            "documents": doc_count,
            "verified": verified_count,
            "starred": starred_count,
            "saved_journals": saved_journals_count,
            "saved_papers": saved_papers_count,
            "curated_journals": curated_journals_count,
        },
        "saved_journal_ids": saved_journal_ids,
        "saved_paper_ids": saved_paper_ids,
        "by_sector": by_sector,
        "by_category": by_category,
        "category_labels": CATEGORY_LABELS,
        "sector_labels": SECTOR_LABELS,
        "last_fetch": dict(last_log) if last_log else None,
        "llm_configured": bool(get_llm_config()["api_key"]),
        "llm_model": get_llm_config()["model"] if get_llm_config()["api_key"] else "",
    }


@app.get("/api/publishers")
def list_publishers(sector: str = ""):
    with get_db() as conn:
        if sector:
            pubs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM publishers WHERE sector = ? ORDER BY sector, name", (sector,)
                ).fetchall()
            ]
        else:
            pubs = [
                dict(r)
                for r in conn.execute("SELECT * FROM publishers ORDER BY sector, name").fetchall()
            ]
        segs = [dict(r) for r in conn.execute("SELECT * FROM segments ORDER BY publisher_id, raw_name").fetchall()]
        counts = {
            r["publisher_id"]: r["cnt"]
            for r in conn.execute(
                "SELECT publisher_id, COUNT(*) AS cnt FROM intelligence_items GROUP BY publisher_id"
            ).fetchall()
        }

    seg_map: Dict[str, List[Dict[str, Any]]] = {}
    for s in segs:
        seg_map.setdefault(s["publisher_id"], []).append(s)

    for p in pubs:
        p["segments"] = seg_map.get(p["id"], [])
        p["intel_count"] = counts.get(p["id"], 0)
    return pubs


@app.post("/api/segments", dependencies=[Depends(require_admin)])
def create_segment(payload: SegmentCreate):
    seg_id = f"{payload.publisher_id}_{secrets.token_hex(3)}"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO segments (id, publisher_id, raw_name, standard_category, core_products, revenue_note, strategic_focus)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                seg_id,
                payload.publisher_id,
                payload.raw_name.strip(),
                payload.standard_category.strip(),
                payload.core_products.strip(),
                payload.revenue_note.strip(),
                payload.strategic_focus.strip(),
            ),
        )
    return {"id": seg_id, "status": "created"}


@app.get("/api/economics")
def economics_ledger(request: Request):
    _check_rate_limit(f"pub:econ:{_client_ip(request)}", 90, 60, "请稍后再试")
    return economics.ledger()


@app.get("/api/economics/research")
def economics_research(request: Request):
    _check_rate_limit(f"pub:econ:research:{_client_ip(request)}", 40, 60, "请稍后再试")
    return economics.trends()


@app.get("/api/economics/leads")
def economics_leads(request: Request):
    _check_rate_limit(f"pub:econ:leads:{_client_ip(request)}", 60, 60, "请稍后再试")
    return economics.leads()


@app.get("/api/admin/economics", dependencies=[Depends(require_admin)])
def admin_economics_ledger():
    return economics.ledger(admin=True)


@app.post("/api/admin/economics", dependencies=[Depends(require_admin)])
def admin_economics_revision(change: economics.Revision):
    return economics.save_revision(change)


@app.get("/api/matrix")
def get_matrix(sector: str = ""):
    with get_db() as conn:
        if sector:
            pubs = [
                dict(r)
                for r in conn.execute("SELECT id, name, name_zh, sector FROM publishers WHERE sector = ? ORDER BY name", (sector,)).fetchall()
            ]
        else:
            pubs = [
                dict(r)
                for r in conn.execute("SELECT id, name, name_zh, sector FROM publishers ORDER BY sector, name").fetchall()
            ]

        rows = conn.execute(
            "SELECT publisher_id, category, COUNT(*) AS cnt FROM intelligence_items GROUP BY publisher_id, category"
        ).fetchall()

    cell_map = {(r["publisher_id"], r["category"]): r["cnt"] for r in rows}
    categories = list(CATEGORY_LABELS.keys())
    matrix = []
    for p in pubs:
        counts = {c: cell_map.get((p["id"], c), 0) for c in categories}
        total = sum(counts.values())
        matrix.append({**p, "counts": counts, "total": total})
    return {"categories": CATEGORY_LABELS, "rows": matrix}


def _query_intelligence(
    sector: str = "",
    publisher_id: str = "",
    category: str = "",
    q: str = "",
    starred: Optional[int] = None,
    verified: Optional[int] = None,
    source_type: str = "",
    limit: int = 200,
    user_id: Optional[int] = None,
    region: str = "",
    source_q: str = "",
) -> List[Dict[str, Any]]:
    if starred == 1 and user_id is None:
        return []

    clauses = []
    params: List[Any] = []
    star_join = ""
    star_select = "0 AS starred"

    if user_id is not None:
        star_join = "LEFT JOIN user_starred_intel usi ON usi.intel_id = i.id AND usi.user_id = ?"
        star_select = "CASE WHEN usi.intel_id IS NOT NULL THEN 1 ELSE 0 END AS starred"
        params.append(user_id)

    if sector:
        clauses.append("p.sector = ?")
        params.append(sector)
    if publisher_id:
        clauses.append("i.publisher_id = ?")
        params.append(publisher_id)
    if category:
        clauses.append("i.category = ?")
        params.append(category)
    if region:
        reg = region.strip().upper()
        if reg == "CN":
            clauses.append("p.hq_country LIKE '%China%'")
    if source_q.strip():
        parts = [p.strip() for p in re.split(r"[|｜,，]+", source_q.strip()) if p.strip()]
        if parts:
            sub = " OR ".join("i.source_title LIKE ?" for _ in parts)
            clauses.append(f"({sub})")
            params.extend([f"%{p}%" for p in parts])
    if starred is not None and user_id is not None:
        if starred == 1:
            clauses.append("usi.intel_id IS NOT NULL")
        else:
            clauses.append("usi.intel_id IS NULL")
    if verified is not None:
        clauses.append("i.verified = ?")
        params.append(verified)
    if source_type:
        clauses.append("i.source_type = ?")
        params.append(source_type)
    if q:
        like = f"%{q.strip()}%"
        clauses.append(
            "(i.title LIKE ? OR i.summary LIKE ? OR i.tags LIKE ? OR i.evidence_quote LIKE ? OR i.source_title LIKE ? OR p.name LIKE ? OR p.name_zh LIKE ?)"
        )
        params.extend([like] * 7)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"""
        SELECT i.id, i.publisher_id, i.segment_id, i.title, i.summary, i.category, i.event_date,
               i.tags, i.source_type, i.source_title, i.source_url, i.document_id, i.page_number,
               i.evidence_quote, i.verified, i.created_at, {star_select},
               p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector AS publisher_sector,
               p.hq_country AS publisher_country,
               COALESCE(s.raw_name, '') AS segment_name, COALESCE(s.standard_category, '') AS segment_standard
        FROM intelligence_items i
        JOIN publishers p ON p.id = i.publisher_id
        LEFT JOIN segments s ON s.id = i.segment_id
        {star_join}
        {where_sql}
        ORDER BY i.event_date DESC, i.id DESC
        LIMIT ?
    """
    params.append(limit)
    with get_db() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


@app.get("/api/intelligence")
def list_intelligence(
    request: Request,
    sector: str = "",
    publisher_id: str = "",
    category: str = "",
    q: str = "",
    starred: Optional[int] = None,
    verified: Optional[int] = None,
    source_type: str = "",
    region: str = "",
    source_q: str = "",
    limit: int = Query(default=200, ge=1, le=1000),
):
    _check_rate_limit(f"pub:intel:{_client_ip(request)}", 120, 60, "请求过于频繁，请稍后再试")
    user = get_current_user(request)
    return _query_intelligence(
        sector, publisher_id, category, q, starred, verified, source_type, limit,
        user_id=user["id"] if user else None,
        region=region,
        source_q=source_q,
    )


@app.get("/api/media-sources")
def list_public_media_sources():
    """Public read-only catalog of monitored authoritative publishing & mainstream media sources."""
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, name, publisher_id, default_sector, last_fetched_at FROM rss_sources WHERE enabled = 1 ORDER BY id"
            ).fetchall()
        ]
        source_titles = [
            r[0]
            for r in conn.execute("SELECT source_title FROM intelligence_items WHERE source_title != ''").fetchall()
        ]

    out = []
    for r in rows:
        name = r["name"]
        is_cn = r.get("publisher_id") == "china_pub_industry" or bool(re.search(r"中国出版传媒商报|中国新闻出版广电报|中华读书报|澎湃|第一财经|光明日报|微短剧|网络文学|游戏", name))
        cnt = sum(1 for st in source_titles if name in st or (name == "中国出版传媒商报" and "中国出版传媒商报" in st))
        out.append(
            {
                "id": r["id"],
                "name": name,
                "region": "CN" if is_cn else "GLOBAL",
                "default_sector": r["default_sector"],
                "last_fetched_at": r["last_fetched_at"] or "",
                "item_count": cnt,
            }
        )
    # Put China authoritative media first (starting with 中国出版传媒商报)
    out.sort(key=lambda x: (0 if x["name"] == "中国出版传媒商报" else (1 if x["region"] == "CN" else 2), x["id"]))
    return {"sources": out, "cn_count": sum(1 for x in out if x["region"] == "CN"), "global_count": sum(1 for x in out if x["region"] == "GLOBAL")}


class IntelStarRequest(BaseModel):
    starred: Optional[int] = None


class ArticleTranslateRequest(BaseModel):
    start_idx: int = 0
    batch_size: int = 6
    force: bool = False
    translate_mode: str = "site"
    custom_base_url: str = ""
    custom_model: str = ""
    custom_api_key: str = ""
    custom_deepl_key: str = ""
    custom_deepl_endpoint: str = ""


@app.get("/api/intelligence/{item_id}/article")
async def get_intelligence_article(item_id: int, request: Request, force: bool = False):
    """Fetch and return clean full-text reader content + decoded direct URL for an intelligence item."""
    ip = _client_ip(request)
    _check_rate_limit(f"pub:article:{ip}", 60, 60, "全文读取过于频繁，请稍后再试")
    allow_force = False
    if force:
        if get_current_admin(request):
            allow_force = True
        else:
            user = get_current_user(request)
            if not user:
                raise HTTPException(status_code=401, detail="强制重新提取全文仅限登录用户或管理员操作")
            _check_rate_limit(f"article_force:u:{user['id']}", 5, 600, "重新提取过于频繁，请 10 分钟后再试")
            _check_rate_limit(f"article_force:item:{item_id}", 2, 300, "该条正文刚刚已重新提取，请稍后再试")
            allow_force = True
    res = await fetch_and_cache_intel_article(item_id, force=allow_force)
    if res.get("error") == "not_found":
        raise HTTPException(status_code=404, detail="情报条目不存在")
    return res


@app.post("/api/intelligence/{item_id}/article/translate")
async def translate_intelligence_article(item_id: int, payload: ArticleTranslateRequest, request: Request):
    """Progressively translate cached English full-text article paragraphs into Chinese."""
    actor = require_user_or_admin(request)
    mode = payload.translate_mode.strip()
    _validate_custom_outbound_endpoints(
        translate_mode=mode,
        custom_base_url=payload.custom_base_url,
        custom_deepl_endpoint=payload.custom_deepl_endpoint,
    )
    if mode in ("custom_llm", "custom_deepl"):
        if payload.start_idx == 0:
            _enforce_ai_quota(actor, request, "article_translate_custom", user_daily=120, ip_daily=180)
        _enforce_ai_quota(actor, request, "article_translate_batch_custom", user_daily=900, ip_daily=1300)
    else:
        if payload.start_idx == 0:
            _enforce_ai_quota(actor, request, "article_translate", user_daily=60, ip_daily=90)
        _enforce_ai_quota(actor, request, "article_translate_batch", user_daily=450, ip_daily=650)
    try:
        res = await translate_cached_article_batch(
            intel_id=item_id,
            start_idx=payload.start_idx,
            batch_size=payload.batch_size,
            force=payload.force,
            translate_mode=mode,
            custom_base_url=payload.custom_base_url.strip(),
            custom_model=payload.custom_model.strip(),
            custom_api_key=payload.custom_api_key.strip(),
            custom_deepl_key=payload.custom_deepl_key.strip(),
            custom_deepl_endpoint=payload.custom_deepl_endpoint.strip(),
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=f"自定义接口地址不安全：{exc}") from exc
    if res.get("error") == "not_found":
        raise HTTPException(status_code=404, detail="情报条目不存在")
    if payload.start_idx == 0:
        _log_event(request, "paper_translate", f"article:{item_id}", user_id=actor["id"] if actor["role"] == "user" else None)
    return res


@app.post("/api/intelligence/{item_id}/star")
def toggle_user_star_intelligence(item_id: int, request: Request, payload: Optional[IntelStarRequest] = None):
    user = require_user(request)
    uid = user["id"]
    starred = payload.starred if payload is not None else None
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM intelligence_items WHERE id = ?", (item_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="情报条目不存在")
        cur_row = conn.execute(
            "SELECT 1 FROM user_starred_intel WHERE user_id = ? AND intel_id = ?",
            (uid, item_id),
        ).fetchone()
        target_val = (0 if cur_row else 1) if starred is None else (1 if starred else 0)
        if target_val == 1:
            conn.execute(
                "INSERT OR IGNORE INTO user_starred_intel (user_id, intel_id, starred_at) VALUES (?, ?, ?)",
                (uid, item_id, now),
            )
        else:
            conn.execute(
                "DELETE FROM user_starred_intel WHERE user_id = ? AND intel_id = ?",
                (uid, item_id),
            )
    return {"id": item_id, "starred": target_val}


@app.post("/api/intelligence", dependencies=[Depends(require_admin)])
def create_intelligence(item: IntelligenceCreate):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    event_date = item.event_date.strip() or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO intelligence_items
            (publisher_id, segment_id, title, summary, category, event_date, tags, source_type, source_title, source_url, document_id, page_number, evidence_quote, verified, starred, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.publisher_id,
                item.segment_id,
                item.title.strip(),
                item.summary.strip(),
                item.category,
                event_date,
                item.tags.strip(),
                item.source_type,
                item.source_title.strip(),
                item.source_url.strip(),
                item.document_id,
                item.page_number,
                item.evidence_quote.strip(),
                item.verified,
                0,
                now,
            ),
        )
        new_id = cur.lastrowid
    return {"id": new_id, "status": "created"}


@app.patch("/api/intelligence/{item_id}", dependencies=[Depends(require_admin)])
def update_intelligence(item_id: int, patch: IntelligencePatch):
    data = patch.model_dump(exclude_none=True)
    data.pop("starred", None)  # Starring is per-user via /api/intelligence/{id}/star
    if not data:
        return {"status": "noop"}
    cols = ", ".join(f"{k} = ?" for k in data.keys())
    vals = list(data.values()) + [item_id]
    with get_db() as conn:
        conn.execute(f"UPDATE intelligence_items SET {cols} WHERE id = ?", vals)
    return {"id": item_id, "status": "updated"}


@app.delete("/api/intelligence/{item_id}", dependencies=[Depends(require_admin)])
def delete_intelligence(item_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM intelligence_items WHERE id = ?", (item_id,))
    return {"id": item_id, "status": "deleted"}


# ---------- RSS & Auto-Updater ----------

@app.get("/api/rss", dependencies=[Depends(require_admin)])
def list_rss():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM rss_sources ORDER BY id").fetchall()]


@app.post("/api/rss", dependencies=[Depends(require_admin)])
def add_rss(src: RssSourceCreate):
    with get_db() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO rss_sources (name, url, publisher_id, default_sector) VALUES (?, ?, ?, ?)",
                (src.name.strip(), src.url.strip(), src.publisher_id.strip(), src.default_sector),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"添加失败（可能 URL 已存在）: {exc}")
    return {"id": cur.lastrowid, "status": "created"}


@app.delete("/api/rss/{source_id}", dependencies=[Depends(require_admin)])
def delete_rss(source_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM rss_sources WHERE id = ?", (source_id,))
    return {"status": "deleted"}


@app.post("/api/rss/fetch", dependencies=[Depends(require_admin)])
async def trigger_rss_fetch():
    return await run_rss_fetch(trigger_type="MANUAL")


@app.get("/api/fetch-logs", dependencies=[Depends(require_admin)])
def get_fetch_logs():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM fetch_logs ORDER BY id DESC LIMIT 20").fetchall()]


# ---------- Annual Report PDF Workbench (Admin Only) ----------

@app.get("/api/documents", dependencies=[Depends(require_admin)])
def list_documents():
    with get_db() as conn:
        return [
            dict(r)
            for r in conn.execute(
                """
                SELECT d.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh
                FROM documents d
                JOIN publishers p ON p.id = d.publisher_id
                ORDER BY d.id DESC
                """
            ).fetchall()
        ]


@app.post("/api/documents/upload", dependencies=[Depends(require_admin)])
async def upload_document(
    publisher_id: str = Form(...),
    title: str = Form(...),
    fiscal_year: str = Form(""),
    notes: str = Form(""),
    file: UploadFile = File(...),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="请上传 .pdf 格式的年报或财报文件")

    ensure_dirs()
    safe_base = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename).name)[:80]
    safe_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{safe_base}"
    dest_path = PDF_DIR / safe_name

    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="单份 PDF 文件不能超过 50 MB")
    dest_path.write_bytes(content)

    try:
        total_pages, pages = extract_pdf_pages(dest_path)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"PDF 解析失败: {exc}")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO documents (publisher_id, title, fiscal_year, filename, file_path, page_count, uploaded_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (publisher_id, title.strip(), fiscal_year.strip(), file.filename, str(dest_path), total_pages, now, notes.strip()),
        )
        doc_id = cur.lastrowid
        conn.executemany(
            """
            INSERT INTO document_pages (document_id, page_number, cleaned_text, detected_topics)
            VALUES (?, ?, ?, ?)
            """,
            [(doc_id, p["page_number"], p["cleaned_text"], p["detected_topics"]) for p in pages],
        )

    high_value_pages = sum(1 for p in pages if p["detected_topics"])
    return {
        "id": doc_id,
        "page_count": total_pages,
        "high_value_pages": high_value_pages,
        "status": "parsed",
    }


@app.get("/api/documents/{doc_id}/pages", dependencies=[Depends(require_admin)])
def get_document_pages(doc_id: int, topic: str = "", q: str = "", only_tagged: bool = False):
    clauses = ["document_id = ?"]
    params: List[Any] = [doc_id]
    if topic:
        clauses.append("detected_topics LIKE ?")
        params.append(f"%{topic}%")
    if only_tagged:
        clauses.append("detected_topics != ''")
    if q:
        clauses.append("cleaned_text LIKE ?")
        params.append(f"%{q.strip()}%")

    with get_db() as conn:
        doc = conn.execute(
            """
            SELECT d.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh
            FROM documents d JOIN publishers p ON p.id = d.publisher_id
            WHERE d.id = ?
            """,
            (doc_id,),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        pages = [
            dict(r)
            for r in conn.execute(
                f"SELECT page_number, cleaned_text, detected_topics FROM document_pages WHERE {' AND '.join(clauses)} ORDER BY page_number",
                params,
            ).fetchall()
        ]
    return {"document": dict(doc), "pages": pages}


@app.get("/api/documents/{doc_id}/download-cleaned", dependencies=[Depends(require_admin)])
def download_cleaned_text(doc_id: int):
    with get_db() as conn:
        doc = conn.execute(
            "SELECT d.*, p.name AS publisher_name FROM documents d JOIN publishers p ON p.id = d.publisher_id WHERE d.id = ?",
            (doc_id,),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        pages = conn.execute(
            "SELECT page_number, cleaned_text, detected_topics FROM document_pages WHERE document_id = ? ORDER BY page_number",
            (doc_id,),
        ).fetchall()

    lines = [
        f"# {doc['title']} ({doc['publisher_name']} | FY {doc['fiscal_year']})",
        f"# Pages: {doc['page_count']} | Source: {doc['filename']}",
        "",
    ]
    for p in pages:
        tag_str = f" [Topics: {p['detected_topics']}]" if p["detected_topics"] else ""
        lines.append(f"=== [Page {p['page_number']}]{tag_str} ===")
        lines.append(p["cleaned_text"])
        lines.append("")

    content = "\n".join(lines)
    filename = f"cleaned_{doc_id}_{doc['fiscal_year'] or 'report'}.txt"
    return PlainTextResponse(
        content=content,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.delete("/api/documents/{doc_id}", dependencies=[Depends(require_admin)])
def delete_document(doc_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT file_path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if row and row["file_path"]:
            Path(row["file_path"]).unlink(missing_ok=True)
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return {"status": "deleted"}


# ---------- Benchmark Modules: SPARC Lifecycle, IOI/ESAC Governance, Segment Financials, AI Analyst ----------

@app.get("/api/lifecycle")
def get_lifecycle():
    with get_db() as conn:
        return [
            dict(r)
            for r in conn.execute(
                """
                SELECT l.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM lifecycle_matrix l
                JOIN publishers p ON p.id = l.publisher_id
                ORDER BY p.name
                """
            ).fetchall()
        ]


@app.get("/api/governance")
def get_governance(sector: str = ""):
    with get_db() as conn:
        if sector:
            rows = conn.execute(
                """
                SELECT g.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM governance_profiles g
                JOIN publishers p ON p.id = g.publisher_id
                WHERE p.sector = ?
                ORDER BY p.sector, p.name
                """,
                (sector,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT g.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM governance_profiles g
                JOIN publishers p ON p.id = g.publisher_id
                ORDER BY p.sector, p.name
                """
            ).fetchall()
        return [dict(r) for r in rows]


@app.get("/api/financials")
def get_financials(publisher_id: str = ""):
    with get_db() as conn:
        if publisher_id:
            rows = conn.execute(
                """
                SELECT f.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM segment_financials f
                JOIN publishers p ON p.id = f.publisher_id
                WHERE f.publisher_id = ?
                ORDER BY f.fiscal_year DESC, f.revenue_usd_m DESC
                """,
                (publisher_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT f.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM segment_financials f
                JOIN publishers p ON p.id = f.publisher_id
                ORDER BY f.publisher_id, f.revenue_usd_m DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/financials", dependencies=[Depends(require_admin)])
def add_financial(payload: FinancialCreate):
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO segment_financials (publisher_id, fiscal_year, segment_name, revenue_usd_m, share_pct, margin_pct, is_estimate, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.publisher_id,
                payload.fiscal_year.strip(),
                payload.segment_name.strip(),
                payload.revenue_usd_m,
                payload.share_pct,
                payload.margin_pct,
                payload.is_estimate,
                payload.note.strip(),
            ),
        )
    return {"id": cur.lastrowid, "status": "created"}


@app.delete("/api/financials/{fin_id}", dependencies=[Depends(require_admin)])
def delete_financial(fin_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM segment_financials WHERE id = ?", (fin_id,))
    return {"status": "deleted"}


# ---------- Cross-Media Vertical Business Matrices (短剧 / 网文 / 游戏) ----------

def _normalize_track(track: str) -> str:
    t = (track or "").strip().upper()
    if t not in VERTICAL_TRACK_LABELS:
        raise HTTPException(status_code=400, detail="无效的业务赛道（仅支持 SHORT_DRAMA / WEB_FICTION / GAMING）")
    return t


def _list_vertical_profiles(track: str, group_type: str = "", stage: str = "", q: str = "") -> Dict[str, Any]:
    tk = _normalize_track(track)
    with get_db() as conn:
        all_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT vp.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh,
                       p.parent_group, p.sector, p.hq_country, p.ir_url,
                       COALESCE(ic.cnt, 0) AS intel_count
                FROM vertical_profiles vp
                JOIN publishers p ON p.id = vp.publisher_id
                LEFT JOIN (
                    SELECT publisher_id, COUNT(*) AS cnt
                    FROM intelligence_items
                    GROUP BY publisher_id
                ) ic ON ic.publisher_id = vp.publisher_id
                WHERE vp.track = ?
                ORDER BY
                    CASE vp.group_type
                        WHEN 'TRAD_PRESS' THEN 1
                        WHEN 'STATE_GROUP' THEN 2
                        WHEN 'PRIVATE_BOOK' THEN 3
                        WHEN 'DIGITAL_BENCHMARK' THEN 4
                        WHEN 'GAME_BENCHMARK' THEN 5
                        ELSE 9
                    END,
                    CASE vp.stage
                        WHEN 'SCALED' THEN 1
                        WHEN 'PILOT' THEN 2
                        WHEN 'EXPLORING' THEN 3
                        WHEN 'WATCHING' THEN 4
                        ELSE 9
                    END,
                    p.name_zh
                """,
                (tk,),
            ).fetchall()
        ]
        china_pub_total = conn.execute(
            "SELECT COUNT(*) FROM publishers WHERE hq_country LIKE '%China%'"
        ).fetchone()[0]
        track_intel_count = conn.execute(
            "SELECT COUNT(*) FROM intelligence_items WHERE category = ?",
            (tk,),
        ).fetchone()[0]

    filtered = all_rows
    gt = group_type.strip().upper()
    if gt == "TRAD_ALL":
        filtered = [r for r in filtered if r["group_type"] in ("STATE_GROUP", "TRAD_PRESS")]
    elif gt:
        filtered = [r for r in filtered if r["group_type"] == gt]

    st = stage.strip().upper()
    if st:
        filtered = [r for r in filtered if r["stage"] == st]

    kw = q.strip().lower()
    if kw:
        filtered = [
            r
            for r in filtered
            if kw
            in " ".join(
                [
                    r.get("publisher_name") or "",
                    r.get("publisher_name_zh") or "",
                    r.get("parent_group") or "",
                    r.get("entry_mode") or "",
                    r.get("representative_works") or "",
                    r.get("platforms") or "",
                    r.get("monetization") or "",
                    r.get("ai_usage") or "",
                    r.get("financial_note") or "",
                ]
            ).lower()
        ]

    summary = {
        "track": tk,
        "total": len(all_rows),
        "trad_count": sum(1 for r in all_rows if r["group_type"] in ("STATE_GROUP", "TRAD_PRESS")),
        "state_group_count": sum(1 for r in all_rows if r["group_type"] == "STATE_GROUP"),
        "trad_press_count": sum(1 for r in all_rows if r["group_type"] == "TRAD_PRESS"),
        "private_book_count": sum(1 for r in all_rows if r["group_type"] == "PRIVATE_BOOK"),
        "digital_benchmark_count": sum(1 for r in all_rows if r["group_type"] == "DIGITAL_BENCHMARK"),
        "game_benchmark_count": sum(1 for r in all_rows if r["group_type"] == "GAME_BENCHMARK"),
        "scaled_count": sum(1 for r in all_rows if r["stage"] == "SCALED"),
        "pilot_count": sum(1 for r in all_rows if r["stage"] == "PILOT"),
        "exploring_count": sum(1 for r in all_rows if r["stage"] == "EXPLORING"),
        "watching_count": sum(1 for r in all_rows if r["stage"] == "WATCHING"),
        "china_publishers_total": china_pub_total,
        "short_drama_intel_count": track_intel_count,
        "track_intel_count": track_intel_count,
    }
    return {
        "track": tk,
        "profiles": filtered,
        "summary": summary,
        "group_labels": SHORT_DRAMA_GROUP_LABELS,
        "stage_labels": SHORT_DRAMA_STAGE_LABELS,
    }


def _upsert_vertical_profile(track: str, payload: ShortDramaProfileUpsert) -> Dict[str, Any]:
    tk = _normalize_track(track)
    pid = payload.publisher_id.strip()
    gt = payload.group_type.strip().upper()
    st = payload.stage.strip().upper()
    if gt not in SHORT_DRAMA_GROUP_LABELS:
        raise HTTPException(status_code=400, detail="无效的主体分类（group_type）")
    if st not in SHORT_DRAMA_STAGE_LABELS:
        raise HTTPException(status_code=400, detail="无效的推进阶段（stage）")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        pub = conn.execute("SELECT id FROM publishers WHERE id = ?", (pid,)).fetchone()
        if not pub:
            raise HTTPException(status_code=404, detail="出版商不存在")
        conn.execute(
            """
            INSERT INTO vertical_profiles (
                track, publisher_id, group_type, entry_mode, stage, representative_works,
                platforms, monetization, ai_usage, financial_note, source_note, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(track, publisher_id) DO UPDATE SET
                group_type = excluded.group_type,
                entry_mode = excluded.entry_mode,
                stage = excluded.stage,
                representative_works = excluded.representative_works,
                platforms = excluded.platforms,
                monetization = excluded.monetization,
                ai_usage = excluded.ai_usage,
                financial_note = excluded.financial_note,
                source_note = excluded.source_note,
                updated_at = excluded.updated_at
            """,
            (
                tk,
                pid,
                gt,
                payload.entry_mode.strip(),
                st,
                payload.representative_works.strip(),
                payload.platforms.strip(),
                payload.monetization.strip(),
                payload.ai_usage.strip(),
                payload.financial_note.strip(),
                payload.source_note.strip(),
                now,
            ),
        )
    return {"track": tk, "publisher_id": pid, "status": "saved"}


def _delete_vertical_profile(track: str, publisher_id: str) -> Dict[str, Any]:
    tk = _normalize_track(track)
    with get_db() as conn:
        conn.execute("DELETE FROM vertical_profiles WHERE track = ? AND publisher_id = ?", (tk, publisher_id))
        if tk == "SHORT_DRAMA":
            conn.execute("DELETE FROM short_drama_profiles WHERE publisher_id = ?", (publisher_id,))
    return {"status": "deleted"}


@app.get("/api/verticals/{track}/profiles")
def list_vertical_profiles(track: str, group_type: str = "", stage: str = "", q: str = ""):
    return _list_vertical_profiles(track, group_type=group_type, stage=stage, q=q)


@app.post("/api/verticals/{track}/profiles", dependencies=[Depends(require_admin)])
def upsert_vertical_profile(track: str, payload: ShortDramaProfileUpsert):
    return _upsert_vertical_profile(track, payload)


@app.delete("/api/verticals/{track}/profiles/{publisher_id}", dependencies=[Depends(require_admin)])
def delete_vertical_profile(track: str, publisher_id: str):
    return _delete_vertical_profile(track, publisher_id)


@app.get("/api/short-drama/profiles")
def list_short_drama_profiles(group_type: str = "", stage: str = "", q: str = ""):
    return _list_vertical_profiles("SHORT_DRAMA", group_type=group_type, stage=stage, q=q)


@app.post("/api/short-drama/profiles", dependencies=[Depends(require_admin)])
def upsert_short_drama_profile(payload: ShortDramaProfileUpsert):
    return _upsert_vertical_profile("SHORT_DRAMA", payload)


@app.delete("/api/short-drama/profiles/{publisher_id}", dependencies=[Depends(require_admin)])
def delete_short_drama_profile(publisher_id: str):
    return _delete_vertical_profile("SHORT_DRAMA", publisher_id)


@app.get("/api/settings/llm", dependencies=[Depends(require_admin)])
def read_llm_settings():
    cfg = get_llm_config()
    masked = ""
    if cfg["api_key"]:
        k = cfg["api_key"]
        masked = f"{k[:4]}...{k[-4:]}" if len(k) > 10 else "****"
    return {
        "configured": bool(cfg["api_key"]),
        "api_key_masked": masked,
        "base_url": cfg["base_url"],
        "model": cfg["model"],
    }


@app.post("/api/settings/llm", dependencies=[Depends(require_admin)])
def save_llm_settings(payload: LlmSettingsUpdate):
    with get_db() as conn:
        if payload.api_key != "__KEEP__":
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES ('llm_api_key', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (payload.api_key.strip(),),
            )
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES ('llm_base_url', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (payload.base_url.strip(),),
        )
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES ('llm_model', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (payload.model.strip(),),
        )
    return {"status": "saved", "configured": bool(get_llm_config()["api_key"])}


@app.post("/api/ai/analyze")
async def ai_analyze(payload: AiAnalyzeRequest, request: Request):
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="请输入研究问题")
    actor = require_user_or_admin(request)
    _enforce_ai_quota(actor, request, "ai_analyze", user_daily=20, ip_daily=35)
    return await analyze_with_ai(
        question=payload.question.strip(),
        publisher_id=payload.publisher_id.strip(),
        sector=payload.sector.strip(),
    )


# ---------- Global Journals & Papers Intelligence (OpenAlex) ----------

def _unique_journals(rows):
    # A missing or malformed ISSN is not evidence of a duplicate.
    seen = set()
    for row in rows:
        issn = re.sub(r"[-\s]", "", row["issn"] or "").upper()
        if re.fullmatch(r"[0-9]{7}[0-9X]", issn):
            if issn in seen:
                continue
            seen.add(issn)
        yield row


@app.get("/api/journals/curated")
def api_curated_journals(
    discipline: str = "",
    index_type: str = "",
    min_if: Optional[float] = None,
    max_if: Optional[float] = None,
    sort: str = "default",
):
    clauses = []
    params: List[Any] = []
    if discipline and discipline.upper() != "ALL":
        clauses.append("discipline = ?")
        params.append(discipline.upper())
    if index_type:
        clauses.append("index_type = ?")
        params.append(index_type.upper())
    if min_if is not None:
        clauses.append("CAST(NULLIF(impact_factor, '') AS REAL) >= ?")
        params.append(float(min_if))
    if max_if is not None:
        clauses.append("CAST(NULLIF(impact_factor, '') AS REAL) < ?")
        params.append(float(max_if))
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    order_map = {
        "if:desc": "CAST(NULLIF(impact_factor, '') AS REAL) DESC, COALESCE(h_index, 0) DESC, id ASC",
        "if:asc": "CAST(NULLIF(impact_factor, '') AS REAL) ASC, COALESCE(h_index, 0) ASC, id ASC",
        "h_index:desc": "COALESCE(h_index, 0) DESC, CAST(NULLIF(impact_factor, '') AS REAL) DESC, id ASC",
        "name:asc": "LOWER(name) ASC, id ASC",
        "default": "discipline, index_type, id",
    }
    order_sql = order_map.get(sort, order_map["default"])
    with get_db() as conn:
        rows = conn.execute(f"SELECT * FROM curated_journals {where} ORDER BY {order_sql}", params)
        return [dict(row) for row in _unique_journals(rows)]


@app.post("/api/journals/curated", dependencies=[Depends(require_admin)])
def api_add_curated_journal(payload: CuratedJournalCreate):
    with get_db() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO curated_journals (name, name_zh, issn, index_type, discipline, publisher, note, columns_info)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.name.strip(),
                    payload.name_zh.strip(),
                    payload.issn.strip(),
                    payload.index_type.strip().upper(),
                    payload.discipline.strip().upper(),
                    payload.publisher.strip(),
                    payload.note.strip(),
                    payload.columns_info.strip(),
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"添加失败（可能期刊名已存在）: {exc}")
    return {"id": cur.lastrowid, "status": "created"}


@app.delete("/api/journals/curated/{cid}", dependencies=[Depends(require_admin)])
def api_delete_curated_journal(cid: int):
    with get_db() as conn:
        conn.execute("DELETE FROM curated_journals WHERE id = ?", (cid,))
    return {"status": "deleted"}

@app.get("/api/journals/search")
async def api_search_journals(
    request: Request,
    q: str = "",
    oa_only: bool = False,
    doaj_only: bool = False,
    sort: str = "cited_by_count:desc",
    min_if: Optional[float] = None,
    max_if: Optional[float] = None,
    per_page: int = Query(default=18, ge=1, le=50),
):
    _check_rate_limit(f"pub:jsearch:{_client_ip(request)}", 40, 60, "期刊检索过于频繁，请稍后再试")
    _log_event(request, "journal_search", q.strip())
    try:
        return await search_journals(
            q=q,
            oa_only=oa_only,
            doaj_only=doaj_only,
            sort=sort,
            min_if=min_if,
            max_if=max_if,
            per_page=per_page,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"OpenAlex 期刊检索暂时不可用: {exc}")


@app.get("/api/journals/saved")
def api_saved_journals(request: Request):
    user = get_current_user(request)
    if not user:
        return []
    with get_db() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM saved_journals WHERE user_id = ? ORDER BY saved_at DESC",
                (user["id"],),
            ).fetchall()
        ]


@app.post("/api/journals/save")
def api_save_journal(j: SaveJournalRequest, request: Request):
    user = require_user(request)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO saved_journals
            (user_id, id, issn_l, name, publisher, country_code, is_oa, is_in_doaj, apc_usd, works_count, cited_by_count, two_yr_mean_citedness, h_index, homepage_url, saved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, id) DO UPDATE SET
              works_count = excluded.works_count,
              cited_by_count = excluded.cited_by_count,
              two_yr_mean_citedness = excluded.two_yr_mean_citedness,
              apc_usd = excluded.apc_usd,
              saved_at = excluded.saved_at
            """,
            (
                user["id"], j.id, j.issn_l, j.name, j.publisher, j.country_code,
                1 if j.is_oa else 0, 1 if j.is_in_doaj else 0, j.apc_usd,
                j.works_count, j.cited_by_count, j.two_yr_mean_citedness, j.h_index, j.homepage_url, now,
            ),
        )
    return {"id": j.id, "status": "saved"}


@app.delete("/api/journals/saved/{journal_id}")
def api_delete_saved_journal(journal_id: str, request: Request):
    user = require_user(request)
    with get_db() as conn:
        conn.execute(
            "DELETE FROM saved_journals WHERE user_id = ? AND id = ?",
            (user["id"], journal_id),
        )
    return {"status": "deleted"}


@app.get("/api/journals/export/excel")
def export_saved_journals_excel(request: Request):
    user = require_user(request)
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM saved_journals WHERE user_id = ? ORDER BY two_yr_mean_citedness DESC",
                (user["id"],),
            ).fetchall()
        ]
    wb = Workbook()
    ws = wb.active
    ws.title = "收藏期刊情报库"
    headers = ["期刊名称", "ISSN", "所属出版商", "国家", "开放获取", "DOAJ收录", "APC (USD)", "2年均引", "h-index", "总发文量", "总被引数", "官网"]
    ws.append(headers)
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    for r in rows:
        ws.append([
            r["name"], r["issn_l"], r["publisher"], r["country_code"],
            "是" if r["is_oa"] else "否", "是" if r["is_in_doaj"] else "否",
            r["apc_usd"] if r["apc_usd"] is not None else "",
            r["two_yr_mean_citedness"], r["h_index"], r["works_count"], r["cited_by_count"], r["homepage_url"],
        ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="saved_journals_{datetime.now().strftime("%Y%m%d")}.xlsx"'},
    )


@app.get("/api/papers/search")
async def api_search_papers(
    request: Request,
    q: str = "",
    source_id: str = "",
    issn: str = "",
    year_from: Optional[int] = None,
    oa_only: bool = False,
    work_type: str = "",
    sort: str = "relevance_score:desc",
    page: int = Query(default=1, ge=1, le=500),
    per_page: int = Query(default=18, ge=1, le=50),
    translate_to_en: bool = False,
):
    _check_rate_limit(f"pub:psearch:{_client_ip(request)}", 40, 60, "论文检索过于频繁，请稍后再试")
    _log_event(request, "paper_search", q.strip() or issn.strip())
    try:
        return await search_papers(
            q=q,
            source_id=source_id,
            issn=issn,
            year_from=year_from,
            oa_only=oa_only,
            work_type=work_type,
            sort=sort,
            page=page,
            per_page=per_page,
            translate_to_en=translate_to_en,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"OpenAlex 论文检索暂时不可用: {exc}")


def _normalize_tags(raw: str) -> str:
    if not raw:
        return ""
    parts = re.split(r"[,，、;；]+", raw)
    seen = set()
    cleaned: List[str] = []
    for p in parts:
        t = p.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            cleaned.append(t[:32])
    return ", ".join(cleaned[:12])


def _split_tags(raw: str) -> List[str]:
    if not raw:
        return []
    return [p.strip() for p in re.split(r"[,，、;；]+", raw) if p.strip()]


def _parse_ref_list(raw: str) -> List[str]:
    if not raw:
        return []
    try:
        arr = json.loads(raw)
        if isinstance(arr, list):
            return [str(x).strip().split("/")[-1] for x in arr if x]
    except Exception:
        pass
    return []


def _query_saved_papers(user_id: int, folder_id: str = "", tag: str = "", q: str = "") -> List[Dict[str, Any]]:
    clauses: List[str] = ["sp.user_id = ?"]
    params: List[Any] = [user_id]
    fid_str = (folder_id or "").strip()
    if fid_str == "0" or fid_str.lower() == "unfiled":
        clauses.append("sp.folder_id IS NULL")
    elif fid_str.isdigit():
        clauses.append("sp.folder_id = ?")
        params.append(int(fid_str))
    q_clean = (q or "").strip().lower()
    if q_clean:
        like = f"%{q_clean}%"
        clauses.append("(LOWER(sp.title) LIKE ? OR LOWER(sp.authors) LIKE ? OR LOWER(sp.journal_name) LIKE ? OR LOWER(sp.user_tags) LIKE ? OR LOWER(sp.user_note) LIKE ?)")
        params.extend([like, like, like, like, like])
    where = "WHERE " + " AND ".join(clauses)
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT sp.*, pf.name AS folder_name, pf.color AS folder_color
                FROM saved_papers sp
                LEFT JOIN paper_folders pf ON pf.id = sp.folder_id AND pf.user_id = sp.user_id
                {where}
                ORDER BY sp.saved_at DESC
                """,
                params,
            ).fetchall()
        ]
    tag_clean = (tag or "").strip().lower()
    out: List[Dict[str, Any]] = []
    for r in rows:
        tags_list = _split_tags(r.get("user_tags") or "")
        if tag_clean and all(t.lower() != tag_clean for t in tags_list):
            continue
        refs = _parse_ref_list(r.get("referenced_works") or "")
        r["tags_list"] = tags_list
        r["ref_count"] = len(refs)
        r["folder_name"] = r.get("folder_name") or ""
        r["folder_color"] = r.get("folder_color") or ""
        out.append(r)
    return out


@app.get("/api/papers/folders")
def api_list_paper_folders(request: Request):
    user = get_current_user(request)
    if not user:
        return {"folders": [], "total_count": 0, "unfiled_count": 0, "tags": []}
    uid = user["id"]
    with get_db() as conn:
        folders = [
            dict(r)
            for r in conn.execute(
                """
                SELECT pf.id, pf.name, pf.color, pf.created_at, COUNT(sp.id) AS paper_count
                FROM paper_folders pf
                LEFT JOIN saved_papers sp ON sp.folder_id = pf.id AND sp.user_id = pf.user_id
                WHERE pf.user_id = ?
                GROUP BY pf.id
                ORDER BY pf.id ASC
                """,
                (uid,),
            ).fetchall()
        ]
        total_count = conn.execute("SELECT COUNT(*) FROM saved_papers WHERE user_id = ?", (uid,)).fetchone()[0]
        unfiled_count = conn.execute("SELECT COUNT(*) FROM saved_papers WHERE user_id = ? AND folder_id IS NULL", (uid,)).fetchone()[0]
        tag_rows = conn.execute("SELECT user_tags FROM saved_papers WHERE user_id = ? AND user_tags != ''", (uid,)).fetchall()
    tag_counter: Counter = Counter()
    tag_display: Dict[str, str] = {}
    for r in tag_rows:
        for t in _split_tags(r[0] or ""):
            k = t.lower()
            tag_counter[k] += 1
            if k not in tag_display:
                tag_display[k] = t
    tags = [
        {"name": tag_display[k], "count": c}
        for k, c in tag_counter.most_common(40)
    ]
    return {
        "folders": folders,
        "total_count": total_count,
        "unfiled_count": unfiled_count,
        "tags": tags,
    }


@app.post("/api/papers/folders")
def api_create_paper_folder(payload: PaperFolderCreate, request: Request):
    user = require_user(request)
    name = (payload.name or "").strip()[:40]
    if not name:
        raise HTTPException(status_code=400, detail="文件夹名称不能为空")
    allowed_colors = {"#bf462b", "#1b2a4a", "#eab308", "#2f6f4e", "#78716c"}
    color = payload.color if payload.color in allowed_colors else "#bf462b"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO paper_folders (user_id, name, color, created_at) VALUES (?, ?, ?, ?)",
                (user["id"], name, color, now),
            )
        except Exception:
            raise HTTPException(status_code=400, detail="同名文件夹已存在")
    return {"id": cur.lastrowid, "name": name, "color": color}


@app.patch("/api/papers/folders/{fid}")
def api_update_paper_folder(fid: int, payload: PaperFolderUpdate, request: Request):
    user = require_user(request)
    updates: List[str] = []
    params: List[Any] = []
    if payload.name is not None:
        name = payload.name.strip()[:40]
        if not name:
            raise HTTPException(status_code=400, detail="文件夹名称不能为空")
        updates.append("name = ?")
        params.append(name)
    if payload.color is not None:
        allowed_colors = {"#bf462b", "#1b2a4a", "#eab308", "#2f6f4e", "#78716c"}
        if payload.color in allowed_colors:
            updates.append("color = ?")
            params.append(payload.color)
    if not updates:
        return {"status": "unchanged"}
    params.extend([fid, user["id"]])
    with get_db() as conn:
        try:
            cur = conn.execute(f"UPDATE paper_folders SET {', '.join(updates)} WHERE id = ? AND user_id = ?", params)
        except Exception:
            raise HTTPException(status_code=400, detail="文件夹名称冲突")
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="文件夹不存在")
    return {"status": "updated"}


@app.delete("/api/papers/folders/{fid}")
def api_delete_paper_folder(fid: int, request: Request):
    user = require_user(request)
    with get_db() as conn:
        conn.execute("UPDATE saved_papers SET folder_id = NULL WHERE user_id = ? AND folder_id = ?", (user["id"], fid))
        conn.execute("DELETE FROM paper_folders WHERE id = ? AND user_id = ?", (fid, user["id"]))
    return {"status": "deleted"}


@app.get("/api/papers/saved")
def api_saved_papers(request: Request, folder_id: str = "", tag: str = "", q: str = ""):
    user = get_current_user(request)
    if not user:
        return []
    rows = _query_saved_papers(user_id=user["id"], folder_id=folder_id, tag=tag, q=q)
    # Strip raw referenced_works JSON from list payload to keep response tiny & fast
    for r in rows:
        r.pop("referenced_works", None)
    return rows


@app.post("/api/papers/save")
def api_save_paper(p: SavePaperRequest, request: Request):
    user = require_user(request)
    uid = user["id"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    clean_refs = [rw.strip().split("/")[-1] for rw in (p.referenced_works or [])[:150] if rw and rw.strip()]
    refs_json = json.dumps(clean_refs) if clean_refs else ""
    refs_synced = 1 if clean_refs else 0
    tags_clean = _normalize_tags(p.user_tags)
    fid = p.folder_id if (p.folder_id and p.folder_id > 0) else None
    with get_db() as conn:
        if fid is not None:
            owned = conn.execute("SELECT id FROM paper_folders WHERE id = ? AND user_id = ?", (fid, uid)).fetchone()
            if not owned:
                fid = None
        conn.execute(
            """
            INSERT INTO saved_papers
            (user_id, id, doi, title, publication_year, publication_date, journal_name, publisher_name, authors, cited_by_count, is_oa, oa_status, oa_url, abstract, saved_at, folder_id, user_tags, user_note, referenced_works, refs_synced)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, id) DO UPDATE SET
              cited_by_count = excluded.cited_by_count,
              saved_at = excluded.saved_at,
              referenced_works = CASE WHEN excluded.referenced_works != '' THEN excluded.referenced_works ELSE saved_papers.referenced_works END,
              refs_synced = CASE WHEN excluded.refs_synced = 1 THEN 1 ELSE saved_papers.refs_synced END
            """,
            (
                uid, p.id, p.doi, p.title, p.publication_year, p.publication_date, p.journal_name,
                p.publisher_name, p.authors, p.cited_by_count, 1 if p.is_oa else 0, p.oa_status, p.oa_url, p.abstract, now,
                fid, tags_clean, (p.user_note or "").strip()[:1000], refs_json, refs_synced,
            ),
        )
    return {"id": p.id, "status": "saved"}


@app.patch("/api/papers/saved/{paper_id}")
def api_update_saved_paper(paper_id: str, payload: SavedPaperUpdate, request: Request):
    user = require_user(request)
    uid = user["id"]
    updates: List[str] = []
    params: List[Any] = []
    fields_set = getattr(payload, "model_fields_set", None) or getattr(payload, "__fields_set__", set())
    if "folder_id" in fields_set:
        fid = payload.folder_id if (payload.folder_id and payload.folder_id > 0) else None
        if fid is not None:
            with get_db() as conn:
                owned = conn.execute("SELECT id FROM paper_folders WHERE id = ? AND user_id = ?", (fid, uid)).fetchone()
            if not owned:
                raise HTTPException(status_code=400, detail="目标文件夹不存在或无权限")
        updates.append("folder_id = ?")
        params.append(fid)
    if payload.user_tags is not None:
        updates.append("user_tags = ?")
        params.append(_normalize_tags(payload.user_tags))
    if payload.user_note is not None:
        updates.append("user_note = ?")
        params.append(payload.user_note.strip()[:1000])
    if not updates:
        return {"status": "unchanged"}
    params.extend([uid, paper_id])
    with get_db() as conn:
        conn.execute(f"UPDATE saved_papers SET {', '.join(updates)} WHERE user_id = ? AND id = ?", params)
    return {"status": "updated"}


@app.delete("/api/papers/saved/{paper_id}")
def api_delete_saved_paper(paper_id: str, request: Request):
    user = require_user(request)
    with get_db() as conn:
        conn.execute("DELETE FROM saved_papers WHERE user_id = ? AND id = ?", (user["id"], paper_id))
    return {"status": "deleted"}


@app.get("/api/papers/export/bibtex")
def api_export_papers_bibtex(request: Request, folder_id: str = "", tag: str = ""):
    user = require_user(request)
    rows = _query_saved_papers(user_id=user["id"], folder_id=folder_id, tag=tag)
    entries: List[str] = []
    for idx, r in enumerate(rows, start=1):
        first_author = (r.get("authors") or "Anon").split(",")[0].strip().split()[-1] if (r.get("authors") or "").strip() else "Anon"
        key_base = re.sub(r"[^A-Za-z0-9]+", "", first_author) or f"Paper{idx}"
        cite_key = f"{key_base}{r.get('publication_year') or 'nd'}_{r['id'][-5:]}"
        authors_bib = " and ".join(a.strip() for a in (r.get("authors") or "").replace(" et al.", "").split(",") if a.strip())
        doi_clean = (r.get("doi") or "").replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
        lines = [f"@article{{{cite_key},"]
        lines.append(f"  title = {{{r.get('title') or ''}}},")
        if authors_bib:
            lines.append(f"  author = {{{authors_bib}}},")
        if r.get("journal_name"):
            lines.append(f"  journal = {{{r['journal_name']}}},")
        if r.get("publication_year"):
            lines.append(f"  year = {{{r['publication_year']}}},")
        if doi_clean:
            lines.append(f"  doi = {{{doi_clean}}},")
        if r.get("oa_url"):
            lines.append(f"  url = {{{r['oa_url']}}},")
        if r.get("user_tags"):
            lines.append(f"  keywords = {{{r['user_tags']}}},")
        if r.get("user_note"):
            lines.append(f"  note = {{{r['user_note']}}},")
        lines.append("}")
        entries.append("\n".join(lines))
    content = "\n\n".join(entries) if entries else "% No saved papers matched."
    return PlainTextResponse(
        content=content,
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="zotero_papers_{datetime.now().strftime("%Y%m%d")}.bib"'},
    )


@app.get("/api/papers/export/ris")
def api_export_papers_ris(request: Request, folder_id: str = "", tag: str = ""):
    user = require_user(request)
    rows = _query_saved_papers(user_id=user["id"], folder_id=folder_id, tag=tag)
    blocks: List[str] = []
    for r in rows:
        lines = ["TY  - JOUR", f"TI  - {r.get('title') or ''}"]
        for a in (r.get("authors") or "").replace(" et al.", "").split(","):
            if a.strip():
                lines.append(f"AU  - {a.strip()}")
        if r.get("journal_name"):
            lines.append(f"JO  - {r['journal_name']}")
        if r.get("publication_year"):
            lines.append(f"PY  - {r['publication_year']}")
        doi_clean = (r.get("doi") or "").replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
        if doi_clean:
            lines.append(f"DO  - {doi_clean}")
        if r.get("oa_url"):
            lines.append(f"UR  - {r['oa_url']}")
        for kw in _split_tags(r.get("user_tags") or ""):
            lines.append(f"KW  - {kw}")
        if r.get("folder_name"):
            lines.append(f"KW  - {r['folder_name']}")
        if r.get("user_note"):
            lines.append(f"N1  - {r['user_note']}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    content = "\n\n".join(blocks)
    return PlainTextResponse(
        content=content,
        media_type="application/x-research-info-systems; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="zotero_papers_{datetime.now().strftime("%Y%m%d")}.ris"'},
    )


@app.get("/api/papers/network")
async def api_papers_citation_network(
    request: Request,
    folder_id: str = "",
    tag: str = "",
    include_cocited: bool = True,
    max_cocited: int = Query(default=8, ge=0, le=15),
    force_sync: bool = False,
):
    user = get_current_user(request)
    if not user:
        return {
            "nodes": [],
            "edges": [],
            "stats": {"saved_count": 0, "direct_edges": 0, "cocited_hubs": 0, "coupling_edges": 0, "synced_count": 0},
        }
    uid = user["id"]
    rows = _query_saved_papers(user_id=uid, folder_id=folder_id, tag=tag)
    if not rows:
        return {
            "nodes": [],
            "edges": [],
            "stats": {"saved_count": 0, "direct_edges": 0, "cocited_hubs": 0, "coupling_edges": 0, "synced_count": 0},
        }

    # Backfill referenced_works in one fast batched OpenAlex call for papers not yet synced
    need_sync = [
        r["id"]
        for r in rows
        if (force_sync or not r.get("refs_synced")) and re.match(r"^W\d+$", str(r["id"]))
    ]
    if need_sync:
        if force_sync:
            # Keep cached edges visible while the refresh is pending, including on timeout.
            with get_db() as conn:
                conn.executemany(
                    "UPDATE saved_papers SET refs_synced = 0 WHERE user_id = ? AND id = ?",
                    [(uid, wid) for wid in need_sync],
                )
        fetched = await fetch_works_references_batch(need_sync)
        with get_db() as conn:
            conn.executemany(
                "UPDATE saved_papers SET referenced_works = ?, refs_synced = 1 WHERE user_id = ? AND id = ?",
                [(json.dumps(fetched[wid]), uid, wid) for wid in need_sync if wid in fetched],
            )
        rows = _query_saved_papers(user_id=uid, folder_id=folder_id, tag=tag)

    saved_ids = {r["id"] for r in rows}
    refs_by_id: Dict[str, List[str]] = {}
    in_deg: Counter = Counter()
    out_deg: Counter = Counter()
    direct_edges: List[Dict[str, Any]] = []
    ext_ref_counter: Counter = Counter()
    ext_ref_sources: Dict[str, List[str]] = {}

    for r in rows:
        wid = r["id"]
        refs = _parse_ref_list(r.get("referenced_works") or "")
        refs_by_id[wid] = refs
        seen_targets = set()
        for ref in refs:
            if ref == wid or ref in seen_targets:
                continue
            seen_targets.add(ref)
            if ref in saved_ids:
                direct_edges.append({"source": wid, "target": ref, "kind": "direct"})
                out_deg[wid] += 1
                in_deg[ref] += 1
            elif re.match(r"^W\d+$", ref):
                ext_ref_counter[ref] += 1
                ext_ref_sources.setdefault(ref, []).append(wid)

    nodes: List[Dict[str, Any]] = []
    for r in rows:
        wid = r["id"]
        nodes.append(
            {
                "id": wid,
                "kind": "saved",
                "title": r["title"],
                "year": r.get("publication_year") or 0,
                "journal_name": r.get("journal_name") or "",
                "authors": r.get("authors") or "",
                "cited_by_count": r.get("cited_by_count") or 0,
                "doi": r.get("doi") or "",
                "oa_url": r.get("oa_url") or "",
                "folder_id": r.get("folder_id"),
                "folder_name": r.get("folder_name") or "未分类",
                "folder_color": r.get("folder_color") or "#1b2a4a",
                "tags": r.get("tags_list") or [],
                "user_note": r.get("user_note") or "",
                "in_deg": in_deg[wid],
                "out_deg": out_deg[wid],
                "ref_count": len(refs_by_id.get(wid) or []),
            }
        )

    cocited_edges: List[Dict[str, Any]] = []
    cocited_hub_count = 0
    if include_cocited and max_cocited > 0:
        shared_candidates = [(ref, cnt) for ref, cnt in ext_ref_counter.most_common(max_cocited * 2) if cnt >= 2][:max_cocited]
        if shared_candidates:
            briefs = await fetch_works_brief_batch([ref for ref, _ in shared_candidates])
            for ref, cnt in shared_candidates:
                b = briefs.get(ref)
                if not b:
                    continue
                cocited_hub_count += 1
                nodes.append(
                    {
                        "id": ref,
                        "kind": "cocited",
                        "title": b["title"],
                        "year": b.get("publication_year") or 0,
                        "journal_name": b.get("journal_name") or "",
                        "publisher_name": b.get("publisher_name") or "",
                        "authors": b.get("authors") or "",
                        "cited_by_count": b.get("cited_by_count") or 0,
                        "doi": b.get("doi") or "",
                        "oa_url": b.get("oa_url") or "",
                        "is_oa": b.get("is_oa", False),
                        "oa_status": b.get("oa_status") or "",
                        "abstract": b.get("abstract") or "",
                        "referenced_works": b.get("referenced_works") or [],
                        "shared_by": cnt,
                        "folder_name": "高频共引文献",
                        "folder_color": "#eab308",
                        "tags": [],
                        "in_deg": cnt,
                        "out_deg": 0,
                    }
                )
                for src_id in ext_ref_sources.get(ref, []):
                    cocited_edges.append({"source": src_id, "target": ref, "kind": "cocited"})

    # Also compute bibliographic coupling edges between saved papers sharing >= 2 references
    coupling_edges: List[Dict[str, Any]] = []
    saved_list = [r["id"] for r in rows]
    ref_sets = {wid: set(refs_by_id.get(wid) or []) for wid in saved_list}
    for i in range(len(saved_list)):
        for j in range(i + 1, len(saved_list)):
            a, b = saved_list[i], saved_list[j]
            shared = len(ref_sets[a] & ref_sets[b])
            if shared >= 2:
                coupling_edges.append({"source": a, "target": b, "kind": "coupling", "weight": shared})
    coupling_edges.sort(key=lambda e: e["weight"], reverse=True)
    coupling_edges = coupling_edges[:30]

    return {
        "nodes": nodes,
        "edges": direct_edges + cocited_edges + coupling_edges,
        "stats": {
            "saved_count": len(rows),
            "direct_edges": len(direct_edges),
            "cocited_hubs": cocited_hub_count,
            "coupling_edges": len(coupling_edges),
            "synced_count": sum(1 for r in rows if r.get("refs_synced")),
        },
    }


@app.post("/api/papers/analyze")
async def api_analyze_paper(payload: PaperAnalyzeRequest, request: Request):
    actor = require_user_or_admin(request)
    mode = payload.translate_mode.strip()
    _validate_custom_outbound_endpoints(
        translate_mode=mode,
        custom_base_url=payload.custom_base_url,
        custom_deepl_endpoint=payload.custom_deepl_endpoint,
    )
    if mode in ("custom_llm", "custom_deepl"):
        _enforce_ai_quota(actor, request, "paper_analyze_custom", user_daily=240, ip_daily=360)
    else:
        _enforce_ai_quota(actor, request, "paper_analyze", user_daily=120, ip_daily=180)
    _log_event(request, "paper_translate", payload.title.strip()[:80], user_id=actor["id"] if actor["role"] == "user" else None)
    try:
        return await analyze_and_translate(
            item_key=payload.item_key.strip(),
            title=payload.title.strip(),
            abstract=payload.abstract.strip(),
            journal_name=payload.journal_name.strip(),
            force=payload.force,
            translate_mode=mode,
            custom_base_url=payload.custom_base_url.strip(),
            custom_model=payload.custom_model.strip(),
            custom_api_key=payload.custom_api_key.strip(),
            custom_deepl_key=payload.custom_deepl_key.strip(),
            custom_deepl_endpoint=payload.custom_deepl_endpoint.strip(),
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=f"自定义接口地址不安全：{exc}") from exc


@app.post("/api/review/generate")
async def api_generate_review(payload: ReviewGenerateRequest, request: Request):
    if not payload.topic.strip():
        raise HTTPException(status_code=400, detail="请输入文献综述主题或研究问题")
    if payload.api_mode.strip() == "custom" and not payload.custom_api_key.strip():
        raise HTTPException(status_code=400, detail="使用自定义 API 时请填写个人 API Key，或切回本站 API")
    actor = require_user_or_admin(request)
    _validate_custom_outbound_endpoints(api_mode=payload.api_mode.strip(), custom_base_url=payload.custom_base_url)
    if payload.api_mode.strip() == "custom":
        _enforce_ai_quota(actor, request, "review_custom", user_daily=30, ip_daily=50)
    else:
        _enforce_ai_quota(actor, request, "review_site", user_daily=10, ip_daily=18)
    uid = actor["id"] if actor["role"] == "user" else None
    _log_event(request, "review_generate", payload.topic.strip()[:80], user_id=uid)
    try:
        return await generate_literature_review(
            topic=payload.topic.strip(),
            style=payload.style.strip(),
            paper_ids=payload.paper_ids,
            auto_fetch_query=payload.auto_fetch_query.strip(),
            api_mode=payload.api_mode.strip(),
            custom_base_url=payload.custom_base_url.strip(),
            custom_model=payload.custom_model.strip(),
            custom_api_key=payload.custom_api_key.strip(),
            user_id=uid,
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=f"自定义接口地址不安全：{exc}") from exc


# ---------- Exports ----------

@app.get("/api/export/excel")
def export_excel(request: Request, sector: str = "", publisher_id: str = "", category: str = "", q: str = "", starred: Optional[int] = None, region: str = "", source_q: str = ""):
    user = get_current_user(request)
    items = _query_intelligence(sector=sector, publisher_id=publisher_id, category=category, q=q, starred=starred, limit=1000, user_id=user["id"] if user else None, region=region, source_q=source_q)

    wb = Workbook()
    ws = wb.active
    ws.title = "全球出版商情报汇总"

    headers = [
        "日期", "阵营", "出版商", "业务板块", "情报类别", "标题", "摘要",
        "标签", "原文摘录/证据", "出处", "页码", "链接", "已核验", "标星",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for it in items:
        ws.append([
            it["event_date"],
            SECTOR_LABELS.get(it["publisher_sector"], it["publisher_sector"]),
            f"{it['publisher_name']} ({it['publisher_name_zh']})",
            it["segment_name"] or "-",
            CATEGORY_LABELS.get(it["category"], it["category"]),
            it["title"],
            it["summary"],
            it["tags"],
            it["evidence_quote"],
            it["source_title"],
            f"p.{it['page_number']}" if it["page_number"] else "",
            it["source_url"],
            "是" if it["verified"] else "待核验",
            "★" if it["starred"] else "",
        ])

    widths = [12, 16, 26, 24, 16, 36, 48, 22, 42, 26, 8, 30, 10, 6]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"publisher_intel_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/export/markdown")
def export_markdown(request: Request, sector: str = "", publisher_id: str = "", category: str = "", q: str = "", starred: Optional[int] = None, region: str = "", source_q: str = ""):
    user = get_current_user(request)
    items = _query_intelligence(sector=sector, publisher_id=publisher_id, category=category, q=q, starred=starred, limit=1000, user_id=user["id"] if user else None, region=region, source_q=source_q)

    lines = [
        "# 全球出版商业务板块与定性情报汇编",
        f"> 导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} | 共 {len(items)} 条记录",
        "",
    ]
    for idx, it in enumerate(items, start=1):
        cat_zh = CATEGORY_LABELS.get(it["category"], it["category"])
        sec_zh = SECTOR_LABELS.get(it["publisher_sector"], it["publisher_sector"])
        cite = it["source_title"] or it["source_type"]
        if it["page_number"]:
            cite += f", p.{it['page_number']}"
        lines.append(f"## {idx}. {it['title']}")
        lines.append(
            f"- **时间**：{it['event_date']} | **出版商**：{it['publisher_name']}（{it['publisher_name_zh']}） | **阵营**：{sec_zh}"
        )
        lines.append(
            f"- **类别**：{cat_zh} | **业务板块**：{it['segment_name'] or '未指定'} | **标签**：{it['tags'] or '-'}"
        )
        lines.append(f"- **摘要**：{it['summary']}")
        if it["evidence_quote"]:
            lines.append(f"> 原文/证据摘录：{it['evidence_quote']}  — `[{cite}]`")
        if it["source_url"]:
            lines.append(f"- **链接**：{it['source_url']}")
        lines.append("")

    filename = f"publisher_intel_{datetime.now().strftime('%Y%m%d')}.md"
    return PlainTextResponse(
        content="\n".join(lines),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
