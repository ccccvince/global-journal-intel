"""FastAPI routers (foreground open read-only + admin import/sync/journal management) for CN Frontier Workspace."""

from __future__ import annotations

import asyncio
import csv
import io
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..frontier.routes import _enforce_frontier_rate_limit, require_frontier_admin
from .analytics import (
    get_cn_authors,
    get_cn_compare_intl,
    get_cn_cross_citations,
    get_cn_funds_and_cited,
    get_cn_journals_and_topics,
    get_cn_meta,
    get_cn_overview,
    get_cn_positioning,
    get_cn_quality_matrix,
    get_cn_regions_and_insts,
    get_cn_tier_coauth,
    list_cn_works,
)
from .config import CN_LAYERS, CN_SCOPE_MODES
from .db import get_cn_frontier_db
from .importer import build_excel_template_bytes, import_cn_records, normalize_journal_name, reclassify_all_cn_works, resolve_cn_citation_links
from .kg import get_cn_kg_ego, suggest_cn_kg_entities
from .kg_views import get_cn_kg_hotspots, get_cn_kg_inst_universe, get_cn_kg_institutions, get_cn_kg_methods, get_cn_kg_publishing
from .sync import get_cn_sync_status, sync_cn_frontier

cn_router = APIRouter(prefix="/api/cn-frontier", tags=["cn-frontier"])
cn_admin_router = APIRouter(prefix="/api/admin/cn-frontier", tags=["cn-frontier-admin"], dependencies=[Depends(require_frontier_admin)])

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _validate_cn_slice(scope_mode: str, from_year: int, to_year: int) -> None:
    if scope_mode not in CN_SCOPE_MODES:
        raise HTTPException(status_code=400, detail="未知国内语料口径")
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能晚于结束年份")


# ---------------------------------------------------------------------------
# Foreground Open Read-Only Endpoints
# ---------------------------------------------------------------------------

@cn_router.get("/meta")
def cn_frontier_meta(request: Request) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    meta = get_cn_meta()
    st = get_cn_sync_status()
    meta["sync_status"] = {
        "running": bool(st.get("running")),
        "phase": st.get("phase") or "idle",
        "journals_done": int(st.get("journals_done") or 0),
        "journals_total": int(st.get("journals_total") or 0),
    }
    return meta


@cn_router.get("/overview")
def cn_frontier_overview(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    article_type: str = Query(""),
    research_object: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_overview(
        scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        domain_code, method_code, fund_level, article_type, research_object, data_mode, index_tier,
    )


@cn_router.get("/positioning")
def cn_frontier_positioning(
    request: Request,
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能晚于结束年份")
    return get_cn_positioning(from_year=from_year, to_year=to_year, exclude_general=exclude_general, data_mode=data_mode)


@cn_router.get("/quality-matrix")
def cn_frontier_quality_matrix(
    request: Request,
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    if from_year > to_year:
        raise HTTPException(status_code=400, detail="起始年份不能晚于结束年份")
    return get_cn_quality_matrix(from_year=from_year, to_year=to_year, data_mode=data_mode)


@cn_router.get("/journals-topics")
def cn_frontier_journals_topics(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_journals_and_topics(scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm, domain_code, method_code, fund_level, data_mode, index_tier)


@cn_router.get("/regions-insts")
def cn_frontier_regions_insts(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    inst_type: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_regions_and_insts(scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm, domain_code, method_code, fund_level, inst_type, data_mode, index_tier)


@cn_router.get("/authors")
def cn_frontier_authors(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    sort_by: str = Query("works", pattern="^(works|citations|downloads)$"),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_authors(scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm, domain_code, method_code, fund_level, sort_by, data_mode, index_tier)


@cn_router.get("/tier-coauth")
def cn_frontier_tier_coauth(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    compare_mode: str = Query("exclusive", pattern="^(exclusive|inclusive)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_tier_coauth(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        domain_code=domain_code, method_code=method_code, fund_level=fund_level,
        data_mode=data_mode, compare_mode=compare_mode,
    )


@cn_router.get("/funds-cited")
def cn_frontier_funds_cited(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    metric: str = Query("citations", pattern="^(citations|downloads|recent)$"),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_funds_and_cited(scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm, domain_code, method_code, fund_level, metric, data_mode, index_tier)


@cn_router.get("/compare-intl")
def cn_frontier_compare_intl(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_compare_intl(
        scope_mode, from_year, to_year, exclude_general, exclude_lis, exclude_comm,
        domain_code, method_code, fund_level, data_mode, index_tier,
    )


@cn_router.get("/citations")
def cn_frontier_citations(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_cross_citations(
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        exclude_general=exclude_general,
        exclude_lis=exclude_lis,
        exclude_comm=exclude_comm,
        domain_code=domain_code,
        article_type=article_type,
        fund_level=fund_level,
        data_mode=data_mode,
        index_tier=index_tier,
    )


@cn_router.get("/kg/ego")
def cn_frontier_kg_ego(
    request: Request,
    entity_type: str = Query("concept", pattern="^(concept|theory|method|author|institution|journal)$"),
    entity_value: str = Query("AIGC", max_length=120),
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    max_per_dim: int = Query(6, ge=4, le=12),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_ego(
        entity_type=entity_type,
        entity_value=entity_value,
        scope_mode=scope_mode,
        from_year=from_year,
        to_year=to_year,
        exclude_general=exclude_general,
        exclude_lis=exclude_lis,
        exclude_comm=exclude_comm,
        data_mode=data_mode,
        index_tier=index_tier,
        max_per_dim=max_per_dim,
    )


@cn_router.get("/kg/suggest")
def cn_frontier_kg_suggest(
    request: Request,
    q: str = Query("", max_length=80),
    entity_type: str = Query("", pattern="^(|concept|theory|method|author|institution|journal)$"),
    limit: int = Query(16, ge=4, le=30),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    return suggest_cn_kg_entities(q=q, entity_type=entity_type, limit=limit)


@cn_router.get("/kg/hotspots")
def cn_frontier_kg_hotspots(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    recent_years: int = Query(2, ge=1, le=5),
    max_nodes: int = Query(24, ge=12, le=34),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_hotspots(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        recent_years=recent_years, max_nodes=max_nodes,
    )


@cn_router.get("/kg/institutions")
def cn_frontier_kg_institutions(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    inst_type: str = Query(""),
    sub_mode: str = Query("topic", pattern="^(topic|collab)$"),
    max_insts: int = Query(50, ge=10, le=160),
    offset: int = Query(0, ge=0, le=5000),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_institutions(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        inst_type=inst_type, sub_mode=sub_mode, max_insts=max_insts, offset=offset,
    )


@cn_router.get("/kg/institutions/universe")
def cn_frontier_kg_inst_universe(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    inst_type: str = Query("university"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_inst_universe(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        inst_type=inst_type,
    )


@cn_router.get("/kg/institutions/export.csv")
def export_cn_kg_inst_universe_csv(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    inst_type: str = Query("university"),
) -> Response:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    data = get_cn_kg_inst_universe(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        inst_type=inst_type,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["排名", "机构/高校名称", "省份", "机构类型", "论文数", "近两年发文", "合作机构数", "主攻议题", "梯队分档", "归并变体数"])
    for it in data["items"]:
        writer.writerow([
            it["rank"], it["name"], it["province"], it["inst_type_label"],
            it["works"], it["recent_works"], it["collab_peers"], it["top_topic_name"],
            it["tier_bucket"], it["variants"],
        ])
    label = "universities" if inst_type == "university" else "institutions"
    return Response(
        content=("\ufeff" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cn_publishing_{label}_{from_year}_{to_year}.csv"'},
    )


@cn_router.get("/kg/publishing")
def cn_frontier_kg_publishing(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    sub_mode: str = Query("flow", pattern="^(flow|similarity)$"),
    max_journals: int = Query(20, ge=10, le=30),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_publishing(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        sub_mode=sub_mode, max_journals=max_journals,
    )


@cn_router.get("/kg/methods")
def cn_frontier_kg_methods(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    domain_code: str = Query(""),
    article_type: str = Query(""),
    fund_level: str = Query(""),
    sub_mode: str = Query("theory_topic", pattern="^(theory_topic|journal)$"),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return get_cn_kg_methods(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        data_mode=data_mode, index_tier=index_tier, domain_code=domain_code,
        article_type=article_type, fund_level=fund_level,
        sub_mode=sub_mode,
    )


@cn_router.get("/works")
def cn_frontier_works(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    layer: str = Query(""),
    journal_group: str = Query(""),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    pub_relevance: str = Query(""),
    article_type: str = Query(""),
    research_object: str = Query(""),
    research_orientation: str = Query(""),
    discipline_code: str = Query(""),
    theory_code: str = Query(""),
    domain_code: str = Query(""),
    topic_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    province: str = Query(""),
    inst_type: str = Query(""),
    journal_id: Optional[int] = Query(None, ge=1),
    institution: str = Query(""),
    author_name: str = Query(""),
    keyword: str = Query(""),
    q: str = Query(""),
    q_mode: str = Query("or", pattern="^(or|and)$"),
    exact_year: Optional[int] = Query(None, ge=1980, le=2100),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
    sort_by: str = Query("year_desc", pattern="^(year_desc|citations|downloads)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
) -> Dict[str, Any]:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    return list_cn_works(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year, layer=layer,
        journal_group=journal_group, index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        pub_relevance=pub_relevance, article_type=article_type, research_object=research_object,
        research_orientation=research_orientation, discipline_code=discipline_code, theory_code=theory_code,
        domain_code=domain_code, topic_code=topic_code, method_code=method_code,
        fund_level=fund_level, province=province, inst_type=inst_type,
        journal_id=journal_id, institution=institution, author_name=author_name,
        keyword=keyword, q=q, q_mode=q_mode, exact_year=exact_year, data_mode=data_mode,
        sort_by=sort_by, page=page, per_page=per_page,
    )


@cn_router.get("/export/works.csv")
def export_cn_works_csv(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    layer: str = Query(""),
    journal_group: str = Query(""),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    pub_relevance: str = Query(""),
    article_type: str = Query(""),
    research_object: str = Query(""),
    discipline_code: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    journal_id: Optional[int] = Query(None, ge=1),
    q: str = Query(""),
    q_mode: str = Query("or", pattern="^(or|and)$"),
    exact_year: Optional[int] = Query(None, ge=1980, le=2100),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
) -> Response:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    data = list_cn_works(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year, layer=layer,
        journal_group=journal_group, index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        pub_relevance=pub_relevance, article_type=article_type, research_object=research_object,
        discipline_code=discipline_code, domain_code=domain_code, method_code=method_code,
        fund_level=fund_level, journal_id=journal_id, q=q, q_mode=q_mode, exact_year=exact_year,
        data_mode=data_mode, page=1, per_page=55000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["题名", "期刊", "渠道层级", "评价层级", "数据层级", "论文相关性", "文章类型", "研究对象", "多学科归属", "年份", "期号", "页码", "栏目", "作者", "第一机构", "省份", "关键词", "基金级别", "被引", "下载", "DOI"])
    for w in data["items"]:
        writer.writerow([
            w["title"], w["journal_name"], w["layer_code"], w.get("index_tier_label", ""), "目录补采" if w.get("data_tier") == "toc_catalog" else "完整题录",
            w["relevance_label"], w["article_type_label"], w["object_label"], "; ".join(w["discipline_labels"]),
            w["pub_year"], w.get("issue", ""), w.get("pages", ""), w.get("column_name", ""),
            "; ".join(w["authors"]), w["first_institution"], w["province"],
            "; ".join(w["keywords"]), w["fund_label"], w["citations"], w["downloads"], w["doi"],
        ])
    return Response(
        content=("\ufeff" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cn_publishing_frontier_{from_year}_{to_year}.csv"'},
    )


@cn_router.get("/export/bibtex")
def export_cn_works_bibtex(
    request: Request,
    scope_mode: str = Query("filtered"),
    from_year: int = Query(2016, ge=1980, le=2100),
    to_year: int = Query(2026, ge=1980, le=2100),
    layer: str = Query(""),
    journal_group: str = Query(""),
    index_tier: str = Query("", pattern="^(|cssci|pkucore|pkucore_only|general)$"),
    exclude_general: bool = Query(False),
    exclude_lis: bool = Query(False),
    exclude_comm: bool = Query(False),
    pub_relevance: str = Query(""),
    article_type: str = Query(""),
    research_object: str = Query(""),
    discipline_code: str = Query(""),
    domain_code: str = Query(""),
    method_code: str = Query(""),
    fund_level: str = Query(""),
    journal_id: Optional[int] = Query(None, ge=1),
    q: str = Query(""),
    q_mode: str = Query("or", pattern="^(or|and)$"),
    exact_year: Optional[int] = Query(None, ge=1980, le=2100),
    data_mode: str = Query("all", pattern="^(all|full_meta|toc_catalog)$"),
) -> Response:
    _enforce_frontier_rate_limit(request)
    _validate_cn_slice(scope_mode, from_year, to_year)
    data = list_cn_works(
        scope_mode=scope_mode, from_year=from_year, to_year=to_year, layer=layer,
        journal_group=journal_group, index_tier=index_tier,
        exclude_general=exclude_general, exclude_lis=exclude_lis, exclude_comm=exclude_comm,
        pub_relevance=pub_relevance, article_type=article_type, research_object=research_object,
        discipline_code=discipline_code, domain_code=domain_code, method_code=method_code,
        fund_level=fund_level, journal_id=journal_id, q=q, q_mode=q_mode, exact_year=exact_year,
        data_mode=data_mode, page=1, per_page=55000,
    )
    entries = []
    for w in data["items"]:
        authors = " and ".join(w["authors"]) if w["authors"] else "Unknown"
        kws = ", ".join(w["keywords"])
        entries.append(
            f"@article{{cn_pub_{w['id']},\n"
            f"  title = {{{w['title']}}},\n"
            f"  author = {{{authors}}},\n"
            f"  journal = {{{w['journal_name']}}},\n"
            f"  year = {{{w['pub_year']}}},\n"
            + (f"  number = {{{w['issue']}}},\n" if w.get("issue") else "")
            + (f"  pages = {{{w['pages']}}},\n" if w.get("pages") else "")
            + (f"  keywords = {{{kws}}},\n" if kws else "")
            + (f"  doi = {{{w['doi']}}},\n" if w["doi"] else "")
            + "}"
        )
    return Response(
        content="\n\n".join(entries).encode("utf-8"),
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cn_publishing_frontier_{from_year}_{to_year}.bib"'},
    )


# ---------------------------------------------------------------------------
# Admin Import, Sync, Batch & 4-Layer Journal Management Endpoints
# ---------------------------------------------------------------------------

class CnJournalCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    issn: str = Field("", max_length=32)
    layer: str = Field("cn_l2_general")
    core_tier: str = Field("普刊", max_length=40)
    publisher: str = Field("", max_length=120)
    note: str = Field("", max_length=300)


class CnJournalUpdate(BaseModel):
    layer: Optional[str] = None
    core_tier: Optional[str] = Field(None, max_length=40)
    enabled: Optional[int] = Field(None, ge=0, le=1)
    note: Optional[str] = Field(None, max_length=300)


@cn_admin_router.get("/template.xlsx")
def admin_cn_template() -> Response:
    return Response(
        content=build_excel_template_bytes(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="cn_publishing_import_template.xlsx"'},
    )


@cn_admin_router.post("/import")
async def admin_cn_import(
    files: List[UploadFile] = File(...),
    default_layer: str = Form(""),
    note: str = Form(""),
) -> Dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="请至少选择一个导出文件")
    if default_layer and default_layer not in CN_LAYERS:
        raise HTTPException(status_code=400, detail="未知默认层级")
    results = []
    tot_parsed = tot_ins = tot_upd = tot_skip = 0
    for f in files:
        raw = await f.read()
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail=f"文件 {f.filename} 超过 50MB 限制")
        res = import_cn_records(f.filename or "upload.txt", raw, default_layer=default_layer, note=note)
        results.append(res)
        tot_parsed += res["total_parsed"]
        tot_ins += res["inserted"]
        tot_upd += res["updated"]
        tot_skip += res["skipped"]
    return {
        "files": len(results),
        "total_parsed": tot_parsed,
        "inserted": tot_ins,
        "updated": tot_upd,
        "skipped": tot_skip,
        "results": results,
    }


@cn_admin_router.get("/batches")
def admin_cn_batches() -> Dict[str, Any]:
    with get_cn_frontier_db() as conn:
        rows = conn.execute("SELECT * FROM cn_import_batches ORDER BY id DESC LIMIT 50").fetchall()
    return {"items": [dict(r) for r in rows]}


@cn_admin_router.delete("/batches/{batch_id}")
def admin_cn_delete_batch(batch_id: int) -> Dict[str, Any]:
    with get_cn_frontier_db() as conn:
        deleted_works = conn.execute("DELETE FROM cn_works WHERE import_batch_id = ?", (batch_id,)).rowcount
        deleted_batch = conn.execute("DELETE FROM cn_import_batches WHERE id = ?", (batch_id,)).rowcount
        conn.execute("DELETE FROM cn_analysis_cache")
    if not deleted_batch:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    return {"deleted_batch": batch_id, "deleted_works": deleted_works}


@cn_admin_router.get("/journals")
def admin_cn_journals(layer: str = Query("")) -> Dict[str, Any]:
    with get_cn_frontier_db() as conn:
        sql = """
            SELECT j.*,
                   (SELECT COUNT(*) FROM cn_works w WHERE w.journal_id = j.id) AS works_count
            FROM cn_journals j
        """
        params: List[Any] = []
        if layer:
            sql += " WHERE j.layer = ?"
            params.append(layer)
        sql += " ORDER BY j.layer, j.enabled DESC, works_count DESC, j.name"
        rows = conn.execute(sql, params).fetchall()
    return {"items": [dict(r) for r in rows]}


@cn_admin_router.post("/journals")
def admin_cn_add_journal(payload: CnJournalCreate) -> Dict[str, Any]:
    if payload.layer not in CN_LAYERS:
        raise HTTPException(status_code=400, detail="无效层级，请选择 CN-L1～CN-L4")
    name = normalize_journal_name(payload.name)
    if not name:
        raise HTTPException(status_code=400, detail="期刊名不能为空")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with get_cn_frontier_db() as conn:
        conn.execute(
            """
            INSERT INTO cn_journals (name, issn, layer, core_tier, publisher, enabled, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                issn = excluded.issn,
                layer = excluded.layer,
                core_tier = excluded.core_tier,
                publisher = excluded.publisher,
                note = excluded.note,
                enabled = 1,
                updated_at = excluded.updated_at
            """,
            (name, payload.issn.strip(), payload.layer, payload.core_tier.strip(), payload.publisher.strip(), payload.note.strip(), now, now),
        )
        row = conn.execute("SELECT * FROM cn_journals WHERE name = ?", (name,)).fetchone()
        conn.execute("DELETE FROM cn_analysis_cache")
    return {"item": dict(row)}


@cn_admin_router.patch("/journals/{journal_id}")
def admin_cn_update_journal(journal_id: int, payload: CnJournalUpdate) -> Dict[str, Any]:
    updates = []
    params: List[Any] = []
    if payload.layer is not None:
        if payload.layer not in CN_LAYERS:
            raise HTTPException(status_code=400, detail="无效层级")
        updates.append("layer = ?")
        params.append(payload.layer)
    if payload.core_tier is not None:
        updates.append("core_tier = ?")
        params.append(payload.core_tier.strip())
    if payload.enabled is not None:
        updates.append("enabled = ?")
        params.append(int(payload.enabled))
    if payload.note is not None:
        updates.append("note = ?")
        params.append(payload.note.strip())
    if not updates:
        raise HTTPException(status_code=400, detail="无修改字段")
    from datetime import datetime, timezone
    updates.append("updated_at = ?")
    params.append(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    params.append(journal_id)
    with get_cn_frontier_db() as conn:
        cur = conn.execute(f"UPDATE cn_journals SET {', '.join(updates)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="期刊不存在")
        row = conn.execute("SELECT * FROM cn_journals WHERE id = ?", (journal_id,)).fetchone()
        conn.execute("DELETE FROM cn_analysis_cache")
    return {"item": dict(row)}


@cn_admin_router.post("/reclassify")
def admin_cn_reclassify() -> Dict[str, Any]:
    return reclassify_all_cn_works()


@cn_admin_router.post("/resolve-citations")
def admin_cn_resolve_citations() -> Dict[str, Any]:
    res = resolve_cn_citation_links()
    with get_cn_frontier_db() as conn:
        conn.execute("DELETE FROM cn_analysis_cache")
    return res


@cn_admin_router.post("/sync")
async def admin_cn_start_sync(
    mode: str = Query("all", pattern="^(all|openalex|oa_official)$"),
    from_year: int = Query(2016, ge=2000, le=2100),
    to_year: int = Query(2026, ge=2000, le=2100),
    oa_from_year: int = Query(2020, ge=2000, le=2100),
    max_openalex_per_source: int = Query(600, ge=50, le=5000),
) -> Dict[str, Any]:
    st = get_cn_sync_status()
    if st.get("running"):
        return {"started": False, "already_running": True, "status": st}
    asyncio.create_task(
        sync_cn_frontier(
            mode=mode,
            from_year=from_year,
            to_year=to_year,
            oa_from_year=oa_from_year,
            max_openalex_per_source=max_openalex_per_source,
        )
    )
    return {"started": True, "status": get_cn_sync_status()}


@cn_admin_router.get("/sync-status")
def admin_cn_sync_status() -> Dict[str, Any]:
    return get_cn_sync_status()
