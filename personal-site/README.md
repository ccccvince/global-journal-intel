# phd 个人网站

这是一个零依赖的静态个人网站目录，使用 Nginx 容器提供 `site/` 中的文件。

## 文件

- `site/index.html`：页面结构与文案
- `site/styles.css`：响应式样式与深浅色主题
- `site/script.js`：主题切换、导航高亮与页脚年份
- `site/favicon.svg`：网站图标
- `nginx-default.conf`：Nginx 静态站点、缓存与安全响应头
- `docker-compose.yml`：容器编排，默认内存上限 64 MB
- `install.sh`：GCP 一键安装与更新脚本

## 在 GCP 上部署

在 GCP 控制台的浏览器 SSH 中执行：

```bash
curl -fsSL https://raw.githubusercontent.com/ccccvince/global-journal-intel/main/personal-site/install.sh | bash
```

脚本会：

1. 检查 80 端口；若已被占用，则改用 8080；
2. 下载网站文件到 `~/phd-personal-site/`；
3. 必要时安装 Docker 与 Compose；
4. 启动或重建 `phd_personal_site` 容器；
5. 输出实际访问地址。

## 更新网站

修改 `site/` 下的文件并提交到 `main`，然后在 GCP 上重新执行上面的安装命令即可。

## 常用命令

在 GCP 虚拟机执行：

```bash
cd ~/phd-personal-site
sudo docker compose ps
sudo docker compose logs --tail=50 web
sudo docker compose restart web
sudo docker compose up -d --force-recreate web
```

## 访问地址

- GCP 个人网站：`http://34.4.216.247/`（若 80 端口被占用，则为 `http://34.4.216.247:8080/`）
- 已有主站：`https://qikanpublishing.bond/`

> GitHub Actions 的现有部署通道连接的是另一台 Lightsail 机器，不负责部署这个个人网站。
