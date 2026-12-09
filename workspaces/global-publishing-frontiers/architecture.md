# 出版学前沿工作区技术架构（Architecture）

> 版本：v0.1  
> 运行环境假设：2 GB RAM / 2 vCPUs / 56 GB SSD，应用内存上限约 1 GiB。  
> 原则：离线预聚合、按需加载、写操作仅后台、所有分析绑定语料版本。

## 1. 产品形态

在现有站点新增第 5 个主工作区「出版学前沿」，前台保持只读，后台承担同步、规则配置、灰区复核和人工覆写。

七个共享同一全局切片条的视图：

1. 总览与界定；
2. 期刊与前沿；
3. 国家与议题；
4. 作者共同体；
5. 双口径高被引；
6. 理论与知识流动；
7. 全球南方 vs 全球北方。

所有图表点击后进入证据论文抽屉，复用现有翻译、论文拆解、收藏、引文网络和综述生成能力。

## 2. 数据隔离

### 2.1 独立数据库

新增：

```text
data/frontier.db
```

理由：

- 与现有 `intel.db` 的体积、写入频率和备份策略隔离；
- 便于重建前沿语料；
- 避免分析任务影响主站目录、RSS 和用户收藏。

### 2.2 备份要求

独立数据库必须纳入现有备份体系：

- 每日 SQLite Online Backup API；
- gzip 压缩；
- 保留期与主库一致或单独配置；
- 备份 manifest 同时记录 `intel.db` 与 `frontier.db`；
- 恢复演练必须覆盖两个库。

> 不能只备份 `intel.db`，否则前沿语料和人工覆写记录会丢失。

### 2.3 与主库的关系

不做跨库 SQL JOIN。通过应用层 ID 关联：

- `frontier_work_id`；
- `openalex_id`；
- `doi`；
- 用户收藏时写入 `source = frontier` 与外部工作 ID；
- 翻译/拆解服务接收标准化的论文对象，不关心其来自哪个库。

## 3. 后端模块

建议新增：

```text
app/services/frontier/
├── db.py             # frontier.db 建表、WAL、迁移、备份
├── scope.py          # 三层语料、类型门、A×B−C、边界判定
├── sync.py           # OpenAlex 断点续传、幂等 upsert、周增量
├── analytics.py      # 预聚合、指标计算、缓存
├── prisma.py         # 筛库日志与审计导出
└── geography.py      # M49、世行收入组、分析组
```

路由建议：

```text
app/routers/frontier.py          # 前台只读分析接口
app/routers/frontier_admin.py    # 同步、词表、灰区复核、人工覆写
```

如果当前 `app/main.py` 已较大，应拆路由，不继续堆叠。

## 4. 同步策略

### 4.1 首次全量

- 按 source ISSN/OpenAlex source ID 拉取；
- 游标分页；
- 每个查询保存 checkpoint；
- 原始 JSON 落盘或压缩存档；
- DOI/OpenAlex ID 去重后 upsert；
- 记录 `query_pack_version`、`taxonomy_version`、`boundary_rules_version`。

### 4.2 周增量

- 按 `from_updated_date` 或出版日期窗口增量；
- 只更新变化记录；
- 引文快照定期刷新；
- 活跃蓝绿槽位才执行，沿用现有防重入锁。

### 4.3 失败恢复

- 查询级 checkpoint；
- 指数退避；
- 限流；
- 失败查询进入管理后台日志；
- 不删除上一版成功快照。

## 5. 预聚合与性能

### 5.1 分析缓存

缓存键至少包含：

```text
corpus_version
scope_mode
time_window
document_types
research_orientations
geography_scheme
metric_version
```

### 5.2 缓存策略

- 常用切片预聚合；
- 长尾切片按需计算并短 TTL 缓存；
- 不缓存论文明细抽屉；
- 语料版本变化时整体失效；
- 管理后台显示缓存大小、命中率和最慢查询。

### 5.3 前端

- 独立脚本 `app/static/frontier.js`；
- Phase 1 复用站点已本地托管的 Chart.js，避免新增依赖；
- 仅进入「出版学前沿」Tab 时懒加载脚本与图表库；
- 图表组件按视图拆包；
- 不在前台实时调用 OpenAlex。

## 6. 权限与写操作

前台：

- 只读分析；
- 登录用户可收藏、翻译、拆解、导出个人切片。

后台 `Depends(require_admin)`：

- 启动/停止同步；
- 期刊和词表配置；
- 灰区 LLM 复核；
- 人工覆写；
- PRISMA 审计导出；
- 缓存重建；
- 备份与恢复。

## 7. 三期实施

### Phase 1：可界定、可审计的核心版

- `frontier.db`；
- OpenAlex 同步；
- 类型门 + A×B−C；
- PRISMA 漏斗；
- 后台人工覆写；
- 视图：总览、期刊与前沿、作者、双口径高被引；
- 收藏、翻译、拆解、CSV/Excel/BibTeX/审计表导出。

### Phase 2：国际流动与比较

- 研究对象国抽取；
- 外部参考文献学科补全；
- 国家×议题 RCA；
- 理论流入/流出桑基图；
- 全球南方/北方比较；
- 南北互引与降落伞研究团队结构。

### Phase 3：多语言与 AI 辅助

- 灰区 LLM 批量复判；
- 中文 CNKI/CSSCI 导入；
- 中英文分栏对照；
- 专题 AI 研报；
- 更完整的概念翻译与理论流动。

## 8. 需要实测的估算

20,000 篇文献、引文边和外部参考元数据约 80–180 MB 是合理估算，但必须用试点数据验证：

- 平均参考文献数；
- 成功匹配率；
- 原始 JSON 压缩率；
- 引文上下文是否落库；
- 预聚合表体积；
- 全量同步耗时；
- 周增量耗时；
- 备份耗时；
- 前台 P50/P95 响应时间。

## 9. 默认口径建议

在正式开工前，建议默认采用：

1. **语料口径**：推荐 `L1 + L2 filtered` 为核心视图，同时保留 `严格 L1` 和 `全量 L1 + L2 参照` 一键对照。
2. **核心刊**：6 本当代核心刊默认开启；*Book History* 默认关闭、可切换；*Publications* 开启但加强综述排除。
3. **交叉刊**：Phase 1 使用现有 4 本评价/计量刊 + 已核验的 4 本编辑/OA 实务刊（European Science Editing、Science Editing、JLSC、Research Integrity and Peer Review）。
4. **地理分组**：保存 UN M49、世界银行收入组、UNCTAD/自定义分析组；默认中国单列，同时支持“全球南方含中国”切换。
5. **灰区策略**：`borderline` 默认不进入核心指标，进入待审队列；Phase 1 先人工复核，Phase 3 再启用 LLM 批量辅助。

## 10. 主要风险

- 核心刊文章级免审会污染语料；
- 只按标题/摘要判定研究国会误判；
- 外部参考文献学科归属稀疏；
- 理论词频不能替代理论流动；
- 预聚合缓存键不完整会导致切片串数据；
- 独立数据库未纳入备份；
- 用户收藏跨库关联不一致；
- 蓝绿部署期间重复同步。
