import os
import re
from typing import Any, Dict, List, Tuple
import httpx

from ..database import get_db


def get_llm_config() -> Dict[str, str]:
    with get_db() as conn:
        rows = {
            r["key"]: r["value"]
            for r in conn.execute("SELECT key, value FROM app_settings").fetchall()
        }
    return {
        "api_key": (rows.get("llm_api_key") or os.getenv("LLM_API_KEY", "")).strip(),
        "base_url": (rows.get("llm_base_url") or os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")).strip().rstrip("/"),
        "model": (rows.get("llm_model") or os.getenv("LLM_MODEL", "deepseek-chat")).strip(),
    }


def _retrieve_context(question: str, publisher_id: str = "", sector: str = "") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9\+\-]+|[\u4e00-\u9fff]{2,}", question) if len(t) >= 2]

    with get_db() as conn:
        intel_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT i.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM intelligence_items i
                JOIN publishers p ON p.id = i.publisher_id
                ORDER BY i.event_date DESC, i.id DESC
                LIMIT 160
                """
            ).fetchall()
        ]
        gov_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT g.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM governance_profiles g
                JOIN publishers p ON p.id = g.publisher_id
                """
            ).fetchall()
        ]
        life_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT l.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh
                FROM lifecycle_matrix l
                JOIN publishers p ON p.id = l.publisher_id
                """
            ).fetchall()
        ]
        drama_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT vp.*, p.name AS publisher_name, p.name_zh AS publisher_name_zh, p.sector
                FROM vertical_profiles vp
                JOIN publishers p ON p.id = vp.publisher_id
                """
            ).fetchall()
        ]

    if publisher_id:
        intel_rows = [r for r in intel_rows if r["publisher_id"] == publisher_id]
        gov_rows = [r for r in gov_rows if r["publisher_id"] == publisher_id]
        life_rows = [r for r in life_rows if r["publisher_id"] == publisher_id]
        drama_rows = [r for r in drama_rows if r["publisher_id"] == publisher_id]
    elif sector:
        intel_rows = [r for r in intel_rows if r["sector"] == sector]
        gov_rows = [r for r in gov_rows if r["sector"] == sector]
        drama_rows = [r for r in drama_rows if r["sector"] == sector]

    def score_row(text: str) -> int:
        low = text.lower()
        return sum(1 for tk in tokens if tk in low)

    scored_intel = sorted(
        intel_rows,
        key=lambda r: (
            score_row(f"{r['publisher_name']} {r['publisher_name_zh']} {r['title']} {r['summary']} {r['tags']} {r['evidence_quote']}"),
            r["starred"],
            r["event_date"],
        ),
        reverse=True,
    )[:10]

    scored_gov = sorted(
        gov_rows,
        key=lambda r: score_row(
            f"{r['publisher_name']} {r['publisher_name_zh']} {r['ai_licensing_stance']} {r['oa_ta_strategy']} {r['eval_reform_stance']}"
        ),
        reverse=True,
    )[:6]

    q_low = question.lower()
    drama_triggers = (
        "短剧", "微短剧", "漫剧", "网文", "网络文学", "免费阅读", "付费阅读", "番茄", "晋江", "七猫", "咪咕",
        "游戏", "版号", "单机", "智明星通", "方块游戏", "中文传媒", "皖新传媒", "黑神话", "米哈游", "腾讯游戏", "网易游戏",
        "国内", "中国出版", "出版社", "红果", "阅文", "掌阅", "中文在线", "磨铁", "中信", "广东人民", "广西出版", "ip转化",
    )
    track_filter = ""
    if any(k in q_low for k in ("游戏", "版号", "单机", "智明星通", "方块游戏", "黑神话", "米哈游")) and "短剧" not in q_low and "网文" not in q_low:
        track_filter = "GAMING"
    elif any(k in q_low for k in ("网文", "网络文学", "番茄小说", "晋江", "七猫", "咪咕", "免费阅读")) and "短剧" not in q_low and "游戏" not in q_low:
        track_filter = "WEB_FICTION"
    elif any(k in q_low for k in ("短剧", "微短剧", "漫剧")) and "网文" not in q_low and "游戏" not in q_low:
        track_filter = "SHORT_DRAMA"

    if any(k in q_low for k in drama_triggers):
        pool = [r for r in drama_rows if not track_filter or r.get("track") == track_filter]
        scored_drama = sorted(
            pool,
            key=lambda r: (
                score_row(
                    f"{r['publisher_name_zh']} {r['entry_mode']} {r['representative_works']} {r['platforms']} {r['monetization']} {r['ai_usage']} {r['financial_note']}"
                ),
                1 if r["stage"] in ("SCALED", "PILOT") else 0,
            ),
            reverse=True,
        )[:10]
    else:
        scored_drama = []

    return scored_intel, scored_gov, life_rows[:8], scored_drama


def _local_synthesis(question: str, intel: List[Dict[str, Any]], gov: List[Dict[str, Any]], drama: List[Dict[str, Any]] = None) -> str:
    lines = [
        f"### 本地证据综合研判：{question}",
        "",
        "> 当前运行在**零成本本地证据引擎模式**（未配置外部大模型 API Key）。以下结论完全基于你本地数据库中的情报卡片与治理档案自动检索聚合：",
        "",
        "#### 一、 核心相关情报证据",
    ]
    if not intel:
        lines.append("- 当前筛选范围内暂无直接匹配的情报记录，建议先在后台录入最新情报或上传年报 PDF。")
    else:
        for idx, it in enumerate(intel[:6], start=1):
            cite = f"{it['source_title'] or it['source_type']}" + (f", p.{it['page_number']}" if it.get("page_number") else "")
            lines.append(
                f"{idx}. **[{it['publisher_name_zh'] or it['publisher_name']}] {it['title']}**（{it['event_date']}）\n"
                f"   - 要点：{it['summary']}\n"
                f"   - 出处：`{cite}`"
            )

    if drama:
        lines.append("")
        lines.append("#### 二、 国内出版主体短剧业务格局对照")
        for d in drama[:8]:
            lines.append(
                f"- **{d['publisher_name_zh']}**（{d['group_type']} / {d['stage']}）：路径——{d['entry_mode']}；代表项目——{d['representative_works']}；财务与策略——{d['financial_note']}"
            )
    elif gov:
        lines.append("")
        lines.append("#### 二、 相关出版商治理立场对照（AI / OA / 科研评价）")
        for g in gov[:4]:
            lines.append(
                f"- **{g['publisher_name']}**：AI 立场——{g['ai_licensing_stance']}；OA 策略——{g['oa_ta_strategy']}；科研评价——{g['eval_reform_stance']}"
            )

    lines.append("")
    lines.append("*提示：在管理后台配置 DeepSeek / Gemini / OpenAI API Key 后，即可在此处直接生成更深度的对比综述。*")
    return "\n".join(lines)


async def analyze_with_ai(question: str, publisher_id: str = "", sector: str = "") -> Dict[str, Any]:
    intel, gov, life, drama = _retrieve_context(question, publisher_id=publisher_id, sector=sector)
    cfg = get_llm_config()

    citations = [
        {
            "id": it["id"],
            "publisher": it["publisher_name_zh"] or it["publisher_name"],
            "title": it["title"],
            "date": it["event_date"],
            "source": f"{it['source_title'] or it['source_type']}" + (f", p.{it['page_number']}" if it.get("page_number") else ""),
        }
        for it in intel[:6]
    ]

    if not cfg["api_key"]:
        return {
            "mode": "local_synthesis",
            "model": "本地证据综合引擎",
            "answer": _local_synthesis(question, intel, gov, drama),
            "citations": citations,
        }

    context_blocks = ["【情报证据库】"]
    for idx, it in enumerate(intel[:8], start=1):
        cite = f"{it['source_title'] or it['source_type']}" + (f", p.{it['page_number']}" if it.get("page_number") else "")
        context_blocks.append(
            f"[{idx}] ({it['event_date']}) {it['publisher_name_zh'] or it['publisher_name']} | {it['title']} | {it['summary']} | 证据:{it['evidence_quote']} | 出处:{cite}"
        )

    if drama:
        context_blocks.append("\n【中国出版商与短剧业务对比矩阵】")
        for d in drama[:10]:
            context_blocks.append(
                f"- {d['publisher_name_zh']} ({d['group_type']}/{d['stage']}): 切入路径={d['entry_mode']}; 代表项目={d['representative_works']}; 渠道={d['platforms']}; 商业化={d['monetization']}; AI应用={d['ai_usage']}; 财报与策略={d['financial_note']}"
            )

    context_blocks.append("\n【治理与战略立场档案】")
    for g in gov[:5]:
        context_blocks.append(
            f"- {g['publisher_name']}: AI={g['ai_licensing_stance']}; OA={g['oa_ta_strategy']}; 科研评价={g['eval_reform_stance']}; 诚信={g['integrity_measures']}"
        )

    context_blocks.append("\n【科研生命周期生态工具】")
    for l in life[:6]:
        context_blocks.append(
            f"- {l['publisher_name']}: 发现={l['discovery']}; 评价={l['research_evaluation']}; CRIS/AI={l['cris_ai_workflow']}"
        )

    system_prompt = (
        "你是全球学术与大众出版业研究专家（兼精中国出版集团转型与微短剧/AI漫剧商业模式）。请严格基于提供的本地情报库与档案数据回答用户问题，"
        "使用清晰的结构化中文 Markdown，关键论点必须标注出处编号或来源名称，避免编造未提供的财务数字。"
    )
    user_prompt = f"研究问题：{question}\n\n以下是从工作台检索到的结构化证据：\n" + "\n".join(context_blocks)

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(
                f"{cfg['base_url']}/chat/completions",
                headers={"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"},
                json={
                    "model": cfg["model"],
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.25,
                },
            )
            resp.raise_for_status()
            answer = resp.json()["choices"][0]["message"]["content"]
            return {
                "mode": "llm",
                "model": cfg["model"],
                "answer": answer,
                "citations": citations,
            }
    except Exception as exc:
        fallback = _local_synthesis(question, intel, gov, drama)
        return {
            "mode": "fallback",
            "model": f"API调用异常已回退本地 ({type(exc).__name__})",
            "answer": fallback,
            "citations": citations,
        }
