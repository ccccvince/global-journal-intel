# 全球出版商业务板块与定性情报工作台（GCP 免费层部署指南）

本应用采用 **Python (FastAPI) + SQLite 单文件数据库 + 零构建静态前端**，单进程常驻内存仅约 **70–90 MB**，专为 **Google Cloud Always Free (`e2-micro`, 1GB RAM)** 永久免费层优化。

## 部署安全约定（2026-12-27 起）

- 应用容器以非 root 用户 `10001:10001` 运行；部署脚本会在启动候选版本前把 `./data` 的所有权移交给该用户。
- Nginx 路由状态存放在 `deploy-state/router/`，不再放在应用可写的 `data/` 中。首次运行新脚本时会从旧的 `data/router/` 迁移；在旧路由器容器仍挂载 `data/router` 的过渡期，脚本会双写两个位置，避免切换后无法收敛。下次正常重建路由器容器后，只读新目录生效。
- 两个应用槽位都以只读方式挂载 `deploy-state/router/`，并通过 `GPI_ROUTER_STATE_FILE` 读取当前上游。槽位状态缺失或读取失败时，定时任务按非活动槽位处理（fail closed），避免蓝绿双跑。
- CI 使用完整 40 位提交 SHA 作为不可变镜像标签，并在宿主机 checkout 同一个提交；不再执行 `git pull`。候选镜像的 revision 必须精确匹配请求 SHA，验证发生在挂载生产数据执行备份代码之前。
- 候选版本启动前会通过离线备份容器备份 SQLite；只有精确 slot/SHA、`/api/bootstrap` 和外部 HTTPS 都验证成功后，才停止旧容器。
- GitHub Actions 需要配置以下 Secrets：
  - `GCP_HOST`、`GCP_USER`、`GCP_SSH_KEY`
  - `GCP_SSH_KNOWN_HOSTS`：该服务器的 SSH 主机公钥记录（不要关闭主机密钥校验）
  - `GHCR_READ_TOKEN`：只读拉取 GHCR 镜像的 token；不要把具有 `packages:write` 权限的 `GITHUB_TOKEN` 通过 SSH 传给服务器

## 一、 本地启动

```powershell
cd global_publisher_intel
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
浏览器打开：`http://127.0.0.1:8000`

## 二、 Google Cloud 永久免费层（Always Free）建机要点

在你的 Google Cloud 控制台 -> **Compute Engine -> 虚拟机实例 -> 创建实例** 时，严格按下面 4 项勾选，确保 90 天赠金到期后也能 **\$0 永久免费**：

1. **区域（Region）**：仅限美国 3 个免费区之一：`us-west1`（俄勒冈）、`us-central1`（爱荷华）或 `us-east1`（南卡）。
2. **机型（Machine type）**：系列选 `E2`，机型选 `e2-micro`（2 vCPU 共享 / 1GB 内存）。
3. **启动磁盘（Boot disk）**：系统选 `Ubuntu 24.04 LTS`，磁盘类型**必须手动改为 `标准永久性磁盘 (Standard persistent disk)`**，大小 ≤ `30 GB`（默认 Balanced 盘会收费）。
4. **网络与防火墙**：
   - 勾选「允许 HTTP 流量」「允许 HTTPS 流量」。
   - 网络层级改为 **`标准 (Standard)`**（每月 200GB 免费出站流量）。

> 建议同步在「结算 -> 预算和提醒」中创建一条 **\$1 预算警报**，彻底避免误扣费。

## 三、 云端一键启动（SSH 连上 Ubuntu 后执行）

```bash
# 1. 安装 Docker & Docker Compose
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2
sudo usermod -aG docker $USER

# 2. 将本目录 global_publisher_intel 上传到服务器后进入目录
cd ~/global_publisher_intel
cp .env.example .env

# 3. 编辑 .env：把 APP_PORT 改为 80，并设置你的私密访问密码 APP_PASSWORD
nano .env

# 4. 启动（自动 7x24 小时运行 + 每 12 小时自动抓取最新出版商动态）
sudo docker compose up -d --build
```

启动后在浏览器访问 `http://你的服务器公网IP`，输入你设置的密码即可随时使用。
