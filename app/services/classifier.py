import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

CATEGORY_RULES: List[Tuple[str, List[str], str]] = [
    (
        "RESEARCH_EVAL",
        [
            "research assessment", "research evaluation", "coara", "dora", "scival",
            "scopus", "web of science", "incites", "dimensions", "altmetric", "cris",
            "pure", "symplectic", "impact factor", "bibliometric", "societal impact",
            "strategy evaluation protocol", "recognition and rewards", "narrative cv",
            "leiden manifesto", "cwts", "qrih", "university press",
            "科研评价", "学术评价", "影响因子", "计量", "社会相关性", "认可与奖励", "叙事简历",
        ],
        "科研评价与工具",
    ),
    (
        "OA",
        [
            "open access", "transformative agreement", "read and publish", "apc",
            "article processing charge", "book processing charge", "bpc", "open access book",
            "open monograph", "monograph", "oapen", "subscribe to open", "s2o", "flip it open",
            "plan s", "coalition s", "diamond oa", "open science", "preprint", "taverne",
            "开放获取", "开放科学", "转换协议", "专著", "图书处理费", "钻石oa", "开放图书",
        ],
        "OA与开放科学",
    ),
    (
        "AI",
        [
            "artificial intelligence", "generative ai", "genai", "llm", "ai licensing",
            "ai training", "scopus ai", "lexis+ ai", "copilot", "chatgpt", "openai",
            "anthropic", "copyright", "人工智能", "大模型", "语料授权", "生成式",
        ],
        "AI与版权治理",
    ),
    (
        "INTEGRITY",
        [
            "retraction", "paper mill", "research integrity", "peer review",
            "fraud", "plagiarism", "image manipulation", "integrity hub", "hindawi",
            "撤稿", "论文工厂", "学术诚信", "同行评审", "造假",
        ],
        "学术诚信与治理",
    ),
    (
        "MA_REORG",
        [
            "acquisition", "acquire", "merger", "divest", "divestiture", "buyout",
            "restructuring", "spin-off", "sale of", "partnership", "reorganization",
            "并购", "收购", "剥离", "重组", "出售",
        ],
        "并购与板块重组",
    ),
    (
        "FINANCIAL",
        [
            "annual report", "revenue", "operating profit", "earnings", "fiscal",
            "margin", "organic growth", "full-year results", "half-year", "dividend",
            "财报", "年报", "营收", "利润", "业绩",
        ],
        "财报与业绩",
    ),
]


def detect_topics(text: str) -> List[str]:
    lower = text.lower()
    matched = []
    for code, keywords, _ in CATEGORY_RULES:
        if any(kw in lower for kw in keywords):
            matched.append(code)
    return matched


def classify_text(
    title: str,
    body: str,
    publishers: List[Dict[str, Any]],
    fallback_publisher_id: str = "",
) -> Tuple[str, str, List[str]]:
    combined = f"{title} {body}".lower()

    # 1. Publisher match
    matched_pub = fallback_publisher_id
    best_hits = 0
    for pub in publishers:
        kws = [k.strip().lower() for k in (pub.get("keywords") or "").split(",") if k.strip()]
        kws.append((pub.get("name") or "").lower())
        hits = sum(1 for kw in kws if kw and kw in combined)
        if hits > best_hits:
            best_hits = hits
            matched_pub = pub["id"]

    if not matched_pub:
        matched_pub = "relx"

    # 2. Category match
    topics = detect_topics(combined)
    primary_category = topics[0] if topics else "FINANCIAL"

    # 3. Auto tags
    tags: List[str] = []
    for code, keywords, label in CATEGORY_RULES:
        if code in topics:
            tags.append(label)
            for kw in keywords:
                if kw in combined and len(tags) < 6:
                    tags.append(kw)
                    break

    # Deduplicate while preserving order
    dedup_tags = list(dict.fromkeys(tags))[:6]
    return matched_pub, primary_category, dedup_tags


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


async def summarize_with_llm(title: str, content: str) -> Optional[Dict[str, Any]]:
    """Optional OpenAI-compatible LLM enhancer (DeepSeek / Gemini OpenAI-compat / OpenAI)."""
    from .ai_analyst import get_llm_config

    cfg = get_llm_config()
    api_key = cfg["api_key"]
    if not api_key:
        return None

    base_url = cfg["base_url"]
    model = cfg["model"]

    prompt = (
        "你是国际出版业与科研评价治理研究助理。请将下面英文/中文行业资讯提炼为严格 JSON："
        '{"title_zh":"简洁中文标题","summary_zh":"2-3句客观中文研究摘要，点明涉及的出版商、业务板块与战略意义","tags":["标签1","标签2","标签3"]}。\n'
        f"原标题：{title}\n内容：{content[:1800]}"
    )

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            raw_text = resp.json()["choices"][0]["message"]["content"]
            match = re.search(r"\{.*\}", raw_text, re.S)
            if match:
                return json.loads(match.group(0))
    except Exception:
        return None
    return None
