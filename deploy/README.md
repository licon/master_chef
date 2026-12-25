# 生产环境部署指南（子路径模式，仓库内不含硬编码域名）

本目录提供基于 **Nginx 子路径反向代理 + systemd** 的前后端生产部署模板与脚本（默认挂载在 `/master_chef` 下，可通过 `BASE_PATH` 自定义）。

## 路由分发规则

对外访问地址均带有 `${BASE_PATH}` 前缀：

- `${BASE_PATH}/`：前端 SPA 静态资源（指向 `WEB_DIR`，带 `${BASE_PATH}/assets/` 30 天长缓存与前端路由回退）。
- `${BASE_PATH}/api/*`：剥离 `${BASE_PATH}` 前缀后反向代理至后端 FastAPI `/api/`；针对 LLM 长耗时 SSE 流关闭代理缓冲与压缩（`proxy_buffering off`、`proxy_cache off`、`gzip off`、`X-Accel-Buffering: no`），并将读写超时放宽至 `600s`。
- `${BASE_PATH}/static/*`、`${BASE_PATH}/healthz`：剥离 `${BASE_PATH}` 前缀后普通反向代理至后端 FastAPI（提供菜谱 SVG 静态资源与健康检查，不附加 `/api/` 的 SSE 无缓冲与长超时参数）。

## 前置环境要求

- **后端运行**：Python 3.11+（含 `venv` 模块）
- **前端构建与发布**：Node.js 20+、`npm`、`rsync`
- **配置渲染与服务托管**：`gettext`（提供 `envsubst` 命令）、Nginx、systemd

## 部署步骤

1. **配置部署参数**（`deploy/deploy.env` 已加入 `.gitignore`，切勿提交入库）：
   ```bash
   cp deploy/deploy.env.example deploy/deploy.env
   # 按服务器实际环境修改 BASE_PATH、WEB_DIR、APP_DIR、SERVICE_USER、BACKEND_HOST、BACKEND_PORT
   ```

2. **渲染 Nginx 与 systemd 配置文件**（依赖 `envsubst`）：
   ```bash
   ./deploy/render.sh
   # 生成 deploy/out/master_chef.nginx.conf 与 deploy/out/master_chef.service
   ```

3. **初始化后端虚拟环境、配置 `.env` 并启动 systemd 服务**：
   - **创建 `backend/venv` 并安装依赖**（`master_chef.service` 启动命令为 `${APP_DIR}/backend/venv/bin/uvicorn`）：
     ```bash
     cd backend
     python3 -m venv venv
     ./venv/bin/pip install --upgrade pip
     ./venv/bin/pip install .
     cd ..
     ```
   - **配置 `${APP_DIR}/.env` 与落盘目录权限**：复制根目录 `.env.example` 为 `.env`，填入大模型配置并将 `FRONTEND_ORIGIN` 设为站点实际 Origin（如 `https://your.domain`），按需开启匿名访问每日配额（`RATE_LIMIT_DAILY_PER_UUID` / `RATE_LIMIT_DAILY_TOTAL`）。
     - 运行时实际生效的持久化路径变量为 `RECIPES_DIR`、`PRESETS_DIR`、`SQLITE_DB_PATH`、`CHECKPOINT_DB_PATH`、`SANDBOX_TMP_DIR`（及可选的 `LOG_FILE_PATH`，未设置时默认写入 `SQLITE_DB_PATH` 父目录下的 `logs/backend.log`）；**仅修改 `DATA_DIR` 不会改变实际落盘位置**。
     - 在 `WorkingDirectory=${APP_DIR}/backend` 下，上述路径默认均位于 `${APP_DIR}/backend/data` 下。请确保 `SERVICE_USER`（默认 `www-data`）对 `${APP_DIR}` 有读取权限，并对实际落盘目录拥有读写权限：
       ```bash
       mkdir -p backend/data
       sudo chown -R www-data:www-data backend/data   # 将 www-data 替换为实际的 SERVICE_USER；若自定义了上述路径请同步赋权
       ```
   - **安装并启动 systemd 服务**：
     ```bash
     sudo cp deploy/out/master_chef.service /etc/systemd/system/
     sudo systemctl daemon-reload
     sudo systemctl enable --now master_chef
     ```

4. **准备 `WEB_DIR` 写权限并构建发布前端**：
   - `./deploy/deploy.sh` 会以**当前执行用户**运行 `npm ci`、以 `VITE_BASE_PATH="${BASE_PATH}/"` 构建前端，并通过 `rsync` 同步至 `WEB_DIR`。执行前请确保当前用户对 `WEB_DIR`（示例默认 `/var/www/master_chef/dist`）拥有写权限且 Nginx 可读：
     ```bash
     sudo mkdir -p /var/www/master_chef/dist
     sudo chown -R "$USER":www-data /var/www/master_chef
     ./deploy/deploy.sh
     ```

5. **接入 Nginx 并重载**：
   - 将渲染出的片段复制到 `/etc/nginx/snippets/`，在目标域名的 `server { ... }` 块内添加 `include snippets/master_chef.nginx.conf;`，校验无误后重载：
     ```bash
     sudo cp deploy/out/master_chef.nginx.conf /etc/nginx/snippets/
     sudo nginx -t && sudo nginx -s reload
     ```
