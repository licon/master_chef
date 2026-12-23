# Master Chef AI — 一句话生成交互性菜谱动画 Agent 统一需求文档 (PRD)

- **文档版本**：v1.0.0
- **产品形态**：Web 全栈应用（左右分栏 AI 工作室 + 可操控矢量灶台动画舞台）
- **技术底座**：React + TypeScript + Vite + Tailwind CSS + Framer Motion（前端） / FastAPI + LangGraph + 受限 Python 子进程沙箱 + SQLite & 本地文件存储（后端）

---

## 1. 产品愿景与核心价值

### 1.1 背景与痛点
传统图文菜谱缺乏火候、下锅时机与动作节奏的直观表达；传统长视频菜谱又难以按照做菜人的实际节奏随时停顿与操控。同时，纯大模型直接手写裸 SVG 往往会出现几何坐标错位、比例失调或语法破损。

### 1.2 产品定位
**Master Chef AI** 是一个**“一句话生成交互式烹饪动画”**的 AI Agent 工作台：
1. 用户只需输入一句话（如*“做一道正宗川味宫保鸡丁”*或*“新手零失败番茄炒蛋”*）。
2. 后端 **LangGraph Agent** 自动拆解烹饪工序、制定统一视觉资产规范，并为每一步生成 **Python 程序化矢量绘图脚本（`drawsvg` + 几何计算）**，在**受限沙箱**中执行产出高精度分层 SVG 与动画时间轴配置（`StepTimeline` JSON），出错时自动捕获异常并闭环修复。
3. 前端采用**左右分栏 AI 工作室**形态：左侧实时透明展示 Agent 规划、沙箱绘图代码与节点进度；右侧通过 **SSE 渐进式流式加载**，在第 1 步素材就绪瞬间即可在墨黑灶台舞台上**点击高亮食材/厨具热区触发烹饪动作动画**，边看边操作。

---

## 2. 目标用户与核心使用场景

| 用户画像 | 典型输入 | 核心诉求 |
| :--- | :--- | :--- |
| **厨房新手 / 年轻独居者** | “教我做一道滑嫩不老的番茄炒蛋” | 看懂每一步“先放什么、怎么翻炒、火开多大”，通过亲手点击触发每步核心动作加深记忆。 |
| **美食爱好者 / 菜谱创作者** | “还原传统川菜宫保鸡丁的七步小荔枝口做法” | 获得兼具“灶台手账”审美质感、步骤要点与师傅叮嘱的可分享交互式菜谱链接。 |
| **AI Agent 开发者 / 极客** | 任意创意菜或家常菜指令 | 在左侧工作台直观观察 LangGraph 多节点编排、并行沙箱 Python 绘图代码及自愈重试全过程。 |

---

## 3. 核心功能需求 (MVP 范围)

### 3.1 功能矩阵与优先级

| 模块 | 功能点 | 详细需求说明 | 优先级 |
| :--- | :--- | :--- | :---: |
| **一句话生成** | 自然语言输入与灵感推荐 | 支持输入任意菜名或带简单约束的一句话需求；内置标杆预置菜谱（如《宫保鸡丁》）供零等待体验。 | P0 |
| **Agent 透明流** | LangGraph 过程可视化 | 左侧实时展示 `菜谱规划 -> 视觉规范设计 -> 分步并行沙箱绘图 -> 校验自愈` 状态，可展开查看每步生成的 Python 代码与沙箱执行耗时。 | P0 |
| **渐进式流式交付** | 首步优先可玩 (Progressive Play) | 菜谱大纲生成后立即渲染步骤轨道与备料表骨架；**第 1 步沙箱完成后立即可交互播放**，其余步骤后台并行补齐并点亮轨道。 | P0 |
| **画布单点动作交互** | 单步单热区点击触发 | 每一步在 `640×460` 灶台画布中设 **1 个明确的高亮交互热区**（带脉冲光圈与动作提示文案，如“点击鸡丁入锅滑炒”），点击后由 Framer Motion 驱动该步完整分层矢量动画。 | P0 |
| **播放与步进控制** | 舞台播放控制栏 | 支持重播当前步、播放/暂停、倍速切换（`0.75× / 1× / 1.5×`）、上一步/下一步及键盘快捷键（`←/→`、`Space`）。 | P0 |
| **手账式菜谱面板** | 师傅口令与分组备料表 | 展示每步核心动作标题、步骤简介、关键`要点`、`师傅叮嘱`；底部提供按“主料/配料/料汁”分组的可勾选备料清单。 | P0 |
| **持久化与回看** | 免登录本地持久化与分享链接 | 免账号体系；生成的菜谱 JSON 与 SVG 素材落盘保存并写入轻量 SQLite 索引，生成唯一访问路由 `/recipes/:id`，支持历史记录列表回看。 | P0 |
| **非首版范围** | 暂不包含项 (Non-Goals) | MVP **暂不做**多阶段复杂拖拽小游戏、动态多人份克数换算、内置倒计时闹钟、多轮局部改菜对话及用户注册登录。 | - |

---

## 4. 系统总体架构设计

```mermaid
flowchart TB
    subgraph FE["前端 Web Studio (React + TS + Vite + Tailwind + Framer Motion)"]
        LeftPane["左侧 AI 工作室面板<br/>Prompt 输入 / Agent 节点轨迹 / Python 代码折叠卡 / 历史列表"]
        RightPane["右侧 交互式灶台舞台<br/>640x460 分层 SVG 画布 / 单点击热区 / 师傅口令卡 / 步骤轨道 / 备料表"]
    end

    subgraph BE["后端服务 (FastAPI + Python)"]
        API["REST & SSE 接口层<br/>POST /api/v1/recipes/generate<br/>GET /api/v1/recipes/:id"]
        subgraph LG["LangGraph 编排引擎"]
            N1["1. RecipePlanner<br/>生成结构化菜谱大纲与单步交互动作定义"]
            N2["2. AssetDesigner<br/>制定全局调色盘、厨具基准坐标与图层命名规范"]
            N3["3. StepGenerator (Send 并行子任务 x N)<br/>LLM 生成 drawsvg Python 脚本 -> 沙箱运行 -> 校验/自愈重试"]
            N4["4. Finalizer<br/>组装完整 Manifest 并标记完成"]
            N1 --> N2 --> N3 --> N4
        end
        subgraph SB["受限 Python 子进程沙箱 (SandboxRunner)"]
            AST["AST 静态白名单审计"]
            SubP["隔离子进程执行 (独立临时目录 / Timeout / Memory Limit)"]
            Val["SVG 尺寸 + 图层 ID + Timeline Schema 校验器"]
            AST --> SubP --> Val
        end
        Store["持久化存储层<br/>SQLite 元数据索引 + data/recipes/{id}/ 本地素材目录"]
    end

    LeftPane -- "POST 一句话需求 (SSE 连接)" --> API
    API --> LG
    N3 <--> SB
    LG -- "SSE 实时推送: recipe_outline_ready / step_code_generated / step_asset_ready / generation_failed" --> LeftPane
    LeftPane -- "同步已就绪步骤资产" --> RightPane
    N4 --> Store
    RightPane -- "GET 静态 SVG & 历史菜谱" --> API
    API <--> Store
```

---

## 5. 后端 LangGraph 工作流与沙箱详细规范

### 5.1 双模型 OpenAI 兼容接入策略
通过统一的 OpenAI 兼容客户端（`LLM_BASE_URL` + `LLM_API_KEY`）支持灵活路由：
- **`PLANNER_MODEL`**：负责 `RecipePlanner` 与 `AssetDesigner` 节点，强调菜谱专业度、工序合理性与 JSON 结构化输出能力。
- **`CODER_MODEL`**：负责 `StepGenerator` 节点，强调 Python 几何计算、`drawsvg` 矢量绘图代码质量与报错自愈能力。

### 5.2 LangGraph 核心节点职责

1. **`RecipePlanner`（菜谱规划节点）**
   - 输入：用户一句话 `prompt`。
   - 输出：`RecipeOutline`（菜名、副标题、烹饪总时长、难度、主料/配料/料汁三组备料清单，以及 `5~8` 个标准化步骤；每一步明确包含：单字动作印章如`腌/调/煸/炒/爆/收/撒`、标题、火力档位、真实耗时标签、步骤说明、`要点`列表、`师傅叮嘱`、以及**唯一点击交互热区的动作语义**）。
   - 完成即通过 SSE 推送 `recipe_outline_ready` 事件，前端立刻渲染右侧完整文字框架与步骤轨道骨架。

2. **`AssetDesigner`（共享视觉规范节点）**
   - 输入：`RecipeOutline`。
   - 输出：`VisualSpec`（定义整道菜跨步骤复用的视觉锚点：统一 `640×460` 画布坐标系、灶台/铁锅/案板/碗具的标准中心坐标与半径、核心食材标准十六进制色值字典与基础几何造型约定），确保并行生成的各步骤画风高度一致。

3. **`StepGenerator`（基于 LangGraph `Send` API 的分步并行生成子图）**
   - 每个步骤独立并行执行闭环：`CodeGen -> AST Guard -> Subprocess Sandbox -> Output Validator`。
   - Python 脚本在沙箱工作目录内必须生成两个标准产物：
     - `scene.svg`：`viewBox="0 0 640 460"` 的纯矢量分层 SVG（无外部位图、无 emoji 文本节点），所有需要参与动画和热区点击的 `<g>` 分组必须带有规范 `id="layer_<name>"`。
     - `timeline.json`：符合 `StepTimeline` Schema 的交互与动画时间轴描述文件，声明 `hotspot` 绑定的 `targetLayerId`、引导文案、热区包围盒，以及步骤默认总时长 `defaultDurationSec` 与点击触发后各 `layer_<name>` 在归一化进度 `at ∈ [0.0, 1.0]` 下的 Framer Motion 关键帧序列（位移 `x/y`、旋转 `rotate`、缩放 `scale`、透明度 `opacity` 与缓动 `ease`）。
   - **自愈重试机制**：若 AST 拦截、Python 运行时异常、`scene.svg` 缺失合法 XML/viewBox、或 `timeline.json` 中引用的 `targetLayerId` 在 SVG DOM 中不存在，将精确错误栈回传给 `CODER_MODEL` 进行修复重试（默认最多重试 `3` 次；超过上限则回退到安全兜底静态模板图层，绝不阻塞整道菜生成）。
   - 单步一旦校验通过，立即落盘并通过 SSE 推送 `step_asset_ready` 事件！

4. **`Finalizer`（汇总归档节点）**
   - 汇总全部就绪步骤，更新本地 `manifest.json` 与 SQLite 状态为 `completed`（或 `partial_completed`），推送 `generation_completed` 事件并关闭 SSE 流。

### 5.3 本地受限 Python 子进程沙箱规范 (`SandboxRunner`)

为兼顾本地零容器依赖的极速并行启动与执行安全，沙箱采用三层防护并预留抽象接口（后续可无缝替换为 `DockerSandboxRunner`）：

1. **第一层：AST 静态白名单审计 (`ast_guard.py`)**
   - 仅允许导入白名单安全模块：`drawsvg`, `svgwrite`, `math`, `cmath`, `random`, `json`, `colorsys`, `itertools`, `functools`, `dataclasses`, `typing`, `pathlib`（受限相对路径）。
   - 严禁导入：`os`, `sys`, `subprocess`, `socket`, `http`, `urllib`, `requests`, `shutil`, `ctypes`, `importlib`, `builtins` 等系统/网络模块。
   - 严禁调用高危内置函数：`eval`, `exec`, `compile`, `__import__`, `open`（仅允许沙箱封装的受限写文件辅助函数或当前目录相对路径写操作）、访问双下划线魔术属性（如 `__subclasses__`, `__globals__`）。
2. **第二层：隔离工作目录与进程资源配额 (`local_runner.py`)**
   - 每次步骤运行分配独立临时目录 `data/sandbox_tmp/<recipe_id>/step_<index>_attempt_<k>/`。
   - 使用纯净环境变量（剔除 `LLM_API_KEY` 等宿主敏感环境变量）启动受限 Python 子进程。
   - 强制执行墙钟超时（默认 `timeout = 12s`）与 POSIX `resource` 内存/CPU 时间软硬上限（如最大虚拟内存/地址空间上限、禁止 `fork` 子进程）。
3. **第三层：产物契约静态校验 (`validator.py`)**
   - 解析生成的 `scene.svg`（校验 XML 合法性、剔除任何 `<script>` / `on*` 事件属性防止 XSS、确认 `viewBox="0 0 640 460"`）。
   - 交叉比对 `timeline.json`：确保 `hotspot.targetLayerId`、`tracks[].layerId` 和 `ambientLayers[].layerId` 均真实存在于 `scene.svg` 的元素 `id` 集合中。

---

## 6. 前后端核心数据契约与接口协议

### 6.1 REST API 列表

| 方法 | 路径 | 用途 | 响应类型 |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/recipes/generate` | 提交一句话需求，启动 LangGraph 并流式返回进度与分步产物 | `text/event-stream` (SSE) |
| `GET` | `/api/v1/recipes` | 获取本地历史生成菜谱列表与内置预置示例摘要 | `application/json` |
| `GET` | `/api/v1/recipes/{recipe_id}` | 获取指定菜谱的完整 `RecipeManifest`（含所有步骤 Timeline） | `application/json` |
| `GET` | `/static/recipes/{recipe_id}/{filename}` | 获取菜谱对应的分层矢量文件（如 `step_01.svg`） | `image/svg+xml` |

### 6.2 SSE 流式事件协议 (`text/event-stream`)

每个 SSE 消息统一采用 `event: <event_type>` 与 JSON `data` 负载：

```json
{
  "event": "step_asset_ready",
  "recipeId": "rcp_20261223_gbjd01",
  "timestamp": "2026-12-23T12:30:05Z",
  "payload": {
    "stepIndex": 1,
    "svgUrl": "/static/recipes/rcp_20261223_gbjd01/step_01.svg",
    "timeline": { "...": "..." },
    "pythonCode": "import drawsvg as draw\n...",
    "executionMs": 420,
    "retryCount": 0
  }
}
```

完整事件序列生命周期：
1. `session_created`：返回新分配的 `recipeId`。
2. `node_status`：播报节点开始/完成状态（`recipe_planner` / `asset_designer` / `step_generator` / `finalizer`）。
3. `recipe_outline_ready`：返回完整的菜谱文本大纲、备料清单与各步骤基础元数据。
4. `visual_spec_ready`：返回全局配色板与基准厨具参数摘要（供左侧透明流展示）。
5. `step_code_generated`：返回某一步生成的 Python 源码与当前尝试次数 `attempt`。
6. `step_sandbox_error`（可选）：某一步沙箱校验报错并触发自愈重试时推送错误摘要。
7. `step_asset_ready`：某一步的 `svgUrl` 与 `timeline` 校验通过，前端立即解锁该步交互动画。
8. `generation_completed` / `generation_failed`：整道菜构建结束。

### 6.3 单步动画与单点击热区协议 (`StepTimeline`)

```json
{
  "stepIndex": 3,
  "canvasWidth": 640,
  "canvasHeight": 460,
  "defaultDurationSec": 3.6,
  "ambientLayers": [
    {
      "layerId": "layer_flame",
      "loopType": "pulse",
      "scaleRange": [0.96, 1.05],
      "opacityRange": [0.85, 1.0],
      "periodSec": 0.8
    }
  ],
  "hotspot": {
    "targetLayerId": "layer_chili_bowl",
    "label": "点击干辣椒与花椒下锅煸香",
    "anchor": { "x": 490, "y": 135, "radius": 44 },
    "highlightColor": "#E2A326"
  },
  "tracks": [
    {
      "layerId": "layer_chili_bowl",
      "keyframes": [
        { "at": 0.0, "x": 0, "y": 0, "rotate": 0, "opacity": 1 },
        { "at": 0.35, "x": -130, "y": 65, "rotate": -38, "opacity": 1 },
        { "at": 0.6, "x": -130, "y": 65, "rotate": -45, "opacity": 0 }
      ],
      "ease": "easeInOut"
    },
    {
      "layerId": "layer_wok_chilies",
      "keyframes": [
        { "at": 0.0, "x": 60, "y": -50, "scale": 0.7, "opacity": 0 },
        { "at": 0.35, "x": 0, "y": 0, "scale": 1.0, "opacity": 1 },
        { "at": 0.7, "x": -18, "y": -14, "rotate": 12, "scale": 1.03, "opacity": 1 },
        { "at": 1.0, "x": 8, "y": 0, "rotate": -6, "scale": 1.0, "opacity": 1 }
      ],
      "ease": "easeOut"
    }
  ]
}
```

---

## 7. 非功能性需求与质量指标

1. **首步可交互延迟 (TTFI - Time to First Interactive Step)**：在主流高速代码模型下，从提交一句话到第 1 步舞台可点击播放控制在 `12 ~ 20s` 以内（得益于大纲先行 + 分步并行生成）。
2. **安全性**：Python 沙箱不得具备外网访问能力，不得读取宿主环境变量或工作目录外任何文件；所有产出的 SVG 在入库与前端挂载前均需经过无脚本安全清洗。
3. **容错与可用性**：单步沙箱重试耗尽不得导致整道菜崩溃；网络中断或刷新页面后，已落盘的菜谱可通过 `/recipes/:id` 完整恢复访问。
4. **无障碍与键盘友好**：支持键盘切换步骤、空格触发/暂停当前步动画，且兼容系统 `prefers-reduced-motion` 偏好设置。

---

## 8. 建议研发里程碑

- **Milestone 1（架构与骨架初始化 - 当前阶段）**：确立统一 PRD、前端设计文档、前后端核心 Schema 契约与工程目录骨架。
- **Milestone 2（沙箱与预置标杆跑通）**：实现 AST 安全沙箱与 SVG/Timeline 校验器，内置《宫保鸡丁》7 步预置数据打通右侧灶台交互播放器。
- **Milestone 3（LangGraph 并行流式闭环）**：实现 `Planner -> AssetDesigner -> Parallel StepGenerator` 状态图与 FastAPI SSE 流式推送，联调左侧 Agent 透明工作台。
- **Milestone 4（持久化、体验打磨与异常处理）**：完善 SQLite 历史菜谱列表、自愈重试日志展示、倍速控制与响应式适配。
