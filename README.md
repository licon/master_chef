# Master Chef AI — 一句话生成交互性菜谱动画 Agent

只需输入一句话（如*“做一道正宗川味宫保鸡丁”*），由 **LangGraph 多节点 Agent** 自动规划烹饪工序、制定统一视觉资产规范，并在**受限本地 Python 沙箱**中执行程序化矢量绘图代码（`drawsvg`），流式生成可点击操控的**“灶台手账风”分层 SVG 交互烹饪动画**。

## 核心文档导航

- [统一产品需求与架构文档 (docs/PRD.md)](./docs/PRD.md) — 产品边界、LangGraph 并行编排拓扑、受限 Python 沙箱机制、SSE 与 Timeline JSON 核心协议。
- [前端视觉与交互设计文档 (docs/FRONTEND_DESIGN.md)](./docs/FRONTEND_DESIGN.md) — 左右分栏 AI 工作室布局、暖调“灶台手账” Design Tokens、单步单热区点击状态机与组件规范。
- [单菜谱标杆视觉参考 (gongbaojiding_task.md)](./gongbaojiding_task.md) — 标杆示例《宫保鸡丁》7 步交互式烹饪动画视觉与版式基准。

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
