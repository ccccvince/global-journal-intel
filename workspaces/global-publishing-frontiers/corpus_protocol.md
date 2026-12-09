# 三层同心圆语料与筛库协议（Corpus Protocol）

> 版本：v0.2  
> 对应边界规则：[boundary_rules.md](boundary_rules.md)  
> 目标：用可审计、可复现、可人工改判的方式，从期刊与 OpenAlex 候选文献中得到“国际出版学核心语料”。

## 1. 三层同心圆语料

### 1.1 内核层：Core Seed Journals

作用：提供高精度候选来源，但**不等于文章级免审**。

一期建议：

- 默认核心：*Learned Publishing*、*Publishing Research Quarterly*、*Journal of Scholarly Publishing*、*Logos*、*Journal of Electronic Publishing*、*Insights: The UKSG Journal*；
- 可切换：*Book History*（当代前沿分析默认关闭，出版史/理论史项目可开启）；
- 可切换：*Publications*（开启后仍需加强单学科计量综述排除）。

后续候选：*Serials Review*、*Mémoires du livre*、*Publishing History*、区域性出版研究刊。

### 1.2 交叉筛选层：Adjacent Filtered

作用：补充出版学外部但含出版实践研究的文献。

一期默认使用八种：

- *Research Evaluation*
- *Scientometrics*
- *Quantitative Science Studies*
- *Journal of Informetrics*
- *European Science Editing*（0258-3127）
- *Science Editing*（2287-7835）
- *Journal of Librarianship and Scholarly Communication*（2162-3309）
- *Research Integrity and Peer Review*（2058-8615）

以上 ISSN 与 OpenAlex source ID 已于 2026-12-09 核验。二期再评估：*JASIST*、*Research Policy*、*New Media & Society*、*Digital Journalism* 等。

> “通常占 10%–25%”只能作为试点预期，不能写死为参数；实际比例必须由筛库结果估计并报告。

### 1.3 外部补充层：External / Manual Import

用于补足英文核心刊盲区：

- 全球南方出版实践专题；
- 网文、微短剧、有声书、平台化等新形态；
- 本地语言出版研究；
- 中文出版学期刊题录：《出版发行研究》《中国出版》《编辑之友》《科技与出版》《出版科学》；
- 访谈、政策文本、出版社档案与行业报告进入案例/情报层，不自动混入文献计量。

## 2. 文章级准入：先类型门，再边界门

### 2.1 类型门（Type Gate）

所有来源层统一执行：

- 优先纳入：研究论文、综述、概念/理论论文；
- 单独编码：社论、前言、专刊导言、书评、行业消息；
- 默认排除：广告、更正启事、纯新闻、重复页面、勘误中无研究内容者。

### 2.2 边界门（Boundary Gate）

按 `boundary_rules.md` 判定：

- `core_publishing`
- `adjacent_theory_method`
- `policy_industry`
- `exclude`

只有 `core_publishing` 进入国际出版学核心流动指标。

## 3. A×B−C 实践性准入规则

A×B−C 用于**候选分类和复核排序**，不是机械纳入条件。

### 维度 A：出版具体形态或行动者

至少命中一类：

- 机构/角色：publisher、publishing house、university press、imprint、editorial board、journal editor、bookseller、literary agent、publishing platform；
- 出版形态：book publishing、scholarly journal、mega-journal、predatory journal、monograph、textbook、e-book、audiobook、preprint server、网文、微短剧、有声书平台。

### 维度 B：出版实践或制度环节

至少命中一类：

- 编辑生产：选题、组稿、同行评审、编校、排版、翻译；
- 商业定价：Gold/Diamond/S2O、APC/BPC、转换协议、订阅、版税、语料授权；
- 发行传播：供应链、元数据、可发现性、营销、电商、平台分发；
- 治理规范：撤稿、论文工厂、LLM 披露、版权保留、出版伦理；
- 评价的出版效应：JIF/CoARA/SEP 等如何改变投稿、选稿、期刊声望竞争、专著生存和编委行为。

### 维度 C：负向排除信号

出现以下情况，优先送边界复核或排除：

- `A bibliometric/scientometric analysis of [某学科]`；
- 纯 h-index 变体、引文归一化、预测模型，未连接出版实践；
- 纯科研绩效、基金分配、大学排名、人才晋升；
- 纯大模型/NLP benchmark，无出版场景；
- 泛知识共享哲学、泛平台算法、泛传播效果。

### 规则输出

- `rule_a_hits`
- `rule_b_hits`
- `rule_c_hits`
- `rule_score`
- `suggested_scope`
- `rule_version`

规则命中只决定：

- `core_candidate`：A、B 命中且无强 C；
- `borderline`：A/B 不完整、C 与出版场景并存、或评价/AI/综述边界；
- `likely_excluded`：强 C 且无出版实践落点。

## 4. 三步筛库流程

### 第一步：规则初筛（零模型费用）

- 去重：DOI → OpenAlex ID → 标题+年份+作者；
- 类型门；
- A/B/C 规则；
- 输出 `core_candidate / borderline / likely_excluded`；
- 保存命中规则与原始文本片段。

### 第二步：AI 只复核 borderline

固定问题：

> 本文的核心分析对象是具体的出版形态、机构或实践环节，还是评价指标、技术算法或他学科综述？请给出纳入/边界待审/剔除、一句话中文理由和实践环节标签。

约束：

- 只处理 `borderline`；
- 输出 JSON schema，禁止自由发挥；
- 保存模型版本、提示词版本、输入摘要和原始输出；
- 低置信度仍转人工；
- 定期抽样复核 `core_candidate` 和 `likely_excluded`，防止规则盲区。

### 第三步：人工改判与 PRISMA 面板

工作区顶部展示：

```text
原始拉取
→ 去重
→ 类型门
→ 内核候选
→ 交叉刊 A×B 命中
→ borderline AI 复核
→ 人工复核
→ 核心出版学入库
→ 相邻理论/方法层
→ 政策/行业层
→ 排除
```

每篇文献保留：

- 当前阶段；
- 判定理由；
- 命中规则；
- AI 建议；
- 人工最终判定；
- 改判人、改判时间、改判原因。

## 5. 研究取向与研究方法分开

### 5.1 研究取向（Research Orientation）

主标签，最多一个：

- `practice_workflow`：实践案例与工作流；
- `policy_industry_governance`：政策与行业治理；
- `empirical_publishing_system`：出版系统实证；
- `theory_critique`：理论建构与批判。

### 5.2 研究方法（Method）

可多选：

- 文献计量/科学计量；
- 引文与共引分析；
- 内容/话语分析；
- 案例研究；
- 访谈/民族志；
- 政策分析；
- 网络分析；
- 调查/实验；
- 历史/档案；
- 概念/理论研究。

> “实证与计量分析”不再作为研究取向，避免把方法和取向混为一列。

## 6. 全球南北比较的默认字段

建议同时保存三套字段，不互相替代：

- `un_m49_region`：联合国 M49 区域；
- `world_bank_income_group`：收入组；
- `analytical_group`：分析组。

一期推荐默认分析组：

- `china`
- `global_south_excluding_china`
- `global_north`
- `other_or_unspecified`

这样既保留中国单列比较的便利，也不把中国从全球南方语境中永久删除。分析时可随时切换为“全球南方含中国”或“南北二分”。

## 7. 一期默认决策建议

1. **内核刊**：6 本当代核心刊默认开启；*Book History* 默认关闭、可切换；*Publications* 默认开启但加强综述排除。
2. **交叉刊**：一期默认使用已核验的 8 本交叉刊（4 本评价/计量刊 + 4 本编辑与学术传播实务刊，见 1.2 节）做 A×B−C 过滤，二期再评估扩展 JASIST、Research Policy、New Media & Society 等。
3. **地理分组**：保存 M49、世界银行收入组和 `analytical_group` 三套字段；默认中国单列，同时保留“全球南方含中国”的切换口径。

## 8. 方法学报告最低要求

正式发表时至少报告：

- 各层期刊清单与版本；
- 时间窗与文章类型；
- 检索式与数据库；
- 去重规则；
- 各筛库阶段数量；
- A/B/C 规则版本；
- AI 复核比例、模型与提示词版本；
- 人工复核样本量、一致性、改判率；
- 核心/相邻/政策行业层的最终数量；
- 语言、国家、期刊覆盖偏差。
