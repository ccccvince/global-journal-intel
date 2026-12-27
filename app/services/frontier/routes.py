"""FastAPI routes for the publishing-studies frontier workspace (Phase 1 + Phase 2)."""

from __future__ import annotations

import csv
import io
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Set

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ...database import get_db
from ...services.auth_service import verify_signed_token
from .analytics import (
    _EFFECTIVE_SCOPE_SQL,
    _base_joins,
    _filters,
    clear_analysis_cache,
    get_author_coauthorship_graph,
    get_author_detail,
    get_author_stats,
    get_highly_cited,
    get_journal_citation_matrix,
    get_journal_stats,
    get_meta,
    get_methods_analytics,
    get_overview,
    get_topic_evolution_and_bursts,
    get_topic_stats,
    get_work_detail,
    list_works,
)
from .analytics_phase2 import (
    get_country_analytics,
    get_knowledge_flow,
    get_north_south_comparison,
)
from .ai_qa import PRIMARY_CHARTS, ask_frontier_section_ai, check_ai_cache_hit, resolve_chart_id
from .config import (
    BOUNDARY_RULES_VERSION,
    GEOGRAPHY_SCHEMES,
    RESEARCH_ORIENTATIONS,
    SCOPE_MODES,
)
from .db import (
    FRONTIER_BACKUP_DIR,
    create_frontier_backup,
    get_frontier_db,
    list_frontier_backups,
)
from .sync import (
    compute_prisma_live,
    enrich_external_references,
    get_sync_runtime_status,
    persist_prisma,
    reclassify_all_works,
    sample_knowledge_outflow,
    sync_frontier,
)
from .jstage import (
    build_jstage_bibtex,
    build_jstage_csv,
    get_jstage_overview,
    get_jstage_runtime_status,
    search_jstage_live,
    sync_jstage_corpus,
)
from .publisher_economics import capital_view, get_publisher_economics

DEFAULT_FRONTIER_ALLOWED_EMAILS = "vinceyuan@gmail.com"
PREVIEW_TOP_LIMIT = 3


def get_frontier_allowed_emails() -> Set[str]:
    raw = os.getenv("FRONTIER_ALLOWED_EMAILS", DEFAULT_FRONTIER_ALLOWED_EMAILS)
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def _is_not_expired(expires_at: Optional[str]) -> bool:
    exp = (expires_at or "").strip()
    if not exp:
        return True
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return exp[:10] >= today


def get_user_vip_status(user: Optional[Dict[str, Any]], is_admin: bool = False) -> Dict[str, Any]:
    """Compute effective VIP status from admin session, owner allowlist, users.is_vip, or vip_email_grants."""
    if is_admin:
        return {"is_vip": True, "expires_at": "", "source": "admin"}
    if not user:
        return {"is_vip": False, "expires_at": "", "source": ""}
    email = (user.get("email") or "").strip().lower()
    if email and email in get_frontier_allowed_emails():
        return {"is_vip": True, "expires_at": "", "source": "owner"}
    if int(user.get("is_vip") or 0) == 1 and _is_not_expired(user.get("vip_expires_at")):
        return {"is_vip": True, "expires_at": (user.get("vip_expires_at") or "").strip(), "source": "vip"}
    if email:
        with get_db() as conn:
            grant = conn.execute(
                "SELECT expires_at FROM vip_email_grants WHERE email = ?",
                (email,),
            ).fetchone()
        if grant and _is_not_expired(grant["expires_at"]):
            return {"is_vip": True, "expires_at": (grant["expires_at"] or "").strip(), "source": "grant"}
    return {"is_vip": False, "expires_at": "", "source": ""}


def is_frontier_user_allowed(user: Optional[Dict[str, Any]], is_admin: bool = False) -> bool:
    return bool(get_user_vip_status(user, is_admin)["is_vip"])


_FRONTIER_RATE: Dict[str, List[float]] = {}
_FRONTIER_AI_QUOTA: Dict[str, List[float]] = {}


def _enforce_frontier_ai_quota(access: Dict[str, Any], request: Request, user_daily: int = 35, ip_daily: int = 60) -> None:
    if access.get("role") == "admin":
        return
    ip = (
        (request.headers.get("cf-connecting-ip") or "").strip()
        or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    now = time.time()
    window = 86400
    if len(_FRONTIER_AI_QUOTA) > 2000:
        for k in list(_FRONTIER_AI_QUOTA.keys()):
            if not _FRONTIER_AI_QUOTA[k] or now - _FRONTIER_AI_QUOTA[k][-1] > window:
                _FRONTIER_AI_QUOTA.pop(k, None)
    uid = access.get("id") or access.get("email") or ip
    for key, lim, msg in (
        (f"u:{uid}", user_daily, f"今日前沿板块 AI 问答已达账号上限（{user_daily} 次/日），请明日再试"),
        (f"ip:{ip}", ip_daily, "当前网络今日前沿板块 AI 问答已达上限，请明日再试"),
    ):
        bucket = [t for t in _FRONTIER_AI_QUOTA.get(key, []) if now - t < window]
        if len(bucket) >= lim:
            _FRONTIER_AI_QUOTA[key] = bucket
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=msg)
        bucket.append(now)
        _FRONTIER_AI_QUOTA[key] = bucket


def _enforce_frontier_rate_limit(request: Request, limit: int = 120, window_seconds: int = 60) -> None:
    ip = (
        (request.headers.get("cf-connecting-ip") or "").strip()
        or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    now = time.time()
    if len(_FRONTIER_RATE) > 2000:
        for k in list(_FRONTIER_RATE.keys()):
            if not _FRONTIER_RATE[k] or now - _FRONTIER_RATE[k][-1] > window_seconds:
                _FRONTIER_RATE.pop(k, None)
    bucket = [t for t in _FRONTIER_RATE.get(ip, []) if now - t < window_seconds]
    if len(bucket) >= limit:
        _FRONTIER_RATE[ip] = bucket
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="前沿工作区请求过于频繁，请稍后再试")
    bucket.append(now)
    _FRONTIER_RATE[ip] = bucket


def resolve_frontier_access(request: Request) -> Dict[str, Any]:
    """Open Frontier workspace access (Plus gate removed) while preserving identity and rate limits."""
    admin_data = verify_signed_token(request.cookies.get("gji_admin_token"))
    if admin_data and admin_data.get("role") == "admin":
        return {"is_vip": True, "role": "admin", "email": "admin", "vip_expires_at": "", "vip_source": "admin"}

    _enforce_frontier_rate_limit(request, limit=120, window_seconds=60)

    user_data = verify_signed_token(request.cookies.get("gji_user_token"))
    if not user_data or user_data.get("role") != "user":
        return {"is_vip": True, "role": "guest", "email": "", "vip_expires_at": "", "vip_source": "open"}

    with get_db() as conn:
        row = conn.execute(
            "SELECT id, email, is_active, is_vip, vip_expires_at FROM users WHERE id = ?",
            (user_data.get("uid"),),
        ).fetchone()
    if not row or not row["is_active"]:
        return {"is_vip": True, "role": "guest", "email": "", "vip_expires_at": "", "vip_source": "open"}

    user_dict = dict(row)
    return {
        "is_vip": True,
        "role": "user",
        "id": int(user_dict["id"]),
        "email": (user_dict["email"] or "").strip().lower(),
        "vip_expires_at": "",
        "vip_source": "open",
    }


def require_frontier_access(request: Request) -> Dict[str, Any]:
    """Allow open access to Frontier drill-down, exports, and AI deep-read (with rate/quota guards)."""
    return resolve_frontier_access(request)


def _preview_slice(items: List[Any], limit: int = PREVIEW_TOP_LIMIT) -> tuple[List[Any], int]:
    arr = list(items or [])
    return arr[:limit], len(arr)


def _sanitize_overview_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["annual"] = []
    out["orientation_annual"] = []
    out["method_annual"] = []
    out["domain_orientation_matrix"] = {"domains": [], "orientations": [], "cells": []}
    out["domains"], out["domains_total"] = _preview_slice(data.get("domains", []))
    out["methods"], out["methods_total"] = _preview_slice(data.get("methods", []))
    out["orientations"], out["orientations_total"] = _preview_slice(data.get("orientations", []))
    out["countries"], out["countries_total"] = _preview_slice(data.get("countries", []))
    return out


def _sanitize_countries_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["map_countries"] = []
    out["rca_heatmap"] = {"countries": [], "topics": [], "cells": []}
    out["coauthorship_graph"] = {"nodes": [], "links": []}
    out["top_countries"], out["top_countries_total"] = _preview_slice(data.get("top_countries", []))
    out["self_vs_external"], out["self_vs_external_total"] = _preview_slice(data.get("self_vs_external", []))
    out["coauthorship_pairs"], out["coauthorship_pairs_total"] = _preview_slice(data.get("coauthorship_pairs", []))
    return out


def _sanitize_cited_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["scatter"] = []
    out["items"], out["total_count"] = _preview_slice(data.get("items", []))
    return out


def _sanitize_flow_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["sankey"] = {"nodes": [], "links": []}
    out["inflow_fields_total"] = len(data.get("inflow_fields", []))
    out["inflow_fields"] = []
    out["outflow_fields"] = []
    out["inflow_annual"] = {"fields": [], "rows": []}
    out["diffusion_lag"] = []
    out["theory_timeline"] = []
    ssb = dict(data.get("social_sciences_breakdown") or {})
    if ssb:
        sliced_sf, total_sf = _preview_slice(ssb.get("subfields", []))
        ssb["subfields"] = sliced_sf
        ssb["subfields_total"] = ssb.get("subfields_total") or total_sf
        out["social_sciences_breakdown"] = ssb
    out["theories"], out["theories_total"] = _preview_slice(data.get("theories", []))
    return out


def _sanitize_north_south_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["topic_divergence"] = []
    pr = dict(data.get("parachute_research") or {})
    pr["annual"] = []
    out["parachute_research"] = pr
    out["oa_breakdown"] = []
    out["oa_apc_annual"] = []
    out["publisher_annual"] = []
    out["publisher_gatekeeping"], out["publisher_gatekeeping_total"] = _preview_slice(data.get("publisher_gatekeeping", []))
    out["regional_slices"], out["regional_slices_total"] = _preview_slice(data.get("regional_slices", []))
    return out


def _sanitize_methods_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["annual"] = []
    out["domain_method_matrix"] = {"domains": [], "methods": [], "cells": []}
    out["country_method_matrix"] = {"countries": [], "methods": [], "cells": []}
    out["group_comparison"] = []
    out["layer_comparison"] = []
    out["items"], out["items_total"] = _preview_slice(data.get("items", []))
    sliced_countries, _ = _preview_slice(data.get("country_methods", []))
    out["country_methods"] = sliced_countries
    out["country_methods_total"] = data.get("country_methods_total") or len(data.get("country_methods", []))
    return out


def _sanitize_publisher_economics_preview(data: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(data)
    out["vip_locked"] = True
    out["preview_limit"] = PREVIEW_TOP_LIMIT
    out["annual"] = []
    out["publishers"], out["publishers_total"] = _preview_slice(data.get("publishers", []))
    out["events"], out["events_total"] = _preview_slice(data.get("events", []), 5)
    out["financials"], out["financials_total"] = _preview_slice(data.get("financials", []), 5)
    flows = dict(data.get("capital_flows") or {})
    flows["enterprises"], flows["enterprises_total"] = _preview_slice(flows.get("enterprises", []), 5)
    flows["flows"], flows["flows_total"] = _preview_slice(flows.get("flows", []), 5)
    flows["by_year"] = []
    flows["amount_totals"] = []
    flows["graph"] = {"nodes": [], "links": [], "metric": "已完成资本或控制权对价事件数（不含授信额度，不是现金金额）"}
    out["capital_flows"] = flows
    return out


router = APIRouter(
    prefix="/api/frontier",
    tags=["frontier"],
)
admin_router = APIRouter(prefix="/api/admin/frontier", tags=["frontier-admin"])


def require_frontier_admin(request: Request) -> Dict[str, Any]:
    token = request.cookies.get("gji_admin_token")
    data = verify_signed_token(token)
    if not data or data.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="需要管理员登录后台（/admin）后操作",
        )
    return data


def _parse_types(value: str = "article,review") -> List[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def _safe_csv_value(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def _csv_response(rows: List[Dict[str, Any]], filename: str) -> Response:
    if not rows:
        return Response(content="\ufeffno_data\n", media_type="text/csv; charset=utf-8")
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _safe_csv_value(v) for k, v in row.items()})
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _bib_escape(text: str) -> str:
    s = (text or "").replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    s = s.replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
    return " ".join(s.split())


def _validate_slice(scope_mode: str, from_year: int, to_year: int, orientation: str = "", geography_scheme: str = "china_separate") -> None:
    if scope_mode not in SCOPE_MODES:
        raise HTTPException(status_code=400, detail="未知语料口径")
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能晚于结束年份")
    if orientation and orientation not in RESEARCH_ORIENTATIONS:
        raise HTTPException(status_code=400, detail="未知研究取向")
    if geography_scheme not in GEOGRAPHY_SCHEMES:
        raise HTTPException(status_code=400, detail="未知南北地理口径")


# ---------------------------------------------------------------------------
# Foreground Read-Only Analytics Endpoints
# ---------------------------------------------------------------------------

@router.get("/meta")
def frontier_meta(access: Dict[str, Any] = Depends(resolve_frontier_access)) -> Dict[str, Any]:
    data = dict(get_meta())
    data["vip_locked"] = not access["is_vip"]
    data["is_vip"] = bool(access["is_vip"])
    data["preview_limit"] = PREVIEW_TOP_LIMIT
    return data


@router.get("/overview")
def frontier_overview(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation)
    data = get_overview(scope_mode, from_year, to_year, _parse_types(types), orientation, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code)
    if not access["is_vip"]:
        return _sanitize_overview_preview(data)
    return {**data, "vip_locked": False}


@router.get("/journals")
def frontier_journals(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year)
    doc_types = _parse_types(types)
    items = get_journal_stats(scope_mode, from_year, to_year, doc_types, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code)
    if not access["is_vip"]:
        sliced, total = _preview_slice(items)
        return {
            "items": sliced,
            "citation_matrix": {"journals": [], "cells": [], "total_edges": 0},
            "total_count": total,
            "vip_locked": True,
            "preview_limit": PREVIEW_TOP_LIMIT,
        }
    cmat = get_journal_citation_matrix(scope_mode, from_year, to_year, doc_types, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code)
    return {"items": items, "citation_matrix": cmat, "total_count": len(items), "vip_locked": False}


@router.get("/topics")
def frontier_topics(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year)
    doc_types = _parse_types(types)
    items = get_topic_stats(scope_mode, from_year, to_year, doc_types, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code)
    if not access["is_vip"]:
        sliced, total = _preview_slice(items)
        return {
            "items": sliced,
            "evolution": {"years": [], "topics": [], "rows": []},
            "bursts": [],
            "total_count": total,
            "vip_locked": True,
            "preview_limit": PREVIEW_TOP_LIMIT,
        }
    evo = get_topic_evolution_and_bursts(scope_mode, from_year, to_year, doc_types, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm, exclude_latam, exclude_africa, method_code=method_code)
    return {
        "items": items,
        "evolution": evo["evolution"],
        "bursts": evo["bursts"],
        "total_count": len(items),
        "vip_locked": False,
    }


@router.get("/countries")
def frontier_countries(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    perspective: str = Query("producer", pattern="^(producer|subject)$"),
    counting: str = Query("full", pattern="^(full|fractional)$"),
    geography_scheme: str = Query("china_separate"),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation, geography_scheme)
    data = get_country_analytics(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=_parse_types(types),
        orientation=orientation,
        perspective=perspective,
        counting=counting,
        geography_scheme=geography_scheme,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        domain_code=domain_code,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        method_code=method_code,
    )
    if not access["is_vip"]:
        return _sanitize_countries_preview(data)
    return {**data, "vip_locked": False}


@router.get("/authors")
def frontier_authors(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    sort_by: str = Query("prolific", pattern="^(prolific|local_impact|bridging)$"),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year)
    doc_types = _parse_types(types)
    items = get_author_stats(
        scope_mode, from_year, to_year, doc_types, sort_by, exclude_publications, exclude_book_history, domain_code, limit, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, method_code=method_code
    )
    if not access["is_vip"]:
        sliced, total = _preview_slice(items)
        return {
            "items": sliced,
            "coauthorship_graph": {"nodes": [], "links": []},
            "total_count": total,
            "vip_locked": True,
            "preview_limit": PREVIEW_TOP_LIMIT,
        }
    graph = get_author_coauthorship_graph(
        scope_mode, from_year, to_year, doc_types, sort_by, exclude_publications, exclude_book_history, domain_code, top_authors=items, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, method_code=method_code
    )
    return {"items": items, "coauthorship_graph": graph, "total_count": len(items), "vip_locked": False}


@router.get("/authors/{author_id}", dependencies=[Depends(require_frontier_access)])
def frontier_author_detail(
    author_id: int,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year)
    res = get_author_detail(author_id, scope_mode, from_year, to_year, _parse_types(types))
    if not res:
        raise HTTPException(status_code=404, detail="未找到该作者")
    return res


@router.get("/highly-cited")
def frontier_highly_cited(
    metric: str = Query("lcs", pattern="^(lcs|gcs|recent|external_seminal|external_reach)$"),
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year)
    data = get_highly_cited(metric, scope_mode, from_year, to_year, _parse_types(types), exclude_publications, exclude_book_history, domain_code, limit, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, method_code=method_code)
    if not access["is_vip"]:
        return _sanitize_cited_preview(data)
    return {**data, "vip_locked": False}


@router.get("/knowledge-flow")
def frontier_knowledge_flow(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    social_mode: str = Query("refined", pattern="^(refined|refined_no_lis|macro)$"),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation)
    data = get_knowledge_flow(scope_mode, from_year, to_year, _parse_types(types), orientation, exclude_publications, exclude_book_history, domain_code, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, method_code=method_code, social_mode=social_mode)
    if not access["is_vip"]:
        return _sanitize_flow_preview(data)
    return {**data, "vip_locked": False}


@router.get("/north-south")
def frontier_north_south(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    geography_scheme: str = Query("china_separate"),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation, geography_scheme)
    data = get_north_south_comparison(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=_parse_types(types),
        orientation=orientation,
        geography_scheme=geography_scheme,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        domain_code=domain_code,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        method_code=method_code,
    )
    if not access["is_vip"]:
        return _sanitize_north_south_preview(data)
    return {**data, "vip_locked": False}


@router.get("/publisher-capital")
def publisher_capital(
    year: Optional[int] = Query(None, ge=1000, le=9999),
    from_year: Optional[int] = Query(None, ge=1000, le=9999),
    to_year: Optional[int] = Query(None, ge=1000, le=9999),
    country: str = "", theme: str = "",
    market: str = "", enterprise: str = "", sector: str = "", instrument: str = "",
    status: str = "", currency: str = "", query: str = Query("", max_length=160),
    consideration_type: Optional[Literal["cash", "stock", "mixed", "unknown"]] = Query(None),
    investment_type: Optional[Literal["majority", "minority", "unknown", "not_applicable"]] = Query(None),
    divestiture_type: Optional[Literal["equity", "asset", "unknown", "not_applicable"]] = Query(None),
    amount_status: Optional[Literal["disclosed", "undisclosed", "not_applicable"]] = Query(None),
    export: str = Query("", pattern="^(csv|xlsx)?$"),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
):
    from .. import economics

    if not access["is_vip"]:
        raise HTTPException(403, "当前仅可查看预览")
    if from_year and to_year and from_year > to_year:
        raise HTTPException(400, "起始年份不能晚于结束年份")
    result = capital_view(
        from_year=from_year, to_year=to_year, country=country, theme=theme,
        events=economics.ledger()["events"], year=year, market=market, enterprise=enterprise,
        sector=sector, instrument=instrument, status=status, currency=currency, query=query,
        consideration_type=consideration_type, investment_type=investment_type,
        divestiture_type=divestiture_type, amount_status=amount_status,
    )
    if not export:
        return result
    rows = [{
        "事件编号": f["event_id"], "日期": f["day"], "主体": f["enterprise"],
        "主体所在国家或地区": f["market"], "业务领域": f["sector"], "资本工具": f["flow_type"],
        "对价形式": f["consideration_label"], "投资类型": f["investment_label"], "剥离类型": f["divestiture_label"],
        "出资方": f["source"], "标的": f["target"], "接受方": f["destination"],
        "交易对手方": f["party"], "状态": f["status"], "计入资本或控制权流向": "是" if f["capital_transfer_completed"] else "否",
        "币种": f["currency"], "金额（百万原币）": f["amount"], "金额状态": f["amount_status_label"], "口径": f["basis"],
        "说明": f["detail"], "来源": f["source_name"], "披露链接": f["url"],
        "标的国家或地区": f["target_market"],
        "研究专题": "、".join(economics.CAPITAL_THEMES[t] for t in f["themes"]),
        "研究问题": f["question"],
        "补充披露": "\n".join(f"{step['when']} {step['note']} {step['url']}" for step in f["steps"]),
    } for f in result["flows"]]
    if not rows:
        raise HTTPException(404, "没有符合条件的资本事件")
    if export == "csv":
        return _csv_response(rows, "publisher-capital.csv")

    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "资本流向台账"
    sheet.append(list(rows[0]))
    for row in rows:
        sheet.append([_safe_csv_value(v) if isinstance(v, str) else v for v in row.values()])
    sheet.freeze_panes = "D2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, width in enumerate((32, 15, 32, 21, 20, 20, 18, 18, 18, 32, 38, 36, 34, 12, 20, 10, 23, 16, 16, 80, 36, 64, 20, 40, 55, 75), 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    output = io.BytesIO()
    notes = book.create_sheet("方法与边界")
    notes.column_dimensions["B"].width = 100
    notes.append(["样本", "本表仅包含当前筛选的交易。地区按企业主体或标的归类，未核实的标的地区留空。"])
    notes.append(["金额", "单位为百万原币。请按币种、资本工具、金额口径和对价形式分别汇总。缺失金额留空。"])
    notes.append(["流向", "计入已完成的外部资本或控制权对价事件，不要求全部为现金。授信协议和内部整合不计入。"])
    notes.append(["披露", "同一笔交易的其他披露仅作参考，不能重复累计。"])
    book.save(output)
    return Response(
        output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="publisher-capital.xlsx"'},
    )


@router.get("/publisher-economics")
def frontier_publisher_economics(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation)
    data = get_publisher_economics(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=_parse_types(types),
        orientation=orientation,
        domain_code=domain_code,
        method_code=method_code,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
    )
    if not access["is_vip"]:
        return _sanitize_publisher_economics_preview(data)
    return {**data, "vip_locked": False}


@router.get("/methods")
def frontier_methods(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    geography_scheme: str = Query("china_separate"),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    access: Dict[str, Any] = Depends(resolve_frontier_access),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation, geography_scheme)
    data = get_methods_analytics(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=_parse_types(types),
        orientation=orientation,
        geography_scheme=geography_scheme,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        domain_code=domain_code,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        method_code=method_code,
    )
    if not access["is_vip"]:
        return _sanitize_methods_preview(data)
    return {**data, "vip_locked": False}


class FrontierAiAskRequest(BaseModel):
    chart_id: str = Field("", max_length=64)
    view: str = Field("", max_length=32)
    question: str = Field("", max_length=400)
    target_chart: str = Field("", max_length=120)
    scope_mode: str = "filtered"
    from_year: int = Field(2016, ge=1980, le=2100)
    to_year: int = Field(2026, ge=1980, le=2100)
    types: str = "article,review"
    orientation: str = ""
    domain_code: str = ""
    method_code: str = ""
    perspective: str = "producer"
    counting: str = "full"
    geography_scheme: str = "china_separate"
    metric: str = "lcs"
    sort_by: str = "prolific"
    social_mode: str = "refined"
    exclude_publications: bool = False
    exclude_book_history: bool = False
    exclude_l3_comm: bool = False
    exclude_latam: bool = False
    exclude_africa: bool = False


@router.post("/ai-ask")
async def frontier_section_ai_ask(
    payload: FrontierAiAskRequest,
    request: Request,
    access: Dict[str, Any] = Depends(require_frontier_access),
) -> Dict[str, Any]:
    try:
        cid = resolve_chart_id(payload.chart_id, payload.view)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _validate_slice(payload.scope_mode, payload.from_year, payload.to_year, payload.orientation, payload.geography_scheme)
    if payload.perspective not in ("producer", "subject"):
        raise HTTPException(status_code=400, detail="未知国家视角")
    if payload.counting not in ("full", "fractional"):
        raise HTTPException(status_code=400, detail="未知计数口径")
    if payload.metric not in ("lcs", "gcs", "recent", "external_seminal", "external_reach"):
        raise HTTPException(status_code=400, detail="未知高被引口径")
    if payload.sort_by not in ("prolific", "local_impact", "bridging"):
        raise HTTPException(status_code=400, detail="未知作者排序口径")
    if payload.social_mode not in ("refined", "refined_no_lis", "macro"):
        raise HTTPException(status_code=400, detail="未知社科细化口径")
    doc_types = _parse_types(payload.types)
    cached_hit = check_ai_cache_hit(
        chart_id=cid,
        view=PRIMARY_CHARTS[cid]["view"],
        question=payload.question,
        scope_mode=payload.scope_mode,
        from_year=payload.from_year,
        to_year=payload.to_year,
        document_types=doc_types,
        orientation=payload.orientation,
        domain_code=payload.domain_code,
        method_code=payload.method_code,
        perspective=payload.perspective,
        counting=payload.counting,
        geography_scheme=payload.geography_scheme,
        metric=payload.metric,
        sort_by=payload.sort_by,
        social_mode=payload.social_mode,
        exclude_publications=payload.exclude_publications,
        exclude_book_history=payload.exclude_book_history,
        exclude_l3_comm=payload.exclude_l3_comm,
        exclude_latam=payload.exclude_latam,
        exclude_africa=payload.exclude_africa,
    )
    if cached_hit:
        return cached_hit
    _enforce_frontier_ai_quota(access, request)
    try:
        return await ask_frontier_section_ai(
            chart_id=cid,
            view=PRIMARY_CHARTS[cid]["view"],
            question=payload.question,
            target_chart=payload.target_chart,
            scope_mode=payload.scope_mode,
            from_year=payload.from_year,
            to_year=payload.to_year,
            document_types=doc_types,
            orientation=payload.orientation,
            domain_code=payload.domain_code,
            method_code=payload.method_code,
            perspective=payload.perspective,
            counting=payload.counting,
            geography_scheme=payload.geography_scheme,
            metric=payload.metric,
            sort_by=payload.sort_by,
            social_mode=payload.social_mode,
            exclude_publications=payload.exclude_publications,
            exclude_book_history=payload.exclude_book_history,
            exclude_l3_comm=payload.exclude_l3_comm,
            exclude_latam=payload.exclude_latam,
            exclude_africa=payload.exclude_africa,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/works", dependencies=[Depends(require_frontier_access)])
def frontier_works(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    country: str = Query(""),
    study_country: str = Query(""),
    source_id: str = Query(""),
    topic_code: str = Query(""),
    theory_code: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    author_id: Optional[int] = Query(None, ge=1),
    analytical_group: str = Query(""),
    geography_scheme: str = Query("china_separate"),
    m49_region: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    q: str = Query(""),
    publisher_name: str = Query("", max_length=200),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
) -> Dict[str, Any]:
    _validate_slice(scope_mode, from_year, to_year, orientation, geography_scheme)
    return list_works(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        document_types=_parse_types(types),
        orientation=orientation,
        country=country,
        study_country=study_country,
        source_id=source_id,
        topic_code=topic_code,
        theory_code=theory_code,
        domain_code=domain_code,
        method_code=method_code,
        author_id=author_id,
        analytical_group=analytical_group,
        geography_scheme=geography_scheme,
        m49_region=m49_region,
        exclude_publications=exclude_publications,
        exclude_book_history=exclude_book_history,
        exclude_l3_comm=exclude_l3_comm,
        exclude_latam=exclude_latam,
        exclude_africa=exclude_africa,
        q=q,
        publisher_name=publisher_name,
        page=page,
        per_page=per_page,
    )


@router.get("/works/{work_id}", dependencies=[Depends(require_frontier_access)])
def frontier_work_detail(work_id: int) -> Dict[str, Any]:
    result = get_work_detail(work_id)
    if not result:
        raise HTTPException(status_code=404, detail="未找到该出版学文献")
    return result


# ---------------------------------------------------------------------------
# Reproducible Exports (CSV / PRISMA / BibTeX)
# ---------------------------------------------------------------------------

@router.get("/export/works.csv", dependencies=[Depends(require_frontier_access)])
def export_works_csv(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    country: str = Query(""),
    study_country: str = Query(""),
    source_id: str = Query(""),
    topic_code: str = Query(""),
    theory_code: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    q: str = Query(""),
    limit: int = Query(10000, ge=1, le=25000),
) -> Response:
    _validate_slice(scope_mode, from_year, to_year, orientation)
    where, params = _filters(
        scope_mode, from_year, to_year, _parse_types(types), orientation, country, study_country, source_id,
        exclude_publications=exclude_publications, exclude_book_history=exclude_book_history, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, domain_code=domain_code, method_code=method_code,
    )
    if topic_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_topics t WHERE t.work_id = w.id AND t.topic_code = ?)"
        params.append(topic_code)
    if theory_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_theories th WHERE th.work_id = w.id AND th.theory_code = ?)"
        params.append(theory_code)
    if q:
        where += " AND (w.title LIKE ? OR w.abstract LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])

    with get_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT w.openalex_id, w.doi, w.title, w.publication_year, w.journal_name, j.layer AS journal_layer,
                   w.type, w.language, w.oa_status, w.apc_usd, w.cited_by_count AS gcs, w.local_citation_count AS lcs,
                   ({_EFFECTIVE_SCOPE_SQL}) AS effective_scope,
                   s.rule_suggested_scope, s.human_final_scope, s.practice_problem,
                   (SELECT GROUP_CONCAT(DISTINCT a.display_name)
                    FROM frontier_work_authors wa JOIN frontier_authors a ON a.id = wa.author_id
                    WHERE wa.work_id = w.id) AS authors,
                   (SELECT GROUP_CONCAT(DISTINCT NULLIF(wa.institution_country_code, ''))
                    FROM frontier_work_authors wa WHERE wa.work_id = w.id) AS author_countries,
                   (SELECT GROUP_CONCAT(DISTINCT sc.country_code)
                    FROM frontier_work_study_countries sc WHERE sc.work_id = w.id) AS study_countries,
                   (SELECT GROUP_CONCAT(DISTINCT d.domain_name)
                    FROM frontier_work_domains d WHERE d.work_id = w.id) AS domains,
                   (SELECT GROUP_CONCAT(DISTINCT m.method_name)
                    FROM frontier_work_methods m WHERE m.work_id = w.id) AS methods,
                   (SELECT GROUP_CONCAT(DISTINCT t.topic_name)
                    FROM frontier_work_topics t WHERE t.work_id = w.id) AS topics,
                   (SELECT GROUP_CONCAT(DISTINCT th.theory_name)
                    FROM frontier_work_theories th WHERE th.work_id = w.id) AS theories
            {_base_joins()}
            WHERE {where}
            ORDER BY w.publication_year DESC, w.cited_by_count DESC, w.id ASC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()
    return _csv_response([dict(r) for r in rows], f"frontier_works_{scope_mode}_{from_year}_{to_year}.csv")


@router.get("/export/prisma.csv", dependencies=[Depends(require_frontier_access)])
def export_prisma_csv() -> Response:
    with get_frontier_db() as conn:
        rows = compute_prisma_live(conn)
    flat = [
        {
            "stage_order": r["stage_order"],
            "stage_name": r["stage_name"],
            "input_count": r["input_count"],
            "excluded_count": r["excluded_count"],
            "output_count": r["output_count"],
            "exclusion_reasons": str(r["exclusion_reasons"]),
            "boundary_rules_version": BOUNDARY_RULES_VERSION,
        }
        for r in rows
    ]
    return _csv_response(flat, "frontier_prisma_audit.csv")


@router.get("/export/bibtex", dependencies=[Depends(require_frontier_access)])
def export_bibtex(
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    types: str = Query("article,review"),
    orientation: str = Query(""),
    country: str = Query(""),
    study_country: str = Query(""),
    source_id: str = Query(""),
    topic_code: str = Query(""),
    theory_code: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    exclude_publications: bool = Query(False),
    exclude_book_history: bool = Query(False),
    exclude_l3_comm: bool = Query(False),
    exclude_latam: bool = Query(False),
    exclude_africa: bool = Query(False),
    q: str = Query(""),
    sort: str = Query("recent", pattern="^(recent|citations)$"),
    limit: int = Query(10000, ge=1, le=25000),
) -> Response:
    _validate_slice(scope_mode, from_year, to_year, orientation)
    where, params = _filters(
        scope_mode, from_year, to_year, _parse_types(types), orientation, country, study_country, source_id,
        exclude_publications=exclude_publications, exclude_book_history=exclude_book_history, exclude_l3_comm=exclude_l3_comm, exclude_latam=exclude_latam, exclude_africa=exclude_africa, domain_code=domain_code, method_code=method_code,
    )
    if topic_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_topics t WHERE t.work_id = w.id AND t.topic_code = ?)"
        params.append(topic_code)
    if theory_code:
        where += " AND EXISTS (SELECT 1 FROM frontier_work_theories th WHERE th.work_id = w.id AND th.theory_code = ?)"
        params.append(theory_code)
    if q:
        where += " AND (w.title LIKE ? OR w.abstract LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])

    order_sql = (
        "ORDER BY w.cited_by_count DESC, w.publication_year DESC, w.id ASC"
        if sort == "citations"
        else "ORDER BY w.publication_year DESC, w.cited_by_count DESC, w.id ASC"
    )

    with get_frontier_db() as conn:
        rows = conn.execute(
            f"""
            SELECT w.id, w.openalex_id, w.doi, w.title, w.publication_year, w.journal_name,
                   (SELECT GROUP_CONCAT(a.display_name, ' and ')
                    FROM frontier_work_authors wa JOIN frontier_authors a ON a.id = wa.author_id
                    WHERE wa.work_id = w.id) AS authors
            {_base_joins()}
            WHERE {where}
            {order_sql}
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()

    entries: List[str] = []
    for row in rows:
        authors_raw = row["authors"] or "Unknown"
        first_surname = re.sub(r"[^A-Za-z0-9]", "", authors_raw.split(" and ")[0].split()[-1]) or "Ref"
        cite_key = f"{first_surname}{row['publication_year'] or ''}_{row['openalex_id']}"
        lines = [
            f"@article{{{cite_key},",
            f"  author = {{{_bib_escape(authors_raw)}}},",
            f"  title = {{{{{_bib_escape(row['title'] or '')}}}}},",
            f"  journal = {{{_bib_escape(row['journal_name'] or '')}}},",
            f"  year = {{{row['publication_year'] or ''}}},",
        ]
        if row["doi"]:
            lines.append(f"  doi = {{{row['doi']}}},")
        lines.append("}")
        entries.append("\n".join(lines))
    return Response(
        content="\n\n".join(entries),
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="frontier_{scope_mode}_{from_year}_{to_year}.bib"'},
    )


@router.get("/jstage/overview", dependencies=[Depends(require_frontier_access)])
def frontier_jstage_overview(
    from_year: int = Query(2016, ge=1950, le=2100),
    to_year: int = Query(2026, ge=1950, le=2100),
    group_code: str = Query(""),
    jstage_code: str = Query(""),
    pub_only: bool = Query(False),
    q: str = Query(""),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
) -> Dict[str, Any]:
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能大于结束年份")
    return get_jstage_overview(
        from_year=from_year,
        to_year=to_year,
        group_code=group_code,
        jstage_code=jstage_code,
        pub_only=pub_only,
        q=q,
        page=page,
        per_page=per_page,
    )


@router.get("/jstage/search", dependencies=[Depends(require_frontier_access)])
async def frontier_jstage_live_search(
    q: str = Query(""),
    cdjournal: str = Query(""),
    from_year: Optional[int] = Query(None, ge=1900, le=2100),
    to_year: Optional[int] = Query(None, ge=1900, le=2100),
    page: int = Query(1, ge=1, le=50),
    per_page: int = Query(20, ge=1, le=50),
) -> Dict[str, Any]:
    if from_year and to_year and from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能大于结束年份")
    try:
        return await search_jstage_live(
            q=q, cdjournal=cdjournal, from_year=from_year, to_year=to_year, page=page, per_page=per_page
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"J-STAGE 官方检索暂时不可用：{exc}")


@router.get("/jstage/export/works.csv", dependencies=[Depends(require_frontier_access)])
def frontier_jstage_export_csv(
    from_year: int = Query(2016, ge=1950, le=2100),
    to_year: int = Query(2026, ge=1950, le=2100),
    group_code: str = Query(""),
    jstage_code: str = Query(""),
    pub_only: bool = Query(False),
    q: str = Query(""),
) -> Response:
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能大于结束年份")
    return Response(
        content=build_jstage_csv(from_year, to_year, group_code, jstage_code, pub_only, q),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jstage_jp_{from_year}_{to_year}.csv"'},
    )


@router.get("/jstage/export/bibtex", dependencies=[Depends(require_frontier_access)])
def frontier_jstage_export_bibtex(
    from_year: int = Query(2016, ge=1950, le=2100),
    to_year: int = Query(2026, ge=1950, le=2100),
    group_code: str = Query(""),
    jstage_code: str = Query(""),
    pub_only: bool = Query(False),
    q: str = Query(""),
) -> Response:
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能大于结束年份")
    return Response(
        content=build_jstage_bibtex(from_year, to_year, group_code, jstage_code, pub_only, q),
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jstage_jp_{from_year}_{to_year}.bib"'},
    )


@admin_router.get("/jstage-status", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_jstage_status() -> Dict[str, Any]:
    ov = get_jstage_overview(from_year=1950, to_year=2026, page=1, per_page=1)
    return {"totals": ov["totals"], "journals": ov["journals"], "runtime": get_jstage_runtime_status()}


@admin_router.post("/sync-jstage", dependencies=[Depends(require_frontier_admin)])
async def frontier_admin_sync_jstage(
    background_tasks: BackgroundTasks,
    from_year: int = Query(2016, ge=1950, le=2100),
    to_year: int = Query(2026, ge=1950, le=2100),
    codes: str = Query(""),
) -> Dict[str, Any]:
    rt = get_jstage_runtime_status()
    if rt.get("running"):
        raise HTTPException(status_code=409, detail="J-STAGE 同步任务正在运行中，请勿重复启动")
    code_list = [x.strip() for x in codes.split(",") if x.strip()] or None
    background_tasks.add_task(sync_jstage_corpus, from_year, to_year, code_list)
    return {"status": "scheduled", "from_year": from_year, "to_year": to_year, "codes": code_list}


# ---------------------------------------------------------------------------
# Admin Control & Editorial Governance Endpoints
# ---------------------------------------------------------------------------

@admin_router.get("/sync-runtime", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_sync_runtime() -> Dict[str, Any]:
    """Lightweight in-memory polling endpoint (zero SQL queries)."""
    return {
        "runtime": get_sync_runtime_status(),
        "jstage_runtime": get_jstage_runtime_status(),
    }


@admin_router.get("/status", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_status() -> Dict[str, Any]:
    data = get_meta()
    with get_frontier_db() as conn:
        checkpoints = conn.execute("SELECT * FROM frontier_sync_checkpoints ORDER BY last_run_at DESC, id DESC LIMIT 50").fetchall()
    data["checkpoints"] = [dict(r) for r in checkpoints]
    data["boundary_rules_version"] = BOUNDARY_RULES_VERSION
    data["runtime"] = get_sync_runtime_status()
    return data


@admin_router.post("/sync", dependencies=[Depends(require_frontier_admin)])
async def frontier_admin_sync(
    background_tasks: BackgroundTasks,
    source_ids: str = Query(""),
    max_per_source: int = Query(50000, ge=50, le=100000),
    from_year: int = Query(2000, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    resume: bool = Query(True),
    enrich_external: bool = Query(True),
) -> Dict[str, Any]:
    rt = get_sync_runtime_status()
    if rt.get("running"):
        raise HTTPException(status_code=409, detail="出版学前沿同步任务正在运行中，请勿重复启动")
    ids = [x.strip() for x in source_ids.split(",") if x.strip()] or None
    background_tasks.add_task(sync_frontier, ids, max_per_source, from_year, to_year, resume, enrich_external)
    return {
        "status": "scheduled",
        "source_ids": ids,
        "max_per_source": max_per_source,
        "from_year": from_year,
        "to_year": to_year,
        "resume": resume,
        "enrich_external": enrich_external,
    }


@admin_router.post("/enrich-external", dependencies=[Depends(require_frontier_admin)])
async def frontier_admin_enrich_external(
    background_tasks: BackgroundTasks,
    min_cocite: int = Query(2, ge=1, le=20),
    max_works: int = Query(10000, ge=50, le=25000),
) -> Dict[str, Any]:
    async def _run() -> None:
        await enrich_external_references(min_cocite=min_cocite, max_works=max_works)
        await sample_knowledge_outflow(sample_size=400)

    background_tasks.add_task(_run)
    return {"status": "scheduled", "min_cocite": min_cocite, "max_works": max_works}


@admin_router.post("/reclassify", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_reclassify() -> Dict[str, Any]:
    return reclassify_all_works()


@admin_router.get("/journals", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_journals() -> Dict[str, Any]:
    return get_meta()


@admin_router.patch("/journals/{journal_id}", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_update_journal(journal_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    enabled = payload.get("enabled")
    if enabled not in (0, 1, True, False):
        raise HTTPException(status_code=400, detail="enabled 必须为 0 或 1")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with get_frontier_db() as conn:
        cur = conn.execute(
            "UPDATE frontier_journals SET enabled = ?, updated_at = ? WHERE id = ?",
            (int(bool(enabled)), now, journal_id),
        )
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="未找到该期刊")
    clear_analysis_cache()
    return {"ok": True}


@admin_router.get("/borderline", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_borderline(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
) -> Dict[str, Any]:
    with get_frontier_db() as conn:
        total = conn.execute(
            """
            SELECT COUNT(*) FROM frontier_scope_classifications s
            JOIN frontier_works w ON w.id = s.work_id
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            WHERE (j.id IS NULL OR j.enabled = 1)
              AND COALESCE(NULLIF(s.human_final_scope, ''), s.rule_suggested_scope) = 'borderline'
            """
        ).fetchone()[0]
        rows = conn.execute(
            """
            SELECT w.id, w.openalex_id, w.title, w.publication_year, w.journal_name,
                   s.rule_a_hits_json, s.rule_b_hits_json, s.rule_c_hits_json,
                   s.practice_problem, s.confidence, s.human_final_scope
            FROM frontier_scope_classifications s
            JOIN frontier_works w ON w.id = s.work_id
            LEFT JOIN frontier_journals j ON j.id = w.journal_id
            WHERE (j.id IS NULL OR j.enabled = 1)
              AND COALESCE(NULLIF(s.human_final_scope, ''), s.rule_suggested_scope) = 'borderline'
            ORDER BY w.publication_year DESC LIMIT ? OFFSET ?
            """,
            (per_page, (page - 1) * per_page),
        ).fetchall()
    return {"total": total, "page": page, "per_page": per_page, "items": [dict(r) for r in rows]}


class ScopeOverride(BaseModel):
    scope: str = Field(..., pattern="^(core_publishing|adjacent_theory_method|policy_industry|exclude)$")
    reason: str = Field("", max_length=2000)


@admin_router.post("/works/{work_id}/scope", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_override_scope(work_id: int, payload: ScopeOverride, request: Request) -> Dict[str, Any]:
    admin = require_frontier_admin(request)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with get_frontier_db() as conn:
        row = conn.execute(
            "SELECT rule_suggested_scope FROM frontier_scope_classifications WHERE work_id = ?", (work_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="该文献尚未进行边界编码")
        conn.execute(
            """
            UPDATE frontier_scope_classifications
            SET human_final_scope = ?, scope_class = ?, human_override_reason = ?,
                human_reviewed_by = ?, human_reviewed_at = ?, review_status = 'confirmed', updated_at = ?
            WHERE work_id = ?
            """,
            (payload.scope, payload.scope, payload.reason, str(admin.get("email") or "admin"), now, now, work_id),
        )
        conn.execute(
            """
            INSERT INTO frontier_screening_events
                (work_id, from_stage, to_stage, decision, reason, decider_type, decider_id, created_at)
            VALUES (?, ?, ?, ?, ?, 'human', ?, ?)
            """,
            (work_id, row[0], payload.scope, payload.scope, payload.reason, str(admin.get("email") or "admin"), now),
        )
    clear_analysis_cache()
    persist_prisma()
    return {"ok": True, "work_id": work_id, "scope": payload.scope}


@admin_router.get("/prisma", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_prisma() -> Dict[str, Any]:
    # Side-effect-free live PRISMA computation (no junk snapshot inserts on GET!)
    with get_frontier_db() as conn:
        items = compute_prisma_live(conn)
    return {"items": items}


@admin_router.get("/backups", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_backups() -> Dict[str, Any]:
    return {"backups": list_frontier_backups()}


@admin_router.post("/backups/run", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_run_backup() -> Dict[str, Any]:
    return create_frontier_backup(keep_count=14)


@admin_router.get("/backups/{filename}", dependencies=[Depends(require_frontier_admin)])
def frontier_admin_download_backup(filename: str) -> FileResponse:
    if Path(filename).name != filename or not filename.startswith("frontier_") or not filename.endswith(".db.gz"):
        raise HTTPException(status_code=400, detail="非法备份文件名")
    path = FRONTIER_BACKUP_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="备份不存在")
    return FileResponse(path, filename=filename, media_type="application/gzip")
