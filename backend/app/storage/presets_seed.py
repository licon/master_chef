"""Idempotent startup seeder for the 7-step benchmark preset recipe 《宫保鸡丁》."""

import math
from datetime import UTC, datetime
from pathlib import Path

import drawsvg as draw

from app.config import settings
from app.sandbox.validator import sanitize_svg_file, validate_step_artifacts
from app.schemas.recipe import (
    IngredientItem,
    PlannedLayerSpec,
    PlannedMotionBeat,
    RecipeManifest,
    RecipeOutline,
    RecipeStepSpec,
    StepAssetBundle,
    StepScenePlan,
    VisualSpec,
)
from app.schemas.timeline import (
    AmbientLayerLoop,
    HotspotAnchor,
    LayerKeyframe,
    StepHotspot,
)
from app.storage.database import upsert_recipe_index

PRESET_GONGBAO_ID = "rcp_preset_gongbaojiding"


def _build_gongbao_outline() -> RecipeOutline:
    """Return the canonical 7-step Gongbao Chicken outline aligned with gongbaojiding_task.md."""
    ingredients = [
        IngredientItem(
            id="ing_01", name="去骨鸡腿肉", amount="300g（切 1.5cm 方丁）", group="main"
        ),
        IngredientItem(id="ing_02", name="去皮红油脆花生", amount="60g", group="main"),
        IngredientItem(id="ing_03", name="二荆条干辣椒节", amount="18g（去籽剪段）", group="side"),
        IngredientItem(id="ing_04", name="汉源红花椒", amount="3g", group="side"),
        IngredientItem(id="ing_05", name="大葱白段", amount="45g（切马耳朵段）", group="side"),
        IngredientItem(id="ing_06", name="老姜片", amount="10g", group="side"),
        IngredientItem(id="ing_07", name="独蒜片", amount="12g", group="side"),
        IngredientItem(id="ing_08", name="保宁陈醋", amount="20ml", group="sauce"),
        IngredientItem(id="ing_09", name="白砂糖", amount="18g", group="sauce"),
        IngredientItem(id="ing_10", name="生抽酱油", amount="15ml", group="sauce"),
        IngredientItem(id="ing_11", name="老抽酱油", amount="3ml", group="sauce"),
        IngredientItem(id="ing_12", name="绍兴料酒", amount="10ml（腌肉用）", group="sauce"),
        IngredientItem(id="ing_13", name="细盐与白胡椒粉", amount="2g", group="sauce"),
        IngredientItem(id="ing_14", name="湿水淀粉", amount="18ml（分腌肉与碗芡）", group="sauce"),
        IngredientItem(id="ing_15", name="熟菜籽油 / 红油", amount="35ml", group="sauce"),
    ]

    steps = [
        RecipeStepSpec(
            stepIndex=1,
            actionBadge="腌",
            title="鸡丁码味上浆",
            summary="鸡腿肉拍松切丁，依次加入细盐、料酒、少许酱油抓至起黏，再裹匀薄水淀粉与封油。",
            keyPoints=[
                "鸡腿肉带少许鸡皮更润口，切 1.5 厘米均匀方丁",
                "先抓入盐水与料酒吃透底味，最后淋少许熟油防粘锅",
            ],
            chefTip="上浆不宜过厚，碗底不见多余水淀粉，滑炒时才能清爽不糊锅。",
            heatLevel="none",
            durationLabel="约 5 分钟",
            interactionIntent="点击水淀粉小碟倒入鸡丁瓷碗抓匀锁水",
        ),
        RecipeStepSpec(
            stepIndex=2,
            actionBadge="调",
            title="调制小荔枝口碗芡",
            summary="空碗中调入保宁醋、白糖、生抽、老抽与水淀粉搅匀，预先兑成酸甜微咸的宫保碗芡。",
            keyPoints=[
                "正宗小荔枝口讲究“醋略多于糖”，入口先酸甜后回糊辣",
                "水淀粉沉底，下锅前务必再次搅动均匀",
            ],
            chefTip="猛火急炒只有十几秒，提前兑好一碗汁是川菜馆一气呵成的秘诀。",
            heatLevel="none",
            durationLabel="约 2 分钟",
            interactionIntent="点击陈醋白糖料勺汇入芡汁碗搅匀",
        ),
        RecipeStepSpec(
            stepIndex=3,
            actionBadge="煸",
            title="温油煸出糊辣底香",
            summary="铁锅炙透滑油后留底油转中火，下干辣椒节与红花椒慢推，煸至辣椒呈棕红枣色。",
            keyPoints=[
                "四成油温下锅，油太热会让干辣椒瞬间发黑发苦",
                "闻到浓郁焦香与麻香交织时立刻准备下肉",
            ],
            chefTip="辣椒刚变深棕枣红即达“糊辣”临界点，多停三秒就会发苦。",
            heatLevel="medium",
            durationLabel="约 25 秒",
            interactionIntent="点击干辣椒与花椒碟下锅煸出枣红糊辣香",
        ),
        RecipeStepSpec(
            stepIndex=4,
            actionBadge="炒",
            title="猛火下鸡丁滑散断生",
            summary="立刻转猛火，倒入浆好的鸡丁快速用锅铲推散，借高温锁住肉汁并染上红亮底油。",
            keyPoints=[
                "鸡丁入锅先静置两秒定型，再顺锅边快速滑散防脱浆",
                "炒至表面泛白微带琥珀油亮色，约八成熟即可",
            ],
            chefTip="火候一定要猛！火力不足鸡丁会出水变柴，失去滑嫩弹性。",
            heatLevel="high",
            durationLabel="约 35 秒",
            interactionIntent="点击码味鸡丁碗滑入猛火红油锅快速翻炒",
        ),
        RecipeStepSpec(
            stepIndex=5,
            actionBadge="爆",
            title="下姜蒜大葱段合炒增香",
            summary="趁锅气最盛投入姜片、蒜片与大葱白段，与鸡丁、辣椒猛火翻炒数铲激出辛香。",
            keyPoints=[
                "大葱只取脆嫩葱白切段，与鸡丁大小相仿",
                "葱段刚断生微带焦边、辛香扑鼻时立即准备烹汁",
            ],
            chefTip="葱白下早了会软烂出水，必须在烹汁前十秒入锅保持脆甜。",
            heatLevel="high",
            durationLabel="约 12 秒",
            interactionIntent="点击葱白姜蒜碟投入热锅猛火爆香",
        ),
        RecipeStepSpec(
            stepIndex=6,
            actionBadge="收",
            title="烹入宫保碗芡翻匀紧汁",
            summary="将搅匀的宫保碗芡顺锅边淋入，借高温瞬间激起醋香蒸汽，快速翻颠使芡汁紧包食材。",
            keyPoints=[
                "碗芡沿炙热锅壁淋入，醋香瞬间挥发去酸涩留醇厚",
                "达到川菜“紧汁亮油”标准：只见红亮油汁包住鸡丁，盘底不汪汤",
            ],
            chefTip="芡汁受热三五秒即糊化明亮，翻拌三四铲立刻收手。",
            heatLevel="high",
            durationLabel="约 10 秒",
            interactionIntent="点击宫保碗芡沿锅边淋入翻炒收亮",
        ),
        RecipeStepSpec(
            stepIndex=7,
            actionBadge="撒",
            title="撒脆花生簸匀起锅",
            summary="关火或转微火，撒入去皮脆花生米大翻两铲裹匀亮油，趁花生酥脆立即装盘。",
            keyPoints=[
                "花生必须最后关火前再放，久炒会吸湿回软",
                "翻匀两下即刻出锅，成品红亮油润、酸甜糊辣脆嫩兼备",
            ],
            chefTip="花生一下锅颠两下就起锅，端上桌每一粒花生都得嘎嘣脆！",
            heatLevel="low",
            durationLabel="约 6 秒",
            interactionIntent="点击脆花生碟撒入锅中颠匀出锅",
        ),
    ]

    return RecipeOutline(
        title="宫保鸡丁",
        subtitle="传统川味七步小荔枝口 · 糊辣荔枝香紧汁亮油",
        cuisineTag="经典川菜",
        totalTimeLabel="约 15 分钟",
        ingredients=ingredients,
        steps=steps,
    )


def _build_gongbao_visual_spec() -> VisualSpec:
    return VisualSpec(
        canvasViewbox="0 0 640 460",
        primaryVessel="wok",
        vesselCenter=(315.0, 270.0),
        vesselRadius=156.0,
        colorPalette={
            "stage_ink": "#1B1412",
            "wok_iron": "#2A1D17",
            "chicken_raw": "#E9B69B",
            "chicken_amber": "#D8893E",
            "dried_chili": "#9B2A12",
            "chili_bright": "#C63A1C",
            "peppercorn": "#5E2118",
            "scallion_white": "#F1EBD9",
            "scallion_green": "#3F7A31",
            "peanut_gold": "#E2A326",
            "gongbao_sauce": "#6B2412",
            "porcelain_bowl": "#FFF8EA",
        },
        sharedLayerConventions=[
            "layer_flame",
            "layer_vessel",
            "layer_wok_contents",
            "layer_hotspot_bowl",
            "layer_spatula",
        ],
    )


def _render_preset_step(
    step_dir: Path,
    step: RecipeStepSpec,
    visual_spec: VisualSpec,
) -> StepAssetBundle:
    """Render distinct layered SVG & StepTimeline for one step of Gongbao Chicken."""
    cx, cy = visual_spec.vessel_center
    r = visual_spec.vessel_radius
    d = draw.Drawing(640, 460, origin=(0, 0))

    # Background + dynamic stove glow
    glow_color = {
        "none": "#2E211A",
        "low": "#743015",
        "medium": "#A83617",
        "high": "#C63A1C",
    }[step.heat_level]
    glow_op = {"none": 0.42, "low": 0.68, "medium": 0.82, "high": 0.96}[step.heat_level]
    bg_glow = draw.RadialGradient(cx, cy + 28, r * 1.48)
    bg_glow.add_stop(0.0, glow_color, glow_op)
    bg_glow.add_stop(1.0, "#1B1412", 0.0)
    d.append(draw.Rectangle(0, 0, 640, 460, fill="#1B1412"))
    d.append(draw.Rectangle(0, 0, 640, 460, fill=bg_glow))
    d.append(draw.Line(42, 398, 598, 398, stroke="#3C2B22", stroke_width=2))

    # Ambient flame / steam
    flame_g = draw.Group(id="layer_flame")
    ambient_loops: list[AmbientLayerLoop] = []
    if step.heat_level != "none":
        n_flames = 9 if step.heat_level == "high" else 6
        for i in range(n_flames):
            t = (i / max(1, n_flames - 1)) - 0.5
            fx = cx + t * r * 1.15
            fy = cy + r * 0.68 - abs(t) * 16
            fh = (38 if step.heat_level == "high" else 24) * (1.05 - abs(t) * 0.6)
            fp = draw.Path(fill="#E2A326" if i % 2 == 0 else "#C63A1C", opacity=0.9)
            fp.M(fx - 11, fy).Q(fx, fy - fh, fx + 11, fy).Q(fx, fy + 6, fx - 11, fy).Z()
            flame_g.append(fp)
        ambient_loops.append(
            AmbientLayerLoop(
                layerId="layer_flame",
                loopType="pulse",
                scaleRange=(0.95, 1.07),
                opacityRange=(0.82, 1.0),
                periodSec=0.72 if step.heat_level == "high" else 1.0,
            )
        )
    else:
        # Subtle counter highlight ring on prep steps
        flame_g.append(draw.Ellipse(cx, cy + 8, r * 0.85, r * 0.55, fill="#2A1D17", opacity=0.35))
        ambient_loops.append(
            AmbientLayerLoop(
                layerId="layer_flame",
                loopType="pulse",
                scaleRange=(0.98, 1.02),
                opacityRange=(0.75, 0.95),
                periodSec=1.8,
            )
        )
    d.append(flame_g)

    # Vessel layer: Porcelain prep bowl for steps 1-2, Seasoned Iron Wok for steps 3-7
    vessel_g = draw.Group(id="layer_vessel")
    if step.step_index in {1, 2}:
        # Wooden prep board + large porcelain bowl
        vessel_g.append(
            draw.Rectangle(
                cx - 150,
                cy - 95,
                300,
                190,
                rx=20,
                ry=20,
                fill="#6B472B",
                stroke="#A88968",
                stroke_width=3,
            )
        )
        vessel_g.append(
            draw.Ellipse(
                cx,
                cy,
                104,
                74,
                fill="#FFF8EA",
                stroke="#C9B79C",
                stroke_width=5,
            )
        )
        vessel_g.append(
            draw.Ellipse(cx, cy + 3, 86, 58, fill="#F4EBDD", stroke="#E0D0B8", stroke_width=2)
        )
    else:
        wok_grad = draw.RadialGradient(cx - 24, cy - 22, r)
        wok_grad.add_stop(0.0, "#3A2A23", 1.0)
        wok_grad.add_stop(0.72, "#241915", 1.0)
        wok_grad.add_stop(1.0, "#150F0D", 1.0)
        vessel_g.append(
            draw.Rectangle(
                cx - r - 24,
                cy - 14,
                26,
                28,
                rx=8,
                ry=8,
                fill="none",
                stroke="#755E50",
                stroke_width=5,
            )
        )
        vessel_g.append(
            draw.Line(
                cx + r - 6,
                cy + 12,
                cx + r + 72,
                cy + 36,
                stroke="#7C5330",
                stroke_width=15,
                stroke_linecap="round",
            )
        )
        vessel_g.append(
            draw.Ellipse(cx, cy, r, r * 0.72, fill=wok_grad, stroke="#6E584B", stroke_width=5)
        )
        # Warm cooking oil pool
        vessel_g.append(draw.Ellipse(cx, cy + 8, r * 0.56, r * 0.37, fill="#8F3914", opacity=0.45))
    d.append(vessel_g)

    # Step-specific contents inside bowl/wok + hotspot target bowl
    contents_g = draw.Group(id="layer_wok_contents")
    hotspot_g = draw.Group(id="layer_hotspot_bowl")
    hx, hy = 496.0, 126.0
    hotspot_g.append(
        draw.Ellipse(hx, hy + 6, 46, 28, fill="#FFF8EA", stroke="#C63A1C", stroke_width=3)
    )

    step_colors: list[str]
    if step.step_index == 1:
        step_colors = ["#E9B69B", "#D89A7C", "#FFF8EA"]
        # Raw diced chicken cubes in prep bowl
        for idx in range(11):
            ang = (idx / 11.0) * math.tau
            rad = 18 + (idx % 3) * 16
            px = cx + math.cos(ang) * rad * 1.1
            py = cy + math.sin(ang) * rad * 0.7
            contents_g.append(
                draw.Rectangle(
                    px - 12,
                    py - 9,
                    24,
                    18,
                    rx=5,
                    ry=5,
                    fill="#E9B69B" if idx % 2 == 0 else "#DF9F80",
                    stroke="#C58365",
                    stroke_width=1.4,
                )
            )
        # Starch & wine in hotspot dish
        hotspot_g.append(draw.Ellipse(hx, hy + 4, 32, 17, fill="#F3EFE6"))
    elif step.step_index == 2:
        step_colors = ["#6B2412", "#8E3418", "#E2A326"]
        contents_g.append(draw.Ellipse(cx, cy + 5, 72, 46, fill="#6B2412", opacity=0.9))
        contents_g.append(draw.Ellipse(cx - 14, cy - 4, 28, 12, fill="#9B3E1E", opacity=0.45))
        hotspot_g.append(draw.Ellipse(hx, hy + 4, 30, 16, fill="#4E1B0E"))
        hotspot_g.append(draw.Circle(hx + 10, hy + 2, 8, fill="#FFF8EA", opacity=0.85))
    elif step.step_index == 3:
        step_colors = ["#9B2A12", "#C63A1C", "#5E2118"]
        for idx in range(9):
            ang = (idx / 9.0) * math.tau
            px = cx + math.cos(ang) * (24 + (idx % 2) * 22)
            py = cy + math.sin(ang) * (16 + (idx % 2) * 14)
            contents_g.append(
                draw.Rectangle(
                    px - 14,
                    py - 5,
                    28,
                    10,
                    rx=4,
                    ry=4,
                    fill="#9B2A12" if idx % 2 == 0 else "#B83318",
                )
            )
            contents_g.append(draw.Circle(px + 10, py + 8, 3.2, fill="#5E2118"))
        for idx in range(5):
            hotspot_g.append(
                draw.Rectangle(
                    hx - 22 + idx * 8, hy - 3 + (idx % 2) * 6, 18, 7, rx=3, fill="#C63A1C"
                )
            )
    elif step.step_index == 4:
        step_colors = ["#D8893E", "#9B2A12", "#E2A326"]
        for idx in range(14):
            ang = (idx / 14.0) * math.tau
            dist = 20 + (idx % 3) * 22
            px = cx + math.cos(ang) * dist * 1.15
            py = cy + math.sin(ang) * dist * 0.7
            if idx % 3 == 0:
                contents_g.append(draw.Rectangle(px - 12, py - 4, 24, 9, rx=4, fill="#9B2A12"))
            else:
                contents_g.append(
                    draw.Rectangle(
                        px - 11,
                        py - 9,
                        22,
                        18,
                        rx=5,
                        fill="#D8893E",
                        stroke="#9C571E",
                        stroke_width=1.2,
                    )
                )
        for idx in range(6):
            hotspot_g.append(
                draw.Rectangle(
                    hx - 20 + (idx % 3) * 14,
                    hy - 4 + (idx // 3) * 11,
                    13,
                    10,
                    rx=3,
                    fill="#E9B69B",
                )
            )
    elif step.step_index == 5:
        step_colors = ["#F1EBD9", "#3F7A31", "#D8893E"]
        for idx in range(15):
            ang = (idx / 15.0) * math.tau
            dist = 18 + (idx % 3) * 24
            px = cx + math.cos(ang) * dist * 1.15
            py = cy + math.sin(ang) * dist * 0.72
            if idx % 3 == 0:
                contents_g.append(
                    draw.Rectangle(
                        px - 10,
                        py - 5,
                        20,
                        10,
                        rx=3,
                        fill="#F1EBD9",
                        stroke="#3F7A31",
                        stroke_width=1.2,
                    )
                )
            elif idx % 3 == 1:
                contents_g.append(draw.Rectangle(px - 11, py - 8, 22, 16, rx=5, fill="#D8893E"))
            else:
                contents_g.append(draw.Rectangle(px - 12, py - 4, 24, 8, rx=4, fill="#9B2A12"))
        for idx in range(5):
            hotspot_g.append(
                draw.Rectangle(
                    hx - 20 + idx * 8, hy - 2 + (idx % 2) * 5, 14, 8, rx=2, fill="#F1EBD9"
                )
            )
    elif step.step_index == 6:
        step_colors = ["#6B2412", "#C63A1C", "#D8893E"]
        contents_g.append(
            draw.Ellipse(cx, cy + 6, r * 0.58, r * 0.39, fill="#7D2812", opacity=0.78)
        )
        for idx in range(14):
            ang = (idx / 14.0) * math.tau
            dist = 20 + (idx % 3) * 22
            px = cx + math.cos(ang) * dist * 1.12
            py = cy + math.sin(ang) * dist * 0.7
            fill_c = ("#C96D28", "#F1EBD9", "#8F2210")[idx % 3]
            contents_g.append(draw.Rectangle(px - 10, py - 7, 20, 15, rx=5, fill=fill_c))
        hotspot_g.append(draw.Ellipse(hx, hy + 4, 33, 18, fill="#6B2412"))
    else:
        step_colors = ["#E2A326", "#C96D28", "#9B2A12"]
        contents_g.append(draw.Ellipse(cx, cy + 6, r * 0.6, r * 0.4, fill="#8A2B12", opacity=0.82))
        for idx in range(18):
            ang = (idx / 18.0) * math.tau
            dist = 16 + (idx % 4) * 19
            px = cx + math.cos(ang) * dist * 1.12
            py = cy + math.sin(ang) * dist * 0.7
            if idx % 3 == 0:
                contents_g.append(
                    draw.Ellipse(px, py, 8, 6, fill="#E2A326", stroke="#9C6B10", stroke_width=1)
                )
            elif idx % 3 == 1:
                contents_g.append(draw.Rectangle(px - 10, py - 7, 20, 15, rx=5, fill="#C96D28"))
            else:
                contents_g.append(draw.Rectangle(px - 9, py - 4, 18, 8, rx=3, fill="#F1EBD9"))
        for idx in range(7):
            hotspot_g.append(
                draw.Ellipse(
                    hx - 18 + (idx % 4) * 12,
                    hy - 2 + (idx // 4) * 9,
                    7,
                    5,
                    fill="#E2A326",
                )
            )

    d.append(contents_g)

    # Spatula / chopsticks utensil layer
    spatula_g = draw.Group(id="layer_spatula")
    spatula_g.append(
        draw.Line(
            cx + 96,
            cy - 94,
            cx + 20,
            cy - 12,
            stroke="#C9B79C",
            stroke_width=6,
            stroke_linecap="round",
        )
    )
    blade = draw.Path(fill="#DFD3C3", stroke="#5A473D", stroke_width=1.5)
    blade.M(cx + 25, cy - 18).L(cx - 4, cy + 6).L(cx + 14, cy + 20).L(cx + 36, cy - 6).Z()
    spatula_g.append(blade)
    d.append(spatula_g)
    d.append(hotspot_g)

    raw_svg = step_dir / f".raw_step_{step.step_index:02d}.svg"
    final_svg = step_dir / f"step_{step.step_index:02d}.svg"
    step_dir.mkdir(parents=True, exist_ok=True)
    d.save_svg(str(raw_svg))
    sanitize_svg_file(raw_svg, final_svg)
    raw_svg.unlink(missing_ok=True)

    dx_pour = round(cx - hx, 1)
    dy_pour = round((cy - 22) - hy, 1)

    scene_plan = StepScenePlan(
        stepIndex=step.step_index,
        sceneOverview=(
            f"第 {step.step_index:02d} 步《{step.title}》灶台矢量分镜："
            "点击右上备料碗入主容器并翻拌。"
        ),
        staticBackdropNotes="640x460 墨黑灶台 (#1B1412) 配火力径向暖光",
        layers=[
            PlannedLayerSpec(
                layerId="layer_flame",
                role="ambient",
                visualElements="灶火或案板环境微光层",
                primaryColors=["#E2A326", "#C63A1C"],
                restCenter=(cx, cy + r * 0.65),
            ),
            PlannedLayerSpec(
                layerId="layer_vessel",
                role="vessel",
                visualElements="中心铁锅或备料青花白瓷碗",
                primaryColors=["#2A1D17", "#FFF8EA"],
                restCenter=(cx, cy),
            ),
            PlannedLayerSpec(
                layerId="layer_wok_contents",
                role="animated_prop",
                visualElements=f"锅内/碗内主食材群组（{step.title}）",
                primaryColors=step_colors,
                restCenter=(cx, cy),
            ),
            PlannedLayerSpec(
                layerId="layer_spatula",
                role="animated_prop",
                visualElements="翻炒铁铲/调料筷",
                primaryColors=["#DFD3C3", "#C9B79C"],
                restCenter=(cx + 45, cy - 40),
            ),
            PlannedLayerSpec(
                layerId="layer_hotspot_bowl",
                role="hotspot_target",
                visualElements="右上待点击投料小碗",
                primaryColors=["#FFF8EA", step_colors[0]],
                restCenter=(hx, hy),
            ),
        ],
        hotspot=StepHotspot(
            targetLayerId="layer_hotspot_bowl",
            label=step.interaction_intent,
            anchor=HotspotAnchor(x=hx, y=hy, radius=46.0),
            highlightColor="#E2A326",
        ),
        ambientLayers=ambient_loops,
        motionBeats=[
            PlannedMotionBeat(
                layerId="layer_hotspot_bowl",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(
                        at=0.36, x=dx_pour, y=dy_pour, rotate=-35.0, scale=0.95, opacity=1.0
                    ),
                    LayerKeyframe(
                        at=0.6, x=dx_pour, y=dy_pour + 10.0, rotate=-45.0, scale=0.86, opacity=0.0
                    ),
                ],
            ),
            PlannedMotionBeat(
                layerId="layer_wok_contents",
                ease="easeOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=-10.0, rotate=0.0, scale=0.84, opacity=0.55),
                    LayerKeyframe(at=0.36, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=0.72, x=-14.0, y=-10.0, rotate=9.0, scale=1.04, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                ],
            ),
            PlannedMotionBeat(
                layerId="layer_spatula",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=22.0, y=-18.0, rotate=0.0, scale=1.0, opacity=0.85),
                    LayerKeyframe(at=0.45, x=-24.0, y=14.0, rotate=-20.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=0.8, x=14.0, y=-8.0, rotate=12.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=0.95),
                ],
            ),
        ],
        defaultDurationSec=3.6,
    )

    timeline = scene_plan.to_step_timeline()
    tmp_timeline = step_dir / f".timeline_{step.step_index:02d}.json"
    tmp_timeline.write_text(timeline.model_dump_json(by_alias=True, indent=2), encoding="utf-8")
    validated_timeline = validate_step_artifacts(
        final_svg,
        tmp_timeline,
        expected_step_index=step.step_index,
    )
    tmp_timeline.unlink(missing_ok=True)

    preset_code = (
        f"# 预置标杆《宫保鸡丁》 Step {step.step_index:02d}: [{step.action_badge}] {step.title}\n"
        "import drawsvg as draw\n\n"
        "d = draw.Drawing(640, 460, origin=(0, 0))\n"
        "# Layers: layer_flame, layer_vessel, layer_wok_contents, "
        "layer_spatula, layer_hotspot_bowl\n"
        f"d.save_svg('step_{step.step_index:02d}.svg')\n"
    )

    return StepAssetBundle(
        stepIndex=step.step_index,
        svgUrl=f"/static/presets/{PRESET_GONGBAO_ID}/step_{step.step_index:02d}.svg",
        timeline=validated_timeline,
        scenePlan=scene_plan,
        pythonCode=preset_code,
        executionMs=45,
        retryCount=0,
        isFallback=False,
    )


async def seed_builtin_presets(
    presets_dir: Path | None = None,
    db_path: Path | None = None,
) -> Path:
    """Ensure the 7-step Gongbao Chicken preset bundle exists on disk and in SQLite."""
    target_presets_dir = presets_dir or settings.presets_dir
    target_db_path = db_path or settings.sqlite_db_path
    bundle_dir = target_presets_dir / PRESET_GONGBAO_ID
    manifest_path = bundle_dir / "manifest.json"

    all_svgs_exist = all((bundle_dir / f"step_{idx:02d}.svg").exists() for idx in range(1, 8))
    if manifest_path.exists() and all_svgs_exist:
        manifest = RecipeManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        await upsert_recipe_index(target_db_path, manifest, manifest_path)
        return manifest_path

    outline = _build_gongbao_outline()
    visual_spec = _build_gongbao_visual_spec()
    step_assets: dict[int, StepAssetBundle] = {}
    for step in outline.steps:
        step_assets[step.step_index] = _render_preset_step(bundle_dir, step, visual_spec)

    manifest = RecipeManifest(
        recipeId=PRESET_GONGBAO_ID,
        sourcePrompt="还原传统川菜宫保鸡丁的七步小荔枝口做法",
        status="completed",
        isPreset=True,
        createdAt=datetime(2026, 12, 23, 0, 0, 0, tzinfo=UTC),
        outline=outline,
        visualSpec=visual_spec,
        stepAssets=step_assets,
    )
    bundle_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        manifest.model_dump_json(by_alias=True, indent=2),
        encoding="utf-8",
    )
    await upsert_recipe_index(target_db_path, manifest, manifest_path)
    return manifest_path
