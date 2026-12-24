import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

CATEGORY_RULES: List[Tuple[str, List[str], str]] = [
    (
        "SHORT_DRAMA",
        [
            "微短剧", "短剧", "ai漫剧", "漫剧", "ai短剧", "红果短剧", "番茄小说",
            "短剧出海", "竖屏剧", "网文改编", "书剧联动", "ip转化", "ip衍生",
            "flareflow", "flareflash", "idrama", "泡漫", "果果剧场", "视听长江",
            "micro-drama", "microdrama", "short drama", "reelshort", "dramabox",
        ],
        "短剧与IP转化",
    ),
    (
        "WEB_FICTION",
        [
            "网络文学", "网文", "网文出海", "免费阅读", "付费阅读", "起点中文网", "起点读书",
            "番茄小说", "晋江文学城", "七猫中文网", "七猫免费小说", "咪咕阅读", "得间",
            "17k", "磨铁文学", "webnovel", "轻小说", "网络作家", "数字阅读",
        ],
        "网文与数字阅读",
    ),
    (
        "GAMING",
        [
            "游戏版号", "国产网络游戏", "单机游戏", "3a游戏", "独立游戏", "手游", "游戏出海",
            "智明星通", "方块游戏", "cubejoy", "凤凰游戏", "黑神话", "游戏科学",
            "腾讯游戏", "网易游戏", "米哈游", "原神", "逆水寒", "燕云十六声", "设定集", "云游戏",
            "列王的纷争", "slg",
        ],
        "游戏与版号/IP",
    ),
    (
        "RESEARCH_EVAL",
        [
            "research assessment", "research evaluation", "coara", "dora", "scival",
            "scopus", "web of science", "incites", "dimensions", "altmetric", "cris",
            "pure", "symplectic", "impact factor", "bibliometric", "societal impact",
            "strategy evaluation protocol", "recognition and rewards", "narrative cv",
            "leiden manifesto", "cwts", "qrih", "university press",
            "科研评价", "学术评价", "影响因子", "计量", "社会相关性", "认可与奖励", "叙事简历",
            "学术期刊", "科技期刊", "世界一流科技期刊", "核心期刊", "知网",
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
            "aigc", "数字出版", "数字编辑", "出版融合", "ai检出", "ai时代", "ai赋能", "版权", "知识服务",
        ],
        "AI与版权治理",
    ),
    (
        "INTEGRITY",
        [
            "retraction", "paper mill", "research integrity", "peer review",
            "fraud", "plagiarism", "image manipulation", "integrity hub", "hindawi",
            "撤稿", "论文工厂", "学术诚信", "同行评审", "造假", "专项治理", "年度核验",
        ],
        "学术诚信与治理",
    ),
    (
        "MA_REORG",
        [
            "acquisition", "acquire", "merger", "divest", "divestiture", "buyout",
            "restructuring", "spin-off", "sale of", "partnership", "reorganization",
            "并购", "收购", "剥离", "重组", "出售", "战略合作", "跨界融合", "十五五", "规划",
        ],
        "并购与板块重组",
    ),
    (
        "FINANCIAL",
        [
            "annual report", "revenue", "operating profit", "earnings", "fiscal",
            "margin", "organic growth", "full-year results", "half-year", "dividend",
            "财报", "年报", "营收", "利润", "业绩", "图书零售", "图书市场", "开卷",
            "内容电商", "实体书店", "上市", "涨停", "股价", "q1", "q2", "q3",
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


GENERIC_NON_ENTITY_KEYWORDS = {
    "微短剧", "短剧", "ai漫剧", "ai短剧", "海外短剧", "文旅微短剧", "情感微短剧",
    "横店微短剧", "轻资产短剧", "微短剧剧本", "红果短剧", "番茄小说", "芒果tv",
    "数字出版", "数字图书", "教育出版", "民营出版", "日本出版", "开放获取",
    "科研评价", "中文核心", "知识服务", "语料资产化", "经典名著", "经典图书",
    "畅销书ip", "期刊ip", "短视频带书", "学术文库", "马栏山", "人文社科专著",
    "人文社科开放获取", "拉美期刊", "钻石oa", "日本学会期刊",
    "monograph", "bpc", "humanities", "diamond oa", "latin america", "brazil",
    "mexico", "edtech", "education publishing", "spanish publishing",
    "pure", "dimensions", "connect", "nature",
}


def _kw_in_text(kw: str, text: str) -> bool:
    if not kw or kw in GENERIC_NON_ENTITY_KEYWORDS:
        return False
    # For short ASCII tokens (<= 4 chars like oup, cup, bmc, jcr, fce, jst, dk, prh, vue, kkr), require word boundaries
    if kw.isascii() and len(kw) <= 4:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text))
    return kw in text


def classify_text(
    title: str,
    body: str,
    publishers: List[Dict[str, Any]],
    fallback_publisher_id: str = "",
) -> Tuple[str, str, List[str]]:
    combined = f"{title} {body}".lower()

    # 1. Publisher match (prefer specific publishers over umbrella industry bucket)
    matched_pub = ""
    best_hits = 0
    for pub in publishers:
        if pub["id"] == "china_pub_industry":
            continue
        kws = [k.strip().lower() for k in (pub.get("keywords") or "").split(",") if k.strip()]
        name_en = (pub.get("name") or "").strip().lower()
        name_zh = (pub.get("name_zh") or "").strip().lower()
        # Strip parenthetical notes from name_zh like "中南出版传媒（含博集天卷）" -> "中南出版传媒"
        name_zh_clean = re.sub(r"[（(].*?[）)]", "", name_zh).strip()
        for candidate in (name_en, name_zh, name_zh_clean):
            if candidate and len(candidate) >= 2:
                kws.append(candidate)
        uniq_kws = set(kws)
        hits = sum(1 for kw in uniq_kws if _kw_in_text(kw, combined))
        if hits > best_hits:
            best_hits = hits
            matched_pub = pub["id"]

    if not matched_pub:
        matched_pub = fallback_publisher_id or ("china_pub_industry" if re.search(r"[\u4e00-\u9fff]", combined) else "relx")

    # 2. Category match
    topics = detect_topics(combined)
    primary_category = topics[0] if topics else "OTHER"
    # An incidental mention of a platform should not hide an explicit acquisition headline.
    if re.search(r"收购|并购|股权转让|\b(?:acquir(?:es|ed|ing)|acquisitions?|merger|buyout)\b", title, re.I):
        primary_category = "MA_REORG"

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
