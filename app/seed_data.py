from datetime import datetime, timezone
from .database import get_db

PUBLISHERS = [
    # --- STM & Professional ---
    {
        "id": "relx",
        "name": "RELX (Elsevier)",
        "name_zh": "励讯集团（爱思唯尔）",
        "parent_group": "RELX plc",
        "sector": "STM",
        "hq_country": "UK / Netherlands",
        "currency": "GBP",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.relx.com/investors/annual-reports",
        "rss_url": "",
        "description": "全球头部信息分析与学术出版集团，旗下 Elsevier 深度覆盖学术期刊、科研评价数据库与临床决策工具。",
        "keywords": "relx,elsevier,scopus,scival,sciencedirect,lexisnexis,pure,clinicalkey,mendeley",
    },
    {
        "id": "springer_nature",
        "name": "Springer Nature",
        "name_zh": "施普林格·自然",
        "parent_group": "Springer Nature AG & Co. KGaA",
        "sector": "STM",
        "hq_country": "Germany / UK",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://group.springernature.com/gp/group/investors",
        "rss_url": "",
        "description": "全球核心 STM 学术出版集团，拥有 Nature、Springer、BMC、Palgrave Macmillan 等品牌，积极推进开放获取转型。",
        "keywords": "springer,nature,bmc,palgrave,nature index,research square,cureus",
    },
    {
        "id": "wiley",
        "name": "John Wiley & Sons",
        "name_zh": "约翰威立",
        "parent_group": "John Wiley & Sons, Inc.",
        "sector": "STM",
        "hq_country": "USA",
        "currency": "USD",
        "fiscal_year_end": "04-30",
        "ir_url": "https://investors.wiley.com/",
        "rss_url": "",
        "description": "美国老牌学术与教育出版商，近年剥离非核心大学服务后聚焦科研出版、AI 语料授权与专业学习。",
        "keywords": "wiley,hindawi,atypon,wiley online library,cochrane",
    },
    {
        "id": "informa_tf",
        "name": "Informa (Taylor & Francis)",
        "name_zh": "英富曼（泰勒与弗朗西斯）",
        "parent_group": "Informa plc",
        "sector": "STM",
        "hq_country": "UK",
        "currency": "GBP",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.informa.com/investors/",
        "rss_url": "",
        "description": "英国 B2B 会展与学术出版集团，旗下 Taylor & Francis 与 Routledge 在人文社科及 STM 专著领域优势显著。",
        "keywords": "informa,taylor & francis,taylor and francis,routledge,f1000,crc press,dovepress",
    },
    {
        "id": "wolters_kluwer",
        "name": "Wolters Kluwer",
        "name_zh": "威科集团",
        "parent_group": "Wolters Kluwer N.V.",
        "sector": "STM",
        "hq_country": "Netherlands",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.wolterskluwer.com/en/investors",
        "rss_url": "",
        "description": "荷兰专业信息与软件解决方案巨头，高度数字化，覆盖医疗健康（Ovid/UpToDate）、财税、法务与合规。",
        "keywords": "wolters kluwer,ovid,uptodate,lippincott,cch",
    },
    {
        "id": "sage",
        "name": "Sage Publishing",
        "name_zh": "赛吉出版",
        "parent_group": "Independent / Trust",
        "sector": "STM",
        "hq_country": "USA / UK",
        "currency": "USD",
        "fiscal_year_end": "12-31",
        "ir_url": "https://group.sagepub.com/",
        "rss_url": "",
        "description": "独立学术出版商，在社会科学方法论、人文社科期刊与高校数字研究工具领域极具影响力。",
        "keywords": "sage publishing,sagepub,sage research methods,lean library,technology from sage",
    },
    {
        "id": "clarivate",
        "name": "Clarivate (Research Analytics)",
        "name_zh": "科睿唯安（科研评价对照）",
        "parent_group": "Clarivate plc",
        "sector": "STM",
        "hq_country": "UK / USA",
        "currency": "USD",
        "fiscal_year_end": "12-31",
        "ir_url": "https://ir.clarivate.com/",
        "rss_url": "",
        "description": "科研评价与知识基础设施关键主体，旗下 Web of Science、InCites、JCR、ProQuest 与 Ex Libris 深刻影响全球高校科研评价。",
        "keywords": "clarivate,web of science,incites,jcr,proquest,ex libris,endnote",
    },
    {
        "id": "digital_science",
        "name": "Digital Science",
        "name_zh": "Digital Science（科研工具对照）",
        "parent_group": "Holtzbrinck Publishing Group",
        "sector": "STM",
        "hq_country": "UK",
        "currency": "GBP",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.digital-science.com/",
        "rss_url": "",
        "description": "霍尔茨布林克旗下科研数据与开放科学工具生态，拥有 Dimensions、Altmetric、Figshare、Symplectic 与 Overleaf。",
        "keywords": "digital science,dimensions,altmetric,figshare,symplectic,overleaf,writefull",
    },
    {
        "id": "degruyter_brill",
        "name": "De Gruyter Brill",
        "name_zh": "德古意特·博睿（人文社科专著巨头）",
        "parent_group": "De Gruyter Brill",
        "sector": "STM",
        "hq_country": "Germany / Netherlands (Leiden)",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.degruyterbrill.com/",
        "rss_url": "",
        "description": "由德国 De Gruyter 与荷兰莱顿百年人文社科名社 Brill 合并而成，是欧洲及荷兰人文社科专著、史料集与 BPC 商业模式的核心代表。",
        "keywords": "brill,de gruyter,degruyter,leiden,monograph,bpc,humanities",
    },
    {
        "id": "oup",
        "name": "Oxford University Press (OUP)",
        "name_zh": "牛津大学出版社",
        "parent_group": "University of Oxford",
        "sector": "STM",
        "hq_country": "UK",
        "currency": "GBP",
        "fiscal_year_end": "03-31",
        "ir_url": "https://corp.oup.com/annual-report/",
        "rss_url": "",
        "description": "全球规模最大的大学出版社，在人文社科权威专著声望、非营利治理与高校转换协议方面具有标杆意义。",
        "keywords": "oxford university press,oup,oxford academic,oxford scholarship",
    },
    {
        "id": "cup",
        "name": "Cambridge University Press (CUP)",
        "name_zh": "剑桥大学出版社",
        "parent_group": "Cambridge University Press & Assessment",
        "sector": "STM",
        "hq_country": "UK",
        "currency": "GBP",
        "fiscal_year_end": "07-31",
        "ir_url": "https://www.cambridge.org/about-us/annual-report",
        "rss_url": "",
        "description": "剑桥大学旗下出版与测评机构，率先探索 Flip It Open 等人文社科专著开放获取新模式与大规模 Read & Publish 协议。",
        "keywords": "cambridge university press,cup,cambridge core,flip it open",
    },
    # --- Trade (Big Five) ---
    {
        "id": "prh",
        "name": "Penguin Random House",
        "name_zh": "企鹅兰登书屋",
        "parent_group": "Bertelsmann SE",
        "sector": "TRADE",
        "hq_country": "USA / Germany",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.bertelsmann.com/investor-relations/",
        "rss_url": "",
        "description": "全球规模最大的大众图书出版商，贝塔斯曼集团核心板块，覆盖英语、西语及多语种虚构与非虚构出版。",
        "keywords": "penguin random house,bertelsmann,dk,dorling kindersley,prh",
    },
    {
        "id": "harpercollins",
        "name": "HarperCollins",
        "name_zh": "哈珀柯林斯",
        "parent_group": "News Corp",
        "sector": "TRADE",
        "hq_country": "USA",
        "currency": "USD",
        "fiscal_year_end": "06-30",
        "ir_url": "https://investors.newscorp.com/",
        "rss_url": "",
        "description": "新闻集团旗下大众出版巨头，在有声书流媒体合作与非虚构内容 AI 授权策略上动向活跃。",
        "keywords": "harpercollins,news corp,harlequin",
    },
    {
        "id": "hachette",
        "name": "Hachette Livre",
        "name_zh": "阿歇特出版集团",
        "parent_group": "Lagardère / Louis Hachette Group",
        "sector": "TRADE",
        "hq_country": "France",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.lagardere.com/en/investor-relations/",
        "rss_url": "",
        "description": "法国及欧洲领先的大众与教育出版集团，业务横跨大众图书、分刊、桌游与教育出版。",
        "keywords": "hachette,lagardere,hachette book group",
    },
    {
        "id": "simon_schuster",
        "name": "Simon & Schuster",
        "name_zh": "西蒙与舒斯特",
        "parent_group": "KKR",
        "sector": "TRADE",
        "hq_country": "USA",
        "currency": "USD",
        "fiscal_year_end": "12-31",
        "ir_url": "https://www.simonandschuster.com/",
        "rss_url": "",
        "description": "美国五大出版商之一，由私募基金 KKR 收购独立运营，聚焦畅销书、有声书与国际渠道扩张。",
        "keywords": "simon & schuster,simon and schuster,kkr",
    },
    {
        "id": "macmillan",
        "name": "Macmillan Publishers",
        "name_zh": "麦克米伦出版",
        "parent_group": "Holtzbrinck Publishing Group",
        "sector": "TRADE",
        "hq_country": "USA / Germany",
        "currency": "EUR",
        "fiscal_year_end": "12-31",
        "ir_url": "https://us.macmillan.com/",
        "rss_url": "",
        "description": "霍尔茨布林克集团旗下大众与高教出版品牌，在文学、非虚构与高等教育教材方面深耕多年。",
        "keywords": "macmillan,holtzbrinck,pan macmillan,tor books",
    },
    # --- Education ---
    {
        "id": "pearson",
        "name": "Pearson",
        "name_zh": "培生集团",
        "parent_group": "Pearson plc",
        "sector": "EDUCATION",
        "hq_country": "UK",
        "currency": "GBP",
        "fiscal_year_end": "12-31",
        "ir_url": "https://plc.pearson.com/en-GB/investors",
        "rss_url": "",
        "description": "全球领先的教育测评与终身学习公司，已从传统教材商深度转型为考试测评与 AI 自适应学习平台。",
        "keywords": "pearson,vue,credly,mondly,pearson+",
    },
    {
        "id": "mcgraw_hill",
        "name": "McGraw Hill",
        "name_zh": "麦格劳希尔",
        "parent_group": "Platinum Equity",
        "sector": "EDUCATION",
        "hq_country": "USA",
        "currency": "USD",
        "fiscal_year_end": "03-31",
        "ir_url": "https://www.mheducation.com/",
        "rss_url": "",
        "description": "美国头部 K12 与高等教育数字出版商，核心优势在于数字课件、自适应学习平台与医学专业出版。",
        "keywords": "mcgraw hill,mcgraw-hill,aleks,connect",
    },
    {
        "id": "cengage",
        "name": "Cengage Group",
        "name_zh": "圣智学习集团",
        "parent_group": "Cengage Group",
        "sector": "EDUCATION",
        "hq_country": "USA",
        "currency": "USD",
        "fiscal_year_end": "03-31",
        "ir_url": "https://www.cengagegroup.com/investors/",
        "rss_url": "",
        "description": "聚焦美国高等教育订阅制教材（Cengage Unlimited）、图书馆数据库（Gale）及职业技能培训。",
        "keywords": "cengage,gale,mindtap,ed2go",
    },
]

SEGMENTS = [
    # RELX
    ("relx_stm", "relx", "Scientific, Technical & Medical (Elsevier)", "学术期刊与科研分析", "ScienceDirect, Scopus, SciVal, Pure, ClinicalKey", "集团高利润核心板块，电子化与分析工具占比持续提升", "从期刊订阅向科研评价底座与临床 AI 决策延伸"),
    ("relx_risk", "relx", "Risk", "专业信息与决策分析", "LexisNexis Risk Solutions", "集团增速最快、利润率领先板块", "大数据风控与行业决策分析"),
    ("relx_legal", "relx", "Legal", "专业信息与决策分析", "LexisNexis, Lexis+ AI", "法律信息检索与生成式 AI 法律助手", "以生成式 AI 驱动法律工作流升级"),
    ("relx_exhibitions", "relx", "Exhibitions (RX)", "会展与B2B服务", "RX Global Events", "线下会展恢复与数字化增值服务", "会展数据化与精准匹配"),
    # Springer Nature
    ("sn_research", "springer_nature", "Research", "学术期刊与科研分析", "Nature Portfolio, Springer, BMC, Palgrave, Cureus", "集团最核心营收与利润来源，OA 占比领先", "加速金色 OA 转型、转换协议与 AI 审稿/诚信工具"),
    ("sn_health", "springer_nature", "Health", "专业信息与决策分析", "Adis, Springer Healthcare", "面向医药与临床专业人士的资讯与医学教育", "精准医学信息与药企合规服务"),
    ("sn_education", "springer_nature", "Education", "教育出版与测评", "Macmillan Education", "国际英语教学与课程教材", "数字化课堂资源与区域课程本地化"),
    # Wiley
    ("wiley_research", "wiley", "Research", "学术期刊与科研分析", "Wiley Online Library, Atypon, Cochrane Library", "期刊出版、学会合作与出版平台技术", "推进开放获取、修复学术诚信体系并拓展 AI 语料授权"),
    ("wiley_learning", "wiley", "Learning", "教育出版与测评", "For Dummies, ZyBooks, Professional Books", "高等教育数字教材与专业图书", "聚焦数字学习平台与 AI 内容授权"),
    # Informa / T&F
    ("informa_tf", "informa_tf", "Taylor & Francis", "学术期刊与科研分析", "Routledge, CRC Press, F1000, Taylor & Francis Online", "人文社科专著与 STM 期刊双轮驱动", "扩大开放研究平台（F1000）与非独家 AI 数据合作"),
    ("informa_markets", "informa_tf", "Informa Markets & Connect", "会展与B2B服务", "Global B2B Trade Shows, Digital Media", "全球 B2B 会展与垂直行业营销", "会展与第一方商业数据整合"),
    # Wolters Kluwer
    ("wk_health", "wolters_kluwer", "Health", "专业信息与决策分析", "UpToDate, Ovid, Lippincott", "临床决策支持与医学期刊", "深度融合生成式 AI 提升临床检索效率"),
    ("wk_tax_legal", "wolters_kluwer", "Tax, Accounting & Legal", "专业信息与决策分析", "CCH Axcess, VitalLaw, TeamMate", "财税、法律与企业合规软件", "云端 SaaS 与专家工作流自动化"),
    # Sage
    ("sage_research", "sage", "Academic Journals & Research Tools", "学术期刊与科研分析", "Sage Journals, Sage Research Methods, Lean Library", "社科期刊集群与研究方法数字产品", "强化图书馆工作流工具与独立学术出版治理"),
    # Clarivate
    ("clarivate_ag", "clarivate", "Academia & Government (A&G)", "科研评价与基础设施", "Web of Science, InCites, JCR, ProQuest, Ex Libris", "高校科研评价、文献计量与图书馆管理系统核心", "构建 AI 辅助科研发现与机构评价分析生态"),
    ("clarivate_ip", "clarivate", "Intellectual Property & Life Sciences", "专业信息与决策分析", "Derwent, Cortellis", "专利情报与医药研发数据", "垂直行业数据与分析订阅"),
    # Digital Science
    ("ds_tools", "digital_science", "Research Intelligence & Open Science", "科研评价与基础设施", "Dimensions, Altmetric, Figshare, Symplectic, Overleaf", "面向高校与资助机构的开放科学和科研评价工具", "契合负责任科研评价（DORA/CoARA）的多维指标与 CRIS 工具"),
    # De Gruyter Brill
    ("dgb_hss", "degruyter_brill", "Humanities & Social Sciences Monographs", "人文社科专著与开放图书", "Brill Online, De Gruyter Books, Reference Works", "欧洲人文社科专著、史料校勘与高端参考书核心供给方", "合并后强化数字专著平台、探索 S2O 与专著 BPC 分层定价"),
    # OUP
    ("oup_academic", "oup", "Academic Publishing (Books & Journals)", "大学出版社与开放专著", "Oxford Academic, Oxford Scholarship Online, OUP Journals", "全球人文社科最具渠道声望的大学出版社板块", "推进 Read & Publish 协议与机构资助开放专著（BPC）"),
    # CUP
    ("cup_academic", "cup", "Academic Publishing (Cambridge Core)", "大学出版社与开放专著", "Cambridge Core, Cambridge Elements, Flip It Open", "高度推进开放获取转型的大学出版社标杆", "以 Flip It Open（销售达标即转 OA）破解人文专著 BPC 困境"),
    # Trade Big Five
    ("prh_trade", "prh", "Global Trade Publishing", "大众图书与有声书", "Penguin, Random House, DK, Knopf", "全球最大大众图书营收体量", "强化多语种版权运营、直接面向读者（D2C）与有声书"),
    ("hc_trade", "harpercollins", "Book Publishing (Trade)", "大众图书与有声书", "HarperCollins, Harlequin, William Morrow", "大众畅销书、基督教出版与数字音频", "借 Spotify 等渠道扩大有声书收入，探索非虚构 AI 授权"),
    ("hachette_trade", "hachette", "Trade, Partworks & Education", "大众图书与有声书", "Hachette Book Group, Little Brown, Orion", "欧美多市场大众图书与分刊业务", "稳健并购中小品牌与拓展棋牌/周边衍生业务"),
    ("ss_trade", "simon_schuster", "Trade & Audio Publishing", "大众图书与有声书", "Simon & Schuster, Scribner, Atria", "畅销书与有声书高占比", "独立运营后加强全球发行网络与音频产能"),
    ("mac_trade", "macmillan", "Trade & Higher Ed", "大众图书与有声书", "Tor, Flatiron, St. Martin's, Macmillan Learning", "文学科幻类型书与美国高教教材", "类型文学 IP 化与数字教学课件协同"),
    # Education
    ("pearson_assess", "pearson", "Assessment & Qualifications", "教育出版与测评", "Pearson VUE, UK & US Qualifications", "集团核心现金牛，高壁垒考试测评业务", "全球专业资格认证与数字化考务扩张"),
    ("pearson_he", "pearson", "Higher Education & Workforce", "教育出版与测评", "Pearson+, Credly, Mondly", "高教数字订阅与企业技能认证", "内置 AI 学习导师工具提升订阅留存"),
    ("mh_ed", "mcgraw_hill", "K-12 & Higher Education", "教育出版与测评", "Connect, ALEKS, AccessMedicine", "北美 K12 与高教数字课程体系", "自适应学习算法与数字课件高占比"),
    ("cengage_ed", "cengage", "Higher Ed & Gale Research", "教育出版与测评", "Cengage Unlimited, MindTap, Gale", "高校订阅制教材与图书馆数字档案", "降本增效与职业教育赛道拓展"),
]

RSS_SOURCES = [
    ("The Scholarly Kitchen", "https://scholarlykitchen.sspnet.org/feed/", "", "STM"),
    ("Leiden Madtrics (CWTS 科研评价)", "https://www.leidenmadtrics.nl/rss.xml", "", "STM"),
    ("Research Information", "https://www.researchinformation.info/rss.xml", "", "STM"),
    ("Retraction Watch", "https://retractionwatch.com/feed/", "", "STM"),
    ("cOAlition S News", "https://www.coalition-s.org/feed/", "", "STM"),
    ("Open Book Publishers (开放专著)", "https://blogs.openbookpublishers.com/feed/", "", "STM"),
    ("Digital Science News", "https://www.digital-science.com/feed/", "digital_science", "STM"),
    ("Publishers Weekly", "https://www.publishersweekly.com/pw/feeds/recent/index.xml", "", "TRADE"),
    ("Publishing Perspectives", "https://publishingperspectives.com/feed/", "", "TRADE"),
]

SEED_INTELLIGENCE = [
    {
        "publisher_id": "relx",
        "segment_id": "relx_stm",
        "title": "Elsevier 持续推进 Scopus AI 与 Pure 科研管理系统联动",
        "summary": "爱思唯尔在 STM 板块强化科研评价与机构研究管理工作流整合，通过生成式 AI 辅助文献综述与科研影响力分析，巩固高校端基础设施粘性。",
        "category": "RESEARCH_EVAL",
        "event_date": "2026-02-18",
        "tags": "Scopus AI,Pure,CRIS,科研评价,工作流",
        "source_type": "ANNUAL_REPORT",
        "source_title": "RELX Annual Report 2025 (示例基座数据)",
        "source_url": "https://www.relx.com/investors/annual-reports",
        "evidence_quote": "示例条目：可在「年报 PDF 工作台」上传真实年报 PDF，自动抽取带精确页码的原文证据进行替换或补充。",
        "verified": 1,
        "starred": 1,
    },
    {
        "publisher_id": "springer_nature",
        "segment_id": "sn_research",
        "title": "Springer Nature 开放获取文章占比过半，转换协议持续扩容",
        "summary": "在 Research 板块中，金色 OA 论文占比与欧洲及北美高校联盟转换协议（Transformative Agreements）继续扩大，同时加强自研 AI 工具用于同行评审匹配与诚信筛查。",
        "category": "OA",
        "event_date": "2026-03-10",
        "tags": "Open Access,转换协议,金色OA,Research板块",
        "source_type": "ANNUAL_REPORT",
        "source_title": "Springer Nature Annual Report 2025 (示例基座数据)",
        "source_url": "https://group.springernature.com/gp/group/investors",
        "evidence_quote": "示例条目：展示 OA 转型与转换协议在 Research 板块中的核心权重。",
        "verified": 1,
        "starred": 1,
    },
    {
        "publisher_id": "wiley",
        "segment_id": "wiley_research",
        "title": "Wiley 剥离大学服务后聚焦科研出版与 AI 大模型语料授权",
        "summary": "威立完成非核心教育服务剥离，将战略重心收拢至 Research 与 Learning 双板块；同时通过向科技企业授权专业语料库开辟新的 AI 版权变现路径，引发学术界对作者授权机制的广泛讨论。",
        "category": "AI",
        "event_date": "2026-01-22",
        "tags": "AI授权,版权治理,板块重组,利益相关者",
        "source_type": "MANUAL",
        "source_title": "Wiley FY2025/2026 战略跟踪 (示例基座数据)",
        "source_url": "https://investors.wiley.com/",
        "evidence_quote": "示例条目：可用于对比 STM 出版商在 AI 语料授权中的不同商业条款与利益相关者回应。",
        "verified": 1,
        "starred": 1,
    },
    {
        "publisher_id": "informa_tf",
        "segment_id": "informa_tf",
        "title": "Taylor & Francis 推进非独家 AI 数据合作并深化人文社科数字专著布局",
        "summary": "英富曼旗下 Taylor & Francis 一方面通过非独家 AI 内容授权协议增加数字收入，另一方面依托 Routledge 巩固人文社科专著与 F1000 开放研究平台。",
        "category": "AI",
        "event_date": "2025-11-14",
        "tags": "Taylor & Francis,Routledge,AI授权,人文社科",
        "source_type": "MANUAL",
        "source_title": "Informa 业务板块动态 (示例基座数据)",
        "source_url": "https://www.informa.com/investors/",
        "evidence_quote": "示例条目：人文社科出版商在 AI 授权与开放研究中的典型路径。",
        "verified": 1,
        "starred": 0,
    },
    {
        "publisher_id": "clarivate",
        "segment_id": "clarivate_ag",
        "title": "Clarivate 强化 Web of Science 与 ProQuest 整合，回应负责任科研评价趋势",
        "summary": "科睿唯安持续整合文献计量数据库与高校图书馆系统，推出面向机构层面的科研分析与 AI 检索助手，同时面对欧洲 CoARA/DORA 去单一指标化的评价改革压力。",
        "category": "RESEARCH_EVAL",
        "event_date": "2026-02-05",
        "tags": "Web of Science,CoARA,DORA,科研评价改革",
        "source_type": "MANUAL",
        "source_title": "Clarivate A&G 板块追踪 (示例基座数据)",
        "source_url": "https://ir.clarivate.com/",
        "evidence_quote": "示例条目：与荷兰 SEP 等定性导向评价体系形成鲜明对照的研究样本。",
        "verified": 1,
        "starred": 1,
    },
    {
        "publisher_id": "digital_science",
        "segment_id": "ds_tools",
        "title": "Digital Science 依托 Dimensions 与 Altmetric 拓展多元社会影响力评价场景",
        "summary": "面向高校与资助机构对“社会相关性（Societal Relevance）”和开放科学的评价需求，Digital Science 整合政策引用、科研数据仓储（Figshare）与机构 CRIS（Symplectic）工具。",
        "category": "RESEARCH_EVAL",
        "event_date": "2026-01-11",
        "tags": "Dimensions,Altmetric,Figshare,社会影响力,开放科学",
        "source_type": "MANUAL",
        "source_title": "Digital Science 生态追踪 (示例基座数据)",
        "source_url": "https://www.digital-science.com/",
        "evidence_quote": "示例条目：高度契合荷兰 SEP 评价框架中‘社会相关性’与‘开放科学’维度的工具观察。",
        "verified": 1,
        "starred": 1,
    },
    {
        "publisher_id": "wiley",
        "segment_id": "wiley_research",
        "title": "STM 出版商全面升级论文工厂检测与科研诚信审查流程",
        "summary": "在撤稿潮与生成式 AI 伪造论文压力下，威立、爱思唯尔与施普林格·自然均加大对自动化诚信筛查工具的投入，并参与 STM Integrity Hub 跨社协作。",
        "category": "INTEGRITY",
        "event_date": "2025-12-08",
        "tags": "学术诚信,论文工厂,STM Integrity Hub,撤稿治理",
        "source_type": "MANUAL",
        "source_title": "STM 学术诚信治理专题 (示例基座数据)",
        "source_url": "https://www.stm-assoc.org/",
        "evidence_quote": "示例条目：学术诚信已成为 STM 巨头运营成本与声誉治理的核心议题。",
        "verified": 1,
        "starred": 0,
    },
    {
        "publisher_id": "harpercollins",
        "segment_id": "hc_trade",
        "title": "HarperCollins 探索非虚构图书 AI 授权与流媒体有声书分发",
        "summary": "大众出版领域中，哈珀柯林斯率先就部分非虚构作品测试作者可选（Opt-in）的 AI 训练授权方案，并借流媒体平台扩大有声书消费规模。",
        "category": "AI",
        "event_date": "2025-11-28",
        "tags": "大众出版,AI授权,有声书,Opt-in",
        "source_type": "MANUAL",
        "source_title": "News Corp / HarperCollins 动态 (示例基座数据)",
        "source_url": "https://investors.newscorp.com/",
        "evidence_quote": "示例条目：展示大众出版商与 STM 出版商在 AI 版权策略上的异同。",
        "verified": 1,
        "starred": 0,
    },
    {
        "publisher_id": "prh",
        "segment_id": "prh_trade",
        "title": "Penguin Random House 通过中小社并购与版权声明应对生成式 AI",
        "summary": "企鹅兰登书屋在版权页明确加入限制未经授权 AI 训练的条款，同时继续通过收购细分领域出版品牌巩固全球大众图书份额。",
        "category": "MA_REORG",
        "event_date": "2025-10-20",
        "tags": "并购,AI版权声明,大众出版,企鹅兰登",
        "source_type": "MANUAL",
        "source_title": "Bertelsmann / PRH 跟踪 (示例基座数据)",
        "source_url": "https://www.bertelsmann.com/investor-relations/",
        "evidence_quote": "示例条目：大众出版头部品牌对版权防御的典型表态。",
        "verified": 1,
        "starred": 0,
    },
    {
        "publisher_id": "pearson",
        "segment_id": "pearson_assess",
        "title": "Pearson 聚焦考试测评（VUE）与 AI 自适应学习工具驱动高教转型",
        "summary": "培生集团持续巩固 Assessment & Qualifications 核心现金牛地位，并在 Pearson+ 平台嵌入生成式 AI 学习辅导功能以提升数字订阅留存率。",
        "category": "FINANCIAL",
        "event_date": "2026-02-27",
        "tags": "教育出版,考试测评,Pearson+,数字化转型",
        "source_type": "ANNUAL_REPORT",
        "source_title": "Pearson Annual Report 2025 (示例基座数据)",
        "source_url": "https://plc.pearson.com/en-GB/investors",
        "evidence_quote": "示例条目：传统教育出版商向测评与数字订阅平台转型的代表性案例。",
        "verified": 1,
        "starred": 0,
    },
]


LIFECYCLE_MATRIX = [
    (
        "relx",
        "Scopus / ScienceDirect / Embase",
        "SSRN (预印本) / Mendeley",
        "Editorial Manager (Aries)",
        "ScienceDirect / Cell Press / Lancet",
        "SciVal / Scopus CiteScore / PlumX",
        "Pure (CRIS) / Scopus AI / ClinicalKey AI",
    ),
    (
        "springer_nature",
        "SpringerLink / Nature.com",
        "Research Square (In Review)",
        "Snapp 自研投稿审稿平台",
        "Nature Portfolio / Springer / BMC",
        "Nature Index / SN Insights",
        "AI 审稿人推荐 / Geppetto 诚信检测",
    ),
    (
        "wiley",
        "Wiley Online Library / Cochrane",
        "Authorea (协作写作与预印本)",
        "Research Exchange (ReX)",
        "Atypon (行业核心宿主平台)",
        "期刊计量与学会表现分析",
        "AI 语料授权接口 / 学术诚信筛查",
    ),
    (
        "informa_tf",
        "Taylor & Francis Online",
        "F1000Research (开放研究预印与出版)",
        "Submission Portal / F1000 开放评议",
        "Routledge / CRC Press / Dovepress",
        "人文社科专著与期刊影响力追踪",
        "非独家 AI 内容授权合作",
    ),
    (
        "wolters_kluwer",
        "Ovid / UpToDate",
        "临床指南与医学知识库",
        "Lippincott 医学期刊审稿流",
        "Ovid 医学平台 / Lippincott",
        "临床循证与医疗决策指标",
        "UpToDate Enterprise AI / 财税法律 SaaS",
    ),
    (
        "sage",
        "Sage Journals / Sage Research Methods",
        "Advance (社科预印本)",
        "Sage Track / 独立编辑流",
        "Sage Journals / CQ Press",
        "社科方法论与社会影响评估支持",
        "Lean Library (高校图书馆插件)",
    ),
    (
        "clarivate",
        "Web of Science / ProQuest",
        "EndNote (文献管理与写作)",
        "ScholarOne Manuscripts",
        "Ex Libris / Alma (高校图书馆底座)",
        "JCR (影响因子) / InCites / ESI",
        "WoS Research Assistant (AI)",
    ),
    (
        "digital_science",
        "Dimensions (全链条科研数据库)",
        "Overleaf (LaTeX 协作) / Writefull",
        "Ripeta (科研诚信与可复现审查)",
        "Figshare (开放数据仓储)",
        "Altmetric (多元社会影响力指标)",
        "Symplectic Elements (高校 CRIS)",
    ),
    (
        "degruyter_brill",
        "De Gruyter Brill 数字文献库",
        "人文史料校勘与多语种专著编辑",
        "人文社科同行评审与丛书编委制",
        "Brill Online / De Gruyter 专著平台",
        "人文学科渠道声望锚点（高影响力名社）",
        "开放专著试点（S2O / 机构基金合作）",
    ),
    (
        "oup",
        "Oxford Academic 检索底座",
        "学术专著与牛津参考工具书生态",
        "顶尖大学出版社双盲审稿体系",
        "Oxford Academic / Oxford Journals",
        "人文社科专著声望最高标杆之一",
        "机构 Read & Publish 与开放专著基金对接",
    ),
    (
        "cup",
        "Cambridge Core 开放发现平台",
        "Cambridge Elements（短篇创新专著）",
        "开放评审与透明同行评议探索",
        "Cambridge Core",
        "积极适配多形态人文社科成果认可",
        "Flip It Open（无 BPC 开放专著创新模式）",
    ),
]

GOVERNANCE_PROFILES = [
    (
        "relx",
        "谨慎开放/强调自研封闭生态",
        "严格限制第三方抓取，强调自有数据仅用于内部 Scopus AI / ClinicalKey AI 迭代",
        "以混合期刊 + 国家/联盟转换协议并行，高影响力旗舰刊维持高 APC",
        "支持多元指标补充，但 Scopus/SciVal 仍深度绑定传统引文评价体系",
        "参与 STM Integrity Hub，加强图像篡改与审稿操弄检测",
    ),
    (
        "springer_nature",
        "可控合作/优先服务科研场景",
        "允许作者披露合规 AI 辅助写作，禁止 AI 列为作者，严控训练数据版权",
        "金色 OA 占比领先，欧洲（如荷兰/德国）转换协议核心签署方",
        "签署 DORA 并推出多元影响力叙事支持，但 Nature Index 仍具强排名效应",
        "自研 Geppetto 与 Snapp 检测工具，常态化筛查论文工厂",
    ),
    (
        "wiley",
        "积极探索商业化 AI 语料授权",
        "推进内容授权变现并发布作者 AI 使用指南，利益相关者对 Opt-out 机制讨论激烈",
        "广泛签署美欧高校联盟转换协议，持续扩大 OA 发文份额",
        "配合资助机构开放科学要求，侧重学会期刊生态稳定",
        "经历 Hindawi 撤稿风波后全面重构特刊审批与自动化诚信审查",
    ),
    (
        "informa_tf",
        "非独家 AI 数据合作模式",
        "与科技巨头签署非独家 AI 语料合作协议，探索人文社科内容新变现渠道",
        "通过 F1000 探索出版后开放同行评审，人文社科图书推进开放专著试点",
        "契合人文社科多元成果评价需求（如 Routledge 专著评价）",
        "强化特刊与客座编辑准入审核",
    ),
    (
        "clarivate",
        "聚焦平台内置 AI 科研助手",
        "依托 Web of Science 授权索引开发自有 AI 检索与分析工具",
        "通过 ProQuest/Ex Libris 支持高校图书馆 OA 资源发现与经费管理",
        "调整 JCR 覆盖范围以回应 DORA/CoARA，但仍是量化评价的核心符号",
        "定期剔除异常期刊（On Hold / Delisting），强化期刊质量准入",
    ),
    (
        "digital_science",
        "开放科研工具 + AI 写作辅助",
        "通过 Writefull/Dimensions AI 服务研究者，强调透明与负责任 AI",
        "通过 Figshare 深度服务数据开放与 FAIR 原则",
        "高度契合荷兰 SEP、DORA、CoARA 的多维评价与社会相关性（Altmetric）导向",
        "通过 Ripeta 提供自动化的科研诚信与可复现性核查",
    ),
    (
        "degruyter_brill",
        "审慎保护人文社科专著版权",
        "强调作者与编辑部在多语种、长周期人文专著中的版权主导权",
        "传统商业专著 BPC 门槛较高，近年同步探索 Subscribe to Open (S2O) 缓解高校基金压力",
        "在荷兰及欧洲人文学科评价中具备极强‘名社渠道声望’效应",
        "维护传统丛书主编与专家同行评议质量把关",
    ),
    (
        "oup",
        "非营利使命下的审慎 AI 授权",
        "注重作者知情权与学术规范，避免激进打包出售人文专著语料",
        "推进期刊转换协议与专著 OA，但高端专著 BPC 仍高于一般高校开放图书基金额度",
        "代表‘去 JIF 化’后仍难以撼动的大学出版社声望标尺",
        "严格执行 COPE 出版伦理与专著同行评议规范",
    ),
    (
        "cup",
        "透明化 AI 指南与开放转型并行",
        "发布清晰的生成式 AI 学术出版伦理准则，保护作者署名与原创性",
        "推出 Flip It Open（专著销量达标自动转开放获取），是破解专著 BPC 困境的代表性实验",
        "积极响应 DORA/CoARA，借 Cambridge Elements 拓宽专著形态边界",
        "推广开放数据与研究透明度政策",
    ),
    (
        "prh",
        "强硬防御版权（大众出版标杆）",
        "在图书版权页明确声明禁止未经许可用于 AI 模型训练",
        "非 OA 赛道，聚焦传统版权贸易、电子书与有声书 D2C",
        "不适用科研评价，核心关注图书畅销榜与版权保护",
        "加强 AI 伪造作者与盗版电子书打击",
    ),
    (
        "harpercollins",
        "作者可选（Opt-in）AI 授权试点",
        "针对部分非虚构作品测试作者自愿参与并获得报酬的 AI 训练授权",
        "非 OA 赛道，借流媒体平台扩大有声书分发",
        "不适用科研评价，聚焦大众阅读与版权分成透明化",
        "推动版权方与科技公司的合规授权框架",
    ),
    (
        "pearson",
        "AI 深度融入自适应学习产品",
        "以自有教材版权训练垂直 AI 辅导工具（Pearson+ AI），不对外裸售语料",
        "数字订阅替代一次性纸质教材，探索低成本包容性获取（Inclusive Access）",
        "聚焦标准化考试测评（VUE）与职业技能微认证（Credly）",
        "强化在线考试防作弊与 AI 监考合规",
    ),
]

# Reference segment mix (approximate structural reference in USD millions, editable by user with exact AR data)
SEGMENT_FINANCIALS = [
    ("relx", "FY2025", "Risk", 4250, 35.8, 37.2, 1, "参考结构：高增长高利润核心"),
    ("relx", "FY2025", "STM (Elsevier)", 3920, 33.0, 38.0, 1, "参考结构：科研期刊与分析底座"),
    ("relx", "FY2025", "Legal", 2480, 20.9, 21.5, 1, "参考结构：Lexis+ AI 驱动增长"),
    ("relx", "FY2025", "Exhibitions", 1220, 10.3, 28.0, 1, "参考结构：全球会展业务"),
    ("springer_nature", "FY2025", "Research", 1560, 76.0, 31.0, 1, "参考结构：集团绝对核心板块"),
    ("springer_nature", "FY2025", "Health", 210, 10.2, 18.0, 1, "参考结构：医药资讯"),
    ("springer_nature", "FY2025", "Education", 280, 13.8, 15.5, 1, "参考结构：国际教育出版"),
    ("wiley", "FY2025", "Research", 1080, 64.0, 29.0, 1, "参考结构：剥离大学服务后聚焦科研"),
    ("wiley", "FY2025", "Learning", 610, 36.0, 24.0, 1, "参考结构：专业学习与 AI 授权"),
    ("informa_tf", "FY2025", "Taylor & Francis", 890, 21.0, 35.5, 1, "参考结构：集团高利润学术支柱"),
    ("informa_tf", "FY2025", "Informa Markets & B2B", 3350, 79.0, 25.0, 1, "参考结构：B2B 会展与营销"),
    ("wolters_kluwer", "FY2025", "Health", 1680, 26.5, 25.2, 1, "参考结构：Ovid/UpToDate 医疗"),
    ("wolters_kluwer", "FY2025", "Tax, Accounting & Legal", 4660, 73.5, 27.8, 1, "参考结构：专业软件与合规"),
    ("pearson", "FY2025", "Assessment & Qualifications", 2050, 44.5, 23.0, 1, "参考结构：高壁垒考试测评现金牛"),
    ("pearson", "FY2025", "Higher Ed & Workforce", 2550, 55.5, 14.5, 1, "参考结构：高教数字订阅与英语"),
]


CURATED_JOURNALS = [
    # --- 出版学 ESCI & 核心期刊 ---
    ("Publishing Research Quarterly", "出版研究季刊", "1053-8801", "ESCI", "PUBLISHING", "Springer Nature", "国际出版学老牌核心刊，覆盖图书出版、数字出版与出版业经济"),
    ("Logos", "国际出版界论坛", "0957-9656", "ESCI", "PUBLISHING", "De Gruyter Brill", "聚焦全球图书与学术出版产业趋势、版权与出版政策"),
    ("Publications", "出版学开放期刊", "2304-6775", "ESCI", "PUBLISHING", "MDPI", "专注开放获取、同行评审、学术出版与科研评价（OA）"),
    ("Journal of Electronic Publishing", "电子出版杂志", "1080-2711", "ESCI", "PUBLISHING", "Michigan Publishing", "聚焦数字学术出版、开放专著与大学出版社转型（钻石 OA）"),
    ("Insights: The UKSG Journal", "UKSG 学术信息洞察", "2048-7754", "ESCI", "PUBLISHING", "Ubiquity Press", "高校图书馆与学术出版商对话核心刊（转换协议/OA/BPC）"),
    ("Book History", "书籍史", "1098-7371", "ESCI", "PUBLISHING", "Johns Hopkins UP", "出版史、阅读史与图书文化权威刊（A&HCI/ESCI）"),
    ("Learned Publishing", "学术出版", "0953-1513", "SSCI", "PUBLISHING", "Wiley / ALPSP", "全球 STM 与学术出版治理核心 SSCI 刊"),
    ("Journal of Scholarly Publishing", "学术出版杂志", "1198-9742", "SSCI", "PUBLISHING", "Univ. of Toronto Press", "聚焦大学出版社、人文社科专著出版与编辑实务"),
    ("Research Evaluation", "科研评价", "0958-2029", "SSCI", "PUBLISHING", "Oxford University Press", "科研评价改革、SEP/DORA/CoARA 与社会相关性顶刊"),
    ("Scientometrics", "科学计量学", "0138-9130", "SSCI", "PUBLISHING", "Springer Nature", "科学计量、引文分析与科研评价核心 SSCI 刊"),
    ("Quantitative Science Studies", "定量科学研究", "2641-3337", "SSCI", "PUBLISHING", "MIT Press", "ISSI 官方开放获取顶刊，深度关注开放科学与负责任评价"),
    ("Journal of Informetrics", "信息计量学杂志", "1751-1577", "SSCI", "PUBLISHING", "Elsevier", "文献计量与科研评价方法论顶刊"),
    # --- 新闻传播学 SSCI 核心期刊 ---
    ("Journal of Communication", "传播学杂志", "0021-9916", "SSCI", "COMM", "Oxford University Press", "ICA 旗舰顶刊，新闻传播学公认顶级 SSCI Q1"),
    ("New Media & Society", "新媒体与社会", "1461-4448", "SSCI", "COMM", "Sage", "数字媒体、平台治理、AI 传播与社会影响顶刊（Q1）"),
    ("Communication Research", "传播研究", "0093-6502", "SSCI", "COMM", "Sage", "传播学实证与理论研究核心顶刊（Q1）"),
    ("Digital Journalism", "数字新闻学", "2167-0811", "SSCI", "COMM", "Taylor & Francis", "数字新闻生产、算法与生成式 AI 新闻治理顶刊（Q1）"),
    ("Journalism Studies", "新闻学研究", "1461-670X", "SSCI", "COMM", "Taylor & Francis", "国际新闻学与新闻业转型核心 SSCI 刊（Q1）"),
    ("Journalism", "新闻学", "1464-8849", "SSCI", "COMM", "Sage", "新闻实践、新闻伦理与媒介制度核心 SSCI 刊（Q1）"),
    ("Journalism & Mass Communication Quarterly", "新闻与大众传播季刊", "1077-6990", "SSCI", "COMM", "Sage", "AEJMC 旗舰刊，新闻与大众传播历史最悠久顶刊（Q1）"),
    ("Information, Communication & Society", "信息、传播与社会", "1369-118X", "SSCI", "COMM", "Taylor & Francis", "数字社会、互联网治理与技术传播核心顶刊（Q1）"),
    ("Media, Culture & Society", "媒介、文化与社会", "0163-4437", "SSCI", "COMM", "Sage", "媒介政治经济学、文化产业与出版媒介研究重镇（Q1）"),
    ("Human Communication Research", "人类传播研究", "0360-3989", "SSCI", "COMM", "Oxford University Press", "ICA 旗下核心实证传播顶刊（Q1）"),
    ("Political Communication", "政治传播", "1058-4609", "SSCI", "COMM", "Taylor & Francis", "政治传播、公共政策话语与媒介影响顶刊（Q1）"),
    ("International Journal of Press/Politics", "国际新闻与政治杂志", "1940-1612", "SSCI", "COMM", "Sage", "新闻制度、公共政策与国际传播顶刊（Q1）"),
    ("Social Media + Society", "社交媒体与社会", "2056-3051", "SSCI", "COMM", "Sage", "社交媒体与平台传播开放获取顶刊（Q1）"),
    ("Communication Theory", "传播理论", "1050-3293", "SSCI", "COMM", "Oxford University Press", "传播学理论建构权威顶刊（Q1）"),
    ("International Journal of Communication", "国际传播杂志", "1932-8036", "SSCI", "COMM", "USC Annenberg Press", "新传领域著名的免费钻石 OA SSCI 期刊"),
    ("Chinese Journal of Communication", "中华传播学刊", "1754-4750", "SSCI", "COMM", "Taylor & Francis", "聚焦华语与大中华区新闻传播与媒介文化 SSCI 刊"),
]


def seed_database() -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        for p in PUBLISHERS:
            conn.execute(
                """
                INSERT OR IGNORE INTO publishers
                (id, name, name_zh, parent_group, sector, hq_country, currency, fiscal_year_end, ir_url, rss_url, description, keywords)
                VALUES (:id, :name, :name_zh, :parent_group, :sector, :hq_country, :currency, :fiscal_year_end, :ir_url, :rss_url, :description, :keywords)
                """,
                p,
            )

        for seg in SEGMENTS:
            conn.execute(
                """
                INSERT OR IGNORE INTO segments
                (id, publisher_id, raw_name, standard_category, core_products, revenue_note, strategic_focus)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                seg,
            )

        for src in RSS_SOURCES:
            conn.execute(
                """
                INSERT OR IGNORE INTO rss_sources (name, url, publisher_id, default_sector)
                VALUES (?, ?, ?, ?)
                """,
                src,
            )

        for cj in CURATED_JOURNALS:
            conn.execute(
                """
                INSERT OR IGNORE INTO curated_journals (name, name_zh, issn, index_type, discipline, publisher, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                cj,
            )

        for row in LIFECYCLE_MATRIX:
            conn.execute(
                """
                INSERT OR IGNORE INTO lifecycle_matrix
                (publisher_id, discovery, writing_preprint, submission_review, publishing_platform, research_evaluation, cris_ai_workflow)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )

        for row in GOVERNANCE_PROFILES:
            conn.execute(
                """
                INSERT OR IGNORE INTO governance_profiles
                (publisher_id, ai_licensing_stance, ai_author_policy, oa_ta_strategy, eval_reform_stance, integrity_measures)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                row,
            )

        fin_count = conn.execute("SELECT COUNT(*) FROM segment_financials").fetchone()[0]
        if fin_count == 0:
            for row in SEGMENT_FINANCIALS:
                conn.execute(
                    """
                    INSERT INTO segment_financials
                    (publisher_id, fiscal_year, segment_name, revenue_usd_m, share_pct, margin_pct, is_estimate, note)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row,
                )

        count = conn.execute("SELECT COUNT(*) FROM intelligence_items").fetchone()[0]
        if count == 0:
            for item in SEED_INTELLIGENCE:
                conn.execute(
                    """
                    INSERT INTO intelligence_items
                    (publisher_id, segment_id, title, summary, category, event_date, tags, source_type, source_title, source_url, evidence_quote, verified, starred, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["publisher_id"],
                        item["segment_id"],
                        item["title"],
                        item["summary"],
                        item["category"],
                        item["event_date"],
                        item["tags"],
                        item["source_type"],
                        item["source_title"],
                        item["source_url"],
                        item["evidence_quote"],
                        item["verified"],
                        item["starred"],
                        now,
                    ),
                )
