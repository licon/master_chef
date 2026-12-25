# Master Chef AI — 一句话生成交互性菜谱动画 Agent

只需输入一句话（如*“做一道正宗川味宫保鸡丁”*），由 **LangGraph 多节点 Agent** 自动规划烹饪工序、制定统一视觉资产规范，并在**受限本地 Python 沙箱**中执行程序化矢量绘图代码（`drawsvg`），流式生成可点击操控的**“灶台手账风”分层 SVG 交互烹饪动画**。

## 核心文档导航

- [统一产品需求与架构文档 (docs/PRD.md)](./docs/PRD.md) — 产品边界、LangGraph 并行编排拓扑、受限 Python 沙箱机制、SSE 与 Timeline JSON 核心协议。
- [前端视觉与交互设计文档 (docs/FRONTEND_DESIGN.md)](./docs/FRONTEND_DESIGN.md) — 左右分栏 AI 工作室布局、暖调“灶台手账” Design Tokens、单步单热区点击状态机与组件规范。
- [单菜谱标杆视觉参考 (gongbaojiding_task.md)](./gongbaojiding_task.md) — 标杆示例《宫保鸡丁》7 步交互式烹饪动画视觉与版式基准。
- [生产部署指南 (deploy/README.md)](./deploy/README.md) — 基于 Nginx 子路径反向代理与 systemd 的前后端部署配置模板与发布脚本。

## 仓库目录结构

```text
master_chef/
├── docs/
│   ├── PRD.md                        # 统一产品需求与系统架构协议文档
│   └── FRONTEND_DESIGN.md            # 前端视觉体系与交互组件设计文档
├── backend/                          # Python 后端 (FastAPI + LangGraph + 受限子进程沙箱 + SQLite)
│   ├── pyproject.toml                # Python 依赖与 Ruff 规范配置
│   ├── app/
│   │   ├── main.py                   # FastAPI 应用入口
│   │   ├── config.py                 # 环境变量与双模型 (Planner/Coder) 配置
│   │   ├── api/routes/               # SSE 生成流端点与历史菜谱 REST 接口
│   │   ├── schemas/                  # Pydantic 核心协议 (Recipe, Timeline, SSE Events)
│   │   ├── agent/                    # LangGraph 状态图、节点与 Prompt 模板
│   │   ├── sandbox/                  # AST 白名单静态审计、受限子进程执行器与 SVG 校验器
│   │   └── storage/                  # SQLite 索引与本地菜谱资产包读写
│   └── data/                         # 预置 Demo 菜谱与本地持久化存储目录
├── frontend/                         # Web 前端 (React + TypeScript + Vite + Tailwind + Framer Motion)
│   ├── package.json                  # 前端工程配置与依赖声明
│   ├── tailwind.config.js            # 灶台手账暖调美食工坊 Design Tokens 配置
│   └── src/
│       ├── types/                    # 与后端严格对齐的 TypeScript 协议定义
│       ├── services/                 # REST & POST-SSE 客户端封装
│       ├── store/                    # 工作室状态与单步交互状态机契约
│       └── components/
│           ├── layout/               # 左右分栏 AI 工作室布局容器
│           ├── studio-left/          # 左侧：一句话输入、LangGraph 节点与沙箱代码流、历史列表
│           └── stage-right/          # 右侧：640x460 墨黑灶台 SVG 舞台、师傅口令卡、步骤轨道、备料表
├── deploy/                           # 生产部署脚本与配置模板（子路径模式，仓库内不含硬编码域名）
│   ├── README.md                     # 生产部署指南（前置环境、权限与完整部署流程）
│   ├── deploy.env.example            # 部署参数模板（子路径、发布目录、后端监听地址等）
│   ├── render.sh                     # 基于 envsubst 渲染 Nginx 与 systemd 配置文件
│   ├── deploy.sh                     # 按指定 BASE_PATH 构建前端并同步至发布目录
│   ├── nginx-master_chef.conf.template # Nginx location 片段模板（含 SPA 回退与 SSE 无缓冲转发）
│   └── master_chef.service.template  # FastAPI 后端 systemd 守护进程单元模板
├── .env.example                      # 环境变量配置模板
└── .gitignore
```

## 本地开发环境准备（后续研发启动说明）

### 1. 配置环境变量
复制根目录 `.env.example` 为 `.env`，填入兼容 OpenAI 接口的大模型 `LLM_BASE_URL`、`LLM_API_KEY` 以及 `PLANNER_MODEL` / `CODER_MODEL`。

### 2. 后端环境 (Python 3.11+)
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --reload-dir app --port 8000
```

### 3. 前端环境 (Node.js 20+)
```bash
cd frontend
npm install
npm run dev
```

## 生产环境部署（Nginx 子路径 + systemd）

`deploy/` 目录提供了无域名硬编码的子路径部署方案（默认挂载在 `/master_chef` 下，可通过 `BASE_PATH` 自定义）：

- **路由分发规则**：
  - `${BASE_PATH}/`：前端 SPA 静态资源（带 `${BASE_PATH}/assets/` 30 天长缓存与前端路由回退）。
  - `${BASE_PATH}/api/*`：剥离 `${BASE_PATH}` 前缀后反向代理至后端 FastAPI `/api/`，并针对 LLM 长耗时 SSE 流关闭代理缓冲与压缩（`proxy_buffering off`、`proxy_cache off`、`gzip off`、`X-Accel-Buffering: no`）、将读写超时放宽至 `600s`。
  - `${BASE_PATH}/static/*`、`${BASE_PATH}/healthz`：剥离 `${BASE_PATH}` 前缀后普通反向代理至后端 FastAPI（分别用于菜谱 SVG 静态资源访问与服务健康检查，不含 `/api/` 的 SSE 无缓冲与长超时参数）。

### 前置环境要求

生产服务器需预先安装以下环境与工具：
- **后端运行**：Python 3.11+（含 `venv` 模块）
- **前端构建与发布**：Node.js 20+、`npm`、`rsync`
- **配置渲染与服务托管**：`gettext`（提供 `envsubst` 命令）、Nginx、systemd

### 部署步骤

1. **配置部署环境变量**（`deploy/deploy.env` 已加入忽略列表，不会提交入库）：
   ```bash
   cp deploy/deploy.env.example deploy/deploy.env
   # 按服务器实际环境修改 BASE_PATH、WEB_DIR、APP_DIR、SERVICE_USER、BACKEND_HOST、BACKEND_PORT 等参数
   ```
2. **渲染 Nginx 与 systemd 配置**（依赖 `gettext` 提供的 `envsubst`）：
   ```bash
   ./deploy/render.sh
   # 输出产物位于 deploy/out/master_chef.nginx.conf 与 deploy/out/master_chef.service
   ```
3. **初始化后端虚拟环境、配置 `.env` 并启动 systemd 服务**：
   - **创建 `backend/venv` 并安装依赖**（`master_chef.service` 硬编码调用 `${APP_DIR}/backend/venv/bin/uvicorn`，首次部署必须先初始化虚拟环境）：
     ```bash
     cd backend
     python3 -m venv venv
     ./venv/bin/pip install --upgrade pip
     ./venv/bin/pip install .
     cd ..
     ```
   - **配置 `.env` 与落盘目录权限**：在项目根目录（`${APP_DIR}/.env`）复制 `.env.example` 为 `.env`，填入大模型密钥并将 `FRONTEND_ORIGIN` 设为站点实际 Origin（如 `https://your.domain`），按需配置每日限流配额（`RATE_LIMIT_DAILY_PER_UUID` / `RATE_LIMIT_DAILY_TOTAL`）。
     - 注意：运行时实际生效的落盘路径配置项为 `RECIPES_DIR`、`PRESETS_DIR`、`SQLITE_DB_PATH`、`CHECKPOINT_DB_PATH`、`SANDBOX_TMP_DIR`（及可选的 `LOG_FILE_PATH`，未设置时默认写入 `SQLITE_DB_PATH` 父目录下的 `logs/backend.log`）；**仅修改 `DATA_DIR` 不会改变实际落盘位置**。
     - 在 `master_chef.service` 的 `WorkingDirectory=${APP_DIR}/backend` 下，上述路径默认均位于 `${APP_DIR}/backend/data` 下。请确保 `SERVICE_USER`（默认 `www-data`）对 `${APP_DIR}` 有读取权限，并对上述实际落盘目录拥有读写权限：
       ```bash
       mkdir -p backend/data
       sudo chown -R www-data:www-data backend/data   # 将 www-data 替换为实际的 SERVICE_USER；若自定义了上述路径请同步赋权
       ```
   - **安装并启动后端服务**：
     ```bash
     sudo cp deploy/out/master_chef.service /etc/systemd/system/
     sudo systemctl daemon-reload
     sudo systemctl enable --now master_chef
     ```
4. **准备发布目录权限并构建发布前端**：
   - `./deploy/deploy.sh` 会以**当前执行用户**运行 `npm ci`、构建前端（自动注入 `VITE_BASE_PATH="${BASE_PATH}/"`）并通过 `rsync` 同步至 `WEB_DIR`。需确保当前环境具备 Node.js 20+、`npm`、`rsync`，且当前用户对 `WEB_DIR`（示例默认为 `/var/www/master_chef/dist`）拥有写权限（同时保持 Nginx 可读）：
     ```bash
     # 首次部署时预先创建发布目录并赋权给当前部署用户（按实际 WEB_DIR 调整）
     sudo mkdir -p /var/www/master_chef/dist
     sudo chown -R "$USER":www-data /var/www/master_chef
     ```
   - 执行构建与同步：
     ```bash
     ./deploy/deploy.sh
     ```
5. **接入 Nginx 并重载**：
   - 将 `deploy/out/master_chef.nginx.conf` 复制至 `/etc/nginx/snippets/`，在对应域名的 `server { ... }` 块内添加 `include snippets/master_chef.nginx.conf;`：
     ```bash
     sudo cp deploy/out/master_chef.nginx.conf /etc/nginx/snippets/
     sudo nginx -t && sudo nginx -s reload
     ```
