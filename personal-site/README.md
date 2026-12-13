# phd 个人网站

这是一个为零依赖静态个人网站设计的轻量部署目录，使用 Nginx 容器直接提供 `site/` 中的文件。

## 本地文件

- `site/index.html`：页面结构与文案
- `site/styles.css`：响应式样式与深浅色主题
- `site/script.js`：主题切换、导航高亮与页脚年份
- `site/favicon.svg`：网站图标
- `nginx-default.conf`：Nginx 静态站点、缓存与安全响应头
- `docker-compose.yml`：容器编排，限制内存为 64 MB

## 更新网站

修改 `site/` 下的文件并提交到 `main` 后，现有的 GitHub Actions 部署流程会自动：

1. 部署主应用并完成健康检查；
2. 将 `personal-site/` 同步到虚拟机 `~/phd-personal-site/`；
3. 重建 `phd_personal_site` 容器；
4. 检查 `http://127.0.0.1/healthz`。

## 常用命令

在虚拟机执行：

```bash
cd ~/phd-personal-site
sudo docker compose ps
sudo docker compose logs --tail=50 web
sudo docker compose restart web
sudo docker compose up -d --force-recreate web
```

## 访问地址

- 当前：`http://34.4.216.247/`
- 已有主站：`https://qikanpublishing.bond/`

个人网站使用宿主机的 80 端口，与主应用的 Docker 内部 Nginx 路由相互独立。
