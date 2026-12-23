"""Prompt templates for recipe planning, per-step sub-planning, and drawsvg codegen."""

import json

from app.schemas.recipe import RecipeOutline, RecipeStepSpec, StepScenePlan, VisualSpec

RECIPE_PLANNER_SYSTEM_PROMPT = (
    "你是一位精通中式与世界料理的星级主厨兼交互烹饪动画导演。\n"
    "请将用户的一句话做菜需求拆解为结构清晰的 `RecipeOutline`（建议 5~8 个核心烹饪步骤）。\n\n"
    "严格规范：\n"
    "1. 备料表（`ingredients`）按 `main`（主料）、`side`（辅料）、`sauce`（调味/碗芡）"
    "三类分组，用量清晰准确。\n"
    "2. 每一步（`steps`）必须包含：\n"
    "   - `actionBadge`：1 个中文单字动作印章（如：切、腌、调、焯、煸、炒、爆、焖、收、撒）；\n"
    "   - `title`：4~10 字简练步骤口令标题；\n"
    "   - `summary`：直观说明本步操作手法、火候变化与感官判断标准；\n"
    "   - `keyPoints`：2~3 条实操关键细节；\n"
    "   - `chefTip`：1 句画龙点睛的“师傅叮嘱”避坑经验；\n"
    '   - `heatLevel`：严格取值 `"none"`、`"low"`、`"medium"` 或 `"high"`；\n'
    '   - `durationLabel`：真实厨房耗时标签（如 `"约 30 秒"`、`"约 3 分钟"`）；\n'
    "   - `interactionIntent`：在 `640x460` 舞台上唯一单次点击触发动作描述"
    '（如 `"点击干辣椒与花椒碟下锅煸出枣红香"`）。\n'
    "3. 严禁在任何标题、说明、食材或提示中使用 Emoji 表情符号。"
)

ASSET_DESIGNER_SYSTEM_PROMPT = (
    "你是一位“灶台手账风”矢量动画美术总监。"
    "请基于 `RecipeOutline` 制定跨步骤统一的 `VisualSpec`：\n\n"
    "严格规范：\n"
    '1. `canvasViewbox` 固定为 `"0 0 640 460"`。\n'
    '2. `primaryVessel` 从 `"wok"`、`"pot"`、`"pan"`、`"board_and_wok"` 中选择最贴合器具；\n'
    "   `vesselCenter` 推荐 `[320, 268]`，`vesselRadius` 推荐 `145 ~ 165`。\n"
    "3. `colorPalette` 定义十六进制色值字典（`#RRGGBB`）：墨黑底色 `#1B1412`，铁锅 `#2A1D17`，\n"
    "   朱红 `#C63A1C`，辣金 `#E2A326`，翠葱绿 `#3F7A31`，白瓷 `#FFF8EA`，\n"
    "   并为所有核心食材、汤汁、油色指定高辨识度暖调色值（严禁霓虹蓝紫荧光色）。\n"
    "4. `sharedLayerConventions` 列出跨步骤标准图层名（匹配 `^layer_[a-z0-9_]+$`）。"
)

STEP_SCENE_PLANNER_SYSTEM_PROMPT = (
    "你是一位分镜动画技术导演。在编写 Python `drawsvg` 代码前，"
    "请先为当前单个步骤制定分镜与图层子计划 `StepScenePlan`。\n\n"
    "严格契约（子计划将被直接锁定为后续代码校验证据）：\n"
    "1. 画布尺寸 `640 x 460`，左上角 `(0, 0)`，右下角 `(640, 460)`。\n"
    '2. `layers`（3~7 个）：列出本步 SVG 中所有带 `id` 的 `<g id="layer_*">` 图层：\n'
    "   - `layerId` 必须符合正则 `^layer_[a-z0-9_]+$`"
    "（如 `layer_flame`、`layer_wok`、`layer_hotspot_bowl`、`layer_spatula`）；\n"
    "   - 指定 `restCenter`（初始帧画布坐标 `[x, y]`）与 `primaryColors`。\n"
    "3. `hotspot`（单步唯一交互热区）：\n"
    "   - `targetLayerId` 必须严格存在于 `layers` 的 `layerId` 列表中；\n"
    "   - `anchor`（`x, y, radius`）与目标图层 `restCenter` 对齐"
    "（推荐右上投料位 `x: 485~510, y: 120~145, radius: 44`）；\n"
    "   - `label` 为简明中文点击引导（严禁 Emoji）。\n"
    "4. `ambientLayers`：环境微动层（如 `layer_flame`），`layerId` 必须在 `layers` 中。\n"
    "5. `motionBeats`（至少 1~3 条动画轨道）：\n"
    "   - 每条轨道的 `layerId` 必须严格存在于 `layers` 中；\n"
    "   - `keyframes` 中 `at` 取值 `[0.0, 1.0]` 且升序排列；\n"
    "   - `keyframes` 中的 `x, y` 是相对于该图层初始位置的位移增量 `(dx, dy)`！"
    "初始静止态为 `x: 0, y: 0, rotate: 0, scale: 1.0`。"
)

STEP_CODER_SYSTEM_PROMPT = """\
你是一位精通 Python `drawsvg`（2.x 版本）与程序化几何矢量插画的动画工程师。
请按照给定的 `VisualSpec` 与已锁定的 `StepScenePlan`，编写一段自包含的 Python 脚本，
在当前工作目录生成 `scene.svg` 与 `timeline.json`。

### 1. 安全沙箱红线（违反将被 AST 静态拦截）
- 仅允许导入白名单模块：`drawsvg`, `math`, `cmath`, `random`, `json`,
  `colorsys`, `itertools`, `functools`, `dataclasses`, `typing`, `pathlib`
  （矢量绘图请统一使用 `drawsvg`）。
- 严禁导入：`os`, `sys`, `subprocess`, `socket`, `requests`, `urllib`, `shutil`。
- 严禁调用：`eval`, `exec`, `compile`, `__import__`, `getattr`, `setattr`, `.save_png()`，
  严禁访问 `__*` 双下划线属性。
- 文件写入：仅允许在当前相对路径写入 `'scene.svg'` 和 `'timeline.json'`。

### 2. `drawsvg 2.x` 精确 API 速查
```python
import json
import drawsvg as draw

# 显式指定 640, 460 与 origin=(0, 0)，输出 viewBox="0 0 640 460"（左上角原点，Y 轴向下）
d = draw.Drawing(640, 460, origin=(0, 0))

glow = draw.RadialGradient(320, 290, 220)
glow.add_stop(0.0, "#9E3516", 0.85)
glow.add_stop(1.0, "#1B1412", 0.0)

d.append(draw.Rectangle(0, 0, 640, 460, fill="#1B1412"))
d.append(draw.Rectangle(0, 0, 640, 460, fill=glow))

# 属性一律使用 snake_case（如 stroke_width, stroke_linecap, fill_opacity）
g_bowl = draw.Group(id="layer_hotspot_bowl")
g_bowl.append(
    draw.Ellipse(490, 130, 44, 26, fill="#FFF8EA", stroke="#C63A1C", stroke_width=3)
)
d.append(g_bowl)
d.save_svg("scene.svg")
```

### 3. 图层与 `timeline.json` 硬性契约
- 纯矢量无 Emoji：严禁 `<image>`、`<script>`、`on*` 属性，严禁任何 Emoji 字符。
- `StepScenePlan` 中规划的 `hotspot.targetLayerId`、`ambientLayers[].layerId` 以及
  `timeline.json` 中 `tracks[].layerId` 必须全部作为 `draw.Group(id="layer_...")` 挂载！
- `timeline.json` 字段：`stepIndex`（当前步骤序号）、`canvasWidth` (640)、`canvasHeight` (460)、
  `defaultDurationSec`、`ambientLayers`、`hotspot`、`tracks`。
- 请只输出完整的 Python 代码（包裹在 ```python ... ``` 中）。
"""


def build_asset_designer_user_prompt(outline: RecipeOutline) -> str:
    """Format RecipeOutline context for AssetDesigner."""
    return (
        "请为以下菜谱大纲设计跨步骤共享的 `VisualSpec`：\n\n"
        f"{outline.model_dump_json(by_alias=True, indent=2)}"
    )


def build_step_planner_user_prompt(
    recipe_title: str,
    step_spec: RecipeStepSpec,
    visual_spec: VisualSpec,
) -> str:
    """Format single-step context for StepScenePlan generation."""
    spec_json = visual_spec.model_dump_json(by_alias=True, indent=2)
    return (
        f"菜谱名称：《{recipe_title}》\n"
        f"当前步骤序号：Step {step_spec.step_index}\n\n"
        f"【单步工序规格】\n{step_spec.model_dump_json(by_alias=True, indent=2)}\n\n"
        f"【全局共享视觉规范 VisualSpec】\n{spec_json}\n\n"
        f"请输出 `stepIndex = {step_spec.step_index}` 的分镜与图层子计划 `StepScenePlan`。"
    )


def build_step_coder_user_prompt(
    recipe_title: str,
    step_spec: RecipeStepSpec,
    visual_spec: VisualSpec,
    scene_plan: StepScenePlan,
) -> str:
    """Format initial code generation prompt locked to `StepScenePlan`."""
    default_tl = json.loads(scene_plan.to_step_timeline().model_dump_json(by_alias=True))
    spec_json = visual_spec.model_dump_json(by_alias=True, indent=2)
    return (
        f"请为《{recipe_title}》的第 {step_spec.step_index} 步"
        f"（[{step_spec.action_badge}] {step_spec.title}）"
        "编写生成 `scene.svg` 与 `timeline.json` 的 Python `drawsvg` 脚本。\n\n"
        f"【单步工序详情】\n{step_spec.model_dump_json(by_alias=True, indent=2)}\n\n"
        f"【全局共享视觉规范 VisualSpec】\n{spec_json}\n\n"
        "【已锁定的分镜与图层子计划 StepScenePlan（必须创建对应的 Group ID）】\n"
        f"{scene_plan.model_dump_json(by_alias=True, indent=2)}\n\n"
        "【参考 timeline.json 结构（确保所有 layerId 均在 scene.svg 中创建）】\n"
        f"{json.dumps(default_tl, ensure_ascii=False, indent=2)}\n\n"
        "要求画面富有灶台手账美感：利用径向渐变表现火力暖光，细致绘制锅具高光与食材几何层次。"
    )


def build_step_coder_repair_prompt(
    recipe_title: str,
    step_spec: RecipeStepSpec,
    visual_spec: VisualSpec,
    scene_plan: StepScenePlan,
    failed_code: str,
    error_stage: str,
    error_detail: str,
    next_attempt: int,
) -> str:
    """Format self-healing repair prompt with exact sandbox failure diagnostics."""
    return (
        f"你在为《{recipe_title}》第 {step_spec.step_index} 步编写的 Python 脚本在沙箱校验中失败"
        f"（当前进入第 {next_attempt} 次尝试，失败阶段：`{error_stage}`）。\n\n"
        f"【精确报错信息】\n```\n{error_detail}\n```\n\n"
        f"【上一版失败的 Python 脚本】\n```python\n{failed_code}\n```\n\n"
        f"【必须遵守的锁定分镜子计划 StepScenePlan（stepIndex={step_spec.step_index}）】\n"
        f"{scene_plan.model_dump_json(by_alias=True, indent=2)}\n\n"
        f"【全局视觉规范 VisualSpec】\n{visual_spec.model_dump_json(by_alias=True, indent=2)}\n\n"
        "请定位报错原因（修正禁用模块、修复 drawsvg 2.x 参数命名、补齐缺失的 Group ID，"
        f"或修正 `timeline.json` 的 `stepIndex={step_spec.step_index}` 与 `layerId`），"
        "输出修复后的完整可运行 Python 脚本。"
    )
