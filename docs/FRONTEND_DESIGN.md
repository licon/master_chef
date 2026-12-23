# Master Chef AI — 前端视觉与交互架构设计文档 (FRONTEND_DESIGN)

- **文档版本**：v1.0.0
- **技术栈**：React 18 + TypeScript 5 + Vite + Tailwind CSS + Framer Motion + Lucide Icons
- **设计定位**：**左右分栏 AI 美食工坊（AI Culinary Studio）** —— 左侧透明呈现 LangGraph Agent 与 Python 沙箱绘图轨迹，右侧呈现高质感**“灶台手账风”可操控矢量烹饪动画舞台**。

---

## 1. 设计哲学与视觉基调

### 1.1 核心审美构想：现代 AI 工作室 × 灶台手账
整体视觉融合了**现代 AI 创作工具的克制秩序感**与**中式主厨灶台手账的烟火温度**（对齐仓库内标杆参考规范 `gongbaojiding_task.md`）：
- **工作台纸面（Paper Surface）**：温暖带细微纸张呼吸感的暖米白底色（`#F4EBDD` / `#FAF5EC`），避免冰冷纯白或通用 SaaS 蓝紫渐变。
- **墨黑灶台舞台（Ink Wok Stage）**：右侧视觉焦点始终是一块深邃的墨黑灶台画布（`#1B1412`），衬托跳动的火焰、琥珀色食材与辣金高亮热区，形成强烈的戏剧舞台感。
- **朱红印章与辣金点缀（Vermilion & Chili Gold）**：朱红（`#C63A1C`）用于主操作按钮、步骤印章与当前激活态；琥珀辣金（`#E2A326`）用于画布交互热区光环、进度填充与火候高光；翠葱绿（`#3F7A31`）用于备料完成勾选与节点就绪徽标。
- **纯矢量图形纪律（Strict Vector Craft）**：
  - **Do**：所有锅具、火焰、食材、碗碟、蒸汽均由后端 Python 沙箱生成纯正分层 SVG 矢量，图标统一采用 `lucide-react` 线性图标。
  - **Don't**：严禁在舞台或标题中使用 Emoji 食材（如 `🍗🍲🔥`）、严禁玻璃拟态毛玻璃堆叠、严禁霓虹蓝紫发光阴影。

---

## 2. Design Tokens 规范

### 2.1 色彩系统 (CSS Custom Properties & Tailwind 映射)

| CSS 变量 | 色值 | Tailwind 语义名 | 核心应用场景 |
| :--- | :--- | :--- | :--- |
| `--kp-studio-bg` | `#FAF5EC` | `studio-bg` | 左侧 AI 工作室侧栏浅暖白底色 |
| `--kp-paper` | `#F4EBDD` | `paper` | 右侧菜谱手账主背景底色 |
| `--kp-paper-deep` | `#E8DBC5` | `paper-deep` | 备料分组底色、步骤轨道悬浮态、代码块折叠头 |
| `--kp-ink` | `#1B1412` | `ink` | 一级正文标题文字、`640×460` 灶台动画舞台背景、代码抽屉深底 |
| `--kp-stage-2` | `#2A1D17` | `stage-surface` | 舞台内层悬浮徽标底、锅沿暖调暗底 |
| `--kp-ink-soft` | `#5A473D` | `ink-soft` | 次要说明文字、时间戳、Agent 辅助日志文本 |
| `--kp-ink-line` | `#C9B79C` | `ink-line` | 1px 扁平卡片描边、左右分栏分隔线 |
| `--kp-vermilion` | `#C63A1C` | `vermilion` | 生成/播放主按钮、朱红序号印章、当前激活步骤标识 |
| `--kp-vermilion-deep` | `#9B2A12` | `vermilion-deep` | 朱红主按钮 Hover / Active 按压态 |
| `--kp-chili-gold` | `#E2A326` | `chili-gold` | 画布单点交互热区脉冲环、步骤播放进度轨、重试警告色 |
| `--kp-jade` | `#3F7A31` | `jade` | 备料清单勾选态、LangGraph 节点与沙箱成功徽标 |
| `--kp-cream` | `#FFF8EA` | `cream` | 墨黑舞台与朱红按钮上的高对比亮色文字（对比度 `≥ 15:1` on ink） |

### 2.2 字体与排版层级 (Typography)

- **中英衬线标题族 (`font-serif-cn`)**：`'Noto Serif SC', 'Songti SC', 'STSong', serif`
  - 菜谱主标题：`36px ~ 42px` / 行高 `1.12` / 字重 `800`
  - 步骤口令标题：`30px ~ 34px` / 行高 `1.15` / 字重 `700`
  - 步骤编号与计时数字：同衬线族，`900` 字重，启用 `font-variant-numeric: tabular-nums` 防止跳动。
- **现代无衬线正文族 (`font-sans-cn`)**：`'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif`
  - 步骤正文说明：`15px` / 行高 `1.7`
  - 要点列表与备料项：`14px` / 行高 `1.6`
  - 状态徽标与辅助标注：`12px` / 行高 `1.4` / 字距 `0.04em`
- **沙箱代码等宽族 (`font-mono`)**：`'JetBrains Mono', 'SF Mono', Menlo, monospace`（`12.5px`，用于左侧展开查看 Python `drawsvg` 源码与沙箱日志）。

### 2.3 圆角、间距与阴影
- **间距阶梯**：遵循 `4px` 基准网格（`4 / 8 / 12 / 16 / 20 / 24 / 28 / 40px`）。
- **圆角规范**：灶台舞台与师傅口令主卡片 `22px`；左侧 Agent 节点卡片 `16px`；按钮 `14px`；胶囊标签 `9999px`。
- **扁平克制质感**：卡片统一采用 `1px solid var(--kp-ink-line)` 扁平描边；仅墨黑灶台舞台拥有柔和外投影 `0 24px 48px -30px rgba(27,20,18,0.55)` 以及随当前步骤火力强弱变化的径向暖光内发光。

---

## 3. 全局布局架构：左右分栏 AI 工作室

```text
+---------------------------------------------------------------------------------------------------+
| TopBar: [Master Chef AI 印章 Logo]   [当前菜谱: 宫保鸡丁 · /recipes/rcp_xxx]   [历史菜谱] [收起侧栏]|
+-----------------------------------+---------------------------------------------------------------+
| 左侧：AI 主厨工坊 (360~400px)      | 右侧：交互式烹饪手账预览区 (自适应剩余宽度，内层最大 1160px)   |
| bg: --kp-studio-bg                | bg: --kp-paper                                                |
|                                   |                                                               |
| 1. 一句话输入框 (PromptComposer)   | +-----------------------------------+-----------------------+ |
| [ "做一道正宗川味宫保鸡丁..."  ]   | | 墨黑灶台舞台 (WokAnimationStage)   | 师傅口令卡              | |
| [ 灵感标签: 番茄炒蛋 | 麻婆豆腐 ]  | | 640x460 等比 SVG (7/12 栏)         | (ChefInstructionCard)   | |
|                                   | | [STEP 03/07]     [FlameIcon 中火]  | [煸] 第03步 糊辣爆香    | |
| 2. LangGraph 透明执行流           | |                                   | 步骤说明文案...         | |
|  [✓] 1. 菜谱工序规划 (1.8s)       | |      ( ◎ 点击干辣椒下锅煸香 )       | • 要点 1               | |
|  [✓] 2. 视觉资产规范 (1.1s)       | |       [琥珀金脉冲交互热区]         | • 要点 2               | |
|  [●] 3. 分步沙箱绘图 (5/7 就绪)   | |                                   | | 师傅叮嘱：辣椒变枣红 | |
|    ├─ Step 1 腌制 [✓ 380ms] [代码]| +-----------------------------------+-----------------------+ |
|    ├─ Step 2 调汁 [✓ 410ms] [代码]| | [▶ 触发/暂停] [|<] [>|]  ════●════ 03.6s  [0.75x|1x|1.5x] | |
|    ├─ Step 3 煸香 [✓ 重试1次][代码]| +-----------------------------------------------------------+ |
|    ├─ Step 4 滑炒 [⟳ 沙箱运行中]  | | 步骤轨道 (StepRail - 7 段灶火格，未就绪步骤显示流式生成中) | |
|    └─ ...                         | | [01 腌 ✓] [02 调 ✓] [03 煸 ●] [04 炒 ⟳] [05 爆 ⟳] ...     | |
|                                   | +-----------------------------------------------------------+ |
|                                   | | 备料清单 (IngredientChecklist - 主料 / 配料 / 料汁 三列)   | |
+-----------------------------------+---------------------------------------------------------------+
```

### 3.1 响应式断点与折叠策略
- **桌面宽屏 (`≥ 1280px`)**：默认展开左侧 `380px` AI 工作室侧栏 + 右侧 `12` 栏网格（灶台舞台占 `7` 栏，师傅口令卡占 `5` 栏，间距 `24px`）；支持一键折叠左侧侧栏进入纯净全宽手账模式。
- **平板横屏 (`768px ~ 1279px`)**：左侧 AI 工作室收起为可呼出的抽屉（Drawer），右侧舞台全宽展示，师傅口令卡与备料表置于舞台下方双列排布。
- **移动端竖屏 (`< 768px`)**：顶部 Tab 切换 `「灶台动画」 / 「AI 生成过程」`；舞台严格保持 `640:460`（`aspect-[640/460]`）原始画布比例等比缩放置顶（避免裁切或热区坐标偏移），步骤轨道支持横向滑动，所有可点击热区与主按钮最小触控尺寸 `≥ 44×44px`。

---

## 4. 核心交互机制设计

### 4.1 单步单热区画布交互状态机 (Single-Hotspot Step State Machine)

每一步遵循极简稳定的**“单次点击触发完整步骤动画”**机制，避免繁琐拖拽导致操作挫败感：

```mermaid
stateDiagram-v2
    [*] --> Generating: 菜谱大纲已出，该步沙箱绘图中
    Generating --> AwaitingAction: SSE 收到 step_asset_ready (SVG + Timeline 就绪)
    AwaitingAction --> Playing: 用户点击画布高亮热区 / 点击主播放按钮 / 按空格键
    Playing --> Paused: 用户点击暂停 / 按空格键
    Paused --> Playing: 用户点击继续播放
    Playing --> Completed: 步骤时间轴播放至 100%
    Completed --> Playing: 用户点击“重播本步”或再次点击热区
    Completed --> NextStep: 用户点击“下一步”或点选底部 StepRail
```

各状态下的视觉与交互反馈：
1. **`Generating`（沙箱绘制中）**：若用户提前切到尚未生成完的步骤，墨黑舞台中央显示优雅的矢量锅具线框呼吸态与当前该步在左侧沙箱的实时状态（如*“正在执行 Python 矢量脚本生成第 4 步...”*）。
2. **`AwaitingAction`（待交互触发态 - 默认进入态）**：
   - 渲染该步 `scene.svg` 的初始静止帧（背景环境层 `ambientLayers` 如灶火微跳正常循环）。
   - 在 `timeline.hotspot` 指定的 `targetLayerId`（及锚点 `anchor.x / y`）上叠加**辣金色（`#E2A326`）双层呼吸脉冲环**与悬浮胶囊提示（如*“点击鸡丁入锅滑炒”*）。
   - 鼠标移入热区目标图层时，光标变为 `pointer`，目标 SVG 图层轻微放大 `scale(1.04)` 并提升亮度。
3. **`Playing`（动作动画执行态）**：
   - 热区引导光环平滑淡出（`180ms`）。
   - Framer Motion 动画控制器按当前倍速（`0.75× / 1× / 1.5×`）驱动 `timeline.tracks` 中声明的各个 `<g id="layer_*">` 执行位移、翻转、缩放与透明度关键帧插值。
   - 底部 `TransportBar` 金色进度条实时推进。
4. **`Completed`（步骤定格完成态）**：
   - 所有图层停留在 `at = 1.0` 的最终成品帧；步骤轨道当前格标记完成；主按钮文案切换为*“下一步 →”*（旁附*“重播”*图标按钮）。

### 4.2 分层 SVG 与 Framer Motion 绑定方案

为确保后端 Python 生成的 `scene.svg` 能被前端 Framer Motion 精准、安全地驱动，采用**受控 SVG AST 解析挂载方案**（而非不可控的 `<img>` 标签）：
1. 前端拉取 `step_XX.svg` 文本后，先通过白名单 DOMPurify / XML 解析提取根 `<svg viewBox="0 0 640 460">` 下的 `<defs>`（线性/径向渐变）与顶层图层节点。
2. 识别所有带 `id="layer_*"` 的 `<g>` 元素：
   - 若该 `id` 命中 `timeline.hotspot.targetLayerId`，为其包裹可交互命中热区、无障碍按钮语义（`role="button"`, `tabIndex=0`, `aria-label={hotspot.label}`）与脉冲指示层。
   - 若该 `id` 命中 `timeline.tracks` 或 `timeline.ambientLayers`，将其映射为 Framer Motion 的 `<motion.g>` 组件，由统一的步骤时间轴进度 `progress ∈ [0, 1]`（基于 `useAnimationFrame` / 受控动画控制器）精确插值变换，从而天然支持**任意时刻暂停、继续、重播与倍速切换**！

### 4.3 SSE 渐进式流式体验 (Progressive Hydration UX)

```mermaid
sequenceDiagram
    participant U as 用户
    participant L as 左侧 AgentTraceStream
    participant R as 右侧 灶台舞台与面板
    participant B as 后端 FastAPI SSE

    U->>L: 输入“做一道鱼香肉丝”并提交
    L->>B: POST /api/v1/recipes/generate
    B-->>L: event: node_status (RecipePlanner 运行中)
    B-->>L: event: recipe_outline_ready
    L->>R: 立即渲染标题、7 段步骤轨道骨架与完整分组备料表
    B-->>L: event: step_code_generated (Step 1 Python 脚本可展开预览)
    B-->>L: event: step_asset_ready (Step 1 SVG + Timeline 就绪)
    L->>R: 解锁 Step 1 舞台！用户立即可以点击热区开始第 1 步交互
    Note over B,R: 用户在体验第 1~2 步时，Step 3~7 在后台并行生成并逐个点亮底部轨道
    B-->>L: event: generation_completed (持久化 URL /recipes/:id 已激活)
```

---

## 5. 核心前端组件拆分规范

| 目录分层 | 组件名 | 核心职责与 Props 契约要点 |
| :--- | :--- | :--- |
| `layout/` | `StudioSplitLayout` | 管理左右分栏宽度、折叠动画、顶栏菜谱标题与路由分享按钮。 |
| `studio-left/` | `PromptComposer` | 一句话多行自适应输入框、回车快捷发送、生成中禁用态及灵感示例词胶囊。 |
| `studio-left/` | `AgentTraceStream` | 订阅 SSE 事件流，展示 `recipe_planner / asset_designer / step_generator / finalizer` 节点进度卡；每个步骤支持折叠展开 Python `drawsvg` 代码高亮块与重试错误详情。 |
| `studio-left/` | `RecipeHistoryDrawer` | 从 `GET /api/v1/recipes` 加载本地持久化历史菜谱与内置《宫保鸡丁》预置标杆，支持一键切换回看。 |
| `stage-right/` | `WokAnimationStage` | `640×460` 墨黑舞台容器；左上浮标 `STEP 0X / 0N`，右上火力徽标；负责 SVG 图层挂载、单热区脉冲引导与 Framer Motion 时间轴插值渲染。 |
| `stage-right/` | `TransportBar` | 朱红主按钮（触发动作/播放/暂停/下一步）、上一步/下一步/重播圆形图标按钮、6px 辣金进度条、倍速分段控制器（`0.75× / 1× / 1.5×`）。 |
| `stage-right/` | `ChefInstructionCard` | 米白描边手账卡片；含 44px 朱红印章序号、粗宋步骤标题、正文解说、`要点`圆点列表、左侧 3px 朱红竖线的`师傅叮嘱`提示块。 |
| `stage-right/` | `StepRail` | 横向步骤轨道（`role="tablist"`）；区分`生成中 (脉冲加载)`、`已就绪`、`当前激活 (朱红高亮+底部金色进度)`、`已完成 (朱红对勾)`四种状态。 |
| `stage-right/` | `IngredientChecklist` | 按`主料 / 配料 / 料汁`三栏分组的可勾选备料表（`role="checkbox"`，行高 `≥ 44px`），勾选后呈现翠葱绿对勾与删除线，顶部统计`已备 x / y`。 |

---

## 6. 动效曲线与无障碍设计 (Motion & A11y)

1. **标准过渡曲线**：步骤切换采用 `300ms` 交叉淡入与微位移（`cubic-bezier(0.2, 0.7, 0.2, 1)`），不设阻塞式退场延迟，确保快速连点切步依然干脆利落。
2. **全键盘可操控**：
   - `←` / `→`：切换上一步 / 下一步。
   - `Space` / `Enter`（焦点在舞台或热区时）：触发当前步骤热区交互动画或切换播放/暂停。
3. **无障碍语义与动效降级**：
   - 所有图标按钮与画布交互热区必须具备明确的中文 `aria-label`。
   - 监听 `prefers-reduced-motion: reduce`：开启系统减弱动态效果时，关闭灶火与热区的无限呼吸小动画，将图层过渡简化为平滑透明度/关键状态切换。
