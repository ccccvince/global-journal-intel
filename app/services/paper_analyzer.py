import json
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple
import httpx

from ..database import get_db
from .ai_analyst import get_llm_config
from .safe_http import UnsafeURLError, safe_post_json

INDEX_TRANSLATE_BASE = "https://index-translate.bilibili.com/v1"
INDEX_TRANSLATE_DEFAULT_MODEL = "Index-Translate-35B-A3B"
INDEX_TRANSLATE_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Index-Translate-Client/1.0",
}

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


def get_translate_config() -> Dict[str, str]:
    """Read admin-configured site translation engine settings from SQLite."""
    keys = (
        "translate_provider",
        "translate_index_model",
        "translate_base_url",
        "translate_model",
        "translate_api_key",
        "translate_deepl_key",
        "translate_deepl_endpoint",
    )
    vals: Dict[str, str] = {}
    with get_db() as conn:
        for k in keys:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (k,)).fetchone()
            vals[k] = (row["value"] or "").strip() if row else ""
    return {
        "provider": vals["translate_provider"] or "builtin",  # builtin | index_translate | site_llm | custom_llm | deepl
        "index_model": vals["translate_index_model"] or INDEX_TRANSLATE_DEFAULT_MODEL,
        "base_url": (vals["translate_base_url"] or "https://api.deepseek.com/v1").rstrip("/"),
        "model": vals["translate_model"] or "deepseek-chat",
        "api_key": vals["translate_api_key"],
        "deepl_key": vals["translate_deepl_key"],
        "deepl_endpoint": vals["translate_deepl_endpoint"] or "https://api-free.deepl.com/v2/translate",
    }


def get_public_translate_status() -> Dict[str, Any]:
    """Return non-sensitive public description of site's default translation engine."""
    tcfg = get_translate_config()
    provider = tcfg["provider"]
    if provider == "index_translate":
        mdl = tcfg["index_model"] or INDEX_TRANSLATE_DEFAULT_MODEL
        short_mdl = mdl.replace("Index-Translate-", "").replace("-A3B", "")
        return {"provider": "index_translate", "label": f"本站 Index-Translate {short_mdl}", "api_configured": True}
    if provider == "deepl" and tcfg["deepl_key"]:
        return {"provider": "deepl", "label": "本站 DeepL 翻译", "api_configured": True}
    if provider == "custom_llm" and tcfg["api_key"]:
        return {"provider": "custom_llm", "label": f"本站模型 ({tcfg['model']})", "api_configured": True}
    if provider == "site_llm":
        lcfg = get_llm_config()
        if lcfg["api_key"]:
            return {"provider": "site_llm", "label": f"本站模型 ({lcfg['model']})", "api_configured": True}
    return {"provider": "builtin", "label": "本站免费翻译", "api_configured": False}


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

    # 2. Fallback: Google Translate public endpoint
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


async def _deepl_translate_zh(text: str, auth_key: str, endpoint: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    ep = (endpoint or "https://api-free.deepl.com/v2/translate").strip()
    status_code, _, body = await safe_post_json(
        ep,
        headers={
            "Authorization": f"DeepL-Auth-Key {auth_key.strip()}",
            "Content-Type": "application/json",
        },
        json_body={"text": [text[:3800]], "target_lang": "ZH"},
        timeout=18.0,
    )
    if status_code >= 400:
        raise httpx.HTTPStatusError(f"DeepL HTTP {status_code}", request=None, response=None)
    items = (json.loads(body.decode("utf-8", errors="ignore")) or {}).get("translations") or []
    return (items[0].get("text") or "").strip() if items else ""


async def _llm_translate_text(text: str, base_url: str, model: str, api_key: str, context: str = "") -> str:
    text = (text or "").strip()
    if not text:
        return ""
    prompt = (
        "你是学术出版与人文社科专业翻译专家。请将下面学术期刊/文献文本准确、凝练地翻译为规范学术中文，"
        "仅输出中文译文正文，不要添加多余解释或引号。\n"
        + (f"上下文说明：{context}\n" if context else "")
        + f"原文：\n{text[:3000]}"
    )
    status_code, _, body = await safe_post_json(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"},
        json_body={
            "model": model.strip(),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        },
        timeout=25.0,
    )
    if status_code >= 400:
        raise httpx.HTTPStatusError(f"LLM HTTP {status_code}", request=None, response=None)
    data = json.loads(body.decode("utf-8", errors="ignore"))
    return (data["choices"][0]["message"]["content"] or "").strip()


def _strip_think(text: str) -> str:
    text = (text or "").strip()
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    return text.strip().removeprefix("<think>").strip()


async def _index_translate_zh(text: str, model: str = INDEX_TRANSLATE_DEFAULT_MODEL, context: str = "") -> str:
    """Call Bilibili's official free Index-Translate OpenAI-compatible API."""
    text = (text or "").strip()
    if not text:
        return ""
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    if zh_chars > len(text) * 0.45:
        return text

    prompt = (
        "请将以下学术出版与科研文献文本翻译成规范、流畅的简体中文，直接输出翻译结果，不要进行任何解释。\n"
        + (f"语境：{context}\n" if context else "")
        + f"\n{text[:3200]}"
    )
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            f"{INDEX_TRANSLATE_BASE}/chat/completions",
            headers=INDEX_TRANSLATE_HEADERS,
            json={
                "model": model or INDEX_TRANSLATE_DEFAULT_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return _strip_think(content)


async def _index_translate_pair(title: str, abstract: str, model: str = INDEX_TRANSLATE_DEFAULT_MODEL) -> Tuple[str, str]:
    """Translate paper title + abstract in one fast JSON-preserving call via Index-Translate."""
    if not abstract.strip():
        t_zh = await _index_translate_zh(title, model=model, context="学术论文标题")
        return (t_zh or title, "")

    payload_obj = {"title": title[:600], "abstract": abstract[:2600]}
    prompt = (
        "请将以下 JSON 中的学术论文标题与摘要翻译成规范、凝练的简体中文，"
        "严格保持相同的 JSON 格式输出，key（title 和 abstract）保持不变，value 为对应中文译文。只输出 JSON，不要有任何额外说明。\n\n"
        + json.dumps(payload_obj, ensure_ascii=False)
    )
    async with httpx.AsyncClient(timeout=28.0) as client:
        resp = await client.post(
            f"{INDEX_TRANSLATE_BASE}/chat/completions",
            headers=INDEX_TRANSLATE_HEADERS,
            json={
                "model": model or INDEX_TRANSLATE_DEFAULT_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        resp.raise_for_status()
        raw = _strip_think(resp.json()["choices"][0]["message"]["content"])
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            parsed = json.loads(m.group(0))
            return (str(parsed.get("title") or "").strip() or title, str(parsed.get("abstract") or "").strip())

    # Fallback to individual calls if model didn't wrap JSON cleanly
    t_zh = await _index_translate_zh(title, model=model, context="学术论文标题")
    a_zh = await _index_translate_zh(abstract, model=model, context="学术论文摘要")
    return (t_zh or title, a_zh)


_QUERY_EN_CACHE: Dict[str, Tuple[float, str]] = {}
_QUERY_EN_TTL = 24 * 3600

_ZH_EN_ACADEMIC_GLOSSARY: Dict[str, str] = {
    "数字出版": "digital publishing",
    "学术出版": "scholarly publishing",
    "图书出版": "book publishing",
    "科技出版": "scientific publishing",
    "大众出版": "trade publishing",
    "教育出版": "educational publishing",
    "学术期刊": "academic journals",
    "科技期刊": "scientific journals",
    "中文期刊": "Chinese academic journals",
    "大学出版社": "university press",
    "出版社": "publisher",
    "出版商": "publisher",
    "开放获取": "open access",
    "开放科学": "open science",
    "钻石开放获取": "diamond open access",
    "金色开放获取": "gold open access",
    "绿色开放获取": "green open access",
    "开放专著": "open access monographs",
    "开放图书": "open access books",
    "转换协议": "transformative agreements",
    "订阅转开放": "Subscribe to Open",
    "文章处理费": "article processing charge",
    "图书处理费": "book processing charge",
    "预印本": "preprint",
    "科研评价": "research evaluation",
    "科研评估": "research assessment",
    "负责任科研评价": "responsible research assessment",
    "代表作制度": "representative work evaluation",
    "破五唯": "research evaluation reform China",
    "同行评议": "peer review",
    "开放同行评议": "open peer review",
    "学术诚信": "research integrity",
    "科研诚信": "research integrity",
    "论文工厂": "paper mills",
    "撤稿": "retraction",
    "文献计量": "bibliometrics",
    "文献计量学": "bibliometrics",
    "科学计量": "scientometrics",
    "引文分析": "citation analysis",
    "引文网络": "citation network",
    "影响因子": "impact factor",
    "人工智能": "artificial intelligence",
    "生成式人工智能": "generative AI",
    "大语言模型": "large language models",
    "大模型": "large language models",
    "版权": "copyright",
    "版权治理": "copyright governance",
    "知识产权": "intellectual property",
    "知识图谱": "knowledge graph",
    "高校图书馆": "academic libraries",
    "图书馆": "library",
    "情报学": "information science",
    "图书情报": "library and information science",
    "文献综述": "literature review",
    "数字人文": "digital humanities",
    "人文社科": "humanities and social sciences",
    "新媒体": "new media",
    "有声书": "audiobooks",
    "电子书": "e-books",
    "融合出版": "convergent publishing",
    "智能审校": "AI proofreading publishing",
    "学术传播": "scholarly communication",
    "科研数据": "research data",
    "高校出版社": "university press",
    "数字化转型": "digital transformation",
    "期刊评价": "journal evaluation",
    "学术评价": "academic evaluation",
    "开放数据": "open data",
    "出版业": "publishing industry",
    "出版行业": "publishing industry",
    "数据共享": "data sharing",
}


def _clean_en_query(raw: str) -> str:
    s = _strip_think(raw or "")
    s = s.splitlines()[0].strip() if s else ""
    s = re.sub(r'^["\'`“”‘’《》【】\[\]\(\)\s]+|["\'`“”‘’《》【】\[\]\(\)\.,;:!?。，；：！？\s]+$', "", s)
    s = re.sub(r"[,:|]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s or re.search(r"[\u4e00-\u9fff]", s) or len(s) > 120:
        return ""
    return s


async def translate_query_to_english(q_zh: str) -> str:
    """Fast ZH->EN academic query translator (glossary -> site engine -> free fallback, 24h cached)."""
    q = (q_zh or "").strip()
    if not q or not re.search(r"[\u4e00-\u9fff]", q):
        return ""

    cache_key = q.lower()
    cached = _QUERY_EN_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _QUERY_EN_TTL:
        return cached[1]

    # 1. Zero-latency exact/token glossary match
    if q in _ZH_EN_ACADEMIC_GLOSSARY:
        en = _ZH_EN_ACADEMIC_GLOSSARY[q]
        _QUERY_EN_CACHE[cache_key] = (time.time(), en)
        return en

    tokens = [t.strip() for t in re.split(r"[\s，、；：,;|]+", q) if t.strip()]
    if tokens and all((t in _ZH_EN_ACADEMIC_GLOSSARY) or (not re.search(r"[\u4e00-\u9fff]", t)) for t in tokens):
        en = _clean_en_query(" ".join(_ZH_EN_ACADEMIC_GLOSSARY.get(t, t) for t in tokens))
        if en:
            _QUERY_EN_CACHE[cache_key] = (time.time(), en)
            return en

    en = ""
    # 2. Fast site translation engine (Index-Translate 35B or configured LLM)
    tcfg = get_translate_config()
    prov = tcfg["provider"]
    prompt = (
        "请将以下中文学术检索词准确翻译为简短规范的英文学术检索关键词，"
        "只输出英文关键词本身，不要解释、不要引号、不要标点：\n"
        f"{q[:120]}"
    )
    try:
        if prov == "index_translate":
            mdl = tcfg["index_model"] or INDEX_TRANSLATE_DEFAULT_MODEL
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{INDEX_TRANSLATE_BASE}/chat/completions",
                    headers=INDEX_TRANSLATE_HEADERS,
                    json={
                        "model": mdl,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "chat_template_kwargs": {"enable_thinking": False},
                    },
                )
                resp.raise_for_status()
                en = _clean_en_query(resp.json()["choices"][0]["message"]["content"])
        elif prov in ("custom_llm", "site_llm"):
            cfg = tcfg if prov == "custom_llm" else get_llm_config()
            if cfg.get("api_key"):
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(
                        f"{cfg['base_url'].rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {cfg['api_key'].strip()}", "Content-Type": "application/json"},
                        json={
                            "model": cfg["model"].strip(),
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.1,
                        },
                    )
                    resp.raise_for_status()
                    en = _clean_en_query(resp.json()["choices"][0]["message"]["content"])
    except Exception:
        en = ""

    # 3. Free fallbacks (MyMemory works in China & overseas -> Google Translate gtx)
    if not en:
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                resp = await client.get(
                    "https://api.mymemory.translated.net/get",
                    params={"q": q[:150], "langpair": "zh-CN|en"},
                )
                resp.raise_for_status()
                cand = ((resp.json().get("responseData") or {}).get("translatedText") or "").strip()
                if cand and "MYMEMORY WARNING" not in cand.upper():
                    en = _clean_en_query(cand)
        except Exception:
            en = ""

    if not en:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(
                    "https://translate.googleapis.com/translate_a/single",
                    params={"client": "gtx", "sl": "zh-CN", "tl": "en", "dt": "t", "q": q[:150]},
                )
                resp.raise_for_status()
                data = resp.json()
                en = _clean_en_query("".join(seg[0] for seg in data[0] if seg and seg[0]))
        except Exception:
            en = ""

    if len(_QUERY_EN_CACHE) > 300:
        oldest = sorted(_QUERY_EN_CACHE.items(), key=lambda kv: kv[1][0])[:80]
        for k, _ in oldest:
            _QUERY_EN_CACHE.pop(k, None)
    if en:
        _QUERY_EN_CACHE[cache_key] = (time.time(), en)
    return en


def _resolve_engine(
    translate_mode: str = "site",
    custom_base_url: str = "",
    custom_model: str = "",
    custom_api_key: str = "",
    custom_deepl_key: str = "",
    custom_deepl_endpoint: str = "",
) -> Tuple[str, Dict[str, str], str, bool]:
    """
    Returns (engine_type, params, human_label, allow_shared_cache).
    engine_type in: 'builtin' | 'index_translate' | 'llm' | 'deepl'
    """
    mode = (translate_mode or "site").strip().lower()

    if mode == "builtin":
        return ("builtin", {}, "内置免费翻译", True)

    if mode == "index_translate":
        tcfg = get_translate_config()
        mdl = tcfg["index_model"] or INDEX_TRANSLATE_DEFAULT_MODEL
        return ("index_translate", {"model": mdl}, f"Index-Translate ({mdl})", True)

    if mode == "custom_llm" and custom_api_key.strip():
        burl = (custom_base_url.strip() or "https://api.deepseek.com/v1").rstrip("/")
        mdl = custom_model.strip() or "deepseek-chat"
        return ("llm", {"base_url": burl, "model": mdl, "api_key": custom_api_key.strip()}, f"自定义模型 ({mdl})", False)

    if mode == "custom_deepl" and custom_deepl_key.strip():
        ep = custom_deepl_endpoint.strip() or "https://api-free.deepl.com/v2/translate"
        return ("deepl", {"deepl_key": custom_deepl_key.strip(), "deepl_endpoint": ep}, "自定义 DeepL API", False)

    # Default: site admin configuration
    tcfg = get_translate_config()
    prov = tcfg["provider"]
    if prov == "index_translate":
        mdl = tcfg["index_model"] or INDEX_TRANSLATE_DEFAULT_MODEL
        return ("index_translate", {"model": mdl}, f"本站 Index-Translate ({mdl})", True)
    if prov == "deepl" and tcfg["deepl_key"]:
        return ("deepl", {"deepl_key": tcfg["deepl_key"], "deepl_endpoint": tcfg["deepl_endpoint"]}, "本站 DeepL 专业翻译", True)
    if prov == "custom_llm" and tcfg["api_key"]:
        return ("llm", {"base_url": tcfg["base_url"], "model": tcfg["model"], "api_key": tcfg["api_key"]}, f"本站翻译模型 ({tcfg['model']})", True)
    if prov == "site_llm":
        lcfg = get_llm_config()
        if lcfg["api_key"]:
            return ("llm", {"base_url": lcfg["base_url"], "model": lcfg["model"], "api_key": lcfg["api_key"]}, f"本站大模型翻译 ({lcfg['model']})", True)

    return ("builtin", {}, "本站内置免费翻译", True)


async def translate_simple_text(
    text: str,
    context: str = "",
    translate_mode: str = "site",
    custom_base_url: str = "",
    custom_model: str = "",
    custom_api_key: str = "",
    custom_deepl_key: str = "",
    custom_deepl_endpoint: str = "",
) -> Dict[str, Any]:
    """Translate journal titles, topics, or arbitrary snippets using the selected engine."""
    text = (text or "").strip()
    if not text:
        return {"translated": "", "engine_label": "无需翻译", "fallback_used": False}

    engine_type, params, label, _ = _resolve_engine(
        translate_mode=translate_mode,
        custom_base_url=custom_base_url,
        custom_model=custom_model,
        custom_api_key=custom_api_key,
        custom_deepl_key=custom_deepl_key,
        custom_deepl_endpoint=custom_deepl_endpoint,
    )

    try:
        if engine_type == "index_translate":
            out = await _index_translate_zh(text, model=params["model"], context=context)
            if out:
                return {"translated": out, "engine_label": label, "fallback_used": False}
        elif engine_type == "llm":
            out = await _llm_translate_text(text, params["base_url"], params["model"], params["api_key"], context=context)
            if out:
                return {"translated": out, "engine_label": label, "fallback_used": False}
        elif engine_type == "deepl":
            out = await _deepl_translate_zh(text, params["deepl_key"], params["deepl_endpoint"])
            if out:
                return {"translated": out, "engine_label": label, "fallback_used": False}
        else:
            out = await free_translate_zh(text)
            return {"translated": out or text, "engine_label": label, "fallback_used": False}
    except Exception as exc:
        fb = await free_translate_zh(text)
        return {
            "translated": fb or text,
            "engine_label": f"{label} 异常，已自动回退内置免费翻译",
            "fallback_used": True,
            "error": str(exc),
        }

    fb = await free_translate_zh(text)
    return {"translated": fb or text, "engine_label": "内置免费翻译", "fallback_used": True}


def _split_sentences(text: str) -> List[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?。！？])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 12]


async def _rule_based_extract(
    title: str,
    abstract: str,
    title_zh: str,
    abstract_zh: str,
    translator_fn=None,
) -> Dict[str, str]:
    combined_en = f"{title} {abstract}".lower()
    detected_methods = []
    for kw, label in METHOD_PATTERNS:
        if kw in combined_en and label not in detected_methods:
            detected_methods.append(label)

    # Extract method sentence directly from already-translated abstract_zh (0 extra network calls!)
    method_detail_zh = ""
    if abstract_zh:
        zh_sents = _split_sentences(abstract_zh)
        zh_method_hits = [
            s for s in zh_sents
            if any(k in s for k in ["方法", "采用", "基于", "通过", "访谈", "问卷", "样本", "数据", "语料", "计量", "回归", "案例", "实验", "内容分析", "模型", "定量", "定性", "质性"])
        ]
        if zh_method_hits:
            method_detail_zh = zh_method_hits[0]

    if detected_methods:
        methodology = "；".join(detected_methods[:3])
        if method_detail_zh:
            methodology += f"。（原文方法句：{method_detail_zh}）"
    elif method_detail_zh:
        methodology = method_detail_zh
    else:
        methodology = "摘要未明确披露具体实证方法（偏理论评述、政策分析或观点论述，建议点击原文链接核实）。"

    research_topic = title_zh or title

    if abstract_zh:
        zh_sents = _split_sentences(abstract_zh)
        main_content = " ".join(zh_sents[:3]) if len(zh_sents) >= 2 else abstract_zh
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
    translate_mode: str = "site",
    custom_base_url: str = "",
    custom_model: str = "",
    custom_api_key: str = "",
    custom_deepl_key: str = "",
    custom_deepl_endpoint: str = "",
) -> Dict[str, Any]:
    engine_type, params, engine_label, allow_shared_cache = _resolve_engine(
        translate_mode=translate_mode,
        custom_base_url=custom_base_url,
        custom_model=custom_model,
        custom_api_key=custom_api_key,
        custom_deepl_key=custom_deepl_key,
        custom_deepl_endpoint=custom_deepl_endpoint,
    )

    engine_sig = f"{engine_type}:{params.get('model', '')}" if engine_type in ("llm", "index_translate") else engine_type
    cache_key = f"{item_key}::{engine_sig}" if item_key else ""

    if not force and allow_shared_cache and cache_key:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM analysis_cache WHERE item_key = ?", (cache_key,)).fetchone()
            if row and (row["title_zh"] or row["research_topic"]):
                d = dict(row)
                d["engine_label"] = engine_label
                return d

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    result: Dict[str, str] = {}
    final_label = engine_label

    # 0. Bilibili Index-Translate (free official 35B/9B/2B translation model) + academic rule extraction
    if engine_type == "index_translate":
        try:
            mdl = params["model"]
            title_zh, abstract_zh = await _index_translate_pair(title, abstract, model=mdl)

            async def _it(t: str) -> str:
                return await _index_translate_zh(t, model=mdl, context="研究方法句")

            extracted = await _rule_based_extract(title, abstract, title_zh, abstract_zh, translator_fn=_it)
            result = {
                "title_zh": title_zh,
                "abstract_zh": abstract_zh,
                "research_topic": extracted["research_topic"],
                "main_content": extracted["main_content"],
                "methodology": extracted["methodology"],
            }
        except Exception:
            result = {}
            final_label = f"{engine_label} 异常，已自动回退内置免费翻译"

    # 1. LLM full academic translation + structured extraction
    if engine_type == "llm":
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
            status_code, _, body = await safe_post_json(
                f"{params['base_url']}/chat/completions",
                headers={"Authorization": f"Bearer {params['api_key']}", "Content-Type": "application/json"},
                json_body={
                    "model": params["model"],
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=28.0,
            )
            if status_code >= 400:
                raise httpx.HTTPStatusError(f"LLM HTTP {status_code}", request=None, response=None)
            raw = json.loads(body.decode("utf-8", errors="ignore"))["choices"][0]["message"]["content"]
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
        except UnsafeURLError:
            raise
        except Exception:
            result = {}
            final_label = f"{engine_label} 异常，已自动回退内置免费翻译"

    # 2. DeepL translation + academic rule extraction
    if not result and engine_type == "deepl":
        try:
            async def _dl(t: str) -> str:
                return await _deepl_translate_zh(t, params["deepl_key"], params["deepl_endpoint"])

            title_zh = await _dl(title) or title
            abstract_zh = await _dl(abstract) if abstract else ""
            extracted = await _rule_based_extract(title, abstract, title_zh, abstract_zh, translator_fn=_dl)
            result = {
                "title_zh": title_zh,
                "abstract_zh": abstract_zh,
                "research_topic": extracted["research_topic"],
                "main_content": extracted["main_content"],
                "methodology": extracted["methodology"],
            }
        except Exception:
            result = {}
            final_label = f"{engine_label} 异常，已自动回退内置免费翻译"

    # 3. Zero-cost built-in fallback (MyMemory / Google + academic rule extractor)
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

    record = {
        "item_key": cache_key or title[:64],
        **result,
        "engine_mode": engine_sig,
        "engine_label": final_label,
        "updated_at": now,
    }

    if allow_shared_cache and cache_key:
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
