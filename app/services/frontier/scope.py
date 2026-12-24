"""Explainable boundary rules (9 publishing domains + 4 disciplinary negative gates), topics, theories, and study countries."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from .config import (
    BOUNDARY_RULES_VERSION,
    PUBLISHING_DOMAINS,
    RESEARCH_METHODS,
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

# 0. Placeholder / paratext garbage titles that OpenAlex mislabels as type='article'
_PLACEHOLDER_TITLE_RE = re.compile(
    r"^(?:title\s+pending\b|\(untitled\)|untitled\b|front\s+matter\b|back\s+matter\b|"
    r"issue\s+information\b|journal\s+information\b|table\s+of\s+contents\b|editorial\s+board\b|cover\s+image\b|"
    r"masthead\b|erratum\b|corrigendum\b|books\s+received\b|acknowledg?ments?\s+of\s+reviewers\b|"
    r"list\s+of\s+reviewers\b|index\s+to\s+volume\b|"
    r"award(?:s)?\s*$|author\s+guidelines\s*$|instructions?\s+for\s+authors?\s*$|"
    r"information\s+for\s+authors?\s*$|notes?\s+for\s+contributors?\s*$|call\s+for\s+papers\b|"
    r"forthcoming\s+(?:articles|papers)\s*$)",
    re.IGNORECASE,
)

# Negative Gate C1: Pure Library Science (collections, cataloging, reference, literacy, space, repo migration)
_LIB_ONLY_RE = re.compile(
    r"\b(?:academic\s+librar(?:y|ies)|university\s+librar(?:y|ies)|further\s+education\s+librar(?:y|ies)|"
    r"research\s+librar(?:y|ies)|public\s+librar(?:y|ies)|librarians?|catalogu?ing|cnmarc|marc21|rda\s+catalog|"
    r"information\s+literacy|library\s+(?:instruction|services?|space|collections?|acquisitions?|discovery|"
    r"management|staff|budget|data\s+services?|linked\s+data|digital\s+transformation)|"
    r"interlibrary\s+loan|reference\s+services?|data\s+management\s+plans?|institutional\s+repositor(?:y|ies)\s+migration|"
    r"digital\s+commons\s+to\s+hyku|library\s+2\.0|personal\s+library)\b|"
    r"图书馆服务|馆藏建设|编目|信息素养",
    re.IGNORECASE,
)

# Publishing-side escape hatch so genuine library-publishing / publisher-library trade papers stay IN
_PUB_INTERFACE_ANCHOR_RE = re.compile(
    r"\b(?:library\s+publishing|university\s+press|academic\s+publisher|publishers?|book\s+publishing|"
    r"journal\s+publishing|transformative\s+agreements?|read-?and-?publish|subscribe\s+to\s+open|\bapc(?:s)?\b|\bbpc(?:s)?\b|"
    r"diamond\s+open\s+access|open\s+textbook|open\s+monograph|fine\s+press|publishing\s+platform|"
    r"peer\s+review|editorial\s+(?:board|policy|workflow)|retraction|predatory\s+journal|copyright\s+(?:law|trade|retention)|"
    r"publishing\s+education|book\s+history|print\s+culture)\b",
    re.IGNORECASE,
)

# Negative Gate C2: Grant peer review, national/university research assessment, pure bibliometrics of other fields
_GRANT_OR_EVAL_TITLE_RE = re.compile(
    r"\b(?:grant\s+peer\s+review|funding\s+peer\s+review|panel\s+peer\s+review|grant\s+(?:review|funding|allocation)|"
    r"funding\s+agenc(?:y|ies)|national\s+research\s+assessment|\bref\s*20\d\d\b|\bvqr\b|\barwu\b|"
    r"university\s+rankings?|research\s+(?:performance|productivity|evaluation\s+in\s+|assessment\s+system)|"
    r"bibliometric\s+(?:analysis|study|review|mapping|overview|survey|methods?|software|data|standardization)\b|"
    r"scientometric\s+(?:analysis|study|review|mapping|overview|survey|indicators?|representation)\b|"
    r"a\s+(?:pair-?wise\s+)?(?:bibliometric|scientometric)\s+(?:analysis|study)\b|"
    r"\bh-?index\b|\bg-?index\b|citation\s+(?:normalization|weighting|distribution|network\s+clustering)|"
    r"patent\s+(?:bibliometric|citation|analysis)|altmetric\.com\s+or\s+plumx|"
    r"co-?authorship\s+networks?\s+in\s+(?!publishing|journal|editorial)|"
    r"knowledge\s+production\s+in\s+.*bibliometric)\b|"
    r"文献计量.*(?:分析|研究|综述|图谱)|科学计量.*(?:分析|研究|综述|图谱)|高校排名|基金评审|科研绩效",
    re.IGNORECASE,
)

# Negative Gate C3: Pure clinical/biomedical/lab methodology unrelated to publishing workflow
_CLINICAL_ONLY_TITLE_RE = re.compile(
    r"\b(?:randomized\s+controlled\s+trial|clinical\s+trials?\s+in\b|animal\s+(?:research|experiment|welfare)|"
    r"informed\s+consent\s+guidelines|biobank|patient\s+recruitment|sample\s+size\s+calculation|"
    r"circular\s+bioeconomy|oncology\s+in\s+spain|dental\s+implant)\b",
    re.IGNORECASE,
)

# Negative Gate C4: Non-publishing journalism / social-media NLP / general ontology engineering
_NON_PUB_TECH_NEWS_TITLE_RE = re.compile(
    r"\b(?:sentiment\s+analysis\s+on\s+twitter|agent\s+skill\s+invocation|ontology\s+collaboration|"
    r"ontology\s+model\s+for\s+semantic|roberta\s+transformer\s+in|journalism\s+articles\s+achieving|"
    r"dialnet\s+plus\s+in\s+systematic\s+reviews|traditional\s+chinese\s+architectural\s+books)\b",
    re.IGNORECASE,
)

# High-precision L3 Communication & Cultural SSCI publishing-core anchors (strict audit to reject Netflix/politics/general news noise)
_L3_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"book\s+(?:publishing|market|trade|industry|culture|sales|distribution|reading|reviews?|clubs?|communities|design|covers?|economy)|"
    r"publishing\s+(?:industry|houses?|sector|market|ecosystem|platforms?|models?|studies|field|world|history)|"
    r"(?:scholarly|academic|digital|independent|self|literary|trade|magazine|scientific|open\s+access)\s+publishing|"
    r"self-?publish(?:ing|ed|ers?)|"
    r"publishers?|university\s+press(?:es)?|harpercollins|penguin\s+random\s+house|hachette|amazon\s+kindle|"
    r"audiobooks?|audio\s+books?|e-?books?|e-?readers?|kindle|kobo|storytel|audible|"
    r"bookshops?|bookstores?|literary\s+(?:agents?|field|prizes?|consecration|translation|reading|marketplace|culture)|"
    r"web\s+(?:novels?|fiction)|online\s+(?:literature|fiction|reading)|wattpad|qidian|goodreads|"
    r"booktok|booktube(?:rs?)?|bookstagram(?:mers?)?|"
    r"print(?:ing)?\s+(?:press|culture|books?)|"
    r"peer\s+review|open\s+access\s+(?:journals?|books?|monographs?|scholarship)|"
    r"social\s+author|authorship\s+(?:and|in)\s+(?:digital|book|publishing)|"
    r"copyright\s+(?:in\s+publishing|law|books?|printing)|"
    r"translation\s+(?:and\s+symbolic\s+capital|rights|market|in\s+the\s+book)"
    r")\b|"
    r"网络文学|网文|电子书|有声书|出版业|出版商|出版社|自助出版|图书市场|书店|学术出版|开放获取",
    re.IGNORECASE,
)

_L3_NON_PUB_MEDIA_TITLE_RE = re.compile(
    r"\b(?:"
    r"netflix|spotify\s+music|social\s+movements?|cloud\s+protest(?:ing)?|political\s+participation|"
    r"election|voting|populism|disinformation|fake\s+news|misinformation|conspiracy|"
    r"hyperlocal\s+working|journalism|journalists?|newsrooms?|newspapers?\s+coverage|"
    r"weibo\s+use|twitter\s+(?:users?|network|sentiment)|facebook\s+(?:groups?|pages?)|"
    r"video\s+games?|esports|television|cinema|film\s+industry|music\s+streaming|"
    r"dating\s+apps?|instagram\s+influencers?|cryptocurrency|blockchain\s+governance|uber|gig\s+economy"
    r")\b",
    re.IGNORECASE,
)

# High-precision L4 Latin American Diamond-OA (ES/PT/EN) publishing-core anchors & negative library/other-field gate
_L4_LATAM_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"revistas?\s+cient[ií]ficas?|peri[oó]dicos?\s+cient[ií]ficos?|publicaci[oó]n(?:es)?\s+cient[ií]ficas?|"
    r"publica[cç][aã]o\s+cient[ií]fica|publica[cç][oõ]es\s+cient[ií]ficas?|comunicaci[oó]n\s+cient[ií]fica|comunica[cç][aã]o\s+cient[ií]fica|"
    r"acceso\s+abierto|acesso\s+aberto|acesso\s+livre|open\s+access|"
    r"revisi[oó]n\s+por\s+pares|revis[aã]o\s+por\s+pares|avalia[cç][aã]o\s+por\s+pares|peer\s+review|"
    r"edici[oó]n\s+(?:acad[eé]mica|cient[ií]fica|universitaria|digital)|editora[cç][aã]o|"
    r"gesti[oó]n\s+editorial|gest[aã]o\s+editorial|pol[ií]ticas?\s+editoria(?:is|les)|fluxo\s+editorial|"
    r"mercado\s+editorial|industria\s+editorial|ind[uú]stria\s+editorial|campo\s+editorial|"
    r"editoriales?\s+universitarias?|editoras?\s+universit[aá]rias?|"
    r"estudios?\s+sobre\s+el\s+libro|historia\s+del\s+libro|hist[oó]ria\s+do\s+livro|libro\s+electr[oó]nico|livro\s+digital|e-?books?|"
    r"scielo|redalyc|amelica|latindex|bibliodiversidad|bibliodiversidade|"
    r"preprints?|ciencia\s+abierta|ci[eê]ncia\s+aberta|open\s+science|"
    r"derechos?\s+de\s+autor|direitos?\s+autorais?|copyright|"
    r"revistas?\s+depredadoras?|revistas?\s+predat[oó]rias?|retractaci[oó]n|retrata[cç][aã]o|integridade\s+cient[ií]fica|"
    r"publica[cç][aã]o\s+de\s+artigos?|financiamento\s+p[uú]blico.*publica[cç][aã]o|\bapc(?:s)?\b|"
    r"scholarly\s+publishing|academic\s+publishing|scientific\s+journals?|scholarly\s+journals?"
    r")\b",
    re.IGNORECASE,
)

_L4_LATAM_NON_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"bibliotecas?\s+(?:p[uú]blicas?|escolares?|universit[aá]rias?|acad[eê]micas?|municipa(?:is|les)|comunit[aá]rias?)|"
    r"bibliotec[aá]rios?|cataloga[cç][aã]o|catalogaci[oó]n|classifica[cç][aã]o\s+bibliogr[aá]fica|"
    r"alfabetizaci[oó]n\s+informacional|compet[eê]ncia\s+em\s+informa[cç][aã]o|"
    r"arquivologia|archiv[ií]stica|museolog[ií]a|patrimonio\s+documental|"
    r"est[aá]dios?\s+de\s+futebol|seguran[cç]a\s+em|tesis\s+doctorales|"
    r"an[aá]lisis\s+bibliom[eé]trico\s+de\s+(?!revistas?|publicaci|edici)|"
    r"estudo\s+bibliom[eé]trico\s+(?:de|sobre)\s+(?!peri[oó]dicos?|revistas?|publica)"
    r")\b",
    re.IGNORECASE,
)

# High-precision publishing-studies gate for L5 African Journals (AJOL / SciELO SA / UNISA / SCOLMA)
_L5_AFRICA_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"scholarly\s+publishing|academic\s+publishing|journal\s+publishing|book\s+publishing|"
    r"publishing\s+(?:industry|houses?|in\s+african\s+languages|in\s+kiswahili|in\s+indigenous|development\s+research|practices?|models?|studies|landscape)|"
    r"open\s+access(?:\s+(?:publishing|journals?|books?|monographs?|scholarly|repositories?|in\s+[\w\s]+|is\s+broken))?|"
    r"diamond\s+(?:open\s+access|oa)|green\s+open\s+access|"
    r"scholarly\s+communication|scientific\s+publishing|academic\s+journals?|scholarly\s+journals?|"
    r"predatory\s+(?:journals?|publishers?|publishing)|peer\s+review|editorial\s+(?:board|polic(?:y|ies)|process|practices?)|"
    r"article\s+processing\s+charges?|\bapcs?\b|preprints?|institutional\s+repositor(?:y|ies)|"
    r"university\s+press(?:es)?|african\s+books?\s+collective|book\s+(?:trade|industry|market|sector|publishing)|"
    r"e-?books?|audiobooks?|copyright(?:\s+(?:law|act|licensing|protection|policy|infringement))?|"
    r"publish\s+or\s+perish|african\s+published\s+books?|indigenous\s+language\s+publishing|textbook\s+publishing|scielo|ajol"
    r")\b",
    re.IGNORECASE,
)

_L5_AFRICA_NON_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"competitive\s+intelligence|records?\s+management|e-?government|cybersecurity|cyber\s+threat|"
    r"knowledge\s+management|information\s+literacy|information\s+seeking|information\s+needs|"
    r"collection\s+development|reference\s+services?|school\s+libraries?|public\s+libraries?|"
    r"e-?library|information\s+systems?\s+security|web\s+2\.0|social\s+media\s+marketing|"
    r"tourism\s+industry|vaccine\s+hesitancy|nurses|hospital|medicinal\s+plant|ladybird|beetle|insect|"
    r"rainfall|temperature|invasive\s+alien|youth\s+resilience|mixed\s+methods\s+research|"
    r"digital\s+divide|digitisation\s+of\s+cultural\s+heritage|seci\s+model|walter\s+rodney"
    r")\b",
    re.IGNORECASE,
)

# High-precision direct publishing-practice title signal for L2 journals (recovers valid papers lacking abstracts!)
_STRONG_L2_PUB_TITLE_RE = re.compile(
    r"\b(?:"
    r"(?:journal|manuscript|open|double-?blind|single-?blind|structured|scientific|editorial|academic|scholarly|transparent|post-?publication|distributed)\s+peer\s+review|"
    r"peer\s+review\s+(?:process|reports?|comments?|labou?r|time|quality|checklist|bias|recognition|system|continuity|training|in\s+[\w\s]+journals?)|"
    r"(?:peer\s+)?reviewer\s+(?:recognition|participation|fatigue|selection|training|pool|continuity|disagreement|labou?r|workload|incentives?)|"
    r"retraction\s+(?:notices?|lag|rates?|patterns?|citations?|watch|guidelines?)|"
    r"retracted\s+(?:papers?|articles?|publications?)|time\s+to\s+retraction|"
    r"paper\s+mills?|predatory\s+(?:journals?|publishers?|publishing)|hijacked\s+journals?|"
    r"publication\s+(?:ethics|integrity|misconduct)|editorial\s+(?:board|office|polic(?:y|ies)|workflow|practice|process|labou?r|training|standards?)|"
    r"copyedit(?:ing|ors?)?|proofread(?:ing|ers?)?|typeset(?:ting)?|jats\s*xml|crossmark|crossref|"
    r"manuscript\s+(?:submission|rejection|handling|editing|processing|screening)|"
    r"journal\s+(?:management|editors?|indexing|discontinuation|quality|publishing|pricing|subscriptions?|internationalization|business\s+model|publishing\s+practice)|"
    r"open\s+access\s+(?:journals?|books?|monographs?|publishing|models?|initiatives?)|"
    r"diamond\s+(?:open\s+access|oa)|transformative\s+agreements?|read-?and-?publish|subscribe\s+to\s+open|"
    r"article\s+processing\s+charges?|book\s+processing\s+charges?|\bapcs?\b|\bbpcs?\b|"
    r"university\s+press(?:es)?|academic\s+publishers?|scholarly\s+publishers?|scholarly\s+publishing|academic\s+publishing|"
    r"book\s+(?:publishing|market|marketing|distribution|history|design|trade)|"
    r"publishing\s+(?:education|academy|industry|houses?|platforms?|strateg(?:y|ies)|polic(?:y|ies)|studies|ecosystems?|models?|workforce)|"
    r"preprint\s+(?:servers?|platforms?|posting|policies?)|"
    r"copyright\s+(?:law|licensing|retention|trade)|rights\s+retention|"
    r"bibliodiversity|multilingual\s+publishing|digital\s+scholarly\s+journals?"
    r")\b|"
    r"期刊管理|编辑实践|稿件审稿|同行评审|撤稿|论文工厂|掠夺性期刊|开放获取期刊|转换协议|出版教育|图书出版|大学出版社",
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
            compiled.append(re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE))
        else:
            compiled.append(re.compile(escaped, re.IGNORECASE))
    return compiled


_COMPILED_TOPICS: List[Tuple[str, str, List[re.Pattern]]] = [
    (code, name, _compile_phrase_patterns(phrases)) for code, name, phrases in TOPICS
]

_COMPILED_DOMAINS: List[Tuple[str, str, List[re.Pattern]]] = [
    (code, name, _compile_phrase_patterns(phrases)) for code, name, _desc, phrases in PUBLISHING_DOMAINS
]

_COMPILED_THEORIES: List[Tuple[str, str, str, str, List[re.Pattern]]] = [
    (code, name_zh, name_en, source_disc, _compile_phrase_patterns(phrases))
    for code, name_zh, name_en, source_disc, phrases in THEORIES
]

_COMPILED_METHODS: List[Tuple[str, str, List[re.Pattern]]] = [
    (code, name, [re.compile(p, re.IGNORECASE) for p in pats])
    for code, name, _desc, pats in RESEARCH_METHODS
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
    if re.search(r"\bpeer\s+review|\beditorial\b|\bworkflow\b|\bcopyedit|\btypeset|同行评审|编辑|流程", text, re.I):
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
    if re.search(r"\bjournal\s+(?:evaluation|ranking|management|selection|indexing|quality|impact|prestige|discontinuation)|期刊评价|期刊管理|期刊排名", text, re.I):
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
    if re.search(r"\bpolic(?:y|ies)\b|\bregulation\b|\bgovernance\b|\bfreedom\s+to\s+publish|\bcensorship\b|\btransformative\s+agreement|\bplan\s+s\b|\bpol[ií]ticas?\s+(?:p[uú]blicas?|editoria|de\s+acceso|de\s+acesso)|\bgovernan[cç]a|\bgobernanza|政策|监管|治理|自由|审查", text, re.I):
        return "policy_industry_governance"
    if re.search(r"\bcase\s+study\b|\bworkflow\b|\beditorial\s+practice|\binterview|\bsurvey\b|\bjournal\s+management|\bpeer\s+review\s+process|\bcopyedit|\btypeset|\bestudo\s+de\s+caso|\bestudio\s+de\s+caso|\bfluxo\s+editorial|\bgesti[oó]n\s+editorial|案例|实务|流程|访谈|调查|办刊", text, re.I):
        return "practice_workflow"
    if re.search(r"\btheory\b|\btheoretical\b|\bconceptual\b|\bcritical\b|\bframework\b|\bepistemic|\bpolitical\s+economy|\bbourdieu\b|\bteor[ií]a|\bcr[ií]tic[ao]|\bepistemolog|理论|概念|批判|框架", text, re.I):
        return "theory_critique"
    return "empirical_publishing_system"


def classify_work(work: Dict[str, Any], journal_layer: str = "core_seed") -> Dict[str, Any]:
    """Classify a work against the 9-domain publishing studies definition and 4 disciplinary boundaries."""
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

    is_placeholder = bool(_PLACEHOLDER_TITLE_RE.search(title)) or not title
    is_lib_only = bool(_LIB_ONLY_RE.search(title)) and not bool(_PUB_INTERFACE_ANCHOR_RE.search(title))
    is_grant_or_eval = bool(_GRANT_OR_EVAL_TITLE_RE.search(title))
    is_clinical_only = bool(_CLINICAL_ONLY_TITLE_RE.search(title)) and not bool(_PUB_INTERFACE_ANCHOR_RE.search(title))
    is_non_pub_tech = bool(_NON_PUB_TECH_NEWS_TITLE_RE.search(title)) and not bool(_PUB_INTERFACE_ANCHOR_RE.search(title))
    has_strong_l2_title = bool(_STRONG_L2_PUB_TITLE_RE.search(title))

    if is_placeholder:
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.99
        reason = "占位符或刊物前附/勘误类脏标题，予以排除"
    elif type_gate == "excluded":
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.95
        reason = "文献类型不在研究论文/综述准入范围"
    elif type_gate == "separate":
        suggested = "likely_excluded"
        scope_class = "policy_industry" if (a_hits or b_hits) else "exclude"
        confidence = 0.82
        reason = "社论、书评或刊物前附材料单独分流，不混入核心实证指标"
    elif is_lib_only:
        suggested = "likely_excluded"
        scope_class = "adjacent_theory_method"
        confidence = 0.90
        reason = "学科边界排除（≠图书馆学）：聚焦馆藏、编目或馆员信息服务，非出版内容生产与传播"
    elif is_non_pub_tech:
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.90
        reason = "学科边界排除（≠泛新闻/泛算法工程）：与出版物和出版活动无直接关联"
    elif is_clinical_only:
        suggested = "likely_excluded"
        scope_class = "adjacent_theory_method"
        confidence = 0.88
        reason = "学科边界排除：属临床/医学实验规范研究，未落回出版编辑流程"
    elif is_grant_or_eval and not (
        re.search(r"\b(?:journal\s+(?:publishing|management|discontinuation|editor)|publisher|book\s+publishing|open\s+access\s+(?:model|journal)|predatory\s+journal)\b", title, re.I)
    ):
        suggested = "likely_excluded"
        scope_class = "adjacent_theory_method"
        confidence = 0.90
        reason = "学科边界排除（≠科研评价/基金评审/他学科计量）：未以出版物或出版实践为核心对象"
    elif journal_layer == "core_seed":
        if c_hits and not (a_hits and b_hits):
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.62
            reason = "核心刊但出现计量/科研评价负向信号且缺少出版实践证据，转边界复核"
        else:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.85 if not c_hits else 0.70
            reason = "L1 核心出版学期刊论文，通过文献类型门与 4 条学科边界门"
    elif journal_layer == "comm_ssci_targeted":
        # L3 Communication & Cultural Sociology SSCI strict audit gate:
        # Title MUST anchor directly to publishing/books/digital reading/BookTok/online literature/scholarly publishing,
        # OR abstract must carry >= 2 strong publishing anchors while title has ZERO non-publishing media noise!
        title_l3_hit = bool(_L3_PUB_TITLE_RE.search(title))
        abs_l3_hits = _hits(_L3_PUB_TITLE_RE, abstract)
        non_pub_media_title = bool(_L3_NON_PUB_MEDIA_TITLE_RE.search(title))
        if non_pub_media_title and not title_l3_hit:
            suggested = "likely_excluded"
            scope_class = "exclude"
            confidence = 0.92
            reason = "L3 新传 SSCI 核查排除：标题属影视/社媒/政治传播或泛新闻议题，非出版物与出版实践研究"
        elif title_l3_hit:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.86
            reason = "L3 新传/文化 SSCI 定向核查通过：标题直接聚焦出版产业、数字阅读、有声书/电子书、网文或 BookTok/文学出版场域"
        elif len(abs_l3_hits) >= 2 and (a_hits or b_hits):
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.76
            reason = "L3 新传/文化 SSCI 定向核查通过：摘要多重命中核心出版形态与出版实践信号"
        elif len(abs_l3_hits) == 1 and a_hits and b_hits:
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.58
            reason = "L3 新传/文化 SSCI 仅摘要边缘提及出版词，转边界复核队列不计入核心"
        else:
            suggested = "likely_excluded"
            scope_class = "exclude"
            confidence = 0.88
            reason = "L3 新传/文化 SSCI 核查排除：正文未以出版活动或出版物为核心研究对象"
    elif journal_layer == "latam_ssci_targeted":
        # L4 Latin American Diamond-OA (ES/PT/EN) strict publishing-core audit gate
        title_l4_hit = bool(_L4_LATAM_PUB_TITLE_RE.search(title))
        abs_l4_hits = _hits(_L4_LATAM_PUB_TITLE_RE, abstract)
        non_pub_lib_title = bool(_L4_LATAM_NON_PUB_TITLE_RE.search(title))
        if non_pub_lib_title and not title_l4_hit:
            suggested = "likely_excluded"
            scope_class = "adjacent_theory_method"
            confidence = 0.90
            reason = "L4 拉美刊核查排除：标题属纯图书馆服务/档案学或他学科计量，非出版实践与学术期刊研究"
        elif title_l4_hit:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.85
            reason = "L4 拉美西葡语钻石 OA 刊核查通过：标题直接聚焦学术期刊、钻石 OA、同行评审、SciELO/Redalyc 或图书出版"
        elif len(abs_l4_hits) >= 2 and not non_pub_lib_title:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.74
            reason = "L4 拉美西葡语钻石 OA 刊核查通过：摘要多重命中西/葡语核心出版实体与出版实践信号"
        elif len(abs_l4_hits) == 1:
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.56
            reason = "L4 拉美刊仅摘要单次提及出版词，转边界复核不直接计入核心"
        else:
            suggested = "likely_excluded"
            scope_class = "exclude"
            confidence = 0.84
            reason = "L4 拉美刊核查排除：未以出版物、学术期刊或出版活动为核心研究对象"
    elif journal_layer == "africa_ssci_targeted":
        # L5 African Publishing & Scholarly Communication strict audit gate
        title_l5_hit = bool(_L5_AFRICA_PUB_TITLE_RE.search(title))
        abs_l5_hits = _hits(_L5_AFRICA_PUB_TITLE_RE, abstract)
        non_pub_africa_title = bool(_L5_AFRICA_NON_PUB_TITLE_RE.search(title))
        if non_pub_africa_title and not title_l5_hit:
            suggested = "likely_excluded"
            scope_class = "adjacent_theory_method"
            confidence = 0.90
            reason = "L5 非洲刊核查排除：标题属纯图书馆服务、档案/知识管理或非出版学科，非出版实践研究"
        elif title_l5_hit:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.85
            reason = "L5 非洲出版与学术交流刊核查通过：标题直接聚焦非洲学术出版、OA、机构库、掠夺性期刊或本土图书出版"
        elif len(abs_l5_hits) >= 2 and not non_pub_africa_title and (a_hits or b_hits):
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.74
            reason = "L5 非洲刊核查通过：摘要多重命中核心出版实体与学术出版实践信号"
        elif len(abs_l5_hits) == 1 and not non_pub_africa_title:
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.56
            reason = "L5 非洲刊仅摘要单次提及出版词，转边界复核不直接计入核心"
        else:
            suggested = "likely_excluded"
            scope_class = "exclude"
            confidence = 0.86
            reason = "L5 非洲刊核查排除：未以出版物、学术期刊或出版活动为核心研究对象"
    elif has_strong_l2_title and not is_grant_or_eval:
        # High-precision direct publishing-practice signal in title (works cleanly even when OpenAlex lacks abstract)
        if c_hits and not re.search(r"\b(?:peer\s+review|retract|predatory|publisher|university\s+press|copyedit|typeset|jats|diamond|transformative|book\s+publishing|publishing\s+education|editorial)\b", title, re.I):
            suggested = "borderline"
            scope_class = "borderline"
            confidence = 0.60
            reason = "交叉刊标题含出版词但伴随科研评价/计量信号，转边界复核"
        else:
            suggested = "core_candidate"
            scope_class = "core_publishing"
            confidence = 0.82
            reason = "交叉刊标题明确命中出版学核心实践（稿件审稿/撤稿/编校制作/出版商业或出版教育）"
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
        confidence = 0.86
        reason = "交叉刊中的科研评价/科学计量方法研究，归入相邻层"
    else:
        suggested = "likely_excluded"
        scope_class = "exclude"
        confidence = 0.74
        reason = "交叉刊未命中明确出版形态/行动者与出版实践环节"

    evaluation_target, evaluation_use = _infer_evaluation(text)
    if (
        journal_layer != "core_seed"
        and evaluation_target in {"researcher", "institution", "discipline", "country"}
        and suggested == "core_candidate"
        and not re.search(r"\b(?:peer\s+review|retract|predatory|publisher|university\s+press|copyedit|book\s+publishing|open\s+access\s+journal)\b", title, re.I)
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
    # Editorial typography varies across sources, including non-breaking hyphens.
    text = re.sub(r"(?i)training[-‐‑–—]data", "training data", text)
    for code, name, patterns in _COMPILED_TOPICS:
        hit_count = sum(1 for pat in patterns if pat.search(text))
        if hit_count:
            out.append((code, name, min(0.95, 0.55 + 0.1 * hit_count)))
    return out


def classify_domains(work: Dict[str, Any], journal_name: str = "") -> List[Tuple[str, str, float]]:
    """Map work to the 9 canonical publishing-studies domains (multi-label)."""
    text = f"{work.get('title') or ''}\n{work.get('abstract') or ''}"
    out: List[Tuple[str, str, float]] = []
    seen = set()
    for code, name, patterns in _COMPILED_DOMAINS:
        hit_count = sum(1 for pat in patterns if pat.search(text))
        if hit_count:
            out.append((code, name, min(0.95, 0.6 + 0.08 * hit_count)))
            seen.add(code)
    # Book History articles belong to D06 even when historical titles omit the word "history"
    if (journal_name or "").strip().lower() == "book history" and "D06" not in seen:
        out.append(("D06", "出版史与出版文化", 0.85))
    return out


def classify_methods(work: Dict[str, Any], journal_name: str = "") -> List[Tuple[str, str, float]]:
    """Map work to canonical publishing-studies research methods (M01-M08, multi-label)."""
    text = f"{work.get('title') or ''}\n{work.get('abstract') or ''}"
    out: List[Tuple[str, str, float]] = []
    seen = set()
    for code, name, patterns in _COMPILED_METHODS:
        hit_count = sum(1 for pat in patterns if pat.search(text))
        if hit_count:
            out.append((code, name, min(0.95, 0.62 + 0.09 * hit_count)))
            seen.add(code)
    if (journal_name or "").strip().lower() == "book history" and "M08" not in seen:
        out.append(("M08", "史料档案与理论概念建构", 0.72))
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
    """Persist rule boundary classification, 9 domains, topics, orientation, theories, and study countries.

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

    # 9 Core Publishing Studies Domains
    domains = classify_domains(work, work.get("journal_name") or "")
    conn.execute("DELETE FROM frontier_work_domains WHERE work_id = ?", (work_id,))
    for code, name, confidence in domains:
        conn.execute(
            """
            INSERT INTO frontier_work_domains (work_id, domain_code, domain_name, confidence, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (work_id, code, name, confidence, now),
        )

    # 8 Publishing Studies Research Methods
    methods = classify_methods(work, work.get("journal_name") or "")
    conn.execute("DELETE FROM frontier_work_methods WHERE work_id = ?", (work_id,))
    for code, name, confidence in methods:
        conn.execute(
            """
            INSERT INTO frontier_work_methods (work_id, method_code, method_name, confidence, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (work_id, code, name, confidence, now),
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

    # Theories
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

    # Study-object countries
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
