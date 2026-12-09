"""Explainable boundary rules, topics, theories, and study-country extraction for publishing studies."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from .config import (
    BOUNDARY_RULES_VERSION,
    RULE_A_BROAD_PATTERNS,
    RULE_A_STRONG_PATTERNS,
    RULE_B_PATTERNS,
    RULE_C_PATTERNS,
    THEORIES,
    TOPICS,
)
from .geography import extract_study_countries

_A_STRONG_RE = re.compile("|".join(f"(?:{p})" for p in RULE_A_STRONG_PATTERNS), re.IGNORECASE)
_A_BROAD_RE = re.compile("|".join(f"(?:{p})" for p in RULE_A_BROAD_PATTERNS), re.IGNORECASE)
_B_RE = re.compile("|".join(f"(?:{p})" for p in RULE_B_PATTERNS), re.IGNORECASE)
_C_RE = re.compile("|".join(f"(?:{p})" for p in RULE_C_PATTERNS), re.IGNORECASE)

_STRONG_C_TITLE_RE = re.compile(
    r"(?:bibliometric|scientometric|bibliometrics|scientometrics)\s+(?:analysis|study|review|survey|mapping|overview)\s+of\b|"
    r"\bh-?index\b|\bg-?index\b|\bcitation\s+(?:normalization|weighting|distribution)\b|\buniversity\s+rankings?\b|"
    r"\bpatent\s+(?:bibliometric|citation|analysis)\b|"
    r"文献计量.*(?:分析|研究|综述|图谱)|科学计量.*(?:分析|研究|综述|图谱)|高校排名|专利计量",
    re.IGNORECASE,
)


def _compile_phrase_patterns(phrases: List[str]) -> List[re.Pattern]:
    compiled: List[re.Pattern] = []
    for phrase in phrases:
        p = phrase.strip()
        if not p:
            continue
        escaped = re.escape(p)
        if p.isascii():
            # Enforce word boundaries for ASCII tokens so "apc"/"doi"/"reading" never match inside unrelated words.
            compiled.append(re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE))
        else:
            compiled.append(re.compile(escaped, re.IGNORECASE))
    return compiled


_COMPILED_TOPICS: List[Tuple[str, str, List[re.Pattern]]] = [
    (code, name, _compile_phrase_patterns(phrases)) for code, name, phrases in TOPICS
]

_COMPILED_THEORIES: List[Tuple[str, str, str, str, List[re.Pattern]]] = [
    (code, name_zh, name_en, source_disc, _compile_phrase_patterns(phrases))
    for code, name_zh, name_en, source_disc, phrases in THEORIES
]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _hits(pattern: re.Pattern, text: str) -> List[str]:
    out: List[str] = []
    for match in pattern.finditer(text or ""):
        value = match.group(0).strip()
        if value and value.lower() not in {x.lower() for x in out}:
            out.append(value)
    return out


def _infer_primary_object(text: str) -> str:
    if re.search(r"\buniversity\s+press|大学出版社", text, re.I):
        return "publisher"
    if re.search(r"\bpublishers?\b|\bpublishing\s+houses?\b|出版社|出版商", text, re.I):
        return "publisher"
    if re.search(r"\b(?:scholarly|academic|predatory|open\s+access)?\s*journals?\b|期刊", text, re.I):
        return "journal"
    if re.search(r"\bbooks?\b|\bmonographs?\b|\btextbooks?\b|\baudiobooks?\b|\be-?books?\b|图书|专著|教材|有声书", text, re.I):
        return "book"
    if re.search(r"\bplatforms?\b|\brepositor(?:y|ies)\b|\bpreprints?\b|平台|仓储|预印本", text, re.I):
        return "platform"
    if re.search(r"\bpeer\s+review|\beditorial\b|\bworkflow\b|同行评审|编辑|流程", text, re.I):
        return "workflow"
    if re.search(r"\bauthors?\b|\beditors?\b|\breviewers?\b|作者|审稿人", text, re.I):
        return "author_editor_reviewer"
    if re.search(r"\breaders?\b|\breading\b|\bbook\s+market|\bdistribution\s+channel|读者|阅读|市场|发行", text, re.I):
        return "reader_market"
    if re.search(r"\bpolic(?:y|ies)\b|\bregulation\b|\bfreedom\s+to\s+publish|\bcensorship\b|政策|监管|自由|审查", text, re.I):
        return "policy_system"
    return "other"


def _infer_evaluation(text: str) -> Tuple[str, str]:
    if not re.search(r"evaluat|ranking|impact\s+factor|\bh-?index\b|research\s+assessment|评价|排名|影响因子|指标", text, re.I):
        return "none", "other"
    if re.search(r"\bjournal\s+(?:evaluation|ranking|management|selection|indexing|quality|impact|prestige)|期刊评价|期刊管理|期刊排名", text, re.I):
        return "journal", "journal_management"
    if re.search(r"\bpublisher|publishing\s+house|出版社|出版商", text, re.I):
        return "publisher", "publishing_policy"
    if re.search(r"\bpublishing\s+(?:system|ecosystem)|出版系统|出版生态", text, re.I):
        return "publishing_system", "publishing_policy"
    if re.search(r"\b(?:researcher|faculty|career|scholar)\s+(?:evaluation|assessment|performance|promotion)|学者评价|人才晋升", text, re.I):
        return "researcher", "research_evaluation"
    if re.search(r"\b(?:university|institution|institutional|department)\s+(?:ranking|evaluation|assessment|performance)|高校排名|机构评价", text, re.I):
        return "institution", "research_evaluation"
    if re.search(r"\bdiscipline|field-normalized|学科评价", text, re.I):
        return "discipline", "research_evaluation"
    if re.search(r"\bnational\s+research\s+(?:assessment|evaluation|performance)|国家科研绩效", text, re.I):
        return "country", "research_evaluation"
    return "none", "metric_development"


def _infer_orientation(text: str) -> str:
    if re.search(r"\bpolic(?:y|ies)\b|\bregulation\b|\bgovernance\b|\bfreedom\s+to\s+publish|\bcensorship\b|\btransformative\s+agreement|\bplan\s+s\b|政策|监管|治理|自由|审查", text, re.I):
        return "policy_industry_governance"
    if re.search(r"\bcase\s+study\b|\bworkflow\b|\beditorial\s+practice|\binterview|\bsurvey\b|\bjournal\s+management|\bpeer\s+review\s+process|案例|实务|流程|访谈|调查|办刊", text, re.I):
        return "practice_workflow"
    if re.search(r"\btheory\b|\btheoretical\b|\bconceptual\b|\bcritical\b|\bframework\b|\bepistemic|\bpolitical\s+economy|\bbourdieu\b|理论|概念|批判|框架", text, re.I):
        return "theory_critique"
    return "empirical_publishing_system"


def classify_work(work: Dict[str, Any], journal_layer: str = "core_seed") -> Dict[str, Any]:
    """Return a conservative, explainable boundary classification.

    - ``core_seed`` journals use broad Dimension A matching + C guard.
    - ``adjacent_filtered`` journals require strong publishing-entity Dimension A AND concrete practice Dimension B.
    """
    title = (work.get("title") or "").strip()
    abstract = (work.get("abstract") or "").strip()
    text = f"{title}\n{abstract}"
    work_type = (work.get("type") or "article").lower()

    if work_type in {"article", "review"}:
        type_gate = "eligible"
    elif work_type in {"editorial", "book-review", "paratext", "letter"}:
        type_gate = "separate"
    else:
        type_gate = "excluded"

    a_re = _A_BROAD_RE if journal_layer == "core_seed" else _A_STRONG_RE
    a_hits = _hits(a_re, text)
    b_hits = _hits(_B_RE, text)
    c_hits = _hits(_C_RE, text)
    strong_c_title = bool(_STRONG_C_TITLE_RE.search(title))

    if type_gate == "excluded":
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.95
        reason = "文献类型不在研究论文/综述准入范围"
    elif type_gate == "separate":
        suggested = "likely_excluded"
        scope_class = "policy_industry" if (a_hits or b_hits) else "exclude"
        confidence = 0.82
        reason = "社论、书评或刊物前附材料单独分流，不混入核心实证指标"
    elif strong_c_title and not (journal_layer == "core_seed" and len(b_hits) >= 2):
        suggested = "likely_excluded"
        scope_class = "adjacent_theory_method"
        confidence = 0.88
        reason = "标题显示纯计量/指标/高校排名研究，未形成明确出版实践落点"
    elif journal_layer == "core_seed":
        if c_hits and not (a_hits and b_hits):
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.62
            reason = "核心刊但出现负向计量/评价信号且缺少出版实践证据，转边界复核"
        else:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.82 if not c_hits else 0.68
            reason = "核心实践刊研究论文，通过文献类型门与边界门"
    elif a_hits and b_hits and not c_hits:
        suggested = "core_candidate"
        scope_class = "core_publishing"
        confidence = 0.76
        reason = "交叉刊同时命中明确出版实体/形态（A）与具体出版实践环节（B）"
    elif a_hits and b_hits and c_hits:
        suggested = "borderline"
        scope_class = "borderline"
        confidence = 0.58
        reason = "交叉刊同时命中 A×B 与负向评价/计量信号 C，需复核实践落点"
    elif c_hits:
        suggested = "likely_excluded"
        scope_class = "adjacent_theory_method"
        confidence = 0.85
        reason = "交叉刊中的纯科研评价/科学计量方法研究，归入相邻层"
    else:
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.72
        reason = "交叉刊未同时命中明确出版形态/行动者（A）与出版实践环节（B）"

    evaluation_target, evaluation_use = _infer_evaluation(text)
    if (
        journal_layer != "core_seed"
        and evaluation_target in {"researcher", "institution", "discipline", "country"}
        and suggested == "core_candidate"
    ):
        suggested = "borderline"
        scope_class = "borderline"
        confidence = min(confidence, 0.58)
        reason = "评价对象指向学者/高校/国家而非期刊或出版系统，转边界复核"

    primary_object = _infer_primary_object(text)
    orientation = _infer_orientation(text)
    evidence = title if title else abstract[:280]

    return {
        "scope_class": scope_class,
        "primary_object": primary_object,
        "practice_problem": reason,
        "evaluation_target": evaluation_target,
        "evaluation_use": evaluation_use,
        "practical_contribution": reason,
        "evidence_quote": evidence,
        "confidence": confidence,
        "coder": "rule",
        "review_status": "pending",
        "rules_version": BOUNDARY_RULES_VERSION,
        "rule_a_hits_json": json.dumps(a_hits, ensure_ascii=False),
        "rule_b_hits_json": json.dumps(b_hits, ensure_ascii=False),
        "rule_c_hits_json": json.dumps(c_hits, ensure_ascii=False),
        "rule_suggested_scope": suggested,
        "research_orientation": orientation,
    }


def classify_topics(work: Dict[str, Any]) -> List[Tuple[str, str, float]]:
    text = f"{work.get('title') or ''}\n{work.get('abstract') or ''}"
    out: List[Tuple[str, str, float]] = []
    for code, name, patterns in _COMPILED_TOPICS:
        hit_count = sum(1 for pat in patterns if pat.search(text))
        if hit_count:
            out.append((code, name, min(0.95, 0.55 + 0.1 * hit_count)))
    return out


def classify_theories(work: Dict[str, Any]) -> List[Dict[str, Any]]:
    text = f"{work.get('title') or ''}\n{work.get('abstract') or ''}"
    out: List[Dict[str, Any]] = []
    for code, name_zh, _name_en, source_disc, patterns in _COMPILED_THEORIES:
        matched: List[str] = []
        for pat in patterns:
            m = pat.search(text)
            if m:
                val = m.group(0).strip()
                if val and val.lower() not in {x.lower() for x in matched}:
                    matched.append(val)
        if matched:
            out.append(
                {
                    "theory_code": code,
                    "theory_name": name_zh,
                    "source_discipline": source_disc,
                    "matched_terms": matched,
                    "confidence": min(0.95, 0.65 + 0.1 * len(matched)),
                }
            )
    return out


def persist_work_classification(conn, work_id: int, work: Dict[str, Any], journal_layer: str) -> Dict[str, Any]:
    """Persist rule boundary classification, topics, orientation, theories, and study countries.

    Preserves any existing ``human_final_scope`` override cleanly across re-syncs.
    """
    result = classify_work(work, journal_layer)
    now = _now()
    conn.execute(
        """
        INSERT INTO frontier_scope_classifications
            (work_id, scope_class, primary_object, practice_problem, evaluation_target, evaluation_use,
             practical_contribution, evidence_quote, confidence, coder, review_status, rules_version,
             rule_a_hits_json, rule_b_hits_json, rule_c_hits_json, rule_suggested_scope, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(work_id) DO UPDATE SET
            scope_class = CASE
                WHEN frontier_scope_classifications.human_final_scope IS NOT NULL
                     AND frontier_scope_classifications.human_final_scope != ''
                THEN frontier_scope_classifications.human_final_scope
                ELSE excluded.scope_class
            END,
            primary_object = excluded.primary_object,
            practice_problem = excluded.practice_problem,
            evaluation_target = excluded.evaluation_target,
            evaluation_use = excluded.evaluation_use,
            practical_contribution = excluded.practical_contribution,
            evidence_quote = excluded.evidence_quote,
            confidence = excluded.confidence,
            review_status = CASE
                WHEN frontier_scope_classifications.human_final_scope IS NOT NULL
                     AND frontier_scope_classifications.human_final_scope != ''
                THEN frontier_scope_classifications.review_status
                ELSE excluded.review_status
            END,
            rules_version = excluded.rules_version,
            rule_a_hits_json = excluded.rule_a_hits_json,
            rule_b_hits_json = excluded.rule_b_hits_json,
            rule_c_hits_json = excluded.rule_c_hits_json,
            rule_suggested_scope = excluded.rule_suggested_scope,
            updated_at = excluded.updated_at
        """,
        (
            work_id,
            result["scope_class"],
            result["primary_object"],
            result["practice_problem"],
            result["evaluation_target"],
            result["evaluation_use"],
            result["practical_contribution"],
            result["evidence_quote"],
            result["confidence"],
            result["coder"],
            result["review_status"],
            result["rules_version"],
            result["rule_a_hits_json"],
            result["rule_b_hits_json"],
            result["rule_c_hits_json"],
            result["rule_suggested_scope"],
            now,
            now,
        ),
    )

    # Topics
    topics = classify_topics(work)
    conn.execute("DELETE FROM frontier_work_topics WHERE work_id = ?", (work_id,))
    for code, name, confidence in topics:
        conn.execute(
            """
            INSERT INTO frontier_work_topics (work_id, topic_code, topic_name, confidence, method, created_at)
            VALUES (?, ?, ?, ?, 'phrase_rule', ?)
            """,
            (work_id, code, name, confidence, now),
        )

    # Primary orientation (remove old rule rows first to prevent duplicate orientation counts across re-runs)
    orientation = result["research_orientation"]
    conn.execute("DELETE FROM frontier_research_orientations WHERE work_id = ? AND coder = 'rule'", (work_id,))
    conn.execute(
        """
        INSERT INTO frontier_research_orientations
            (work_id, orientation, is_primary, confidence, evidence_quote, coder, review_status, created_at)
        VALUES (?, ?, 1, ?, ?, 'rule', 'pending', ?)
        ON CONFLICT(work_id, orientation) DO UPDATE SET
            confidence = excluded.confidence,
            evidence_quote = excluded.evidence_quote
        """,
        (work_id, orientation, result["confidence"], result["evidence_quote"], now),
    )

    # Phase 2: Theories
    theories = classify_theories(work)
    conn.execute("DELETE FROM frontier_work_theories WHERE work_id = ?", (work_id,))
    for th in theories:
        conn.execute(
            """
            INSERT INTO frontier_work_theories
                (work_id, theory_code, theory_name, source_discipline, matched_terms_json, confidence, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                work_id,
                th["theory_code"],
                th["theory_name"],
                th["source_discipline"],
                json.dumps(th["matched_terms"], ensure_ascii=False),
                th["confidence"],
                now,
            ),
        )

    # Phase 2: Study-object countries
    study_countries = extract_study_countries(work.get("title") or "", work.get("abstract") or "")
    conn.execute("DELETE FROM frontier_work_study_countries WHERE work_id = ?", (work_id,))
    for sc in study_countries:
        conn.execute(
            """
            INSERT INTO frontier_work_study_countries
                (work_id, country_code, region_code, analytical_group, evidence_term, confidence, method, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                work_id,
                sc["country_code"],
                sc["region_code"],
                sc["analytical_group"],
                sc["evidence_term"],
                sc["confidence"],
                sc["method"],
                now,
            ),
        )
    return result
