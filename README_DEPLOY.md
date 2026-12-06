# 全球出版商业务板块与定性情报工作台（GCP 免费层部署指南）

本应用采用 **Python (FastAPI) + SQLite 单文件数据库 + 零构建静态前端**，单进程常驻内存仅约 **70–90 MB**，专为 **Google Cloud Always Free (`e2-micro`, 1GB RAM)** 永久免费层优化。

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
