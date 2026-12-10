from datetime import datetime
import json
from typing import Any, Dict, List, Optional
import httpx

from ..database import get_db
from .ai_analyst import get_llm_config
from .openalex_client import search_papers
from .safe_http import UnsafeURLError, safe_post_json, validate_public_url

STYLE_INSTRUCTIONS = {
    "thematic": (
        "请撰写一篇结构严谨的**主题式学术文献综述**，包含以下模块：\n"
        "1. **研究背景与议题演进**（梳理所选文献的整体研究脉络）；\n"
        "2. **核心主题与主要争论**（按主题归类综合对比，而非逐篇罗列流水账，关键论点必须用 `(第一作者, 年份)` 格式标注所引文献）；\n"
        "3. **研究方法与实证路径对比**（概括这些文献采用的主要研究方法、数据来源及局限）；\n"
        "4. **现有研究空白与后续切入点**（提炼 2–3 个明确的 Research Gaps）；\n"
        "5. **规范参考文献列表**（仅列出本次实际提供的真实文献，保留作者、年份、标题、期刊与 DOI）。"
    ),
    "methodology": (
        "请聚焦**研究方法论与实证设计对比**，包含：\n"
        "1. **方法谱系总览**（质性、定量、混合方法或计量模型分布）；\n"
        "2. **Markdown 方法对照表**（列：文献(作者,年份) | 研究问题 | 研究方法与数据 | 核心发现）；\n"
        "3. **方法优势与局限评述**（指出当前实证研究的方法论瓶颈与改进建议）；\n"
        "4. **参考文献列表**（严格基于提供文献）。"
    ),
    "gaps": (
        "请提炼**研究空白（Research Gaps）与潜在选题方向**，可直接用于学术论文引言或讨论部分：\n"
        "1. **已有共识概览**（简述既有文献已确立的核心结论，带 `(作者, 年份)` 引用）；\n"
        "2. **三至四个核心研究空白**（从理论视角、实证样本、制度/利益相关者维度逐条剖析）；\n"
        "3. **可落地的研究问题（RQs）建议**；\n"
        "4. **参考文献列表**（严格基于提供文献）。"
    ),
}


def _first_author(authors_str: str) -> str:
    if not authors_str:
        return "Anonymous"
    first = authors_str.split(",")[0].strip()
    parts = first.split()
    return parts[-1] if parts else first


def _format_ref(idx: int, p: Dict[str, Any]) -> str:
    authors = p.get("authors") or "Unknown Author"
    year = p.get("publication_year") or (p.get("publication_date") or "")[:4] or "n.d."
    title = p.get("title") or "Untitled"
    journal = p.get("journal_name") or ""
    doi = p.get("doi") or p.get("oa_url") or ""
    parts = [f"[{idx}] {authors} ({year}). {title}."]
    if journal:
        parts.append(f"*{journal}*.")
    if doi:
        parts.append(doi)
    return " ".join(parts)


def _local_structured_review(topic: str, style: str, papers: List[Dict[str, Any]]) -> str:
    years = sorted({str(p.get("publication_year") or "") for p in papers if p.get("publication_year")})
    year_span = f"{years[0]}–{years[-1]}" if len(years) >= 2 else (years[0] if years else "近年")
    journals = list(dict.fromkeys(p.get("journal_name") for p in papers if p.get("journal_name")))

    lines = [
        f"# 文献综述初稿：{topic}",
        "",
        f"> 生成模式：**本地结构化文献汇编（免费兜底模式）** | 覆盖文献：**{len(papers)} 篇**（{year_span}） | 涉及期刊：{', '.join(journals[:6]) or '多元学术出版源'}",
        "> 提示：当前未检测到可用的大模型 API Key。你可以在上方选择「使用本站 API」（在管理后台配置）或选择「使用自定义 API」填入 DeepSeek / Gemini / OpenAI 密钥，即可生成深度学术综述正文。",
        "",
        "## 一、 所选文献核心脉络清单",
        "",
        "| 编号 | 引用标识 | 发表年份 | 来源期刊 | 被引 | 文献标题 |",
        "| :---: | :--- | :---: | :--- | :---: | :--- |",
    ]
    for i, p in enumerate(papers, start=1):
        cite = f"{_first_author(p.get('authors', ''))}, {p.get('publication_year') or '-'}"
        lines.append(
            f"| [{i}] | ({cite}) | {p.get('publication_year') or '-'} | {p.get('journal_name') or '-'} | {p.get('cited_by_count') or 0} | {p.get('title')} |"
        )

    lines.extend(["", "## 二、 逐篇要点摘编（供综述写作整合）", ""])
    for i, p in enumerate(papers, start=1):
        cite = f"{_first_author(p.get('authors', ''))}, {p.get('publication_year') or '-'}"
        abs_text = (p.get("abstract") or "").strip()
        snippet = (abs_text[:320] + "...") if len(abs_text) > 320 else (abs_text or "（该条 OpenAlex 元数据未附摘要，建议点击文末 DOI 链接核实全文）")
        lines.append(f"### [{i}] {p.get('title')} ({cite})")
        lines.append(f"- **期刊与出版商**：{p.get('journal_name') or '-'} / {p.get('publisher_name') or '-'} | **OA 状态**：{p.get('oa_status') or ('OA' if p.get('is_oa') else '订阅')}")
        lines.append(f"- **摘要核心**：{snippet}")
        lines.append("")

    lines.extend(["## 三、 参考文献列表（基于真实元数据）", ""])
    for i, p in enumerate(papers, start=1):
        lines.append(_format_ref(i, p))

    return "\n".join(lines)


async def generate_literature_review(
    topic: str,
    style: str = "thematic",
    paper_ids: Optional[List[str]] = None,
    auto_fetch_query: str = "",
    api_mode: str = "default",  # default | custom
    custom_base_url: str = "",
    custom_model: str = "",
    custom_api_key: str = "",
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    papers: List[Dict[str, Any]] = []

    # 1. Load selected saved papers strictly scoped to the logged-in user
    if user_id is not None:
        with get_db() as conn:
            if paper_ids:
                placeholders = ",".join("?" for _ in paper_ids)
                papers = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT * FROM saved_papers WHERE user_id = ? AND id IN ({placeholders}) ORDER BY publication_year DESC, cited_by_count DESC",
                        [user_id, *paper_ids],
                    ).fetchall()
                ]
            elif not auto_fetch_query.strip():
                papers = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM saved_papers WHERE user_id = ? ORDER BY publication_year DESC, cited_by_count DESC LIMIT 20",
                        (user_id,),
                    ).fetchall()
                ]

    # 2. If user provided a topic query (or has 0 saved papers), fetch real papers live from OpenAlex
    if not papers:
        query = auto_fetch_query.strip() or topic.strip()
        fetched = await search_papers(q=query, year_from=2021, sort="relevance_score:desc", per_page=10)
        papers = fetched.get("results", [])
        if not papers and any("\u4e00" <= ch <= "\u9fff" for ch in query):
            fetched_en = await search_papers(
                q=query, year_from=2021, sort="relevance_score:desc", per_page=10, translate_to_en=True
            )
            papers = fetched_en.get("results", [])

    if not papers:
        return {
            "mode": "empty",
            "model": "无可用文献",
            "paper_count": 0,
            "review_markdown": "当前收藏夹暂无已收藏论文，且未检索到相关文献。请先在「前沿论文检索」中收藏几篇目标论文，或输入英文/中文关键词自动检索。",
            "papers_used": [],
        }

    # Resolve API configuration: site default (/admin) vs user custom BYOK
    if api_mode == "custom" and custom_api_key.strip():
        api_key = custom_api_key.strip()
        base_url = (custom_base_url.strip() or "https://api.deepseek.com/v1").rstrip("/")
        validate_public_url(f"{base_url}/chat/completions", allow_http=False, allowed_ports={443})
        model = custom_model.strip() or "deepseek-chat"
        source_label = f"自定义 API ({model})"
    else:
        cfg = get_llm_config()
        api_key = cfg["api_key"]
        base_url = cfg["base_url"]
        model = cfg["model"]
        source_label = f"本站 API ({model})"

    papers_used = [
        {
            "id": p.get("id"),
            "title": p.get("title"),
            "authors": p.get("authors"),
            "year": p.get("publication_year"),
            "journal": p.get("journal_name"),
            "doi": p.get("doi") or p.get("oa_url") or "",
        }
        for p in papers[:18]
    ]

    if not api_key:
        return {
            "mode": "local_fallback",
            "model": "本地结构化汇编",
            "paper_count": len(papers_used),
            "review_markdown": _local_structured_review(topic, style, papers[:18]),
            "papers_used": papers_used,
        }

    # Build strictly grounded corpus context
    corpus_lines = []
    for idx, p in enumerate(papers[:18], start=1):
        cite_key = f"{_first_author(p.get('authors', ''))}, {p.get('publication_year') or 'n.d.'}"
        abs_clean = (p.get("abstract") or "无摘要").replace("\n", " ")[:900]
        corpus_lines.append(
            f"[{idx}] ({cite_key}) | 标题: {p.get('title')} | 作者: {p.get('authors')} | 期刊: {p.get('journal_name')} | "
            f"年份: {p.get('publication_year')} | 被引: {p.get('cited_by_count')} | DOI: {p.get('doi') or p.get('oa_url') or ''}\n"
            f"摘要: {abs_clean}"
        )

    style_guide = STYLE_INSTRUCTIONS.get(style, STYLE_INSTRUCTIONS["thematic"])
    system_prompt = (
        "你是一位严谨的学术出版与人文社科领域教授。请严格基于用户提供的真实学术文献元数据与摘要撰写中文文献综述。\n"
        "铁律：绝对禁止编造未在文献清单中出现的论文、作者、年份或数据；所有行文引用必须对应清单中的真实文献，文末参考文献必须保留真实标题与 DOI。"
    )
    user_prompt = (
        f"综述主题：{topic}\n\n"
        f"写作要求：\n{style_guide}\n\n"
        f"以下是本次提供的 {len(corpus_lines)} 篇真实文献清单：\n\n"
        + "\n\n".join(corpus_lines)
    )

    try:
        status_code, _, body = await safe_post_json(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json_body={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
            },
            timeout=90.0,
        )
        if status_code >= 400:
            raise httpx.HTTPStatusError(f"LLM HTTP {status_code}", request=None, response=None)
        md = json.loads(body.decode("utf-8", errors="ignore"))["choices"][0]["message"]["content"]
        return {
            "mode": "llm",
            "model": source_label,
            "paper_count": len(papers_used),
            "review_markdown": md,
            "papers_used": papers_used,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    except UnsafeURLError:
        raise
    except Exception as exc:
        return {
            "mode": "error_fallback",
            "model": f"API 调用异常，已回退本地汇编 ({type(exc).__name__})",
            "paper_count": len(papers_used),
            "review_markdown": f"> **API 请求报错**：`{exc}`\n\n" + _local_structured_review(topic, style, papers[:18]),
            "papers_used": papers_used,
        }
