#!/usr/bin/env bash
set -e

echo "=== 全球期刊情报库 · GCP 永久免费层 (e2-micro) 一键部署脚本 ==="

# 1. Install Docker & Compose if missing
if ! command -v docker >/dev/null 2>&1; then
  echo "[1/4] 正在安装 Docker 与 Docker Compose..."
  sudo apt-get update -y
  sudo apt-get install -y docker.io docker-compose-v2
  sudo systemctl enable --now docker
fi

# 2. Add 1GB swap file to keep 1GB RAM e2-micro rock-solid during Docker builds
if [ ! -f /swapfile ]; then
  echo "[2/4] 创建 1GB Swap 虚拟内存（防止 e2-micro 1GB 内存构建时 OOM）..."
  sudo fallocate -l 1G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

# 3. Create .env if not exists
if [ ! -f .env ]; then
  echo "[3/4] 生成 .env 配置文件..."
  cp .env.example .env
  sed -i 's/^APP_PORT=.*/APP_PORT=80/' .env
  if [ -n "${INIT_PASSWORD:-}" ]; then
    sed -i "s/^APP_PASSWORD=.*/APP_PASSWORD=${INIT_PASSWORD}/" .env
  fi
fi

mkdir -p data/pdfs

echo "[4/4] 构建并启动 Docker 容器（SQLite 数据库持久化在 ./data/intel.db）..."
sudo docker compose up -d --build

echo ""
echo "✅ 部署完成！服务已监听 80 端口，SQLite 数据库持久化保存在 $(pwd)/data/intel.db"
echo "👉 后续更新代码只需执行：git pull && sudo docker compose up -d --build"
