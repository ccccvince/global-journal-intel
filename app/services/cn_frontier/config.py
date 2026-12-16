"""Configuration, 4-layer CN journal catalog (CN-L1~CN-L4), taxonomy, boundary rules, and province mapping."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

CN_WORKSPACE_VERSION = "1.0.0"

CN_LAYERS: Dict[str, Dict[str, str]] = {
    "cn_l1_core": {
        "code": "CN-L1",
        "label": "CN-L1 出版学核心专业刊",
        "short": "L1 出版核心",
        "policy": "全量纳入研究论文（仅剔除卷首语、书讯、征稿、广告等非研究条目）",
        "color": "#002147",
    },
    "cn_l2_general": {
        "code": "CN-L2",
        "label": "CN-L2 出版与编辑专业普刊",
        "short": "L2 出版普刊",
        "policy": "放宽核心限制，全量纳入出版/数字出版/编辑实务专业普刊研究论文",
        "color": "#1f5a8a",
    },
    "cn_l3_lis": {
        "code": "CN-L3",
        "label": "CN-L3 图书情报与档案交叉刊",
        "short": "L3 图情交叉",
        "policy": "按中文出版边界规则过滤，保留学术出版、OA、期刊评价、预印本与出版伦理交叉论文，剔除纯馆藏编目与纯档案业务",
        "color": "#2a6f68",
    },
    "cn_l4_comm": {
        "code": "CN-L4",
        "label": "CN-L4 新闻传播学交叉刊",
        "short": "L4 新传交叉",
        "policy": "按中文出版边界规则过滤，保留出版业、数字阅读、网络文学、版权与书籍史交叉论文，剔除纯广电影视、广告公关与一般新闻采写",
        "color": "#9a5b13",
    },
}

CN_LAYER_ORDER: List[str] = ["cn_l1_core", "cn_l2_general", "cn_l3_lis", "cn_l4_comm"]

CN_SCOPE_MODES: Dict[str, str] = {
    "filtered": "全层过滤核心（CN-L1/L2 全量 + L3/L4 交叉过滤，推荐）",
    "publishing_only": "仅出版专业刊（CN-L1 核心 + CN-L2 普刊）",
    "core_only": "仅出版核心刊（CN-L1）",
    "reference": "全量入库参照（CN-L1～L4 全部文献）",
}

# Built-in 47 Chinese journals across 4 distinct layers (extensible via /admin or import auto-matching)
# openalex_source_id: verified OpenAlex source IDs; oa_cms/oa_archive_url: verified public open-access publisher archives (no login/CAPTCHA)
CN_JOURNALS: List[Dict[str, Any]] = [
    # ---- CN-L1: 出版学核心专业刊 (10) ----
    {"name": "出版科学", "issn": "1009-5853", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "湖北省编辑学会 / 武汉大学", "note": "出版学基础理论、学术出版、出版史与融合出版核心刊", "openalex_source_id": "S4306544215", "oa_cms": "magtech", "oa_archive_url": "http://cbkx.whu.edu.cn/jwk3/cbkx/CN/article/showOldVolumn.do"},
    {"name": "编辑学报", "issn": "1001-4314", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国科学技术期刊编辑学会", "note": "科技期刊编辑学、同行评议与学术规范核心刊", "openalex_source_id": "S4306500318", "oa_cms": "founder", "oa_archive_url": "http://bjxb.cessp.org.cn/ch/reader/issue_browser.aspx"},
    {"name": "中国科技期刊研究", "issn": "1001-7143", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国科学院自然科学期刊编辑研究会", "note": "科技期刊高质量发展、开放科学、集群化与期刊评价核心刊", "openalex_source_id": "S4306542142"},
    {"name": "科技与出版", "issn": "1005-0590", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "清华大学出版社", "note": "融合出版、AIGC、数字出版产业与学术出版核心刊", "openalex_source_id": "S4306556297", "oa_cms": "magtech", "oa_archive_url": "http://kjycb.tsinghuajournals.com/CN/article/showOldVolumn.do"},
    {"name": "编辑之友", "issn": "1003-6687", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "山西出版传媒集团", "note": "出版理论、版权治理、融合出版与媒介传播核心刊", "openalex_source_id": "S4306556987"},
    {"name": "出版发行研究", "issn": "1001-9316", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国新闻出版研究院", "note": "出版政策、书业发行、全民阅读与数字出版核心刊", "openalex_source_id": "S4306544209"},
    {"name": "中国出版", "issn": "1002-4166", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国新闻出版传媒集团", "note": "主题出版、出版强国战略、行业政策与融合转型核心刊", "openalex_source_id": "S4306541502"},
    {"name": "现代出版", "issn": "2095-0330", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国大学出版社协会", "note": "大学出版社、学术出版、出版理论与国际传播核心刊", "openalex_source_id": "S4306554692"},
    {"name": "中国编辑", "issn": "1671-9220", "layer": "cn_l1_core", "core_tier": "CSSCI/北核", "publisher": "中国编辑学会", "note": "编辑学理论、主题出版、教材与专业出版核心刊", "openalex_source_id": "S7407153317"},
    {"name": "出版广角", "issn": "1006-7000", "layer": "cn_l1_core", "core_tier": "北核/CSSCI扩", "publisher": "广西出版传媒集团", "note": "出版业前沿动态、书业经营、数字内容与跨界融合", "openalex_source_id": "S4306544212"},
    # ---- CN-L2: 出版与编辑专业普刊 / 新锐专业刊 (14) ----
    {"name": "数字出版研究", "issn": "2097-1869", "layer": "cn_l2_general", "core_tier": "专业新锐/AMI", "publisher": "中国新闻出版研究院 / 卓众出版", "note": "聚焦数字出版、AIGC 出版、数据要素与知识服务的专业新刊"},
    {"name": "中国数字出版", "issn": "2097-2865", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "中国新闻出版传媒集团", "note": "数字出版产业、智能编辑、网络文学与视听融合专业刊"},
    {"name": "出版参考", "issn": "1006-5784", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "中国出版科学研究所", "note": "国内外书业情报、出版实务与行业政策参考刊", "openalex_source_id": "S4306544207"},
    {"name": "编辑学刊", "issn": "1002-4158", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "上海编辑学会", "note": "编辑学史、编校实务、古籍与辞书编辑专业刊", "openalex_source_id": "S4306556988"},
    {"name": "出版与印刷", "issn": "1007-1938", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "上海印刷(集团) / 上海出版印刷高等专科学校", "note": "出版技术、绿色印刷、装帧设计与数字印制专业刊", "openalex_source_id": "S4306544203"},
    {"name": "传播与版权", "issn": "2095-5707", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "广西师范大学出版社集团", "note": "版权治理、出版法律、数字内容授权与融合出版普刊", "openalex_source_id": "S4306543391"},
    {"name": "新阅读", "issn": "2096-773X", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "中国新闻出版传媒集团", "note": "全民阅读、书香社会、童书与阅读推广专业刊"},
    {"name": "大学出版", "issn": "1005-8826", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "中国大学出版社协会", "note": "高校出版社经营、学术专著与教材出版专业刊", "openalex_source_id": "S4306546660"},
    {"name": "出版人", "issn": "1673-016X", "layer": "cn_l2_general", "core_tier": "行业专业刊", "publisher": "中南出版传媒集团", "note": "书业市场观察、发行营销与出版社实务报道", "openalex_source_id": "S4306544204"},
    {"name": "中国传媒科技", "issn": "1671-0134", "layer": "cn_l2_general", "core_tier": "专业普刊", "publisher": "中国新闻技术工作者联合会", "note": "出版与传媒技术应用、融媒体平台与智能审校", "openalex_source_id": "S7407153429"},
    {"name": "新闻研究导刊", "issn": "1674-8883", "layer": "cn_l2_general", "core_tier": "普刊", "publisher": "重庆日报报业集团", "note": "含大量融合出版、编辑实务与图书营销研究论文", "openalex_source_id": "S4306550257"},
    {"name": "传媒论坛", "issn": "2096-5079", "layer": "cn_l2_general", "core_tier": "普刊", "publisher": "江西日报社", "note": "含数字出版、编辑转型与出版经营相关实务论文"},
    {"name": "今传媒", "issn": "1672-8122", "layer": "cn_l2_general", "core_tier": "普刊", "publisher": "陕西省新闻出版局", "note": "出版传媒实务、融媒体出版与期刊运营研究", "openalex_source_id": "S4306543234"},
    {"name": "采写编", "issn": "1007-8177", "layer": "cn_l2_general", "core_tier": "普刊", "publisher": "河北省新闻工作者协会", "note": "编辑实务、书刊编校与融媒体内容生产", "openalex_source_id": "S4306559106"},
    # ---- CN-L3: 图书情报与档案管理交叉刊 (13) ----
    {"name": "中国图书馆学报", "issn": "1001-8867", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国图书馆学会 / 国家图书馆", "note": "图情顶刊，交叉筛选开放科学、学术出版、预印本与阅读推广论文", "openalex_source_id": "S4306541643", "oa_cms": "founder", "oa_archive_url": "https://www.jlis.cn/jtlsc/ch/reader/issue_browser.aspx"},
    {"name": "情报学报", "issn": "1000-0135", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国科学技术信息研究所", "note": "情报顶刊，交叉筛选期刊评价、同行评议、引文与知识出版论文", "openalex_source_id": "S4306549096", "oa_cms": "magtech", "oa_archive_url": "https://qbxb.istic.ac.cn/CN/article/showOldVolumn.do"},
    {"name": "图书情报工作", "issn": "0252-3116", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国科学院文献情报中心", "note": "交叉筛选开放获取、转换协议、数据出版与学术交流论文", "openalex_source_id": "S4306546149", "oa_cms": "magtech", "oa_archive_url": "https://www.lis.ac.cn/CN/article/showOldVolumn.do"},
    {"name": "图书情报知识", "issn": "1003-2797", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "武汉大学信息管理学院", "note": "交叉筛选数字出版、出版伦理、学术交流与古籍数字人文论文", "openalex_source_id": "S4306546151", "oa_cms": "magtech", "oa_archive_url": "https://dik.whu.edu.cn/jwk3/tsqbzs/CN/article/showOldVolumn.do"},
    {"name": "大学图书馆学报", "issn": "1002-1027", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "北京大学 / 教育部高校图工委", "note": "交叉筛选学术资源采购、OA 转换协议、图书馆出版与机构知识库论文", "openalex_source_id": "S4306546666"},
    {"name": "情报理论与实践", "issn": "1000-7490", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国国防科学技术信息学会", "note": "交叉筛选学术期刊评价、数据出版与科研诚信监测论文", "openalex_source_id": "S4306513277", "oa_cms": "magtech", "oa_archive_url": "http://www.itapress.cn/CN/article/showOldVolumn.do"},
    {"name": "情报资料工作", "issn": "1002-0314", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国人民大学书报资料中心", "note": "交叉筛选人文社科学术出版、期刊评价与二次文献出版论文", "openalex_source_id": "S4306513260", "oa_cms": "magtech", "oa_archive_url": "http://qbzl.ruc.edu.cn/CN/article/showOldVolumn.do"},
    {"name": "图书与情报", "issn": "1003-6938", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "甘肃省图书馆", "note": "交叉筛选阅读推广、古籍出版与开放获取政策论文", "openalex_source_id": "S4306546148"},
    {"name": "数据分析与知识发现", "issn": "2096-3467", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "中国科学院文献情报中心", "note": "交叉筛选智能审稿、语义出版、学术文本挖掘与引文分析论文", "openalex_source_id": "S2764613313", "oa_cms": "magtech", "oa_archive_url": "https://manu44.magtech.com.cn/Jwk_infotech_wk3/CN/article/showOldVolumn.do"},
    {"name": "文献与数据学报", "issn": "2096-6466", "layer": "cn_l3_lis", "core_tier": "CSSCI扩", "publisher": "中国科学院文献情报中心", "note": "交叉筛选科学数据出版、开放科学基础设施与数据期刊论文", "openalex_source_id": "S4210197453"},
    {"name": "图书馆论坛", "issn": "1002-1167", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "广东省立中山图书馆", "note": "交叉筛选出版史、古籍整理、阅读社会与开放出版论文", "openalex_source_id": "S2764714415"},
    {"name": "图书馆杂志", "issn": "1000-4254", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "上海市图书馆学会 / 上海图书馆", "note": "交叉筛选图书馆出版、古籍文献整理与数字阅读论文", "openalex_source_id": "S4306546160"},
    {"name": "国家图书馆学刊", "issn": "1009-3125", "layer": "cn_l3_lis", "core_tier": "CSSCI/北核", "publisher": "国家图书馆", "note": "交叉筛选古籍出版保护、版本目录学与版权制度论文", "openalex_source_id": "S4306545919", "oa_cms": "founder", "oa_archive_url": "https://gtxk.nlc.cn/ch/reader/issue_browser.aspx"},
    # ---- CN-L4: 新闻传播学交叉刊 (10) ----
    {"name": "新闻与传播研究", "issn": "1005-2577", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "中国社会科学院新闻与传播研究所", "note": "新传顶刊，交叉筛选出版史、印刷文化、数字出版与知识生产论文", "openalex_source_id": "S4306550238"},
    {"name": "国际新闻界", "issn": "1002-5685", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "中国人民大学", "note": "交叉筛选印刷文化史、书业跨国传播、网络文学与平台出版论文", "openalex_source_id": "S4306546033", "oa_cms": "magtech", "oa_archive_url": "http://cjjc.ruc.edu.cn/CN/article/showOldVolumn.do"},
    {"name": "现代传播", "issn": "1007-8770", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "中国传媒大学", "note": "交叉筛选数字出版、融媒体内容产业、版权与网络文学论文", "openalex_source_id": "S4306554675"},
    {"name": "新闻大学", "issn": "1006-1460", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "复旦大学", "note": "交叉筛选书籍史、报刊出版史、数字阅读与版权治理论文", "openalex_source_id": "S4306550246"},
    {"name": "新闻界", "issn": "1007-2438", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "四川日报报业集团", "note": "交叉筛选智能出版、融合出版、平台版权与知识付费论文", "openalex_source_id": "S4306550255"},
    {"name": "当代传播", "issn": "1009-5322", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "新疆日报社 / 新疆新闻学会", "note": "交叉筛选融合出版、网络文学出海与微短剧 IP 出版论文", "openalex_source_id": "S4306548750"},
    {"name": "青年记者", "issn": "1002-2759", "layer": "cn_l4_comm", "core_tier": "北核/CSSCI扩", "publisher": "大众报业集团", "note": "交叉筛选出版融合、期刊转型与编辑伦理实务论文", "openalex_source_id": "S4306559970"},
    {"name": "传媒", "issn": "1009-9263", "layer": "cn_l4_comm", "core_tier": "北核/CSSCI扩", "publisher": "中国新闻出版研究院", "note": "交叉筛选出版集团转型、数字阅读、版权运营与融媒体书业论文", "openalex_source_id": "S4306543386"},
    {"name": "传媒观察", "issn": "1672-3406", "layer": "cn_l4_comm", "core_tier": "CSSCI/北核", "publisher": "新华报业传媒集团", "note": "交叉筛选数字出版、AIGC 版权与知识传播论文", "openalex_source_id": "S4306543387"},
    {"name": "中国记者", "issn": "1003-1146", "layer": "cn_l4_comm", "core_tier": "北核", "publisher": "新华社", "note": "交叉筛选主题出版、报刊融合出版与国际传播论文", "openalex_source_id": "S7407153197"},
]

# Journal name aliases for robust CNKI/CSSCI normalization
CN_JOURNAL_ALIASES: Dict[str, str] = {
    "现代传播(中国传媒大学学报)": "现代传播",
    "现代传播（中国传媒大学学报）": "现代传播",
    "现代传播-中国传媒大学学报": "现代传播",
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
        ["出版学", "自主知识体系", "学科建设", "出版教育", "出版专业", "编辑学", "出版强国", "出版理论", "人才培养", "出版硕士", "出版博士"],
    ),
    (
        "CD02",
        "融合出版与 AIGC/数字出版",
        "媒体融合出版、生成式人工智能（AIGC）、大模型智能审校、知识服务与出版数字化转型",
        ["融合出版", "数字出版", "AIGC", "人工智能", "大模型", "生成式", "ChatGPT", "知识服务", "元宇宙", "数字化转型", "智能编辑", "智能审校", "语义出版", "增强出版", "富媒体", "数字教材"],
    ),
    (
        "CD03",
        "学术期刊与科研评价治理",
        "科技期刊与社科学术期刊高质量发展、同行评议、开放获取（OA）、预印本、集群化与科研诚信",
        ["学术期刊", "科技期刊", "同行评议", "同行评审", "开放获取", "开放科学", "预印本", "期刊评价", "影响因子", "科研诚信", "撤稿", "学术不端", "集群化", "一流期刊", "卓越行动计划", "数据出版", "APC", "转换协议", "双盲审稿", "编委会"],
    ),
    (
        "CD04",
        "主题出版与主流价值传播",
        "主题出版策划、党史党建与重大题材出版、意识形态安全、主流价值引领与社会效益考核",
        ["主题出版", "主流价值", "社会效益", "出版导向", "红色出版", "重大题材", "乡村振兴", "生态文明出版", "党史", "意识形态", "马克思主义出版", "新时代出版", "科普出版"],
    ),
    (
        "CD05",
        "版权治理与数据要素",
        "著作权法、AIGC 版权归属、数据出版确权、合理使用、数字版权保护与全版权 IP 运营",
        ["版权", "著作权", "知识产权", "数据要素", "数据确权", "语料授权", "全版权", "区块链版权", "盗版", "合理使用", "许可协议", "IP开发", "IP运营"],
    ),
    (
        "CD06",
        "出版史、古籍整理与文献文化",
        "中国近现代出版史、古籍整理与数字化、版本目录学、印刷文化史与中华优秀传统文化出版",
        ["出版史", "书籍史", "古籍", "版本", "刻书", "书坊", "印书", "商务印书馆", "中华书局", "近代出版", "民国出版", "印刷文化", "装帧", "辞书", "文献整理", "传统文化"],
    ),
    (
        "CD07",
        "书业市场、全民阅读与跨媒介",
        "实体书店、直播电商售书、童书与教育教材、全民阅读推广、网络文学、有声书与微短剧",
        ["实体书店", "全民阅读", "阅读推广", "图书发行", "直播电商", "短视频售书", "图书营销", "童书", "少儿出版", "教材出版", "网络文学", "有声书", "微短剧", "漫剧", "数字阅读", "书香社会", "书业", "定价", "折扣"],
    ),
    (
        "CD08",
        "国际传播与出版走出去",
        "中国图书与期刊国际传播、版权贸易、海外本土化出版、国际书展与跨文化译介",
        ["走出去", "国际传播", "版权贸易", "海外出版", "对外出版", "外译", "翻译出版", "国际书展", "一带一路", "跨文化", "本土化出版", "国际影响力", "海外发行"],
    ),
]

CN_DOMAIN_LABELS: Dict[str, str] = {c: n for c, n, _, _ in CN_DOMAINS}

# 18 fine-grained Chinese frontier topics, with cross-mapping to international theme buckets for Sino-Foreign comparison
CN_TOPICS: List[Tuple[str, str, str, List[str]]] = [
    ("CT01", "AIGC 与智能编辑出版", "ai_workflow", ["AIGC", "人工智能", "大模型", "ChatGPT", "生成式", "智能编辑", "智能审校", "AI赋能", "AI出版"]),
    ("CT02", "融合出版与知识服务转型", "digital_platform", ["融合出版", "知识服务", "数字化转型", "富媒体", "增强出版", "语义出版", "融媒体出版", "出版平台"]),
    ("CT03", "开放获取、预印本与开放科学", "open_access", ["开放获取", "开放科学", "预印本", "钻石OA", "钻石开放", "APC", "转换协议", "数据共享", "数据出版", "开放数据"]),
    ("CT04", "同行评议与学术把关机制", "peer_review", ["同行评议", "同行评审", "审稿", "编委会", "开放评审", "透明评审", "审稿专家"]),
    ("CT05", "科研诚信、撤稿与出版伦理", "integrity", ["科研诚信", "撤稿", "学术不端", "论文工厂", "出版伦理", "掠夺性期刊", "剽窃", "学术规范"]),
    ("CT06", "期刊评价体系与卓越行动计划", "journal_eval", ["期刊评价", "影响因子", "卓越行动计划", "世界一流科技期刊", "破五唯", "代表作", "引文评价", "核心期刊", "集群化"]),
    ("CT07", "主题出版与社会效益治理", "theme_policy", ["主题出版", "社会效益", "出版强国", "主流价值", "红色出版", "重大题材", "出版政策", "高质量出版"]),
    ("CT08", "版权治理、AIGC 确权与数据要素", "copyright_data", ["版权", "著作权", "数据要素", "数据资产", "语料授权", "合理使用", "知识产权", "区块链"]),
    ("CT09", "古籍数字化与近现代出版史", "book_history", ["古籍", "出版史", "书籍史", "商务印书馆", "中华书局", "近代出版", "民国出版", "书坊", "印刷史", "版本"]),
    ("CT10", "国际传播、版权贸易与出版走出去", "intl_comm", ["走出去", "国际传播", "版权贸易", "外译", "海外出版", "国际书展", "一带一路", "跨文化"]),
    ("CT11", "网络文学、有声书与微短剧 IP", "cross_media", ["网络文学", "网文", "有声书", "听书", "微短剧", "短剧", "漫剧", "IP改编", "IP开发", "电子书"]),
    ("CT12", "直播电商、实体书店与图书营销", "book_market", ["直播电商", "短视频", "实体书店", "图书营销", "图书发行", "折扣", "定价", "电商平台", "私域"]),
    ("CT13", "全民阅读与书香社会建设", "public_reading", ["全民阅读", "阅读推广", "书香社会", "儿童阅读", "乡村阅读", "阅读立法", "阅读生态"]),
    ("CT14", "教材出版、童书与专业出版", "education_pub", ["教材", "数字教材", "童书", "少儿出版", "科普出版", "教育出版", "大学出版社", "学术专著"]),
    ("CT15", "出版学科自主知识体系与人才培养", "discipline_edu", ["自主知识体系", "出版学科", "出版专业", "出版教育", "人才培养", "产教融合", "专业学位"]),
    ("CT16", "编校质量、语言规范与编辑素养", "editorial_craft", ["编校", "校对", "差错", "语言规范", "编辑素养", "编辑角色", "选题策划", "三审三校"]),
    ("CT17", "科学数据出版与元数据基础设施", "metadata_infra", ["元数据", "XML", "DOI", "知识图谱", "本体", "数据期刊", "数据论文", "语义标注"]),
    ("CT18", "出版集团经营、并购与财务治理", "industry_econ", ["出版集团", "上市出版", "经营模式", "盈利模式", "产业链", "并购", "转型升级", "降本增效"]),
]

# Mapping from shared comparative theme bucket -> (display_zh, international topic_codes)
SINO_FOREIGN_COMPARE_BUCKETS: List[Tuple[str, str, List[str]]] = [
    ("ai_workflow", "AI / AIGC 与智能出版工作流", ["T12"]),
    ("open_access", "开放获取（OA）、预印本与开放科学", ["T01", "T02", "T06", "T08", "T18"]),
    ("peer_review", "同行评审与编辑把关治理", ["T04", "T17"]),
    ("integrity", "科研诚信、撤稿与掠夺性期刊", ["T05", "T07"]),
    ("journal_eval", "期刊评价与学术评价治理", ["T15", "T22"]),
    ("digital_platform", "融合出版、数字平台与制作技术", ["T13", "T24"]),
    ("copyright_data", "版权治理、许可与数据要素", ["T11", "T23"]),
    ("book_history", "出版史、书籍史与古籍文化", ["T16", "T27"]),
    ("intl_comm", "国际传播、翻译贸易与语言多样性", ["T20", "T25"]),
    ("cross_media", "数字阅读、网文、有声书与跨媒介", ["T26", "T28"]),
    ("metadata_infra", "元数据、数据出版与基础设施", ["T09", "T14"]),
    ("theme_policy", "主题出版与本土政策治理（中国特色）", []),
    ("public_reading", "全民阅读与实体书店生态（中国特色）", []),
    ("discipline_edu", "出版学科建设与人才培养（中国特色）", []),
]

CN_METHODS: List[Tuple[str, str, List[str]]] = [
    ("CM01", "文献计量与知识图谱", ["文献计量", "CiteSpace", "VOSviewer", "知识图谱", "共词分析", "共现", "引文分析", "计量分析", "社会网络分析"]),
    ("CM02", "问卷调查与深度访谈", ["问卷", "访谈", "调研", "调查研究", "实证调查", "抽样调查", "半结构化", "扎根理论"]),
    ("CM03", "案例分析与比较研究", ["案例分析", "个案研究", "以.*为例", "比较研究", "对比分析", "启示", "经验借鉴", "田野调查"]),
    ("CM04", "内容分析与政策文本分析", ["内容分析", "文本分析", "话语分析", "政策文本", "主题模型", "LDA", "BERTopic", "情感分析", "词频"]),
    ("CM05", "量化统计与实证建模", ["回归", "结构方程", "SEM", "面板数据", "DID", "fsQCA", "组态", "相关性", "显著性", "实验研究", "博弈模型"]),
    ("CM06", "史料考据与理论思辨", ["史料", "考证", "考辨", "嬗变", "历史演进", "理论建构", "逻辑机理", "学理", "哲学"]),
]

CN_METHOD_LABELS: Dict[str, str] = {c: n for c, n, _ in CN_METHODS}

CN_FUND_LEVELS: Dict[str, str] = {
    "nssfc": "国家社科基金",
    "nsfc": "国家自科基金",
    "moe": "教育部人文社科项目",
    "provincial": "省部级/行业重点项目",
    "other_fund": "其他/校级基金",
    "unfunded": "无基金标注",
}

# Non-research noise filter (applied to all layers including CN-L1 / CN-L2)
CN_NOISE_TITLE_RE = re.compile(
    r"^(?:卷首语|编者按|本刊声明|征稿启事|征稿简则|投稿须知|投稿指南|征订启事|书讯|新书推荐|新书速递|"
    r"目录|总目录|年度总目录|要目|勘误|更正声明|撤稿声明|致谢审稿专家|审稿专家名单|本刊讯|会议纪要|"
    r"会议综述|论坛综述|广告|封底|封面说明|读者来信|获奖名单|启事|声明)\b|"
    r"(?:征稿启事|征订启事|投稿须知|年度总目录|审稿专家致谢|新书推介)$",
    re.IGNORECASE,
)

# Cross-discipline boundary rules for CN-L3 (LIS) and CN-L4 (Communication)
CN_PUB_ANCHOR_RE = re.compile(
    r"(?:出版|期刊|编辑|审稿|同行评议|同行评审|开放获取|开放出版|预印本|数据出版|科学数据期刊|"
    r"专著|图书市场|图书发行|实体书店|书业|书商|书坊|刻书|印书|印刷史|书籍史|版本学|古籍整理|"
    r"出版社|出版集团|编辑部|编委会|主编|撤稿|掠夺性期刊|论文工厂|学术不端|版权贸易|著作权|"
    r"网络文学|数字阅读|电子书|有声书|微短剧|全民阅读|转换协议|APC|文章处理费|论文处理费|"
    r"教材|辞书|工具书|期刊评价|核心期刊|影响因子|科技期刊|学术期刊|融合出版|主题出版|语义出版|增强出版)",
    re.IGNORECASE,
)

CN_L3_EXCLUDE_RE = re.compile(
    r"^(?:.*(?:公共图书馆|高校图书馆|少儿图书馆|智慧图书馆|图书馆空间|馆员|读者服务|参考咨询|"
    r"馆藏建设|图书编目|分类法|档案管理|档案馆|电子档案|口述档案|档案数字化|政府信息公开|应急情报|竞争情报))",
    re.IGNORECASE,
)

CN_L4_EXCLUDE_RE = re.compile(
    r"^(?:.*(?:电视节目|综艺节目|电视剧|电影评论|院线电影|纪录片|广播电视|直播带货(?!.*图书)|"
    r"广告创意|品牌公关|危机公关|舆情监测|政务新媒体|短视频平台(?!.*(?:图书|出版|阅读|书店|编辑))|"
    r"新闻采访|突发事件报道|体育新闻|国际舆论战))",
    re.IGNORECASE,
)

# Province inference table: direct province/city names + major Chinese universities/publishers/institutes
CN_PROVINCE_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("北京", ["北京", "清华大学", "北京大学", "中国人民大学", "中国传媒大学", "北京师范大学", "中国科学院", "中国社会科学院", "中国新闻出版研究院", "中国出版", "商务印书馆", "中华书局", "科学出版社", "高等教育出版社", "人民出版社", "国家图书馆", "中国科学技术信息研究所", "北京印刷学院", "北京理工大学", "北京航空航天大学", "中国农业大学", "对外经济贸易大学", "中央民族大学", "中国政法大学", "新华社", "光明日报", "中国编辑学会", "中国科学技术期刊编辑学会"]),
    ("上海", ["上海", "复旦大学", "同济大学", "华东师范大学", "上海交通大学", "上海大学", "华东政法大学", "上海图书馆", "上海世纪出版", "上海译文", "上海古籍", "上海辞书", "上海编辑学会"]),
    ("湖北", ["湖北", "武汉", "武汉大学", "华中科技大学", "华中师范大学", "中南财经政法大学", "中国地质大学", "武汉理工大学", "湖北大学", "长江出版", "湖北长江"]),
    ("江苏", ["江苏", "南京", "苏州", "无锡", "常州", "徐州", "扬州", "南通", "南京大学", "东南大学", "南京师范大学", "南京农业大学", "南京理工大学", "中国药科大学", "中国矿业大学", "南京邮电大学", "南京财经大学", "河海大学", "苏州大学", "江南大学", "江苏凤凰", "凤凰出版", "译林出版社", "新华报业"]),
    ("广东", ["广东", "广州", "深圳", "珠海", "佛山", "东莞", "中山大学", "华南理工大学", "暨南大学", "华南师范大学", "深圳大学", "南方科技大学", "广东外语外贸大学", "广东人民出版社", "南方出版传媒", "中山图书馆"]),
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

INST_TYPE_RULES: List[Tuple[str, str, re.Pattern]] = [
    ("university", "高校与院系", re.compile(r"(?:大学|学院|党校|师范|职业技术|高专)")),
    ("publisher", "出版集团与出版社", re.compile(r"(?:出版社|出版集团|出版传媒|书局|书社|印书馆|出版公司|出版有限公司|发行集团|书店|图书公司)")),
    ("journal_office", "期刊社与编辑部", re.compile(r"(?:编辑部|期刊社|杂志社|报社|报业集团|融媒体|电视台|广播)")),
    ("research_inst", "科研院所与图书馆", re.compile(r"(?:研究院|研究所|科学院|社科院|社会科学院|图书馆|情报所|信息中心|学会|协会|委员会|研究中心)")),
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


EN_PROVINCE_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("北京", ["beijing", "peking", "tsinghua", "renmin university", "communication university of china", "chinese academy of sciences", "chinese academy of social sciences", "national library of china", "istic"]),
    ("上海", ["shanghai", "fudan", "tongji", "east china normal"]),
    ("湖北", ["hubei", "wuhan", "huazhong", "zhongnan university of economics"]),
    ("江苏", ["jiangsu", "nanjing", "soochow", "suzhou", "southeast university", "hohai", "jiangnan university"]),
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


def infer_inst_type(institution: str) -> str:
    text = (institution or "").strip()
    if not text:
        return "other"
    for code, _, pat in INST_TYPE_RULES:
        if pat.search(text):
            return code
    return "other"


def infer_fund_level(fund_raw: str) -> str:
    text = (fund_raw or "").strip()
    if not text:
        return "unfunded"
    if re.search(r"国家社会科学|国家社科", text):
        return "nssfc"
    if re.search(r"国家自然科学|国家自科|NSFC", text, re.IGNORECASE):
        return "nsfc"
    if re.search(r"教育部", text):
        return "moe"
    if re.search(r"(?:省|市|自治区|国家新闻出版署|中宣部|中国科协|财政部|科技部|博士后|出版融合发展)", text):
        return "provincial"
    return "other_fund"


def guess_journal_layer(journal_name: str) -> Tuple[str, str]:
    """Guess layer and core_tier for a journal not yet in CN_JOURNALS."""
    j = (journal_name or "").strip()
    if re.search(r"(?:出版|编辑|书业|印刷|版权|阅读|辞书|学报编辑)", j):
        return "cn_l2_general", "普刊/待核"
    if re.search(r"(?:图书|情报|文献|档案|数据|知识发现)", j):
        return "cn_l3_lis", "交叉刊/待核"
    if re.search(r"(?:新闻|传播|传媒|记者|媒介|广播|电视|影视)", j):
        return "cn_l4_comm", "交叉刊/待核"
    return "cn_l2_general", "普刊/待核"
