import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List
import httpx

from ..database import get_db
from .ai_analyst import get_llm_config

METHOD_PATTERNS = [
    ("mixed methods", "混合研究方法（Mixed Methods）"),
    ("content analysis", "内容分析法（Content Analysis）"),
    ("bibliometric", "文献计量分析（Bibliometric Analysis）"),
    ("scientometric", "科学计量分析（Scientometric Analysis）"),
    ("systematic review", "系统文献综述（Systematic Review）"),
    ("scoping review", "范围综述（Scoping Review）"),
    ("meta-analysis", "元分析（Meta-analysis）"),
    ("case study", "案例研究法（Case Study）"),
    ("case studies", "多案例比较研究（Case Studies）"),
    ("interview", "深度访谈法（Interviews）"),
    ("survey", "问卷调查法（Survey）"),
    ("questionnaire", "问卷调查法（Questionnaire）"),
    ("regression", "回归分析（Regression Analysis）"),
    ("text mining", "文本挖掘（Text Mining）"),
    ("natural language processing", "自然语言处理（NLP）"),
    ("machine learning", "机器学习（Machine Learning）"),
    ("ethnograph", "民族志研究（Ethnography）"),
    ("discourse analysis", "话语分析（Discourse Analysis）"),
    ("policy analysis", "政策文本分析（Policy Analysis）"),
    ("comparative analysis", "比较分析法（Comparative Analysis）"),
    ("qualitative", "质性研究（Qualitative Study）"),
    ("quantitative", "定量实证研究（Quantitative Study）"),
    ("longitudinal", "纵向追踪研究（Longitudinal Study）"),
    ("experiment", "实验研究法（Experimental Study）"),
]


async def free_translate_zh(text: str) -> str:
    """Zero-cost EN->ZH translator with fast fallback (MyMemory + Google Translate)."""
    text = (text or "").strip()
    if not text:
        return ""
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    if zh_chars > len(text) * 0.35:
        return text

    # 1. Try MyMemory public API (fast & accessible from both China and overseas; 450-char chunks)
    try:
        chunks = [text[i : i + 450] for i in range(0, min(len(text), 1800), 450)]
        parts: List[str] = []
        async with httpx.AsyncClient(timeout=8.0) as client:
            for chunk in chunks:
                resp = await client.get(
                    "https://api.mymemory.translated.net/get",
                    params={"q": chunk, "langpair": "en|zh-CN"},
                )
                resp.raise_for_status()
                translated = ((resp.json().get("responseData") or {}).get("translatedText") or "").strip()
                if translated and "MYMEMORY WARNING" not in translated.upper():
                    parts.append(translated)
        if parts:
            return "".join(parts).strip()
    except Exception:
        pass

    # 2. Fallback: Google Translate public endpoint (ideal when deployed on GCP US VM)
    try:
        chunks = [text[i : i + 1200] for i in range(0, min(len(text), 3600), 1200)]
        translated_parts: List[str] = []
        async with httpx.AsyncClient(timeout=5.0) as client:
            for chunk in chunks:
                resp = await client.get(
                    "https://translate.googleapis.com/translate_a/single",
                    params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": chunk},
                )
                resp.raise_for_status()
                data = resp.json()
                part = "".join(seg[0] for seg in data[0] if seg and seg[0])
                translated_parts.append(part)
        return "".join(translated_parts).strip()
    except Exception:
        return ""


def _split_sentences(text: str) -> List[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?。！？])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 12]


async def _rule_based_extract(title: str, abstract: str, title_zh: str, abstract_zh: str) -> Dict[str, str]:
    combined_en = f"{title} {abstract}".lower()
    detected_methods = []
    for kw, label in METHOD_PATTERNS:
        if kw in combined_en and label not in detected_methods:
            detected_methods.append(label)

    # Extract method sentence from abstract if present
    sents_en = _split_sentences(abstract)
    method_sents = [
        s for s in sents_en
        if any(k in s.lower() for k in ["method", "using ", "based on", "we analyze", "we examine", "data from", "sample of", "survey", "interview", "dataset", "corpus"])
    ]
    method_detail_zh = ""
    if method_sents:
        method_detail_zh = await free_translate_zh(method_sents[0])

    if detected_methods:
        methodology = "；".join(detected_methods[:3])
        if method_detail_zh:
            methodology += f"。（原文方法句：{method_detail_zh}）"
    elif method_detail_zh:
        methodology = method_detail_zh
    else:
        methodology = "摘要未明确披露具体实证方法（偏理论评述、政策分析或观点论述，建议点击原文链接核实）。"

    # Topic
    research_topic = title_zh or title

    # Main content
    if abstract_zh:
        zh_sents = _split_sentences(abstract_zh)
        if len(zh_sents) >= 2:
            main_content = " ".join(zh_sents[:3])
        else:
            main_content = abstract_zh
    elif abstract:
        main_content = abstract[:360]
    else:
        main_content = f"本文围绕「{research_topic}」展开探讨（OpenAlex 未提供该文完整摘要，可点击标题直达原文）。"

    return {
        "research_topic": research_topic,
        "main_content": main_content,
        "methodology": methodology,
    }


async def analyze_and_translate(
    item_key: str,
    title: str,
    abstract: str = "",
    journal_name: str = "",
    force: bool = False,
) -> Dict[str, Any]:
    if not force and item_key:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM analysis_cache WHERE item_key = ?", (item_key,)).fetchone()
            if row and (row["title_zh"] or row["research_topic"]):
                return dict(row)

    cfg = get_llm_config()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    result: Dict[str, str] = {}
    engine_mode = "free_rule"

    # 1. Try LLM if API key is configured
    if cfg["api_key"]:
        prompt = (
            "你是学术出版与科研评价领域资深学者。请阅读下面论文/资讯的标题与摘要，输出严格 JSON（不要 markdown 代码块）：\n"
            '{"title_zh":"准确流畅的学术中文标题",'
            '"abstract_zh":"完整忠实的中文摘要翻译（若无摘要则留空）",'
            '"research_topic":"一句话精准概括研究主题与核心议题",'
            '"main_content":"2-3句概括研究主要内容、核心论证与主要发现",'
            '"methodology":"提炼研究方法、数据/语料来源与分析手段（若未披露请明确说明）"}\n\n'
            f"来源期刊/媒体：{journal_name}\n标题：{title}\n摘要：{abstract[:2400]}"
        )
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{cfg['base_url']}/chat/completions",
                    headers={"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"},
                    json={
                        "model": cfg["model"],
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                )
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"]
                m = re.search(r"\{.*\}", raw, re.S)
                if m:
                    parsed = json.loads(m.group(0))
                    result = {
                        "title_zh": str(parsed.get("title_zh") or ""),
                        "abstract_zh": str(parsed.get("abstract_zh") or ""),
                        "research_topic": str(parsed.get("research_topic") or ""),
                        "main_content": str(parsed.get("main_content") or ""),
                        "methodology": str(parsed.get("methodology") or ""),
                    }
                    engine_mode = f"llm:{cfg['model']}"
        except Exception:
            result = {}

    # 2. Zero-cost fallback (free translation + academic rule extractor)
    if not result:
        title_zh = await free_translate_zh(title) or title
        abstract_zh = await free_translate_zh(abstract) if abstract else ""
        extracted = await _rule_based_extract(title, abstract, title_zh, abstract_zh)
        result = {
            "title_zh": title_zh,
            "abstract_zh": abstract_zh,
            "research_topic": extracted["research_topic"],
            "main_content": extracted["main_content"],
            "methodology": extracted["methodology"],
        }
        engine_mode = "free_translate_rule"

    record = {
        "item_key": item_key or title[:64],
        **result,
        "engine_mode": engine_mode,
        "updated_at": now,
    }

    if item_key:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO analysis_cache
                (item_key, title_zh, abstract_zh, research_topic, main_content, methodology, engine_mode, updated_at)
                VALUES (:item_key, :title_zh, :abstract_zh, :research_topic, :main_content, :methodology, :engine_mode, :updated_at)
                ON CONFLICT(item_key) DO UPDATE SET
                  title_zh = excluded.title_zh,
                  abstract_zh = excluded.abstract_zh,
                  research_topic = excluded.research_topic,
                  main_content = excluded.main_content,
                  methodology = excluded.methodology,
                  engine_mode = excluded.engine_mode,
                  updated_at = excluded.updated_at
                """,
                record,
            )

    return record
