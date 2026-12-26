# 全球期刊情报库（Global Journal Intelligence Hub）

面向出版学、新闻传播学、图书情报与科研评价治理研究的**全球期刊检索、文献拆解、中外出版商情报监测及短剧 / 网文 / 游戏跨媒介业务追踪平台**。

- **线上前台**：https://qikanpublishing.bond
- **管理后台**：https://qikanpublishing.bond/admin（管理员密码鉴权，承载全部编辑与配置操作）
- **部署文档**：参见 [README_DEPLOY.md](README_DEPLOY.md)

---

## 核心功能模块

### 1. 期刊目录与全球检索
- 内置 **46 种精选核心学术期刊目录**（覆盖出版学 ESCI/核心、新闻传播学 SSCI、图书情报与档案、科技政策与高教、人文社科与数字人文），支持按收录库（`SSCI` / `ESCI` / `AHCI` / `DOAJ`）、2 年均引区间与 h-index 筛选排序。
- 直连 **OpenAlex 全球开放学术图谱**（25 万+ 期刊、2.5 亿+ 文献），支持按刊名、ISSN 与主题实时检索。

### 2. 前沿论文检索与中文结构拆解
- 采用 OpenAlex `title_and_abstract.search` 精准检索，支持 **CJK 中文短语自动精确加引号**、DOI 直达匹配及相关性优先排序。
- 内置 **「中译英搜全球文献」** 跨语言检索（学术词汇表 + `Index-Translate 35B` 翻译缓存 + 免费回退）。
- 一键调用翻译引擎生成标题/摘要译文，并结构化拆解**研究主题、主要内容与研究方法**。

### 3. 出版商情报专题栏
下设 7 个子标签页：

1. **行业动态（Radar）**
   - 聚合 **20 个海内外权威媒体监测信源**（9 个国内媒体 + 11 个国际出版与学术媒体），支持每 24 小时自动并发抓取与按 **监测媒体** 一键筛选：
     - **国内出版与政策媒体**：《中国出版传媒商报》（`cbbr.com.cn`）、《中国新闻出版广电报》与国家新闻出版署政策动态、《中华读书报》/百道网/出版人/北京开卷/新京报书评周刊。
     - **国内主流财经与垂直专题**：澎湃新闻、界面新闻、第一财经、21 财经、财联社、36 氪、虎嗅、光明日报、新华网、科学网，以及「出版社 × 微短剧/AI 漫剧」「网络文学与数字阅读」「出版集团与游戏/版号」三大专题流。
     - **国际出版与学术媒体**：The Scholarly Kitchen、Leiden Madtrics (CWTS)、Research Information、Retraction Watch、cOAlition S News、Open Book Publishers、Digital Science News、Publishers Weekly、Publishing Perspectives、Inside Higher Ed、国际主流媒体出版动态。
   - 内置 **标题相关性过滤** 与 **非实体停用词防错配分类器**，避免泛类词误标出版商；国内综合行业报道归入「中国出版传媒行业综合」。
   - **直链还原 + 站内全文阅读器**：
     - 抓取入库时自动将 Google News 中转链解码为真实媒体直链（如 `cbbr.com.cn`、`m.yicai.com`、`thepaper.cn` 等），国内网络可直接打开原网页；历史中转链会在启动后自动修复。
     - 点击任意标题或 **「阅读全文」**，服务端抓取洁净正文并缓存至 SQLite `article_cache`（支持 UTF-8 / GB18030 自动解码及 SSRF 公网地址校验）；RSS 自带完整正文的海外媒体（如 *The Scholarly Kitchen*）直接入库缓存。
     - **英文全文逐段翻译**：阅读英文报道时自动显示翻译工具栏，支持 **原文 / 双语对照 / 纯中文** 三模式切换、分批流式翻译（避免长文超时）、SQLite 译文共享缓存秒开、中断/续译与按当前模式一键复制正文。
2. **出版商与板块**
   - 覆盖全球及中国 **54 个出版、网文与游戏标杆主体**（含中国内地 27 个主体），支持按阵营（`STM` / `大众出版` / `教育出版`）与地区（`中国内地` / `欧美` / `东亚` / `拉美`）筛选及业务板块双口径映射。
3. **短剧业务**
   - **短剧业务全景对比表**（14 家：国有出版集团与传统大社 9 家、民营头部书业 2 家、数字出版短剧标杆 3 家）+ 短剧业务动态流 + AI 格局研判 + Excel/Markdown 导出。
4. **网文业务**
   - **网文业务全景对比表**（12 家：阅文集团、番茄小说、晋江文学城、七猫中文网、中文在线、掌阅科技、咪咕阅读、凤凰传媒、中南传媒、浙版传媒、磨铁集团、果麦文化），对照付费订阅、免费广告、纸电出版与 AI 出海 + 网文动态流 + AI 研判。
5. **游戏业务**
   - **游戏业务全景对比表**（12 家：中文传媒/智明星通、皖新传媒/方块游戏、凤凰出版、浙版传媒/《黑神话：悟空》出版方、中信出版、中南传媒/天闻角川、阅文集团、中文在线、腾讯游戏、网易游戏、米哈游、游戏科学），对照出海手游、PC 单机平台、版号申报与反向设定集出版 + 游戏动态流 + AI 研判。
6. **科研生态与治理对比**
   - 对标 SPARC Landscape Analysis 与 IOI / ESAC 框架，呈现科研全生命周期工具布局与 AI 授权 / OA 转换协议 / 科研评价改革立场对照。
7. **板块财务与矩阵**
   - 国际主流出版商分部营收堆叠柱状图、议题分布环图（Chart.js）、出版商 × 研究议题情报密度矩阵及定性事件时间轴。

### 4. 个人收藏与轻量 Zotero 文献库
- 按 `user_id` 严格隔离每个账号的**收藏期刊、收藏论文、自定义文件夹、标签、研读批注与情报标星**。
- 支持一键导出 BibTeX / RIS / 期刊 Excel、生成收藏文献**互引与共引网络图**，以及基于所选文献或自动检索生成结构化文献综述。

### 5. 管理后台（`/admin`）
- 前台保持只读浏览（仅保留登录用户的个人收藏与情报标星），全部编辑与运维能力收口至 `/admin`：
  - 情报条目管理（录入 / 核验 / 删除）
  - **中国出版商短剧业务矩阵管理**（新增 / 载入编辑 / 删除）
  - 年报 PDF 上传与逐页精洗工作台（单文件上限 50 MB，自动保留物理页码并支持一键转为情报条目）
  - 板块财报营收与业务板块管理
  - RSS 监测信源管理、手动触发抓取与日志查看
  - 服务器内存 / Swap / CPU / 磁盘 / 数据库体积实时监控
  - **SQLite 每日自动热备份**（Online Backup API + gzip 压缩，保留 14 份快照，支持一键手动备份与下载）
  - 前台注册用户管理、访问与功能调用统计（脱敏哈希）、邮箱发信接口（Brevo / Resend / SMTP）、LLM 与翻译引擎配置

### 6. 全球出版经济观察

从[出版经济](https://qikanpublishing.bond/?tab=economics)进入。各页可按地址分享案例和研究议题。

- 资本流向按原币汇总已完成收购的交易对价。净现金、授信、解约费和拟议金额单列。明细导出包含所有币种，可按口径和币种重算。
- 出版商情报新增「国际出版商资本流动」独立页签：优先展示出版企业间并购、股权投资、IPO、债务融资与回购的流向、对手方和分口径金额；不占用国际出版学研究工作区。页内研究语料中的出版商/OA/APC 结构仅作辅助证据，不代表全球市场份额。
- 中国作者发表支出用公开报告估算论文处理费、前四家占比，并分解发文量与篇均费用的贡献。费用变化也受期刊组合影响。
- 研究前沿沿用中外工作区各自的推荐样本，按题名统计近五年议题占比。缓存 30 分钟，未完年份还会补录。两个样本不能直接代表全部研究。
- 最新线索从近期 RSS 标题筛选。只有核对公告或财报后，管理员才在[事件管理](https://qikanpublishing.bond/admin#sec-economics)中登记。交易价格调整请修订原事件，保留旧披露日期及来源。
- 初始案例、费用表与研究问题在 `app/services/economics.json`，数据库表 `economics_revisions` 记录增补和撤下历史。同一编号以最新版本为准。年度更新费用表时请同步替换比较期、机构范围和原始出处。

---

## 技术栈

- **后端**：FastAPI、Uvicorn、SQLite（WAL 模式）、HTTPX、feedparser、APScheduler、PyMuPDF、openpyxl
- **前端**：原生 HTML + JavaScript（[index.html](app/static/index.html)、[admin.html](app/static/admin.html)、[app.js](app/static/app.js)）、预编译压缩 Tailwind CSS（[tailwind.min.css](app/static/tailwind.min.css)）、Chart.js
- **容器与部署**：Docker 多阶段/精简镜像、Nginx 蓝绿零停机切换（`publisher-blue` / `publisher-green`）、GitHub Actions 4 核云端构建并推送至 GHCR

---

## 目录结构

```text
global_publisher_intel/
├── app/
│   ├── main.py                    # FastAPI 主入口、路由鉴权、定时任务与导出接口
│   ├── database.py                # SQLite 建表、安全幂等迁移与 Online gzip 热备份
│   ├── seed_data.py               # 出版商、板块、短剧矩阵、精选期刊与媒体 RSS 种子数据
│   ├── services/
│   │   ├── article_reader.py      # Google News 直链解码、SSRF 校验、全文抽取与分批翻译缓存
│   │   ├── rss_fetcher.py         # 并发 RSS 抓取、标题相关性过滤、日期排序与正文预缓存
│   │   ├── classifier.py          # 中英文议题分类与非实体停用词防错配出版商识别
│   │   ├── openalex_client.py     # OpenAlex 期刊/论文检索（支持 CJK 精确短语与引用抓取）
│   │   ├── paper_analyzer.py      # 多引擎翻译（Index-Translate 35B / LLM / DeepL / 内置）与论文拆解
│   │   ├── ai_analyst.py          # 出版商与短剧格局 AI 证据综合研判
│   │   ├── review_generator.py    # 文献综述生成器
│   │   ├── pdf_processor.py       # 年报 PDF 逐页清洗与议题识别
│   │   ├── auth_service.py        # PBKDF2 密码哈希、独立 HMAC 签名会话令牌
│   │   └── email_service.py       # Brevo / Resend / SMTP 验证码发信服务
│   └── static/
│       ├── index.html             # 前台主应用页面
│       ├── admin.html             # 管理员后台编辑与运维中心
│       ├── app.js                 # 前台交互逻辑（检索、短剧矩阵、媒体筛选、阅读器与翻译）
│       └── tailwind.min.css       # 本地构建压缩样式表
├── scripts/
│   ├── zero_downtime_deploy.sh    # 拉取不可变 SHA 镜像并执行 Nginx 蓝绿健康切换
│   └── rollback_bluegreen.sh      # 蓝绿快速回滚脚本
├── tests/
│   └── test_security_and_isolation.py  # 鉴权隔离、防爆破、备份、短剧矩阵、媒体筛选与阅读器测试
├── docker-compose.bluegreen.yml   # 蓝绿容器编排（独立不可变镜像标签、无代码热挂载）
├── Dockerfile                     # 应用容器镜像定义
├── requirements.txt               # Python 依赖列表
├── README.md                      # 项目总览与使用文档
└── README_DEPLOY.md               # 部署与运维说明
```

---

## 核心安全与稳定性机制

- **后台权限隔离**：所有 21 个内容编辑、PDF、RSS、财报、短剧矩阵与备份接口均强制 `Depends(require_admin)`，游客与普通用户统一返回 `401`。
- **多用户数据隔离**：`saved_journals`、`saved_papers` 使用 `(user_id, id)` 复合主键，`paper_folders` 按 `(user_id, name)` 唯一约束，`user_starred_intel` 按用户独立存储情报标星。
- **认证与防爆破**：签名密钥独立于 `APP_PASSWORD`（自动生成持久化或读取 `SESSION_SECRET`）；邮箱验证码连续错 5 次自动作废；管理员密码连续错 5 次按 IP 锁定 15 分钟；HTTPS 请求自动下发 `HttpOnly` + `Secure` Cookie。
- **AI 与翻译配额**：AI 研判、文献综述、论文拆解、全文翻译等接口均要求登录并执行按账号/IP 的日配额限制（用户自带 API Key 不占用站点额度）。
- **SSRF 防护**：站内全文阅读器仅抓取数据库中已入库条目的 `source_url`，拒绝任意 URL 代理，并校验证实为公网 IP 后再发起请求。
- **蓝绿单活调度**：定时 RSS 抓取与每日 SQLite 热备份均通过活跃槽位检测 + POSIX `flock` 文件锁防重入，避免蓝绿并存期重复执行。

---

## 本地运行与测试

### 1. 环境准备

```bash
pip install -r requirements.txt
```

主要环境变量（均可在 `.env` 或容器环境中配置）：

| 变量名 | 说明 |
| --- | --- |
| `APP_PASSWORD` | 管理后台 `/admin` 登录密码（必填，生产环境勿使用弱口令） |
| `SESSION_SECRET` | 会话令牌独立 HMAC 密钥（未设置时首次运行自动随机生成并持久化） |
| `GPI_DATA_DIR` | SQLite 数据库、上传 PDF 与备份存放目录（默认 `./data`） |
| `AUTO_FETCH_HOURS` | RSS 自动同步周期（小时，默认 `24`，设为 `0` 可关闭后台定时任务） |
| `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` | 可选，默认大模型接口（也可在 `/admin` 后台配置） |

### 2. 启动服务

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```



### 3. 运行自动化测试

```bash
python -m pip install -r requirements.txt pytest
python -m pytest -q
```

`tests/test_regression_scripts.py` 会把现有脚本式测试逐一放到独立进程运行，避免多个测试套件共享同一个临时数据库。CI 在构建和部署前执行同一命令。

测试覆盖：后台 21+ 端点 `401` 拦截、AI/翻译端点登录校验、邮箱验证码 5 次熔断、管理员登录 IP 锁定与 Cookie 安全属性、多用户标星隔离、SQLite 在线热备份解压校验、短剧矩阵 CRUD 与不复活幂等种子、媒体信源筛选与中文分类器、阅读器 SSRF 校验及前后台 HTML 分离。

---

## 线上自动部署（CI/CD）

推送至 `main` 分支后，GitHub Actions（`.github/workflows`）自动执行：

1. 在 4 核云端 runner 上构建不可变镜像 `ghcr.io/ccccvince/global-journal-intel:<sha7>` 并推送至 GHCR（具备并发控制 `concurrency`，避免连续 push 冲突）。
2. SSH 登录 GCP 实例拉取该 SHA 镜像，启动空闲蓝绿槽位容器并执行内部健康检查。
3. 校验 `nginx -t` 并等待 Nginx worker 收敛后平滑切换流量，停用旧槽位容器；

---

## 主要 API 概览

| 方法与路径 | 权限 | 说明 |
| --- | --- | --- |
| `GET /api/health` | 公开 | 服务健康状态、当前蓝绿槽位与部署 `git_sha` |
| `GET /api/bootstrap` | 公开 | 前台首屏聚合初始化数据 |
| `GET /api/journals/curated` | 公开 | 精选学术期刊目录查询与排序 |
| `GET /api/publishers` | 公开 | 全球与中国出版商及业务板块列表 |
| `GET /api/media-sources` | 公开 | 已接入的权威监测媒体目录（只读） |
| `GET /api/intelligence` | 公开 | 情报流检索（支持 `sector` / `publisher_id` / `category` / `region=CN` / `source_q` / `q` / `starred`） |
| `GET /api/intelligence/{id}/article` | 公开 | 获取解码后的直链、洁净正文与已缓存中文译文 |
| `POST /api/intelligence/{id}/article/translate` | 登录用户/管理员 | 分批翻译英文情报正文并写入共享缓存 |
| `POST /api/intelligence/{id}/star` | 登录用户 | 个人情报标星/取消标星 |
| `GET /api/verticals/{track}/profiles` | 公开 | 跨媒介业务对比矩阵与汇总统计（`SHORT_DRAMA` / `WEB_FICTION` / `GAMING`） |
| `POST / DELETE /api/verticals/{track}/profiles` | 管理员 | 新增、更新或删除指定赛道矩阵档案（兼容旧 `/api/short-drama/profiles`） |
| `GET /api/export/excel` · `/api/export/markdown` | 公开 | 按当前筛选条件（含 `region=CN` 与 `source_q`）导出情报 |
| `POST /api/ai/analyze` | 登录用户/管理员 | 出版商与短剧格局 AI 证据研判 |
| `GET / POST /api/admin/backups` | 管理员 | 查看、触发与下载 SQLite gzip 热备份 |
