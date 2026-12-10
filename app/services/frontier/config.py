"""Configuration, taxonomy, theories, and boundary rules for the publishing-studies frontier workspace."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

WORKSPACE_VERSION = "0.5.0"
BOUNDARY_RULES_VERSION = "0.5.0"
QUERY_PACK_VERSION = "0.5.0"

# Targeted OpenAlex title_and_abstract queries for L3 Communication & Cultural Sociology SSCI journals.
# Split into 2 clean batches so OpenAlex never truncates long OR queries.
L3_COMM_TARGETED_QUERIES: List[str] = [
    '"book publishing"|"publishing industry"|"publishing house"|"scholarly publishing"|"academic publishing"|"digital publishing"|"self-publishing"|"university press"|"open access publishing"|"book market"|"book trade"',
    '"audiobook"|"audiobooks"|"e-book"|"ebook"|"bookshop"|"bookstore"|"web novel"|"online literature"|"booktok"|"booktube"|"bookstagram"|"literary agent"|"wattpad"|"goodreads"|"kindle"|"print culture"',
]

# OpenAlex source IDs and ISSNs verified against OpenAlex API.
JOURNALS: List[Dict[str, Any]] = [
    {
        "openalex_source_id": "S29676049",
        "issn": "0953-1513",
        "name": "Learned Publishing",
        "name_zh": "学术出版",
        "layer": "core_seed",
        "enabled": 1,
        "note": "当代核心学术出版实践刊（Wiley / ALPSP）",
    },
    {
        "openalex_source_id": "S13921844",
        "issn": "1198-9742",
        "name": "Journal of Scholarly Publishing",
        "name_zh": "学术出版杂志",
        "layer": "core_seed",
        "enabled": 1,
        "note": "大学出版社、人文社科专著与编辑实务",
    },
    {
        "openalex_source_id": "S16603589",
        "issn": "1053-8801",
        "name": "Publishing Research Quarterly",
        "name_zh": "出版研究季刊",
        "layer": "core_seed",
        "enabled": 1,
        "note": "图书出版、数字出版与出版业经济",
    },
    {
        "openalex_source_id": "S2738164666",
        "issn": "2048-7754",
        "name": "Insights: The UKSG Journal",
        "name_zh": "UKSG 学术信息洞察",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "出版商与图书馆双边刊，经非图书馆学门控严筛出版实践文",
    },
    {
        "openalex_source_id": "S105231406",
        "issn": "1080-2711",
        "name": "Journal of Electronic Publishing",
        "name_zh": "电子出版杂志",
        "layer": "core_seed",
        "enabled": 1,
        "note": "数字学术出版、开放专著与大学出版社转型",
    },
    {
        "openalex_source_id": "S2738007992",
        "issn": "2304-6775",
        "name": "Publications",
        "name_zh": "出版学开放期刊",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "跨界开放刊，严筛排除纯文献计量综述与图书馆编目服务",
    },
    {
        "openalex_source_id": "S4210214616",
        "issn": "0957-9656",
        "name": "Logos",
        "name_zh": "国际出版界论坛",
        "layer": "core_seed",
        "enabled": 1,
        "note": "全球图书与学术出版产业、版权与政策",
    },
    {
        "openalex_source_id": "S149807985",
        "issn": "1098-7371",
        "name": "Book History",
        "name_zh": "书籍史",
        "layer": "core_seed",
        "enabled": 1,
        "note": "出版史与出版文化核心刊（前台可一键排除看纯当代前沿）",
    },
    {
        "openalex_source_id": "S148561398",
        "issn": "0138-9130",
        "name": "Scientometrics",
        "name_zh": "科学计量学",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "A×B−C 过滤（排除纯指标与他学科计量）",
    },
    {
        "openalex_source_id": "S4210195326",
        "issn": "2641-3337",
        "name": "Quantitative Science Studies",
        "name_zh": "定量科学研究",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "A×B−C 过滤（开放科学基础设施与出版实践）",
    },
    {
        "openalex_source_id": "S205292342",
        "issn": "1751-1577",
        "name": "Journal of Informetrics",
        "name_zh": "信息计量学杂志",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "A×B−C 过滤（排除纯计量模型）",
    },
    {
        "openalex_source_id": "S16793705",
        "issn": "0958-2029",
        "name": "Research Evaluation",
        "name_zh": "科研评价",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "A×B−C 过滤（仅留期刊/出版治理实践）",
    },
    {
        "openalex_source_id": "S939220348",
        "issn": "0258-3127",
        "name": "European Science Editing",
        "name_zh": "欧洲科学编辑",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "编辑实践与出版规范",
    },
    {
        "openalex_source_id": "S2739153651",
        "issn": "2287-7835",
        "name": "Science Editing",
        "name_zh": "科学编辑",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "东亚与非欧美编辑实践视角",
    },
    {
        "openalex_source_id": "S2736656839",
        "issn": "2162-3309",
        "name": "Journal of Librarianship and Scholarly Communication",
        "name_zh": "图书馆学与学术传播杂志",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "学术传播、钻石 OA 与图书馆出版实践",
    },
    {
        "openalex_source_id": "S4210167556",
        "issn": "2058-8615",
        "name": "Research Integrity and Peer Review",
        "name_zh": "科研诚信与同行评审",
        "layer": "adjacent_filtered",
        "enabled": 1,
        "note": "同行评审、科研诚信与出版治理",
    },
    # ---- L3: Communication & Cultural Sociology SSCI (Targeted Retrieval + Strict Audit) ----
    {
        "openalex_source_id": "S88603889",
        "issn": "1461-4448",
        "name": "New Media & Society",
        "name_zh": "新媒体与社会",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI Q1 · 定向检索电子书、有声书订阅、数字阅读与平台化出版",
    },
    {
        "openalex_source_id": "S18522216",
        "issn": "0163-4437",
        "name": "Media, Culture & Society",
        "name_zh": "媒介、文化与社会",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI Q1 · 定向检索出版产业政治经济学、网络文学与出版集团",
    },
    {
        "openalex_source_id": "S46576051",
        "issn": "1354-8565",
        "name": "Convergence",
        "name_zh": "媒介融合",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI Q1 · 定向检索社交作者、跨媒介出版与数字阅读平台",
    },
    {
        "openalex_source_id": "S70010600",
        "issn": "1369-118X",
        "name": "Information, Communication & Society",
        "name_zh": "信息、传播与社会",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI Q1 · 定向检索数字阅读平台、开放知识与出版生态治理",
    },
    {
        "openalex_source_id": "S2764570952",
        "issn": "2056-3051",
        "name": "Social Media + Society",
        "name_zh": "社交媒体与社会",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI Q1 · 定向检索 BookTok / BookTube 图书社交营销与出版商协作",
    },
    {
        "openalex_source_id": "S191319304",
        "issn": "1932-8036",
        "name": "International Journal of Communication",
        "name_zh": "国际传播杂志",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "新传 SSCI · 定向检索学术出版基础设施、开放获取与跨国图书市场",
    },
    {
        "openalex_source_id": "S98355519",
        "issn": "0304-422X",
        "name": "Poetics",
        "name_zh": "诗学（文化消费与场域）",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "文化社会学 SSCI Q1 · 定向检索出版场域、图书市场与文学奖项象征经济",
    },
    {
        "openalex_source_id": "S69220080",
        "issn": "1749-9755",
        "name": "Cultural Sociology",
        "name_zh": "文化社会学",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "文化社会学 SSCI · 定向检索自助出版正当化、翻译象征资本与独立出版",
    },
    {
        "openalex_source_id": "S44753038",
        "issn": "1367-5494",
        "name": "European Journal of Cultural Studies",
        "name_zh": "欧洲文化研究杂志",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "文化传播 SSCI Q1 · 定向检索 BookTok、电子书经济与阅读文化",
    },
    {
        "openalex_source_id": "S87403961",
        "issn": "1754-4750",
        "name": "Chinese Journal of Communication",
        "name_zh": "中国传播学刊",
        "layer": "comm_ssci_targeted",
        "enabled": 1,
        "note": "区域新传 SSCI · 定向检索中国数字出版、网络文学与印刷版权史",
    },
]

SCOPE_MODES = {
    "filtered": "L1 + L2 + L3 过滤（推荐）",
    "strict": "严格 L1 核心刊",
    "reference": "全量 L1 + L2 + L3 参照",
}

DOCUMENT_TYPES = {
    "article": "期刊论文",
    "review": "综述",
    "editorial": "社论/编者按",
    "book-review": "书评",
    "paratext": "刊物前附/目录",
    "book": "图书",
    "book-chapter": "图书章节",
    "preprint": "预印本",
    "proceedings-article": "会议论文",
    "dataset": "数据集",
    "report": "研究报告",
    "other": "其他",
}

RESEARCH_ORIENTATIONS = {
    "practice_workflow": "实践案例与工作流",
    "policy_industry_governance": "政策与行业治理",
    "empirical_publishing_system": "出版系统实证",
    "theory_critique": "理论建构与批判",
}

GEOGRAPHY_SCHEMES = {
    "china_separate": "UNCTAD（中国单列对照）",
    "unctad_binary": "UNCTAD 标准南北二分",
    "wb_income": "世界银行收入分组",
}

ANALYTICAL_GROUPS = {
    "global_north": "全球北方",
    "global_south_excluding_china": "全球南方（不含中国）",
    "china": "中国",
    "global_south": "全球南方",
    "high_income": "高收入经济体",
    "middle_low_income": "中低收入经济体",
    "other_or_unspecified": "其他/未判定",
}

# Dimension A (strong, publishing-entity/form specific — prevents bare "journal" from hijacking Scientometrics).
RULE_A_STRONG_PATTERNS = [
    r"\bpublishers?\b",
    r"\bpublishing\s+(?:houses?|industr(?:y|ies)|compan(?:y|ies)|groups?|ecosystems?|models?|platforms?|markets?|sectors?|systems?|practices?)\b",
    r"\bscholarly\s+publishing\b",
    r"\bacademic\s+publishing\b",
    r"\bscientific\s+publishing\b",
    r"\bbook\s+publishing\b",
    r"\bdigital\s+publishing\b",
    r"\beducational\s+publishing\b",
    r"\bopen\s+access\s+(?:journals?|books?|publishing|monographs?)\b",
    r"\buniversity\s+press(?:es)?\b",
    r"\bimprints?\b",
    r"\beditorial\s+boards?\b",
    r"\bjournal\s+editors?\b",
    r"\beditors?-in-chief\b",
    r"\bmanaging\s+editors?\b",
    r"\bbooksellers?\b",
    r"\bbookstores?\b",
    r"\bliterary\s+agents?\b",
    r"\bscholarly\s+journals?\b",
    r"\bacademic\s+journals?\b",
    r"\bmega-?journals?\b",
    r"\bpredatory\s+(?:journals?|publishers?)\b",
    r"\bhybrid\s+journals?\b",
    r"\bmonographs?\b",
    r"\btextbooks?\b",
    r"\be-?books?\b",
    r"\baudiobooks?\b",
    r"\bpreprint\s+(?:servers?|platforms?|repositories)\b",
    r"\bjournal\s+(?:management|governance|operations?|policies?|publishing)\b",
    r"出版商",
    r"出版社",
    r"大学出版社",
    r"出版集团",
    r"学术出版",
    r"图书出版",
    r"数字出版",
    r"学术期刊",
    r"科技期刊",
    r"掠夺性期刊",
    r"预印本平台",
    r"专著",
    r"有声书",
    r"编委会?",
]

# Mild A patterns accepted for core_seed journals where context is already publishing.
RULE_A_BROAD_PATTERNS = RULE_A_STRONG_PATTERNS + [
    r"\bjournals?\b",
    r"\bpublishing\b",
    r"\bbooks?\b",
    r"出版",
    r"期刊",
    r"图书",
]

# Dimension B: concrete publishing practices, workflows, business models, and governance.
# Note: bare "distribution" is intentionally excluded to avoid matching "citation distribution" in Scientometrics.
RULE_B_PATTERNS = [
    r"\bpeer\s+review(?:ers?|ing)?\b",
    r"\bopen\s+peer\s+review\b",
    r"\beditorial\s+(?:polic(?:y|ies)|workflows?|decisions?|practices?|processes?|standards?|labor|labour|board)\b",
    r"\bmanuscript\s+(?:submission|handling|processing|screening|rejection|acceptance)\b",
    r"\bcopyediting\b",
    r"\btypesetting\b",
    r"\bretract(?:ed|ions?)\b",
    r"\bpaper\s+mills?\b",
    r"\bpublication\s+ethics\b",
    r"\bresearch\s+integrity\b",
    r"\bbusiness\s+models?\b",
    r"\btransformative\s+agreements?\b",
    r"\bread-?and-?publish\b",
    r"\bsubscribe\s+to\s+open\b|\bs2o\b",
    r"\bjournal\s+subscriptions?\b|\bsubscription\s+(?:models?|pricing|fees?)\b",
    r"\barticle\s+processing\s+charges?\b",
    r"\bbook\s+processing\s+charges?\b",
    r"\bapc(?:s)?\b",
    r"\bbpc(?:s)?\b",
    r"\bdiamond\s+open\s+access\b|\bgold\s+open\s+access\b|\bhybrid\s+open\s+access\b|\bgreen\s+open\s+access\b",
    r"\bopen\s+access\b",
    r"\bcopyright(?:s)?\b",
    r"\bcreative\s+commons\b|\blicen[cs](?:e|es|ing)\b",
    r"\bmetadata\b",
    r"\bpersistent\s+identifiers?\b|\bdoi(?:s)?\b|\borcid\b",
    r"\b(?:book|journal|content|print|digital|publishing)\s+distribution\b|\bdistribution\s+channels?\b",
    r"\bbook\s+marketing\b|\bdiscoverability\b",
    r"\bai\s+disclos(?:ure|ing)\b|\bgenerative\s+ai\b.*\b(?:publish|journal|editorial|review|author)\b",
    r"\bjournal\s+(?:management|evaluation|ranking|selection|indexing|metrics?\s+manipulation|governance)\b",
    r"\btranslation\s+rights?\b|\bcopyright\s+trade\b",
    r"\bbibliodiversity\b|\bmultilingual\s+publishing\b",
    r"\bpredatory\s+publishing\b",
    r"转换协议",
    r"同行评审",
    r"审稿",
    r"编辑政策",
    r"编辑流程",
    r"撤稿",
    r"论文工厂",
    r"出版伦理",
    r"商业模式",
    r"开放获取",
    r"钻石\s*OA",
    r"版权",
    r"许可协议",
    r"元数据",
    r"图书发行",
    r"图书营销",
    r"期刊评价",
    r"期刊管理",
    r"办刊",
]

# Dimension C: negative signals indicating pure scientometrics / evaluation methods / non-publishing topics.
RULE_C_PATTERNS = [
    r"\bbibliometric\s+(?:analysis|study|review|mapping|overview|survey)\s+of\b",
    r"\bscientometric\s+(?:analysis|study|review|mapping|overview|survey)\s+of\b",
    r"\bh-?index\b",
    r"\bg-?index\b",
    r"\bcitation\s+(?:normalization|weighting|distribution|network\s+clustering|prediction\s+model)\b",
    r"\bpatent\s+(?:bibliometric|citation|analysis|mapping)\b",
    r"\buniversity\s+rankings?\b",
    r"\bresearch\s+performance\b",
    r"\bresearch\s+assessment\b",
    r"\bfunding\s+allocation\b",
    r"\bcareer\s+(?:evaluation|progression|assessment)\b",
    r"\bfaculty\s+(?:evaluation|promotion)\b",
    r"\bbenchmark\s+(?:score|dataset|evaluation)\b",
    r"\bnlp\s+model\b",
    r"\bco-?citation\s+clustering\s+algorithm\b",
    r"文献计量.*(?:分析|研究|综述|图谱)",
    r"科学计量.*(?:分析|研究|综述|图谱)",
    r"高校排名",
    r"科研绩效",
    r"人才晋升",
    r"指标构建",
    r"专利计量",
]

# 28 explainable publishing-studies topics (ASCII tokens are compiled with word boundaries in scope.py).
TOPICS: List[Tuple[str, str, List[str]]] = [
    ("T01", "学术出版与学术交流", ["academic publishing", "scholarly communication", "scholarly publishing", "学术出版", "学术交流"]),
    ("T02", "期刊运营与编辑实践", ["journal management", "editorial practice", "editorial board", "journal editor", "managing editor", "copyediting", "proofreading", "editorial office", "期刊管理", "编辑实践", "办刊", "编校"]),
    ("T03", "同行评审与审稿治理", ["peer review", "open peer review", "peer reviewer", "refereeing", "reviewer recognition", "同行评审", "审稿"]),
    ("T04", "开放获取与转换协议", ["open access", "diamond open access", "transformative agreement", "subscribe to open", "plan s", "开放获取", "转换协议"]),
    ("T05", "APC、BPC 与出版经济", ["apc", "apcs", "bpc", "article processing charge", "book processing charge", "publishing economics", "subscription pricing", "出版经济", "论文处理费"]),
    ("T06", "大学出版社与专著出版", ["university press", "monograph", "scholarly book", "open monograph", "大学出版社", "专著出版"]),
    ("T07", "图书市场、发行与营销", ["book market", "book distribution", "bookseller", "bookstore", "book marketing", "booktok", "book trade", "图书市场", "图书发行", "图书营销"]),
    ("T08", "制作技术、电子书与数字平台", ["audiobook", "e-book", "ebook", "digital publishing", "publishing platform", "electronic publishing", "typesetting", "jats", "epub", "print-on-demand", "book design", "有声书", "数字出版", "电子书", "出版平台", "数字排版"]),
    ("T09", "AI 与出版工作流", ["artificial intelligence", "generative ai", "large language model", "chatgpt", "llm", "machine learning", "人工智能", "生成式", "大模型"]),
    ("T10", "AI 版权、授权与披露", ["ai licensing", "ai disclosure", "text and data mining", "training data", "ai policy", "ai guidelines", "人工智能版权", "语料授权", "AI披露"]),
    ("T11", "学术诚信、撤稿与论文工厂", ["research integrity", "publication ethics", "retraction", "paper mill", "predatory journal", "predatory publishing", "plagiarism", "学术诚信", "撤稿", "论文工厂", "掠夺性期刊"]),
    ("T12", "期刊评价的出版效应", ["journal evaluation", "journal ranking", "impact factor", "jif", "journal indexing", "journal prestige", "期刊评价", "期刊排名", "影响因子"]),
    ("T13", "科研评价改革的出版影响", ["dora", "coara", "responsible metrics", "research evaluation reform", "科研评价改革", "负责任评价"]),
    ("T14", "平台化与基础设施权力", ["platformization", "infrastructural power", "platform capitalism", "oligopoly", "vertical integration", "market concentration", "平台化", "基础设施权力", "出版垄断"]),
    ("T15", "元数据、DOI 与可发现性", ["metadata", "doi", "crossref", "orcid", "discoverability", "persistent identifier", "indexing", "元数据", "可发现性"]),
    ("T16", "版权、许可与翻译贸易", ["copyright", "creative commons", "licensing", "rights retention", "translation rights", "copyright trade", "版权", "许可协议", "翻译版权"]),
    ("T17", "全球南方出版机构", ["global south", "developing countries", "sub-saharan africa", "latin america", "scielo", "redalyc", "ajol", "全球南方", "非洲出版", "拉美出版"]),
    ("T18", "全球北方与欧美出版生态", ["global north", "north america", "western europe", "uk publishing", "us publishing", "european publishing", "全球北方", "欧美出版"]),
    ("T19", "知识主权、语言与多语种", ["knowledge sovereignty", "data sovereignty", "multilingual", "bibliodiversity", "linguistic diversity", "non-english", "local language", "知识主权", "数据主权", "多语种", "文献多样性"]),
    ("T20", "出版政策、自由与审查", ["publishing policy", "freedom to publish", "censorship", "open science policy", "public funding", "出版政策", "出版自由", "审查"]),
    ("T21", "教育出版与教材治理", ["educational publishing", "textbook", "open educational resources", "oer", "教育出版", "教材"]),
    ("T22", "阅读、读者与图书文化", ["reading culture", "book culture", "readership", "book club", "literary market", "reading habits", "阅读文化", "读者", "图书文化"]),
    ("T23", "出版史与书籍史", ["book history", "publishing history", "print culture", "history of the book", "printing press", "出版史", "书籍史", "印刷文化"]),
    ("T24", "编辑劳动、出版教育与职业", ["editorial labor", "editorial labour", "publishing labor", "freelance editor", "publishing workforce", "diversity in publishing", "publishing education", "editorial training", "editor training", "编辑劳动", "出版职业", "出版教育", "编辑培训"]),
    ("T25", "图书馆、馆藏与学术交流", ["academic library", "research library", "collection management", "library publishing", "consortium", "图书馆出版", "馆藏", "联盟采购"]),
    ("T26", "预印本、仓储与开放基础设施", ["preprint", "institutional repository", "open infrastructure", "open science", "arxiv", "biorxiv", "预印本", "机构知识库", "开放基础设施"]),
    ("T27", "跨国出版与知识流动", ["international publishing", "transnational publishing", "knowledge flow", "internationalization", "global circulation", "国际出版", "知识流动", "国际化"]),
    ("T28", "出版学研究方法与元研究", ["publishing studies", "meta-research", "research methods", "systematic review", "scoping review", "出版学", "元研究", "研究方法"]),
]

# 9 Core Publishing Studies Domains (aligned with canonical disciplinary definition).
PUBLISHING_DOMAINS: List[Tuple[str, str, str, List[str]]] = [
    (
        "D01",
        "出版基础理论",
        "概念、功能、要素、发展规律及出版与社会政治经济文化技术关系",
        [
            "publishing theory", "publishing studies", "scholarly communication", "publishing ecosystem",
            "publishing system", "bibliodiversity", "knowledge sovereignty", "knowledge commons",
            "political economy of publishing", "gatekeeping", "communications circuit", "field theory",
            "epistemic injustice", "publishing industry", "出版基础理论", "出版规律", "出版生态", "知识传播",
        ],
    ),
    (
        "D02",
        "编辑与内容生产",
        "选题策划、组稿、审读与同行评审、编辑加工、校对、装帧设计",
        [
            "peer review", "open peer review", "reviewer", "editorial board", "editorial practice",
            "editorial office", "editorial workflow", "journal editor", "managing editor", "copyediting",
            "proofreading", "manuscript", "commissioning", "acquisition editor", "book design",
            "cover design", "editing", "审稿", "同行评审", "选题", "组稿", "编校", "校对", "装帧",
        ],
    ),
    (
        "D03",
        "出版物制作与复制",
        "印刷、装订、复制技术、数字排版、XML/JATS、按需出版、电子书与有声书制作",
        [
            "typesetting", "printing", "printing press", "print-on-demand", "print on demand", "binding",
            "typography", "jats", "xml", "epub", "production workflow", "ebook production",
            "audiobook production", "crossref", "crossmark", "metadata", "doi", "排版", "印刷", "装订", "按需出版",
        ],
    ),
    (
        "D04",
        "发行与市场营销",
        "流通渠道、书店与电商发行、读者需求、市场调查、营销策略、品牌与公关",
        [
            "bookseller", "bookstore", "book market", "book marketing", "book distribution",
            "distribution channel", "book trade", "booktok", "readership", "reading culture",
            "book culture", "book club", "discoverability", "retail", "book export", "sales",
            "subscription pricing", "market survey", "发行", "书店", "图书市场", "营销", "读者需求",
        ],
    ),
    (
        "D05",
        "出版经营与管理",
        "出版社组织、战略、成本核算、质量管理、版权贸易、集团化经营、产业政策与期刊管理",
        [
            "university press", "academic publisher", "publishing house", "publishing group",
            "business model", "transformative agreement", "read-and-publish", "subscribe to open",
            "apc", "bpc", "article processing charge", "book processing charge", "oligopoly",
            "market concentration", "merger", "journal management", "journal strategy", "publishing policy",
            "public funding", "copyright trade", "translation rights", "sustainability",
            "出版经营", "出版管理", "版权贸易", "商业模式", "转换协议", "集团化", "产业政策",
        ],
    ),
    (
        "D06",
        "出版史与出版文化",
        "书籍史、出版机构史、编辑家与出版家、阅读史及出版在文明发展中的作用",
        [
            "book history", "publishing history", "print culture", "history of the book",
            "history of publishing", "history of reading", "literary agent", "early modern",
            "nineteenth century", "eighteenth century", "twentieth century", "historical press",
            "manuscript culture", "periodical history", "出版史", "书籍史", "阅读史", "印刷文化",
        ],
    ),
    (
        "D07",
        "出版法规与伦理",
        "著作权法、出版管理条例、内容规范、合同制度、版权保护、出版职业道德与撤稿治理",
        [
            "copyright", "licensing", "creative commons", "rights retention", "fair use",
            "publishing regulation", "censorship", "freedom to publish", "contract",
            "publication ethics", "research integrity", "retraction", "paper mill", "plagiarism",
            "predatory journal", "predatory publishing", "ai disclosure", "ai policy", "cope",
            "著作权", "版权", "出版法规", "出版伦理", "撤稿", "论文工厂", "掠夺性期刊",
        ],
    ),
    (
        "D08",
        "数字出版与融合出版",
        "电子书、数据库、网络文学、有声出版、数字阅读平台、AI 辅助出版与媒体融合",
        [
            "digital publishing", "electronic publishing", "e-book", "ebook", "audiobook",
            "web fiction", "online fiction", "publishing platform", "digital reading",
            "open access", "diamond open access", "preprint", "generative ai", "large language model",
            "artificial intelligence", "chatgpt", "platformization", "media convergence",
            "数字出版", "融合出版", "电子书", "有声书", "网络文学", "开放获取", "人工智能",
        ],
    ),
    (
        "D09",
        "出版教育与人才培养",
        "编辑出版专业教育、职业能力、继续教育、编辑劳动与行业人才发展",
        [
            "publishing education", "publishing program", "editorial training", "editor training",
            "reviewer training", "publishing workforce", "editorial labor", "editorial labour",
            "publishing labor", "freelance editor", "career in publishing", "publishing professionals",
            "publishing academy", "curriculum", "professional development",
            "出版教育", "人才培养", "编辑培训", "出版职业", "编辑劳动",
        ],
    ),
]

PUBLISHING_DOMAIN_LABELS: Dict[str, str] = {code: name for code, name, _, _ in PUBLISHING_DOMAINS}

# 24 core theoretical frameworks tracked in Module 6 (Knowledge Flow).
# Tuple: (code, name_zh, name_en, source_discipline, patterns)
THEORIES: List[Tuple[str, str, str, str, List[str]]] = [
    ("TH01", "场域理论与象征资本（Bourdieu）", "Field Theory & Symbolic Capital", "社会学", ["bourdieu", "field theory", "symbolic capital", "cultural capital", "consecration", "场域理论", "象征资本"]),
    ("TH02", "平台化与平台资本主义", "Platformization & Platform Capitalism", "传播学/媒介研究", ["platformization", "platform capitalism", "platform governance", "platform power", "平台化", "平台资本主义"]),
    ("TH03", "守门理论与算法守门", "Gatekeeping & Algorithmic Gatekeeping", "新闻传播学", ["gatekeeping", "gatekeeper", "algorithmic gatekeeping", "editorial gatekeeping", "守门理论", "守门人"]),
    ("TH04", "中心—边缘与依附/世界体系", "Center-Periphery & World-Systems", "社会学/发展研究", ["center-periphery", "centre-periphery", "core-periphery", "world-systems", "dependency theory", "中心-边缘", "中心边缘", "依附理论"]),
    ("TH05", "认知正义与去殖民研究", "Epistemic Injustice & Decoloniality", "哲学/后殖民研究", ["epistemic injustice", "epistemic justice", "decolonial", "decolonizing", "epistemicide", "cognitive justice", "认知正义", "认知不公", "去殖民"]),
    ("TH06", "知识公地与公共品理论", "Knowledge Commons & Public Goods", "经济学/公共管理", ["knowledge commons", "scholarly commons", "public good", "ostrom", "commons governance", "知识公地", "公共品"]),
    ("TH07", "行动者网络理论与 STS 基础设施", "ANT & STS Infrastructure Studies", "STS/科技哲学", ["actor-network", "latour", "infrastructure studies", "infrastructural power", "sociotechnical", "行动者网络", "社会技术"]),
    ("TH08", "传播政治经济学与寡头垄断", "Political Economy & Publishing Oligopoly", "传播政治经济学", ["political economy", "oligopoly", "academic capitalism", "commodification", "enclosure", "政治经济学", "学术资本主义", "寡头垄断"]),
    ("TH09", "制度理论与组织同构", "Institutional Theory & Isomorphism", "组织管理学", ["institutional theory", "isomorphism", "institutional logics", "neo-institutional", "制度理论", "组织同构", "制度逻辑"]),
    ("TH10", "文献多样性（Bibliodiversity）", "Bibliodiversity", "出版学/图书馆学", ["bibliodiversity", "linguistic diversity", "multilingualism", "epistemic diversity", "文献多样性", "语言多样性"]),
    ("TH11", "默顿规范与开放科学范式", "Mertonian Norms & Open Science", "科学社会学", ["merton", "mertonian", "matthew effect", "ethos of science", "communalism", "马太效应", "默顿", "科学规范"]),
    ("TH12", "创新扩散理论（Rogers）", "Diffusion of Innovations", "传播学/管理学", ["diffusion of innovation", "diffusion of innovations", "everett rogers", "adoption curve", "创新扩散"]),
    ("TH13", "技术接受模型（TAM / UTAUT）", "Technology Acceptance Model", "信息系统/管理学", ["technology acceptance", "utaut", "perceived usefulness", "技术接受模型"]),
    ("TH14", "信息不平等与数字鸿沟", "Information Inequality & Digital Divide", "信息科学/社会学", ["digital divide", "information inequality", "knowledge divide", "access gap", "数字鸿沟", "信息不平等"]),
    ("TH15", "双边市场与出版经济学", "Two-Sided Markets & Platform Economics", "经济学", ["two-sided market", "multi-sided market", "price elasticity", "market power", "transaction cost", "双边市场", "交易成本"]),
    ("TH16", "知识主权与数据主权", "Knowledge & Data Sovereignty", "法学/国际关系", ["knowledge sovereignty", "data sovereignty", "digital sovereignty", "indigenous data", "知识主权", "数据主权"]),
    ("TH17", "媒介生态与印刷文化史", "Media Ecology & Print Culture", "历史学/媒介研究", ["print culture", "darnton", "communications circuit", "media ecology", "materiality of the book", "印刷文化", "传播循环"]),
    ("TH18", "社会网络与社会资本理论", "Social Network & Social Capital", "社会学/网络科学", ["social capital", "structural holes", "brokerage", "co-authorship network", "社会资本", "结构洞"]),
    ("TH19", "同行评审偏见与问责治理", "Peer Review Bias & Accountability", "科学社会学/伦理学", ["publication bias", "confirmation bias", "prestige bias", "peer review bias", "gender bias in peer review", "发表偏倚", "审稿偏见"]),
    ("TH20", "信任标记与科研诚信治理", "Markers of Trust & Integrity Governance", "伦理学/科学治理", ["markers of trust", "trustworthiness", "epistemic trust", "research misconduct", "信任标记", "科研失信"]),
    ("TH21", "版权法、合理使用与开放许可", "Copyright Theory & Open Licensing", "法学/知识产权", ["fair use", "fair dealing", "copyright law", "rights retention", "copyleft", "intellectual property rights", "合理使用", "知识产权"]),
    ("TH22", "翻译研究与跨文化知识旅行", "Translation Studies & Travelling Concepts", "翻译学/比较文学", ["travelling concepts", "traveling concepts", "translation flow", "translation studies", "cultural translation", "概念旅行", "翻译研究"]),
    ("TH23", "劳动过程与创意劳动理论", "Editorial & Creative Labor Theory", "劳动社会学/媒介研究", ["creative labor", "creative labour", "invisible labor", "invisible labour", "precarious work", "emotional labor", "创意劳动", "隐形劳动"]),
    ("TH24", "价值链与商业模式创新", "Value Chain & Business Model Innovation", "战略管理学", ["value chain", "business model innovation", "disintermediation", "reintermediation", "价值链", "商业模式创新"]),
]

# 9 frontier concepts tracked for L2 -> L1 diffusion lag in Module 6.
DIFFUSION_CONCEPTS: List[Tuple[str, str, List[str]]] = [
    ("C01", "生成式 AI / LLM", ["generative ai", "large language model", "chatgpt", "gpt-4", "llm"]),
    ("C02", "钻石 OA（Diamond OA）", ["diamond open access", "diamond oa", "non-commercial open access"]),
    ("C03", "论文工厂（Paper Mills）", ["paper mill", "paper mills"]),
    ("C04", "预印本（Preprints）", ["preprint", "preprints", "biorxiv", "medrxiv"]),
    ("C05", "转换协议（Transformative Agreements）", ["transformative agreement", "read and publish", "read-and-publish"]),
    ("C06", "文献多样性（Bibliodiversity）", ["bibliodiversity", "linguistic diversity", "multilingual publishing"]),
    ("C07", "科研评价改革（DORA / CoARA）", ["coara", "dora", "responsible metrics", "research assessment reform"]),
    ("C08", "AI 披露与信任标记", ["ai disclosure", "markers of trust", "ai policy", "ai guidelines"]),
    ("C09", "开放同行评审（Open Peer Review）", ["open peer review", "transparent peer review"]),
]

BIG5_PUBLISHER_KEYWORDS = (
    "elsevier",
    "relx",
    "springer",
    "nature portfolio",
    "biomed central",
    "wiley",
    "taylor & francis",
    "informa",
    "routledge",
    "sage",
)

UNIVERSITY_PRESS_KEYWORDS = (
    "university press",
    "mit press",
    "michigan publishing",
    "johns hopkins",
    "oxford university",
    "cambridge university",
    "toronto press",
    "chicago press",
    "duke university",
    "harvard university",
)

SOCIETY_NONPROFIT_KEYWORDS = (
    "alpsp",
    "uksg",
    "ubiquity",
    "ease",
    "korean council of science editors",
    "pacific university",
    "society",
    "association",
    "institute",
    "council",
    "academy",
    "scielo",
    "redalyc",
    "ajol",
    "public knowledge project",
)

COMMERCIAL_OA_KEYWORDS = (
    "mdpi",
    "frontiers",
    "hindawi",
    "de gruyter",
    "brill",
    "emerald",
    "wolters kluwer",
)


def classify_publisher_group(publisher_name: str, journal_name: str = "") -> str:
    text = f"{publisher_name or ''} {journal_name or ''}".lower()
    if any(k in text for k in UNIVERSITY_PRESS_KEYWORDS):
        return "university_press"
    if any(k in text for k in BIG5_PUBLISHER_KEYWORDS):
        return "big5_commercial"
    if any(k in text for k in COMMERCIAL_OA_KEYWORDS):
        return "other_commercial"
    if any(k in text for k in SOCIETY_NONPROFIT_KEYWORDS):
        return "society_nonprofit"
    return "other"


PUBLISHER_GROUP_LABELS = {
    "big5_commercial": "五大商业出版集团",
    "university_press": "大学出版社",
    "society_nonprofit": "学会/非营利与区域平台",
    "other_commercial": "其他商业/OA 出版商",
    "other": "其他/未标注",
}
