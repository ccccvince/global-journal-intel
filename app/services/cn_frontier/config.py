"""Configuration, 4-layer CN journal catalog (50 journals), paper-level multi-dimensional taxonomy,
verified Sino-Foreign mapping, boundary rules, and province/institution mapping."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

CN_WORKSPACE_VERSION = "2.12.0"

CN_INDEX_TIERS: Dict[str, Dict[str, str]] = {
    "cssci": {
        "code": "CSSCI",
        "label": "CSSCI 来源刊",
        "short": "CSSCI",
        "desc": "南大核心正刊（含 CSSCI/北核双核心 29 刊 + 单 CSSCI 2 刊，共 31 刊）",
        "color": "#002147",
    },
    "pkucore": {
        "code": "北核",
        "label": "北大中文核心（全量）",
        "short": "北核全量",
        "desc": "北大核心全量（含双核心 29 刊 + 北核/C扩 3 刊，共 32 刊）",
        "color": "#2a6f68",
    },
    "pkucore_only": {
        "code": "北核/C扩",
        "label": "仅北核 / CSSCI 扩",
        "short": "北核/C扩",
        "desc": "非 CSSCI 正刊之北核或 CSSCI 扩展版（4 刊：出版广角、出版与印刷、青年记者、传媒）",
        "color": "#2a6f68",
    },
    "general": {
        "code": "非C/非北核",
        "label": "其他（非 CSSCI / 非北核）",
        "short": "其他(非C/北核)",
        "desc": "非 CSSCI 且非北大核心之专业刊/新刊/普刊（含 AMI、RCCSE、CACJ 等收录，共 15 刊）",
        "color": "#9a5b13",
    },
}
CN_INDEX_TIER_LABELS: Dict[str, str] = {k: v["label"] for k, v in CN_INDEX_TIERS.items()}


def classify_index_tier(core_tier: str) -> str:
    """Classify a journal's core_tier into mutually exclusive 3-way index tier: cssci / pkucore_only / general."""
    ct = (core_tier or "").strip()
    if "CSSCI" in ct and "CSSCI扩" not in ct and "非当前CSSCI" not in ct:
        return "cssci"
    if "北核" in ct or "CSSCI扩" in ct:
        return "pkucore_only"
    return "general"

CN_DATA_MODES: Dict[str, str] = {
    "all": "全部数据（含目录补采）",
    "full_meta": "仅详情题录（字段可能缺失）",
}

CN_LAYERS: Dict[str, Dict[str, str]] = {
    "cn_l1_core": {
        "code": "CN-L1",
        "label": "CN-L1 出版学核心专业刊",
        "short": "L1 出版核心",
        "policy": "出版学专业核心发表渠道；按论文级规则自动剥离卷首语、专题序、书讯、征稿等非研究条目",
        "color": "#002147",
    },
    "cn_l2_general": {
        "code": "CN-L2",
        "label": "CN-L2 出版与传媒专业/综合刊（含核心扩展与普刊）",
        "short": "L2 专业/综合刊",
        "policy": "区分纯出版专业刊（8 刊，含 CSSCI 扩展版与出版史专刊）与传媒综合刊（6 刊）：前者直接纳研，后者逐篇按出版边界过滤以防纯影视/新闻误收，未纳入篇目仍留存全库供新传检索",
        "color": "#1f5a8a",
    },
    "cn_l3_lis": {
        "code": "CN-L3",
        "label": "CN-L3 信息资源管理 / 图情交叉刊",
        "short": "L3 图情交叉",
        "policy": "全量题录留存检索；出版学分析口径按论文级出版锚点过滤，保留学术出版、OA、预印本、数据出版与期刊评价，将纯馆务与档案保留在参照库",
        "color": "#2a6f68",
    },
    "cn_l4_comm": {
        "code": "CN-L4",
        "label": "CN-L4 新闻传播学交叉与参照刊",
        "short": "L4 新传参照/交叉",
        "policy": "全量题录开放用于新闻传播学研究与跨学科参照；出版学分析口径按论文级锚点识别书刊、书籍史、数字阅读、网文、版权与平台出版",
        "color": "#9a5b13",
    },
}

CN_LAYER_ORDER: List[str] = ["cn_l1_core", "cn_l2_general", "cn_l3_lis", "cn_l4_comm"]

# 4 primary open-research corpus scopes + backward-compatible aliases
CN_SCOPE_MODES: Dict[str, str] = {
    "filtered": "出版学全景库（核心直接 + 跨学科交叉，推荐默认）",
    "publishing_direct": "出版学核心库（仅直接研究出版活动）",
    "comm_reference": "新闻传播学参照库（新传 13 刊 + 传媒综合 6 刊全量研究论文）",
    "reference": "全库研究文献（出版 + 新传 + 图情全量参照）",
    "all_raw": "原始全库（含序言/征稿/动态，数据审计用）",
    "publishing_only": "仅出版专业刊渠道（CN-L1 + CN-L2 出版相关）",
    "core_only": "仅 CN-L1 出版核心刊渠道",
}

CN_RELEVANCE_LEVELS: Dict[str, str] = {
    "direct": "出版学直接研究",
    "cross": "出版与相邻学科交叉",
    "reference": "新传/图情参照文献",
    "noise": "非研究条目（序/讯/征稿）",
}

# Paper-level article type taxonomy (separating empirical/theoretical research from policy/industry commentary)
CN_ARTICLE_TYPES: List[Tuple[str, str, str]] = [
    ("empirical", "实证研究", "含调查、实验、计量、内容分析、回归建模或系统数据集检验的研究论文"),
    ("theoretical", "理论与概念研究", "聚焦学科范式、自主知识体系、学理逻辑与概念建构的理论研究"),
    ("policy", "政策解读与宏观治理", "聚焦规划解读、出版强国、主题出版、立法与宏观治理的政策研究"),
    ("industry", "行业观察与办刊实务", "聚焦办刊经验、出版社转型、流程优化、业务策略与个案实践的实务文章"),
    ("education", "教学与人才培养", "聚焦出版专业学位、教材建设、课程改革与编辑人才职业发展的文章"),
    ("editorial_misc", "序言/综述/书评/动态", "专题序、卷首语、会议综述、书单、简讯与非研究栏目文本"),
    ("toc_pending", "目录题录（待补摘要）", "公开目录补采记录，仅含题名、作者、期号与栏目，待补摘要后细分实证/实务类型"),
]
CN_ARTICLE_TYPE_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_ARTICLE_TYPES}

# Paper-level research object taxonomy (diagnosing "journal-centrism" vs full publishing studies)
CN_RESEARCH_OBJECTS: List[Tuple[str, str, List[str]]] = [
    ("journal", "学术与科技期刊", ["科技期刊", "学术期刊", "期刊评价", "期刊集群", "刊群", "卓越行动计划", "影响因子", "核心期刊", "学报", "英文科技期刊", "医学期刊", "办刊", "同行评议", "同行评审", "撤稿", "论文工厂", "掠夺性期刊", "预印本", "开放获取", "转换协议", "APC", "审稿"]),
    ("book", "图书、专著、教材与童书", ["图书", "书籍", "专著", "教材", "数字教材", "童书", "绘本", "少儿出版", "畅销书", "古籍", "辞书", "工具书", "书评", "书刊", "读库", "丛书", "读物", "封面设计", "装帧", "版本"]),
    ("publisher", "出版社、集团与编辑部", ["出版社", "出版集团", "出版传媒", "大学出版社", "上市出版", "书局", "商务印书馆", "中华书局", "出版企业", "出版机构", "编辑部", "杂志社"]),
    ("platform", "数字平台、网文与跨媒介", ["融合出版", "数字出版", "知识服务", "网络文学", "网络小说", "网文", "有声书", "听书", "电子书", "微短剧", "漫剧", "出版平台", "数字阅读平台", "微信读书", "元宇宙", "AIGC", "大模型", "生成式人工智能", "智能编辑", "语义出版", "增强出版"]),
    ("actor", "编辑、作者、审稿人与人才", ["编辑人才", "编辑素养", "青年编辑", "科学编辑", "审稿人", "审稿专家", "编委会", "主编", "出版教育", "出版专业", "人才培养", "出版硕士", "出版博士", "编辑劳动", "编辑角色"]),
    ("reader", "读者、全民阅读与书店发行", ["全民阅读", "阅读推广", "书香社会", "实体书店", "书店", "图书发行", "图书营销", "直播电商", "短视频售书", "分级阅读", "数字阅读", "阅读史", "读者", "书展", "旧书"]),
    ("institution", "出版制度、版权与出版史", ["版权", "著作权", "知识产权", "数据要素", "语料授权", "出版史", "书籍史", "印刷史", "印刷文化", "主题出版", "出版强国", "出版政策", "自主知识体系", "出版学", "走出去", "版权贸易", "国际传播"]),
    ("general_pub", "综合出版议题（待补摘要细分）", []),
    ("other_comm", "新传/图情等相邻学科参照对象", []),
]
CN_RESEARCH_OBJECT_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_RESEARCH_OBJECTS}

# 4 Research Orientations — aligned 1:1 with International Frontier Workspace!
CN_ORIENTATIONS: List[Tuple[str, str, str]] = [
    ("practice_workflow", "实践案例与工作流", "办刊流程、编校审校、智能工具应用与出版机构实务案例"),
    ("policy_industry_governance", "政策与行业治理", "出版政策、产业规划、版权法规、伦理规范与科研评价治理"),
    ("empirical_publishing_system", "出版系统实证", "基于调查、计量、文本挖掘、模型回归或大规模数据的实证检验"),
    ("theory_critique", "理论建构与批判", "学科范式、自主知识体系、历史演进、文化批判与概念建构"),
]
CN_ORIENTATION_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_ORIENTATIONS}

# 9 Multi-disciplinary tags (Paper-level, decoupled from journal channel)
CN_DISCIPLINES: List[Tuple[str, str, List[str]]] = [
    ("publishing", "出版学", ["出版", "书刊", "编辑", "审稿", "同行评议", "出版社", "书店", "图书", "书籍", "专著", "教材", "版权", "著作权", "预印本", "开放获取", "科技期刊", "学术期刊", "撤稿", "编校", "古籍", "读库"]),
    ("communication", "新闻传播学", ["新闻", "传播", "媒介", "媒体", "舆论", "受众", "记者", "融媒体", "国际传播", "短视频", "直播", "社交平台", "叙事", "国家形象", "报刊", "广播", "电视", "影视", "广告", "公关"]),
    ("lis", "信息资源管理 / 图情", ["图书馆", "情报", "文献计量", "引文", "知识组织", "信息检索", "开放科学", "机构知识库", "科学数据", "档案", "目录学", "学术交流", "知识图谱", "数据要素"]),
    ("literature", "中国语言文学", ["网络文学", "网络小说", "网文", "文学", "叙事", "书评", "文本", "译本", "翻译", "修辞", "古典文学", "当代文学", "儿童文学", "绘本"]),
    ("history", "历史学", ["出版史", "书籍史", "印刷史", "阅读史", "近代", "民国", "晚清", "抗战", "古籍", "版本", "刻书", "书坊", "商务印书馆", "中华书局", "历史演进", "嬗变", "考证"]),
    ("law", "法学", ["著作权", "版权法", "立法", "法律", "知识产权", "侵权", "合理使用", "许可协议", "商业秘密", "数据确权", "合规", "条例", "法治", "监管"]),
    ("econ_mgmt", "经济管理学", ["商业模式", "盈利", "定价", "折扣", "市场结构", "产业链", "产业政策", "经营", "并购", "上市", "价值共创", "生态运营", "营销", "电商", "转型升级", "降本增效", "新质生产力"]),
    ("education", "教育学", ["教材", "数字教材", "高等教育", "中小学", "教学", "课程", "人才培养", "产教融合", "专业学位", "学科建设", "儿童阅读", "教育出版"]),
    ("cs_ai", "计算机与人工智能", ["人工智能", "AIGC", "大模型", "大语言模型", "ChatGPT", "DeepSeek", "算法", "机器学习", "自然语言处理", "知识图谱", "智能体", "元宇宙", "区块链", "XML", "语义", "数据挖掘"]),
]
CN_DISCIPLINE_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_DISCIPLINES}

# 10 Theoretical lineages for publishing & cross-disciplinary studies
CN_THEORIES: List[Tuple[str, str, List[str]]] = [
    ("TH01", "把关理论与编辑把关", ["把关", "守门人", "技术把关", "同行评议", "学术把关", "三审三校"]),
    ("TH02", "场域理论与文化资本", ["场域", "布迪厄", "文化资本", "符号资本", "惯习"]),
    ("TH03", "媒介生态、媒介考古与物质性", ["媒介生态", "媒介考古", "媒介环境", "物质性", "媒介化", "可供性", "affordance"]),
    ("TH04", "文化生产、价值共创与产业链", ["价值共创", "价值共毁", "文化生产", "产业链", "生态系统", "创新生态", "商业生态"]),
    ("TH05", "图书传播循环与书籍史范式", ["传播循环", "达恩顿", "书籍史", "阅读史", "印刷文化", "文本社会学", "伴随文本"]),
    ("TH06", "平台化、基础设施与算法治理", ["平台化", "基础设施", "算法治理", "平台权力", "平台生态", "数字平台"]),
    ("TH07", "开放科学与知识公地理论", ["开放科学", "知识公地", "开放获取", "钻石OA", "学术交流系统", "知识共享", "知识生产模式"]),
    ("TH08", "符号互动、行动者网络与场景理论", ["符号互动", "行动者网络", "ANT", "场景理论", "利益相关者", "技术接受", "TAM", "UTAUT"]),
    ("TH09", "自主知识体系与中国式出版现代化", ["自主知识体系", "中国式出版现代化", "出版强国", "建制化", "马克思主义出版", "学科范式"]),
    ("TH10", "风险治理、科技伦理与信任机制", ["风险治理", "AI伦理", "科技伦理", "出版伦理", "科研诚信", "可信", "多元共治", "韧性治理"]),
]
CN_THEORY_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_THEORIES}

# 12 Chinese domestic concept-supply trackers
CN_CONCEPTS: List[Tuple[str, str, List[str]]] = [
    ("CC01", "融合出版", ["融合出版", "出版融合", "深度融合"]),
    ("CC02", "主题出版", ["主题出版", "红色出版", "重大题材出版"]),
    ("CC03", "自主知识体系", ["自主知识体系", "学科建制", "出版学范式"]),
    ("CC04", "出版强国", ["出版强国", "中国式出版现代化", "文化强国"]),
    ("CC05", "期刊集群化 / 刊群", ["集群化", "期刊集群", "刊群", "集约化"]),
    ("CC06", "卓越行动计划", ["卓越行动计划", "世界一流科技期刊", "高起点新刊"]),
    ("CC07", "AIGC / 大模型出版", ["AIGC", "大模型", "大语言模型", "生成式人工智能", "ChatGPT", "DeepSeek"]),
    ("CC08", "全民阅读 / 书香社会", ["全民阅读", "书香社会", "阅读立法", "阅读推广"]),
    ("CC09", "开放科学 / 开放获取", ["开放科学", "开放获取", "预印本", "转换协议", "数据出版"]),
    ("CC10", "数字教材 / 教育出版", ["数字教材", "智慧教材", "教材建设", "教育出版"]),
    ("CC11", "数据要素 / 版权确权", ["数据要素", "数据确权", "语料授权", "数据资产", "全版权"]),
    ("CC12", "新质生产力 / 知识服务", ["新质生产力", "知识服务", "数智赋能", "数智化转型"]),
]

# Built-in 50 active Chinese journals across 4 channel layers (extensible via /admin)
# Note: 《大学出版》 is the former name of 《现代出版》 (renamed 2011) and is mapped via CN_JOURNAL_ALIASES.
# Organization roles are cleanly split into supervisor (主管), sponsor (主办), publisher (出版/编辑出版), host_organization (平台/托管).
# hybrid_filter=True marks CN-L2 general media/comprehensive journals that MUST go through paper-level publishing filtering.
CN_JOURNALS: List[Dict[str, Any]] = [
    # ---- CN-L1: 出版学核心专业刊 (10) ----
    {"name": "出版科学", "issn": "1009-5853", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "湖北省编辑学会 / 武汉大学", "publisher": "《出版科学》编辑部", "note": "出版学基础理论、学术出版、出版史与融合出版核心刊", "openalex_source_id": "S4306544215", "oa_cms": "magtech", "oa_archive_url": "http://cbkx.whu.edu.cn/jwk3/cbkx/CN/article/showOldVolumn.do"},
    {"name": "编辑学报", "issn": "1001-4314", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国科学技术期刊编辑学会", "publisher": "《编辑学报》编辑部", "note": "科技期刊编辑学、同行评议与学术规范核心刊", "openalex_source_id": "S4306500318", "oa_cms": "founder", "oa_archive_url": "http://bjxb.cessp.org.cn/ch/reader/issue_browser.aspx"},
    {"name": "中国科技期刊研究", "issn": "1001-7143", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国科学院自然科学期刊编辑研究会 / 中国科学院文献情报中心", "publisher": "《中国科技期刊研究》编辑部", "note": "科技期刊高质量发展、开放科学、集群化与期刊评价核心刊", "openalex_source_id": "S4306542142"},
    {"name": "科技与出版", "issn": "1005-0590", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "清华大学出版社有限公司", "publisher": "清华大学出版社有限公司", "note": "融合出版、AIGC、数字出版产业与学术出版核心刊", "openalex_source_id": "S4306556297", "oa_cms": "magtech", "oa_archive_url": "http://kjycb.tsinghuajournals.com/CN/article/showOldVolumn.do"},
    {"name": "编辑之友", "issn": "1003-6687", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "山西出版传媒集团有限责任公司", "publisher": "《编辑之友》杂志社", "note": "出版理论、版权治理、融合出版与媒介传播核心刊", "openalex_source_id": "S4306556987"},
    {"name": "出版发行研究", "issn": "1001-9316", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国新闻出版研究院", "publisher": "《出版发行研究》杂志社", "note": "出版政策、书业发行、全民阅读与数字出版核心刊", "openalex_source_id": "S4306544209"},
    {"name": "中国出版", "issn": "1002-4166", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国新闻出版传媒集团有限公司", "publisher": "中国出版杂志社", "note": "主题出版、出版强国战略、行业政策与融合转型核心刊", "openalex_source_id": "S4306541502"},
    {"name": "现代出版", "issn": "2095-0330", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国大学出版社协会 / 中国传媒大学出版社有限责任公司", "publisher": "《现代出版》编辑部", "note": "原名《大学出版》，大学出版社、学术出版、出版理论与国际传播核心刊", "openalex_source_id": "S4306554692"},
    {"name": "中国编辑", "issn": "1671-9220", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "sponsor": "中国编辑学会 / 高等教育出版社有限公司", "publisher": "高等教育出版社有限公司", "note": "编辑学理论、主题出版、教材与专业出版核心刊", "openalex_source_id": "S7407153317"},
    {"name": "出版广角", "issn": "1006-7000", "layer": "cn_l1_core", "core_tier": "北核/CSSCI扩", "sponsor": "广西期刊传媒集团有限公司", "publisher": "广西期刊传媒集团有限公司", "note": "出版业前沿动态、书业经营、数字内容与跨界融合", "openalex_source_id": "S4306544212"},
    # ---- CN-L2: 纯出版专业刊 (8) + 传媒综合刊 (6, hybrid_filter=True) = 14 ----
    {"name": "数字出版研究", "issn": "2097-1869", "layer": "cn_l2_general", "core_tier": "AMI/专业新锐", "sponsor": "北京卓众出版有限公司", "publisher": "北京卓众出版有限公司", "note": "聚焦数字出版、AIGC 出版、数据要素与知识服务的专业新刊", "founded_year": 2022},
    {"name": "中国数字出版", "issn": "2097-356X", "layer": "cn_l2_general", "core_tier": "专业刊", "supervisor": "国家新闻出版署", "sponsor": "中国音像与数字出版协会", "publisher": "《中国数字出版》编辑部", "note": "数字出版产业、智能编辑、网络文学与视听融合专业刊", "founded_year": 2023},
    {"name": "中国出版史研究", "issn": "2095-8889", "cn_number": "10-1176/G2", "layer": "cn_l2_general", "core_tier": "AMI扩展", "sponsor": "《中国出版传媒商报》社有限公司", "publisher": "《中国出版史研究》编辑部", "note": "出版史与书籍史专业刊（2026年6月起主办由中华书局有限公司变更为《中国出版传媒商报》社有限公司；OpenAlex未收录，走CNKI/万方导入）", "founded_year": 2015},
    {"name": "出版参考", "issn": "1006-5784", "layer": "cn_l2_general", "core_tier": "专业刊", "sponsor": "中国出版协会 / 中国新闻出版研究院", "publisher": "《出版参考》编辑部", "note": "国内外书业情报、出版实务与行业政策参考刊", "openalex_source_id": "S4306544207", "alt_openalex_source_ids": ["S4306544208"]},
    {"name": "编辑学刊", "issn": "1007-3884", "layer": "cn_l2_general", "core_tier": "专业刊(待复核C扩)", "supervisor": "上海世纪出版股份有限公司", "sponsor": "上海咬文嚼字文化传播有限公司", "publisher": "《编辑学刊》编辑部", "note": "编辑学史、编校实务、古籍与辞书编辑专业刊（历史为CSSCI扩展/北核，2025—2026状态待官方目录复核）", "openalex_source_id": "S4306556988"},
    {"name": "出版与印刷", "issn": "1007-1938", "layer": "cn_l2_general", "core_tier": "CSSCI扩/AMI扩展/CACJ核心", "supervisor": "上海市教育委员会", "sponsor": "上海出版印刷高等专科学校", "publisher": "《出版与印刷》编辑部", "note": "2025—2026 CSSCI 扩展版期刊；出版技术、融合出版、绿色印刷与装帧设计专业刊", "openalex_source_id": "S4306544203"},
    {"name": "新阅读", "issn": "2095-1655", "layer": "cn_l2_general", "core_tier": "CACJ扩展/专业刊", "sponsor": "中国新闻出版研究院", "publisher": "《新阅读》编辑部", "note": "全民阅读、书香社会、童书与阅读推广专业刊", "founded_year": 2018},
    {"name": "出版人", "issn": "1673-0119", "layer": "cn_l2_general", "core_tier": "行业专业刊", "sponsor": "中南出版传媒集团股份有限公司", "publisher": "中南出版传媒集团股份有限公司", "note": "书业市场观察、发行营销与出版社实务报道", "openalex_source_id": "S4306544204"},
    {"name": "传播与版权", "issn": "2096-8078", "layer": "cn_l2_general", "core_tier": "传媒综合刊", "sponsor": "广西师范大学出版社集团有限公司", "publisher": "广西出版杂志社有限公司", "note": "版权治理、出版法律与综合传媒刊（逐篇出版边界过滤）", "openalex_source_id": "S4306543391", "hybrid_filter": True, "founded_year": 2013},
    {"name": "中国传媒科技", "issn": "1671-0134", "layer": "cn_l2_general", "core_tier": "RCCSE/CACJ核心", "sponsor": "中国新闻技术工作者联合会", "publisher": "《中国传媒科技》杂志社", "note": "出版与传媒技术、融媒体平台综合刊（逐篇出版边界过滤）", "openalex_source_id": "S7407153429", "hybrid_filter": True},
    {"name": "新闻研究导刊", "issn": "1674-8883", "layer": "cn_l2_general", "core_tier": "RCCSE核心/传媒综合", "sponsor": "重庆日报报业集团", "publisher": "《新闻研究导刊》编辑部", "note": "综合新闻传媒刊，逐篇区分出版研究与一般新闻/影视参照文献", "openalex_source_id": "S4306550257", "hybrid_filter": True, "founded_year": 2010},
    {"name": "传媒论坛", "issn": "2096-5079", "layer": "cn_l2_general", "core_tier": "传媒综合刊", "sponsor": "江西日报社", "publisher": "《传媒论坛》编辑部", "note": "综合传媒刊，逐篇区分出版实务与一般新闻传播论文", "hybrid_filter": True, "founded_year": 2018},
    {"name": "今传媒", "issn": "1672-8122", "layer": "cn_l2_general", "core_tier": "传媒综合刊", "sponsor": "陕西今传媒杂志社有限责任公司", "publisher": "陕西今传媒杂志社有限责任公司", "note": "出版传媒综合刊，逐篇区分出版研究与影视/新媒体参照文献", "openalex_source_id": "S4306543234", "hybrid_filter": True},
    {"name": "采写编", "issn": "1007-8177", "layer": "cn_l2_general", "core_tier": "传媒综合刊", "sponsor": "河北日报报业集团 / 河北省新闻工作者协会", "publisher": "《采写编》杂志社", "note": "新闻采写与书刊编校综合刊（逐篇出版边界过滤）", "openalex_source_id": "S4306559106", "alt_openalex_source_ids": ["S4306559107"], "hybrid_filter": True},
    # ---- CN-L3: 信息资源管理 / 图书情报交叉刊 (13) ----
    {"name": "中国图书馆学报", "issn": "1001-8867", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国图书馆学会 / 国家图书馆", "publisher": "《中国图书馆学报》编辑部", "note": "图情顶刊，交叉筛选开放科学、学术出版、预印本与阅读推广论文", "openalex_source_id": "S4306541643", "oa_cms": "founder", "oa_archive_url": "https://www.jlis.cn/jtlsc/ch/reader/issue_browser.aspx"},
    {"name": "情报学报", "issn": "1000-0135", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国科学技术情报学会 / 中国科学技术信息研究所", "publisher": "《情报学报》编辑部", "note": "情报顶刊，交叉筛选期刊评价、同行评议、引文与知识出版论文", "openalex_source_id": "S4306549096", "oa_cms": "magtech", "oa_archive_url": "https://qbxb.istic.ac.cn/CN/article/showOldVolumn.do"},
    {"name": "图书情报工作", "issn": "0252-3116", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国科学院文献情报中心", "publisher": "《图书情报工作》杂志社", "note": "交叉筛选开放获取、转换协议、数据出版与学术交流论文", "openalex_source_id": "S4306546149", "oa_cms": "magtech", "oa_archive_url": "https://www.lis.ac.cn/CN/article/showOldVolumn.do"},
    {"name": "图书情报知识", "issn": "1003-2797", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "武汉大学", "publisher": "武汉大学信息管理学院 / 信息资源研究中心", "note": "交叉筛选数字出版、出版伦理、学术交流与古籍数字人文论文", "openalex_source_id": "S4306546151", "oa_cms": "magtech", "oa_archive_url": "https://dik.whu.edu.cn/jwk3/tsqbzs/CN/article/showOldVolumn.do"},
    {"name": "大学图书馆学报", "issn": "1002-1027", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "北京大学", "publisher": "北京大学图书馆", "note": "交叉筛选学术资源采购、OA 转换协议、图书馆出版与机构知识库论文（2026年9月启用新官网 https://jal.pku.edu.cn）", "openalex_source_id": "S4306546666"},
    {"name": "情报理论与实践", "issn": "1000-7490", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国国防科学技术信息学会 / 中国兵器工业集团第二一零研究所", "publisher": "《情报理论与实践》编辑部", "note": "交叉筛选学术期刊评价、数据出版与科研诚信监测论文", "openalex_source_id": "S4306513277", "oa_cms": "magtech", "oa_archive_url": "http://www.itapress.cn/CN/article/showOldVolumn.do"},
    {"name": "情报资料工作", "issn": "1002-0314", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国人民大学", "publisher": "中国人民大学书报资料中心", "note": "交叉筛选人文社科学术出版、期刊评价与二次文献出版论文", "openalex_source_id": "S4306513260", "oa_cms": "magtech", "oa_archive_url": "http://qbzl.ruc.edu.cn/CN/article/showOldVolumn.do"},
    {"name": "图书与情报", "issn": "1003-6938", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "甘肃省图书馆 / 甘肃省科学技术情报研究所", "publisher": "《图书与情报》编辑部", "note": "交叉筛选阅读推广、古籍出版与开放获取政策论文", "openalex_source_id": "S4306546148", "oa_cms": "magtech", "oa_archive_url": "https://tsyqb.gslib.com.cn/CN/article/showOldVolumn.do"},
    {"name": "数据分析与知识发现", "issn": "2096-3467", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "中国科学院文献情报中心", "publisher": "《数据分析与知识发现》编辑部", "note": "交叉筛选智能审稿、语义出版、学术文本挖掘与引文分析论文", "openalex_source_id": "S2764613313", "alt_openalex_source_ids": ["S4306554713"], "oa_cms": "magtech", "oa_archive_url": "https://manu44.magtech.com.cn/Jwk_infotech_wk3/CN/article/showOldVolumn.do"},
    {"name": "文献与数据学报", "issn": "2096-6695", "layer": "cn_l3_lis", "core_tier": "AMI新刊核心", "sponsor": "中国社会科学院图书馆", "publisher": "社会科学文献出版社", "note": "AMI 新刊核心（非当前 CSSCI）；交叉筛选科学数据出版、开放科学基础设施与数据期刊论文", "openalex_source_id": "S4210197453", "founded_year": 2019, "oa_cms": "ajcass", "oa_archive_url": "http://wxysjxb.ajcass.com/"},
    {"name": "图书馆论坛", "issn": "1002-1167", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "广东省立中山图书馆", "publisher": "《图书馆论坛》编辑部", "note": "交叉筛选出版史、古籍整理、阅读社会与开放出版论文", "openalex_source_id": "S2764714415", "oa_cms": "magtech", "oa_archive_url": "http://tsglt.zslib.com.cn/CN/article/showOldVolumn.do"},
    {"name": "图书馆杂志", "issn": "1000-4254", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "上海市图书馆学会 / 上海图书馆", "publisher": "《图书馆杂志》社", "note": "交叉筛选图书馆出版、古籍文献整理与数字阅读论文", "openalex_source_id": "S4306546160"},
    {"name": "国家图书馆学刊", "issn": "1009-3125", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "sponsor": "国家图书馆", "publisher": "《国家图书馆学刊》编辑部", "note": "交叉筛选古籍出版保护、版本目录学与版权制度论文", "openalex_source_id": "S4306545919", "oa_cms": "founder", "oa_archive_url": "https://gtxk.nlc.cn/ch/reader/issue_browser.aspx"},
    # ---- CN-L4: 新闻传播学交叉与参照刊 (13) ----
    {"name": "新闻与传播研究", "issn": "1005-2577", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "中国社会科学院新闻与传播研究所", "publisher": "《新闻与传播研究》编辑部", "note": "新传顶刊，全量留存新传参照并交叉识别出版史、印刷文化与数字出版论文", "openalex_source_id": "S4306550238"},
    {"name": "国际新闻界", "issn": "1002-5685", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "中国人民大学", "publisher": "中国人民大学新闻学院 / 《国际新闻界》编辑部", "note": "新传顶刊（含官方开放过刊），全量留存新传参照并交叉识别出版与印刷文化论文", "openalex_source_id": "S4306546033", "oa_cms": "magtech", "oa_archive_url": "http://cjjc.ruc.edu.cn/CN/article/showOldVolumn.do"},
    {"name": "现代传播", "issn": "1007-8770", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "中国传媒大学", "publisher": "《现代传播》编辑部", "note": "新传核心刊，全量留存新传参照并交叉识别数字出版、版权与网络文学论文", "openalex_source_id": "S4306554675"},
    {"name": "新闻大学", "issn": "1006-1460", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "复旦大学", "publisher": "复旦大学新闻学院 / 《新闻大学》编辑部", "note": "新传核心刊，全量留存新传参照并交叉识别书籍史、报刊出版史与数字阅读论文", "openalex_source_id": "S4306550246"},
    {"name": "新闻记者", "issn": "1006-3277", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "上海报业集团 / 上海社会科学院新闻研究所", "publisher": "《新闻记者》编辑部", "note": "新传核心刊，关注新闻生产、平台治理与媒体出版转型", "openalex_source_id": "S4306550259"},
    {"name": "新闻与写作", "issn": "1002-2295", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "北京日报报业集团", "publisher": "《新闻与写作》编辑部", "note": "新传核心刊，关注新闻编辑、融合出版与数字内容生产", "openalex_source_id": "S4306550239"},
    {"name": "全球传媒学刊", "issn": "2095-9516", "layer": "cn_l4_comm", "core_tier": "CSSCI", "sponsor": "清华大学", "publisher": "清华大学出版社", "host_organization": "SciOpen / 清华大学新闻与传播学院", "note": "CSSCI（2025—2026）来源刊（非2023北核），关注国际传播、计算传播、平台治理与全球知识流动", "openalex_source_id": "S4387289078", "founded_year": 2014},
    {"name": "新闻界", "issn": "1007-2438", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "四川日报报业集团", "publisher": "《新闻界》杂志社", "note": "新传核心刊，交叉识别智能出版、融合出版、平台版权与知识付费论文", "openalex_source_id": "S4306550255"},
    {"name": "当代传播", "issn": "1009-5322", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "sponsor": "新疆日报社 / 新疆新闻工作者协会", "publisher": "《当代传播》杂志社", "note": "新传核心刊，交叉识别融合出版、网络文学出海与微短剧 IP 出版论文", "openalex_source_id": "S4306548750"},
    {"name": "青年记者", "issn": "1002-2759", "layer": "cn_l4_comm", "core_tier": "北核/CSSCI扩", "sponsor": "大众报业集团 / 山东省新闻工作者协会 / 山东省新闻学会", "publisher": "大众报业集团", "note": "新传实务核心刊，交叉识别传统书刊创新、期刊转型与编辑伦理论文", "openalex_source_id": "S4306559970"},
    {"name": "传媒", "issn": "1009-9263", "layer": "cn_l4_comm", "core_tier": "北核/CSSCI扩", "sponsor": "中国新闻出版研究院", "publisher": "《传媒》杂志社", "note": "传媒产业核心刊，交叉识别出版集团转型、数字阅读与版权运营论文", "openalex_source_id": "S4306543386"},
    {"name": "传媒观察", "issn": "1672-3406", "layer": "cn_l4_comm", "core_tier": "CSSCI", "sponsor": "新华报业传媒集团", "publisher": "《传媒观察》杂志社", "note": "CSSCI（2025—2026）来源刊（北核仅历史版本），交叉识别数字出版、AIGC 版权与知识传播论文", "openalex_source_id": "S4306543387"},
    {"name": "中国记者", "issn": "1003-1146", "layer": "cn_l4_comm", "core_tier": "AMI扩展/非当前核心", "sponsor": "新华通讯社", "publisher": "《中国记者》杂志社", "note": "新闻核心历史刊（北核仅至2014版，当前为AMI扩展），交叉识别主题出版、报刊融合出版与国际传播论文", "openalex_source_id": "S7407153197"},
]

HYBRID_FILTER_JOURNALS = {j["name"] for j in CN_JOURNALS if j.get("hybrid_filter")}
COMM_EXTENDED_JOURNALS = {j["name"] for j in CN_JOURNALS if j["layer"] == "cn_l4_comm" or j.get("hybrid_filter")}

CN_JOURNAL_ALIASES: Dict[str, str] = {
    "大学出版": "现代出版",
    "现代图书情报技术": "数据分析与知识发现",
    "现代传播(中国传媒大学学报)": "现代传播",
    "现代传播（中国传媒大学学报）": "现代传播",
    "现代传播-中国传媒大学学报": "现代传播",
    "现代传播：中国传媒大学学报": "现代传播",
    "情报资料工作(人大)": "情报资料工作",
    "中国科技期刊研究(月刊)": "中国科技期刊研究",
    "出版科学(双月刊)": "出版科学",
}

# 8 Chinese domestic publishing-studies domains
CN_DOMAINS: List[Tuple[str, str, str, List[str]]] = [
    (
        "CD01",
        "出版基础理论与学科建设",
        "出版学自主知识体系、出版专业硕士/博士教育、编辑学原理与出版强国战略",
        ["出版学", "自主知识体系", "学科建设", "出版教育", "出版专业", "编辑学", "出版强国", "出版理论", "人才培养", "出版硕士", "出版博士", "出版现代化"],
    ),
    (
        "CD02",
        "融合出版与 AIGC/数字出版",
        "媒体融合出版、生成式人工智能（AIGC）、大模型智能审校、知识服务与出版数字化转型",
        ["融合出版", "数字出版", "AIGC", "人工智能", "大模型", "大语言模型", "生成式", "ChatGPT", "DeepSeek", "知识服务", "元宇宙", "数字化转型", "智能编辑", "智能审校", "语义出版", "增强出版", "富媒体", "数字教材", "智能体"],
    ),
    (
        "CD03",
        "学术期刊与科研评价治理",
        "科技期刊与社科学术期刊高质量发展、同行评议、开放获取（OA）、预印本、集群化与科研诚信",
        ["学术期刊", "科技期刊", "同行评议", "同行评审", "开放获取", "开放科学", "预印本", "期刊评价", "影响因子", "科研诚信", "撤稿", "学术不端", "集群化", "刊群", "一流期刊", "卓越行动计划", "数据出版", "APC", "转换协议", "双盲审稿", "编委会", "办刊"],
    ),
    (
        "CD04",
        "主题出版与主流价值传播",
        "主题出版策划、党史党建与重大题材出版、意识形态安全、主流价值引领与社会效益考核",
        ["主题出版", "主流价值", "社会效益", "出版导向", "红色出版", "重大题材", "乡村振兴", "生态文明出版", "党史", "意识形态", "马克思主义出版", "新时代出版", "科普出版", "科普期刊"],
    ),
    (
        "CD05",
        "版权治理与数据要素",
        "著作权法、AIGC 版权归属、数据出版确权、合理使用、数字版权保护与全版权 IP 运营",
        ["版权", "著作权", "知识产权", "数据要素", "数据确权", "语料授权", "全版权", "区块链版权", "盗版", "合理使用", "许可协议", "IP开发", "IP运营", "商业秘密"],
    ),
    (
        "CD06",
        "出版史、古籍整理与文献文化",
        "中国近现代出版史、古籍整理与数字化、版本目录学、印刷文化史与中华优秀传统文化出版",
        ["出版史", "书籍史", "阅读史", "古籍", "版本", "刻书", "书坊", "印书", "商务印书馆", "中华书局", "近代出版", "民国出版", "印刷文化", "装帧", "封面设计", "辞书", "文献整理", "传统文化"],
    ),
    (
        "CD07",
        "书业市场、全民阅读与跨媒介",
        "实体书店、直播电商售书、童书与教育教材、全民阅读推广、网络文学、有声书与微短剧",
        ["实体书店", "旧书", "全民阅读", "阅读推广", "分级阅读", "图书发行", "直播电商", "短视频售书", "图书营销", "童书", "绘本", "少儿出版", "教材出版", "网络文学", "网络小说", "有声书", "微短剧", "漫剧", "数字阅读", "书香社会", "书业", "定价", "折扣", "畅销书", "书评"],
    ),
    (
        "CD08",
        "国际传播与出版走出去",
        "中国图书与期刊国际传播、版权贸易、海外本土化出版、国际书展与跨文化译介",
        ["走出去", "国际传播", "版权贸易", "海外出版", "对外出版", "外译", "翻译出版", "国际书展", "一带一路", "跨文化", "本土化出版", "国际影响力", "海外发行", "出海", "英文科技期刊"],
    ),
]
CN_DOMAIN_LABELS: Dict[str, str] = {c: n for c, n, _, _ in CN_DOMAINS}
CN_DOMAIN_LABELS["UNCLASSIFIED"] = "待识别 / 跨学科泛议题"

# 18 fine-grained Chinese frontier topics
CN_TOPICS: List[Tuple[str, str, str, List[str]]] = [
    ("CT01", "AIGC 与智能编辑出版", "ai_workflow", ["AIGC", "人工智能", "大模型", "大语言模型", "ChatGPT", "DeepSeek", "生成式", "智能编辑", "智能审校", "AI赋能", "AI出版", "智能体"]),
    ("CT02", "融合出版与知识服务转型", "digital_platform", ["融合出版", "知识服务", "数字化转型", "富媒体", "增强出版", "语义出版", "融媒体出版", "出版平台", "电子书", "数字出版"]),
    ("CT03", "开放获取、预印本与开放科学", "open_access", ["开放获取", "开放科学", "预印本", "钻石OA", "钻石开放", "APC", "转换协议", "数据共享", "数据出版", "开放数据"]),
    ("CT04", "同行评议与学术把关机制", "peer_review", ["同行评议", "同行评审", "审稿", "编委会", "开放评审", "透明评审", "审稿专家", "影子审稿"]),
    ("CT05", "科研诚信、撤稿与出版伦理", "integrity", ["科研诚信", "撤稿", "学术不端", "论文工厂", "出版伦理", "掠夺性期刊", "剽窃", "学术规范", "科技伦理", "利益冲突"]),
    ("CT06", "期刊评价体系与卓越行动计划", "journal_eval", ["期刊评价", "影响因子", "卓越行动计划", "世界一流科技期刊", "破五唯", "代表作", "引文评价", "核心期刊", "集群化", "刊群"]),
    ("CT07", "主题出版与出版政策治理", "theme_policy", ["主题出版", "社会效益", "出版强国", "主流价值", "红色出版", "重大题材", "出版政策", "高质量出版", "十五五", "意识形态"]),
    ("CT08", "版权治理、AIGC 确权与数据要素", "copyright_data", ["版权", "著作权", "数据要素", "数据资产", "语料授权", "合理使用", "知识产权", "区块链", "商业秘密"]),
    ("CT09", "古籍数字化与近现代出版史", "book_history", ["古籍", "出版史", "书籍史", "商务印书馆", "中华书局", "近代出版", "民国出版", "书坊", "印刷史", "版本", "阅读史"]),
    ("CT10", "国际传播、版权贸易与出版走出去", "intl_comm", ["走出去", "国际传播", "版权贸易", "外译", "海外出版", "国际书展", "一带一路", "跨文化", "出海", "英文科技期刊"]),
    ("CT11", "网络文学、有声书与微短剧 IP", "cross_media", ["网络文学", "网络小说", "网文", "有声书", "听书", "微短剧", "短剧", "漫剧", "IP改编", "IP开发"]),
    ("CT12", "直播电商、实体书店与图书营销", "book_market", ["直播电商", "短视频", "实体书店", "旧书", "图书营销", "图书发行", "折扣", "定价", "电商平台", "畅销书"]),
    ("CT13", "全民阅读与书香社会建设", "public_reading", ["全民阅读", "阅读推广", "书香社会", "儿童阅读", "分级阅读", "乡村阅读", "阅读立法", "阅读生态", "社会化阅读"]),
    ("CT14", "教材出版、童书与学术专著", "education_pub", ["教材", "数字教材", "童书", "绘本", "少儿出版", "科普出版", "教育出版", "大学出版社", "学术专著", "学术图书"]),
    ("CT15", "出版学科自主知识体系与人才培养", "discipline_edu", ["自主知识体系", "出版学科", "出版专业", "出版教育", "人才培养", "产教融合", "专业学位", "编辑人才", "职业成长"]),
    ("CT16", "编校质量、语言规范与编辑素养", "editorial_craft", ["编校", "校对", "差错", "语言规范", "编辑素养", "编辑角色", "选题策划", "三审三校", "参考文献著录"]),
    ("CT17", "科学数据出版与元数据基础设施", "metadata_infra", ["元数据", "XML", "DOI", "知识图谱", "本体", "数据期刊", "数据论文", "语义标注", "数据集"]),
    ("CT18", "出版集团经营、并购与财务治理", "industry_econ", ["出版集团", "上市出版", "经营模式", "盈利模式", "产业链", "并购", "转型升级", "降本增效", "价值共创"]),
]

# VERIFIED Sino-Foreign comparative mapping strictly aligned to app/services/frontier/config.py T01–T28!
# Tuple: (bucket_code, display_zh, intl_topic_codes, comparability ['direct'|'partial'|'unmapped'], comparability_note)
SINO_FOREIGN_COMPARE_BUCKETS: List[Tuple[str, str, List[str], str, str]] = [
    ("ai_workflow", "AI / AIGC 与智能出版工作流", ["T09", "T10"], "direct", "国际侧取 T09(AI与出版工作流) ∪ T10(AI版权披露)，按论文去重"),
    ("open_access", "开放获取（OA）、预印本与开放科学", ["T04", "T05", "T26"], "direct", "国际侧取 T04(开放获取) ∪ T05(APC/BPC) ∪ T26(预印本与开放基础设施)，按论文去重"),
    ("peer_review", "同行评审与编辑把关治理", ["T02", "T03"], "direct", "国际侧取 T02(期刊运营与编辑实践) ∪ T03(同行评审与审稿治理)，按论文去重"),
    ("integrity", "科研诚信、撤稿与出版伦理", ["T11"], "direct", "国际侧取 T11(学术诚信、撤稿与论文工厂)"),
    ("journal_eval", "期刊评价与科研评价治理", ["T12", "T13"], "direct", "国际侧取 T12(期刊评价的出版效应) ∪ T13(科研评价改革)，按论文去重"),
    ("digital_platform", "融合出版、数字平台与制作技术", ["T08", "T14"], "direct", "国际侧取 T08(制作技术、电子书与数字平台) ∪ T14(平台化与基础设施权力)，按论文去重"),
    ("copyright_data", "版权治理、许可与数据要素", ["T16", "T10"], "direct", "国际侧取 T16(版权、许可与翻译贸易) ∪ T10(AI版权与语料授权)，按论文去重"),
    ("book_history", "出版史、书籍史与古籍文化", ["T23"], "direct", "国际侧取 T23(出版史与书籍史)"),
    ("intl_comm", "国际传播、跨国出版与语言多样性", ["T19", "T27"], "direct", "国际侧取 T19(知识主权与多语种) ∪ T27(跨国出版与知识流动)，按论文去重"),
    ("book_market", "图书市场、书店发行与营销", ["T07"], "direct", "国际侧取 T07(图书市场、发行与营销)"),
    ("education_pub", "教育出版、教材与大学专著", ["T06", "T21"], "direct", "国际侧取 T06(大学出版社与专著) ∪ T21(教育出版与教材治理)，按论文去重"),
    ("metadata_infra", "元数据、DOI 与数据基础设施", ["T15"], "direct", "国际侧取 T15(元数据、DOI与可发现性)"),
    ("public_reading", "全民阅读、读者与图书文化", ["T22"], "partial", "部分可比：国际侧 T22 侧重阅读文化与书友社群，国内侧侧重全民阅读立法与公共推广"),
    ("discipline_edu", "出版学科建设、教育与元研究", ["T24", "T28"], "partial", "部分可比：国际侧 T24(编辑劳动与出版教育) ∪ T28(元研究)，国内侧侧重自主知识体系与专博建设"),
    ("theme_policy", "主题出版与出版政策治理", ["T20"], "partial", "部分可比：国际侧 T20 为出版政策/公共资助/审查，国内侧侧重主题出版与社会效益考核"),
    ("cross_media", "网络文学、有声书与微短剧跨媒介 IP", [], "unmapped", "未建立稳定国际可比口径（国际 L1+L2 核心刊极少覆盖中文网文/微短剧生态，故不强行置零）"),
]

# 8 Chinese research methods (separating historical research, theoretical construction, and computational/LLM experiments)
CN_METHODS: List[Tuple[str, str, List[str]]] = [
    ("CM01", "文献计量与知识图谱", ["文献计量", "CiteSpace", "VOSviewer", "知识图谱", "共词分析", "共现", "引文分析", "计量分析", "社会网络分析"]),
    ("CM02", "问卷调查与深度访谈", ["问卷", "访谈", "半结构", "调研", "调查研究", "实证调查", "抽样调查", "扎根理论", "德尔菲"]),
    ("CM03", "案例分析与比较研究", ["案例分析", "个案研究", "以.*为例", "比较研究", "对比分析", "启示", "经验借鉴", "田野调查", "多案例"]),
    ("CM04", "内容分析与政策文本分析", ["内容分析", "文本分析", "文本挖掘", "话语分析", "政策文本", "主题模型", "LDA", "BERTopic", "情感分析", "词频", "PMC指数"]),
    ("CM05", "量化统计与实证建模", ["回归", "结构方程", "SEM", "面板数据", "DID", "fsQCA", "组态", "相关性", "显著性", "实证检验", "量化分析", "博弈模型"]),
    ("CM06", "史料考据与文献研究", ["史料", "考证", "考辨", "版本", "古籍", "民国", "晚清", "历史演进", "媒介考古"]),
    ("CM07", "理论建构与概念思辨", ["理论建构", "理论逻辑", "逻辑机理", "学理", "范式", "自主知识体系", "价值追问", "本质之辨", "框架建构"]),
    ("CM08", "计算方法与大模型实验", ["大语言模型", "大模型.*实验", "多模型协同", "算法", "智能体", "RAG", "检索增强", "测评", "鉴别效能", "效能评价"]),
]
CN_METHOD_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_METHODS}

CN_FUND_LEVELS: Dict[str, str] = {
    "nssfc": "国家社科基金",
    "nsfc": "国家自科基金",
    "moe": "教育部人文社科项目",
    "provincial": "省部级/行业重点项目",
    "other_fund": "其他/校级基金",
    "unfunded": "已采详情·无基金标注",
    "unknown": "缺摘要/未采基金字段",
}
CN_FUNDED_CODES: Tuple[str, ...] = ("nssfc", "nsfc", "moe", "provincial", "other_fund")

# Non-research noise filter (applied across all channels)
CN_NOISE_TITLE_RE = re.compile(
    r"^(?:卷首语|编者按|专题序|卷首|本刊声明|征稿启事|征稿简则|投稿须知|投稿指南|征订启事|书讯|新书推荐|新书速递|"
    r"目录|总目录|年度总目录|要目|勘误|更正声明|撤稿声明|致谢审稿专家|审稿专家名单|本刊讯|会议纪要|"
    r"会议综述|论坛综述|广告|封底|封面说明|读者来信|获奖名单|启事|声明)\b|"
    r"(?:征文启事|编委会会议通知|征稿启事|征订启事|投稿须知|年度总目录|审稿专家致谢|新书推介|阅读书单|阅读推荐)$",
    re.IGNORECASE,
)

# Paper-level publishing studies anchor regex (broadened to capture 书刊/读库/图书(非图书馆)/书籍/绘本/童书/丛书/编校/装帧/书评 etc.)
CN_PUB_ANCHOR_RE = re.compile(
    r"(?:出版|书刊|期刊|编辑|编校|校对|组稿|审稿|同行评议|同行评审|开放获取|开放出版|开放科学|预印本|数据出版|科学数据期刊|"
    r"专著|图书(?!馆|编目)|书籍|书评|童书|绘本|畅销书|丛书|读物|读本|读库|实体书店|书店|书业|书商|书坊|书展|书目|旧书|"
    r"刻书|印书|印刷史|印刷文化|书籍史|版本学|古籍整理|古籍出版|古籍数字|装帧|封面设计|"
    r"出版社|出版集团|编辑部|编委会|主编|撤稿|掠夺性期刊|论文工厂|学术不端|科研诚信|版权|著作权|"
    r"网络文学|网络小说|网文|数字阅读|分级阅读|电子书|有声书|全民阅读|阅读推广|阅读史|转换协议|APC|文章处理费|论文处理费|"
    r"教材|辞书|工具书|期刊评价|核心期刊|影响因子|科技期刊|学术期刊|刊群|集群化|办刊|融合出版|主题出版|语义出版|增强出版|知识服务)",
    re.IGNORECASE,
)

# Strong direct-publishing core terms (distinguishes 'direct' from 'cross')
CN_PUB_DIRECT_RE = re.compile(
    r"(?:出版|书刊|读库|科技期刊|学术期刊|编辑学|编辑部|编校|同行评议|同行评审|审稿|撤稿|论文工厂|掠夺性期刊|"
    r"出版社|出版集团|实体书店|图书发行|图书营销|图书市场|书业|书籍史|印刷史|古籍整理|数字教材|童书|绘本|专著|"
    r"融合出版|主题出版|数字出版|开放获取|预印本|转换协议|版权贸易|刊群|集群化|办刊|书评|全民阅读|网络文学|有声书|电子书)",
    re.IGNORECASE,
)

CN_L3_EXCLUDE_RE = re.compile(
    r"^(?:.*(?:公共图书馆|高校图书馆|少儿图书馆|智慧图书馆|图书馆空间|馆员|读者服务|参考咨询|"
    r"馆藏建设|图书编目|分类法|档案管理|档案馆|电子档案|口述档案|档案数字化|政府信息公开|应急情报|竞争情报))",
    re.IGNORECASE,
)

CN_L4_EXCLUDE_RE = re.compile(
    r"^(?:.*(?:电视节目|综艺节目|真人秀|电视剧|电影|院线|影评|男性凝视|纪录片|广播电视|直播带货(?!.*图书)|"
    r"广告创意|品牌公关|危机公关|舆情监测|政务新媒体|短视频平台(?!.*(?:图书|出版|阅读|书店|编辑|书刊))|"
    r"新闻采访|突发事件报道|体育新闻|国际舆论战|播音主持|主持人))",
    re.IGNORECASE,
)

# Province inference table
CN_PROVINCE_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("北京", ["北京", "清华大学", "北京大学", "中国人民大学", "中国传媒大学", "北京师范大学", "中国科学院", "中国社会科学院", "中国新闻出版研究院", "中国出版", "商务印书馆", "中华书局", "科学出版社", "高等教育出版社", "人民出版社", "国家图书馆", "中国科学技术信息研究所", "北京印刷学院", "北京理工大学", "北京航空航天大学", "北京邮电大学", "北京科技大学", "中国农业大学", "对外经济贸易大学", "中央民族大学", "中国政法大学", "新华社", "光明日报", "中华医学会", "中国编辑学会", "中国科学技术期刊编辑学会", "北京日报"]),
    ("上海", ["上海", "复旦大学", "同济大学", "华东师范大学", "上海交通大学", "上海大学", "上海财经大学", "华东政法大学", "上海图书馆", "上海世纪出版", "上海译文", "上海古籍", "上海辞书", "上海编辑学会", "上海报业"]),
    ("湖北", ["湖北", "武汉", "武汉大学", "华中科技大学", "华中师范大学", "中南财经政法大学", "中国地质大学", "武汉理工大学", "湖北大学", "长江出版", "湖北长江"]),
    ("江苏", ["江苏", "南京", "苏州", "无锡", "常州", "徐州", "扬州", "南通", "南京大学", "东南大学", "南京师范大学", "南京农业大学", "南京理工大学", "中国药科大学", "中国矿业大学", "南京邮电大学", "南京财经大学", "河海大学", "苏州大学", "江南大学", "江苏凤凰", "凤凰出版", "译林出版社", "新华报业"]),
    ("广东", ["广东", "广州", "深圳", "珠海", "佛山", "东莞", "中山大学", "华南理工大学", "暨南大学", "华南师范大学", "华南农业大学", "深圳大学", "南方科技大学", "广东外语外贸大学", "广东人民出版社", "南方出版传媒", "中山图书馆"]),
    ("浙江", ["浙江", "杭州", "宁波", "温州", "浙江大学", "浙江工业大学", "浙江师范大学", "浙江传媒学院", "宁波大学", "浙版传媒", "浙江出版联合", "浙江古籍"]),
    ("四川", ["四川", "成都", "绵阳", "四川大学", "电子科技大学", "西南财经大学", "西南交通大学", "四川师范大学", "新华文轩", "四川日报"]),
    ("陕西", ["陕西", "西安", "西安交通大学", "西北工业大学", "西北大学", "陕西师范大学", "西安电子科技大学", "长安大学", "西北农林科技大学"]),
    ("湖南", ["湖南", "长沙", "湘潭", "中南大学", "湖南大学", "湖南师范大学", "湘潭大学", "中南出版传媒", "岳麓书社", "湖南人民出版社"]),
    ("山东", ["山东", "济南", "青岛", "烟台", "威海", "山东大学", "中国海洋大学", "山东师范大学", "青岛大学", "山东出版", "大众报业"]),
    ("河南", ["河南", "郑州", "开封", "洛阳", "郑州大学", "河南大学", "河南师范大学", "中原出版传媒", "大象出版社"]),
    ("天津", ["天津", "南开大学", "天津大学", "天津师范大学", "天津出版传媒"]),
    ("重庆", ["重庆", "重庆大学", "西南大学", "西南政法大学", "重庆邮电大学", "重庆日报"]),
    ("福建", ["福建", "福州", "厦门", "泉州", "厦门大学", "福州大学", "福建师范大学", "华侨大学", "海峡出版"]),
    ("安徽", ["安徽", "合肥", "芜湖", "中国科学技术大学", "安徽大学", "合肥工业大学", "安徽师范大学", "时代出版", "皖新传媒"]),
    ("辽宁", ["辽宁", "沈阳", "大连", "大连理工大学", "东北大学", "辽宁大学", "辽宁师范大学", "北方联合出版"]),
    ("吉林", ["吉林", "长春", "吉林大学", "东北师范大学", "吉林出版"]),
    ("黑龙江", ["黑龙江", "哈尔滨", "哈尔滨工业大学", "哈尔滨工程大学", "黑龙江大学", "东北林业大学", "黑龙江出版"]),
    ("山西", ["山西", "太原", "山西大学", "太原理工大学", "山西出版传媒", "三晋出版社"]),
    ("河北", ["河北", "石家庄", "保定", "秦皇岛", "唐山", "河北大学", "燕山大学", "河北师范大学", "河北出版传媒"]),
    ("江西", ["江西", "南昌", "南昌大学", "江西师范大学", "江西财经大学", "中文天地", "中文传媒", "江西出版", "江西日报"]),
    ("广西", ["广西", "南宁", "桂林", "广西大学", "广西师范大学", "广西出版传媒", "接力出版社"]),
    ("云南", ["云南", "昆明", "云南大学", "云南师范大学", "云南出版"]),
    ("贵州", ["贵州", "贵阳", "贵州大学", "贵州师范大学", "贵州出版"]),
    ("甘肃", ["甘肃", "兰州", "兰州大学", "西北师范大学", "读者出版", "甘肃省图书馆"]),
    ("内蒙古", ["内蒙古", "呼和浩特", "包头", "内蒙古大学", "内蒙古师范大学"]),
    ("新疆", ["新疆", "乌鲁木齐", "石河子", "新疆大学", "石河子大学", "新疆日报"]),
    ("海南", ["海南", "海口", "三亚", "海南大学", "海南师范大学"]),
    ("宁夏", ["宁夏", "银川", "宁夏大学"]),
    ("青海", ["青海", "西宁", "青海大学", "青海师范大学"]),
    ("西藏", ["西藏", "拉萨", "西藏大学"]),
    ("香港", ["香港", "香港大学", "香港中文大学", "香港科技大学", "香港浸会大学", "香港城市大学", "香港理工大学"]),
    ("澳门", ["澳门", "澳门大学", "澳门科技大学"]),
    ("台湾", ["台湾", "台北", "高雄", "台中", "台湾大学", "政治大学"]),
]

EN_PROVINCE_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("北京", ["beijing", "peking", "tsinghua", "renmin university", "communication university of china", "chinese academy of sciences", "chinese academy of social sciences", "national library of china", "istic"]),
    ("上海", ["shanghai", "fudan", "tongji", "east china normal"]),
    ("湖北", ["hubei", "wuhan", "huazhong", "zhongnan university of economics"]),
    ("江苏", ["jiangsu", "nanjing", "soochow", "suzhou", "southeast university", "hohai", "jiangnan university", "china pharmaceutical"]),
    ("广东", ["guangdong", "guangzhou", "shenzhen", "sun yat-sen", "south china", "jinan university"]),
    ("浙江", ["zhejiang", "hangzhou", "ningbo"]),
    ("四川", ["sichuan", "chengdu", "uestc", "southwestern university of finance"]),
    ("陕西", ["shaanxi", "xi'an", "xian", "northwest university", "northwestern polytechnical"]),
    ("湖南", ["hunan", "changsha", "central south university", "xiangtan"]),
    ("山东", ["shandong", "jinan", "qingdao", "ocean university of china"]),
    ("河南", ["henan", "zhengzhou"]),
    ("天津", ["tianjin", "nankai"]),
    ("重庆", ["chongqing", "southwest university"]),
    ("福建", ["fujian", "fuzhou", "xiamen"]),
    ("安徽", ["anhui", "hefei", "university of science and technology of china"]),
    ("辽宁", ["liaoning", "shenyang", "dalian", "northeastern university"]),
    ("吉林", ["jilin", "changchun", "northeast normal"]),
    ("黑龙江", ["heilongjiang", "harbin"]),
    ("山西", ["shanxi", "taiyuan"]),
    ("河北", ["hebei", "shijiazhuang", "yanshan"]),
    ("江西", ["jiangxi", "nanchang"]),
    ("广西", ["guangxi", "nanning", "guilin"]),
    ("云南", ["yunnan", "kunming"]),
    ("贵州", ["guizhou", "guiyang"]),
    ("甘肃", ["gansu", "lanzhou"]),
    ("内蒙古", ["inner mongolia", "hohhot"]),
    ("新疆", ["xinjiang", "urumqi"]),
    ("海南", ["hainan", "haikou"]),
    ("宁夏", ["ningxia", "yinchuan"]),
    ("青海", ["qinghai", "xining"]),
    ("西藏", ["tibet", "lhasa"]),
    ("香港", ["hong kong"]),
    ("澳门", ["macau", "macao"]),
    ("台湾", ["taiwan", "taipei"]),
]

# Ordered carefully: Publishers & Journal Offices & Research Institutes (CAS/CASS) checked BEFORE generic '学院' in University!
INST_TYPE_RULES: List[Tuple[str, str, re.Pattern]] = [
    ("publisher", "出版集团与出版社", re.compile(r"(?:出版社|出版集团|出版传媒|书局|书社|印书馆|出版公司|出版有限公司|发行集团|书店|图书公司)")),
    ("journal_office", "期刊社与编辑部", re.compile(r"(?:编辑部|期刊社|杂志社|报社|报业集团|融媒体|电视台|广播)")),
    ("research_inst", "科研院所、学会与图书馆", re.compile(r"(?:^(?:中国科学院|中国社会科学院|中国工程院)(?!大学)|研究院|研究所|社科院|社会科学院|图书馆|情报所|信息中心|学会|协会|委员会|研究中心|疾控中心|医院)")),
    ("university", "高校与院系", re.compile(r"(?:大学|学院|党校|师范|职业技术|高专)")),
]


def infer_province(institution: str) -> str:
    text = (institution or "").strip()
    if not text:
        return ""
    for prov, kws in CN_PROVINCE_KEYWORDS:
        for kw in kws:
            if kw in text:
                return prov
    low = text.lower()
    for prov, kws in EN_PROVINCE_KEYWORDS:
        for kw in kws:
            if kw in low:
                return prov
    return ""


def infer_inst_type(institution: str) -> str:
    text = (institution or "").strip()
    if not text:
        return "other"
    # Universities containing Academy name (e.g., 中国科学院大学 / 中国社会科学院大学) are universities
    if text.endswith("大学"):
        return "university"
    for code, _, pat in INST_TYPE_RULES:
        if pat.search(text):
            return code
    return "other"


def infer_fund_level(
    fund_raw: str,
    fund_checked: bool = True,
    data_tier: str = "full_meta",
    abstract: str = "",
) -> str:
    text = (fund_raw or "").strip()
    if text:
        if re.search(r"国家社会科学|国家社科", text):
            return "nssfc"
        if re.search(r"国家自然科学|国家自科|NSFC", text, re.IGNORECASE):
            return "nsfc"
        if re.search(r"教育部", text):
            return "moe"
        if re.search(r"(?:省|市|自治区|国家新闻出版署|中宣部|中国科协|财政部|科技部|博士后|出版融合发展|中央高校)", text):
            return "provincial"
        return "other_fund"
    if data_tier == "toc_catalog" or not fund_checked or len((abstract or "").strip()) < 15:
        return "unknown"
    return "unfunded"


def guess_journal_layer(journal_name: str) -> Tuple[str, str]:
    j = (journal_name or "").strip()
    if re.search(r"(?:出版|编辑|书业|印刷|版权|阅读|辞书|学报编辑)", j):
        return "cn_l2_general", "普刊/待核"
    if re.search(r"(?:图书|情报|文献|档案|数据|知识发现)", j):
        return "cn_l3_lis", "交叉刊/待核"
    if re.search(r"(?:新闻|传播|传媒|记者|媒介|广播|电视|影视)", j):
        return "cn_l4_comm", "交叉刊/待核"
    return "cn_l2_general", "普刊/待核"


_INST_PREFIX_RE = re.compile(
    r"^(?:[\s\ue000-\uf8ff\(\)（）\[\]【】①-⑩\.．、,，;；:：]+|\d+[\)）\]】\.．、\s\ue000-\uf8ff]+)+"
)
_INST_PUA_RE = re.compile(r"[\ue000-\uf8ff]+")


def canonical_institution(raw: str) -> str:
    """Non-destructively strip OCR/PDF PUA chars and leading numbering prefixes (e.g. '1）武汉大学', '2\\ue010武汉大学')."""
    s = _INST_PREFIX_RE.sub("", (raw or "").strip())
    s = _INST_PUA_RE.sub("", s).strip()
    return _INST_PREFIX_RE.sub("", s).strip()
