import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

import { parseRecipeIdFromPathname } from "../src/hooks/useRecipeRouter";
import { normalizeManifestStepAssets } from "../src/services/api";
import {
  CLIENT_ID_HEADER,
  CLIENT_ID_STORAGE_KEY,
  generateUuidV4,
  getClientHeaders,
  getOrCreateClientId,
  isValidClientId,
  resetMemoryClientIdForTest,
} from "../src/services/clientSession";
import { parseSseFrame } from "../src/services/sseClient";
import {
  INITIAL_STUDIO_STATE,
  formatExactTokenNumber,
  formatMetricsTooltip,
  formatTaskElapsedMs,
  formatTokenCount,
  getStreamErrorTitle,
  studioReducer,
} from "../src/store/studioStore";
import type { RecipeManifest } from "../src/types/recipe";
import { SvgSecurityError, parseAndSanitizeSvgScene } from "../src/utils/svgSceneParser";
import { sampleTrackAtProgress } from "../src/utils/timelineInterpolator";

/**
 * Minimal self-contained XML Element/Document adapter for Node `node:test` verification
 * of `parseAndSanitizeSvgScene` without requiring external `jsdom` dependencies.
 */
interface MiniAttr {
  name: string;
  localName: string;
  value: string;
}

class MiniXmlElement {
  tagName: string;
  localName: string;
  attributes: MiniAttr[] = [];
  children: MiniXmlElement[] = [];
  textContent = "";

  constructor(tagName: string) {
    this.tagName = tagName;
    this.localName = tagName.split(":").pop() ?? tagName;
  }

  getAttribute(name: string): string | null {
    const found = this.attributes.find((a) => a.name === name || a.localName === name);
    return found ? found.value : null;
  }

  querySelector(selector: string): MiniXmlElement | null {
    const target = selector.toLowerCase();
    if (this.localName.toLowerCase() === target) return this;
    for (const child of this.children) {
      const hit = child.querySelector(target);
      if (hit) return hit;
    }
    return null;
  }
}

function createNodeXmlDomParser(): {
  parseFromString(str: string, type: DOMParserSupportedType): Document;
} {
  return {
    parseFromString(xmlInput: string): Document {
      const cleaned = xmlInput
        .replace(/<\?xml[\s\S]*?\?>/gi, "")
        .replace(/<!--[\s\S]*?-->/g, "")
        .trim();

      const rootHolder = new MiniXmlElement("__doc__");
      const stack: MiniXmlElement[] = [rootHolder];
      const tokenRe = /<\/?([A-Za-z_][\w:.-]*)([^>]*?)(\/?)>|([^<]+)/g;
      let match: RegExpExecArray | null;
      let malformed = false;

      while ((match = tokenRe.exec(cleaned)) !== null) {
        const [rawToken, tagName, attrChunk, selfClosingSlash, textNode] = match;
        if (textNode !== undefined) {
          if (textNode.trim()) {
            stack[stack.length - 1].textContent += textNode;
          }
          continue;
        }
        if (rawToken.startsWith("</")) {
          if (stack.length <= 1 || stack[stack.length - 1].tagName !== tagName) {
            malformed = true;
            break;
          }
          stack.pop();
          continue;
        }

        const elem = new MiniXmlElement(tagName);
        const attrRe = /([A-Za-z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
        let attrMatch: RegExpExecArray | null;
        while ((attrMatch = attrRe.exec(attrChunk)) !== null) {
          const name = attrMatch[1];
          const value = attrMatch[2] ?? attrMatch[3] ?? "";
          elem.attributes.push({
            name,
            localName: name.split(":").pop() ?? name,
            value,
          });
        }

        stack[stack.length - 1].children.push(elem);
        if (!selfClosingSlash) {
          stack.push(elem);
        }
      }

      if (malformed || stack.length !== 1 || rootHolder.children.length !== 1) {
        const errElem = new MiniXmlElement("parsererror");
        errElem.textContent = "Malformed XML structure";
        return {
          documentElement: errElem,
          querySelector: (sel: string) => (sel === "parsererror" ? errElem : null),
        } as unknown as Document;
      }

      const rootElem = rootHolder.children[0];
      return {
        documentElement: rootElem,
        querySelector: (sel: string) => rootElem.querySelector(sel),
      } as unknown as Document;
    },
  };
}

const PRESET_DIR = fs.existsSync(
  path.resolve(process.cwd(), "backend/data/presets/rcp_preset_gongbaojiding"),
)
  ? path.resolve(process.cwd(), "backend/data/presets/rcp_preset_gongbaojiding")
  : path.resolve(process.cwd(), "../backend/data/presets/rcp_preset_gongbaojiding");

test("parseRecipeIdFromPathname extracts valid /recipes/:id permalinks", () => {
  assert.equal(
    parseRecipeIdFromPathname("/recipes/rcp_preset_gongbaojiding"),
    "rcp_preset_gongbaojiding",
  );
  assert.equal(
    parseRecipeIdFromPathname("/recipes/rcp_20261223_a1b2c3d4/"),
    "rcp_20261223_a1b2c3d4",
  );
  assert.equal(parseRecipeIdFromPathname("/"), null);
  assert.equal(parseRecipeIdFromPathname("/recipes/bad/nested"), null);
});

test("parseSseFrame handles standard SSE envelopes and ignores heartbeat ping comments", () => {
  assert.equal(parseSseFrame(": ping - 2026-12-23T12:00:00Z"), null);

  const frame = [
    "event: session_created",
    'data: {"event":"session_created","recipeId":"rcp_test_01","timestamp":"2026-12-23T12:00:00Z","payload":{"recipeId":"rcp_test_01"}}',
  ].join("\n");

  const parsed = parseSseFrame(frame);
  assert.ok(parsed);
  assert.equal(parsed.event, "session_created");
  assert.equal(parsed.recipeId, "rcp_test_01");
});

test("sampleTrackAtProgress interpolates multi-keyframe tracks and holds terminal states", () => {
  const track = {
    layerId: "layer_hotspot_bowl",
    ease: "linear" as const,
    keyframes: [
      { at: 0.0, x: 0, y: 0, rotate: 0, scale: 1, opacity: 1 },
      { at: 0.4, x: -160, y: 120, rotate: -40, scale: 0.9, opacity: 1 },
      { at: 0.6, x: -160, y: 130, rotate: -50, scale: 0.8, opacity: 0 },
    ],
  };

  const start = sampleTrackAtProgress(track, 0);
  assert.equal(start.x, 0);
  assert.equal(start.opacity, 1);

  const mid = sampleTrackAtProgress(track, 0.2);
  assert.ok(Math.abs(mid.x - -80) < 1e-6);
  assert.ok(Math.abs(mid.y - 60) < 1e-6);
  assert.ok(Math.abs(mid.rotate - -20) < 1e-6);

  // Beyond last keyframe `at = 0.6`, values must hold terminal keyframe cleanly
  const held = sampleTrackAtProgress(track, 0.95);
  assert.equal(held.x, -160);
  assert.equal(held.y, 130);
  assert.equal(held.opacity, 0);
});

test("parseAndSanitizeSvgScene parses all 7 Kung Pao Chicken preset SVGs, scopes <defs>, and blocks XSS", () => {
  const parser = createNodeXmlDomParser();
  const manifestRaw = fs.readFileSync(path.join(PRESET_DIR, "manifest.json"), "utf-8");
  const manifest = normalizeManifestStepAssets(JSON.parse(manifestRaw) as RecipeManifest);

  assert.equal(manifest.outline.steps.length, 7);

  for (let stepIdx = 1; stepIdx <= 7; stepIdx += 1) {
    const svgFile = path.join(PRESET_DIR, `step_0${stepIdx}.svg`);
    const rawSvg = fs.readFileSync(svgFile, "utf-8");
    const scope = `preset_s0${stepIdx}`;
    const parsed = parseAndSanitizeSvgScene(rawSvg, scope, parser);

    assert.equal(parsed.viewBox, "0 0 640 460");

    const bundle = manifest.stepAssets[stepIdx];
    assert.ok(bundle, `Missing step asset bundle for step ${stepIdx}`);

    // Confirm hotspot, tracks, and ambient layers all match extracted `layer_*` IDs
    assert.ok(parsed.layerIds.has(bundle.timeline.hotspot.targetLayerId));
    for (const track of bundle.timeline.tracks) {
      assert.ok(parsed.layerIds.has(track.layerId));
    }
    for (const amb of bundle.timeline.ambientLayers) {
      assert.ok(parsed.layerIds.has(amb.layerId));
    }

    // Confirm `<defs>` gradient ID `d0` is scoped to `preset_s0X_d0` and url(#...) matches
    const defsNode = parsed.children.find((c) => c.tag === "defs");
    assert.ok(defsNode && defsNode.children.length > 0);
    assert.equal(defsNode.children[0].attrs.id, `${scope}_d0`);

    const glowRect = parsed.children.find(
      (c) => c.tag === "rect" && String(c.attrs.fill ?? "").startsWith("url("),
    );
    assert.ok(glowRect);
    assert.equal(glowRect.attrs.fill, `url(#${scope}_d0)`);
  }

  // Verify security blocks against XSS / script / inline event / external href
  assert.throws(
    () =>
      parseAndSanitizeSvgScene(
        '<svg viewBox="0 0 640 460"><script>alert(1)</script></svg>',
        "sec",
        parser,
      ),
    SvgSecurityError,
  );
  assert.throws(
    () =>
      parseAndSanitizeSvgScene(
        '<svg viewBox="0 0 640 460"><g id="layer_a" onclick="alert(1)"/></svg>',
        "sec",
        parser,
      ),
    SvgSecurityError,
  );
  assert.throws(
    () =>
      parseAndSanitizeSvgScene(
        '<svg viewBox="0 0 640 460"><use href="https://evil.example/payload.svg#x"/></svg>',
        "sec",
        parser,
      ),
    SvgSecurityError,
  );
});

test("studioReducer enforces Progressive Play (TTFI) without interrupting active playback", () => {
  let state = studioReducer(INITIAL_STUDIO_STATE, {
    type: "GENERATION_START",
    prompt: "新手零失败番茄炒蛋",
  });
  assert.equal(state.isGenerating, true);

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "session_created",
      recipeId: "rcp_test_ttfi",
      timestamp: "2026-12-23T12:00:00Z",
      payload: { recipeId: "rcp_test_ttfi", prompt: "新手零失败番茄炒蛋" },
    },
  });
  assert.equal(state.stepPhase, "generating");
  assert.equal(state.currentStepIndex, 1);

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "recipe_outline_ready",
      recipeId: "rcp_test_ttfi",
      timestamp: "2026-12-23T12:00:02Z",
      payload: {
        outline: {
          title: "番茄炒蛋",
          subtitle: "滑嫩多汁",
          cuisineTag: "国民家常",
          totalTimeLabel: "约 8 分钟",
          ingredients: [{ id: "ing_01", name: "鸡蛋", amount: "3个", group: "main" }],
          steps: [
            {
              stepIndex: 1,
              actionBadge: "打",
              title: "蛋液打散",
              summary: "加少许盐打匀",
              keyPoints: [],
              chefTip: "",
              heatLevel: "none",
              durationLabel: "1 分钟",
              interactionIntent: "点击蛋抽搅打",
            },
            {
              stepIndex: 2,
              actionBadge: "炒",
              title: "热油滑蛋",
              summary: "大火澎起盛出",
              keyPoints: [],
              chefTip: "",
              heatLevel: "high",
              durationLabel: "30 秒",
              interactionIntent: "点击蛋碗入锅",
            },
          ],
        },
      },
    },
  });
  assert.equal(state.stepPhase, "generating");
  assert.ok(state.stepTraces[1]);
  assert.ok(state.stepTraces[2]);

  const dummyTimeline = {
    stepIndex: 1,
    canvasWidth: 640,
    canvasHeight: 460,
    defaultDurationSec: 3.2,
    ambientLayers: [],
    hotspot: {
      targetLayerId: "layer_bowl",
      label: "点击蛋抽搅打",
      anchor: { x: 320, y: 240, radius: 44 },
      highlightColor: "#E2A326",
    },
    tracks: [
      {
        layerId: "layer_bowl",
        ease: "easeInOut",
        keyframes: [
          { at: 0, x: 0, y: 0, rotate: 0, scale: 1, opacity: 1 },
          { at: 1, x: 10, y: 0, rotate: 5, scale: 1, opacity: 1 },
        ],
      },
    ],
  };

  // Step 1 asset arrives -> MUST unlock Stage immediately to `awaiting_action`!
  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "step_asset_ready",
      recipeId: "rcp_test_ttfi",
      timestamp: "2026-12-23T12:00:08Z",
      payload: {
        stepIndex: 1,
        svgUrl: "/static/recipes/rcp_test_ttfi/step_01.svg",
        timeline: dummyTimeline,
        pythonCode: "import drawsvg as draw",
        executionMs: 360,
        retryCount: 0,
      },
    },
  });
  assert.equal(state.stepPhase, "awaiting_action");

  // User starts playing Step 1 while Step 2 finishes in the background
  state = studioReducer(state, { type: "TRIGGER_HOTSPOT" });
  assert.equal(state.stepPhase, "playing");

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "step_asset_ready",
      recipeId: "rcp_test_ttfi",
      timestamp: "2026-12-23T12:00:11Z",
      payload: {
        stepIndex: 2,
        svgUrl: "/static/recipes/rcp_test_ttfi/step_02.svg",
        timeline: { ...dummyTimeline, stepIndex: 2 },
        pythonCode: "import drawsvg as draw",
        executionMs: 410,
        retryCount: 1,
      },
    },
  });
  // Step 1 active playback MUST NOT be disrupted!
  assert.equal(state.stepPhase, "playing");
  assert.ok(state.activeRecipe?.stepAssets[2]);

  // Step 1 finishes playing -> marked completed
  state = studioReducer(state, { type: "STEP_PLAYBACK_COMPLETED" });
  assert.equal(state.stepPhase, "completed");
  assert.equal(state.completedStepIndices[1], true);
});

test("studioReducer tracks real-time metrics_updated, manifest persistence, resume baseline, and badge formatting", () => {
  assert.equal(formatTaskElapsedMs(420), "0.4s");
  assert.equal(formatTaskElapsedMs(38_420), "38.4s");
  assert.equal(formatTaskElapsedMs(75_200), "1m 15s");

  assert.equal(formatTokenCount(0, false, true), "-- tok");
  assert.equal(formatTokenCount(860, false, false), "860 tok");
  assert.equal(formatTokenCount(14_230, false, false), "14.2k tok");
  assert.equal(formatTokenCount(14_230, true, false), "~14.2k tok");
  assert.equal(formatExactTokenNumber(8920, false), "8,920");
  assert.equal(formatExactTokenNumber(5310, true), "~5,310");

  const tip = formatMetricsTooltip(38_400, {
    elapsedMs: 38_400,
    inputTokens: 8920,
    outputTokens: 5310,
    totalTokens: 14_230,
    llmCalls: 9,
    isEstimated: false,
  });
  assert.ok(tip.includes("38.4s"));
  assert.ok(tip.includes("14,230 tokens"));
  assert.ok(tip.includes("9 次模型调用"));

  let state = studioReducer(INITIAL_STUDIO_STATE, {
    type: "GENERATION_START",
    prompt: "蒜蓉粉丝蒸扇贝",
  });
  assert.ok(state.generationStartedAtMs !== null);
  assert.equal(state.generationMetrics?.totalTokens, 0);

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "session_created",
      recipeId: "rcp_metrics_01",
      timestamp: "2026-12-23T14:00:00Z",
      payload: { recipeId: "rcp_metrics_01", prompt: "蒜蓉粉丝蒸扇贝" },
    },
  });

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "metrics_updated",
      recipeId: "rcp_metrics_01",
      timestamp: "2026-12-23T14:00:04Z",
      payload: {
        metrics: {
          elapsedMs: 4100,
          inputTokens: 1200,
          outputTokens: 650,
          totalTokens: 1850,
          llmCalls: 2,
          isEstimated: false,
        },
      },
    },
  });
  assert.equal(state.generationMetrics?.totalTokens, 1850);
  assert.equal(state.activeRecipe?.metrics?.totalTokens, 1850);

  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "generation_completed",
      recipeId: "rcp_metrics_01",
      timestamp: "2026-12-23T14:00:22Z",
      payload: {
        recipeId: "rcp_metrics_01",
        status: "partial_completed",
        readySteps: 3,
        totalSteps: 4,
        recipeUrl: "/recipes/rcp_metrics_01",
        metrics: {
          elapsedMs: 22_400,
          inputTokens: 6400,
          outputTokens: 4100,
          totalTokens: 10_500,
          llmCalls: 8,
          isEstimated: false,
        },
      },
    },
  });
  assert.equal(state.isGenerating, false);
  assert.equal(state.generationStartedAtMs, null);
  assert.equal(state.generationMetrics?.elapsedMs, 22_400);
  assert.equal(state.generationMetrics?.totalTokens, 10_500);

  // Resume carries forward baseline elapsedMs and tokens
  state = studioReducer(state, { type: "RESUME_START" });
  assert.equal(state.isResuming, true);
  assert.equal(state.generationBaseElapsedMs, 22_400);
  assert.equal(state.generationMetrics?.totalTokens, 10_500);
});

test("clientSession generates valid UUIDv4, persists across browser reopens, and degrades in strict privacy mode", () => {
  resetMemoryClientIdForTest();

  const uuid1 = generateUuidV4();
  const uuid2 = generateUuidV4();
  assert.notEqual(uuid1, uuid2);
  assert.equal(isValidClientId(uuid1), true);
  assert.match(uuid1, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i);

  // Simulated browser localStorage retains the same client UUID across visits
  const store = new Map<string, string>();
  const fakeStorage = {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
  };

  const firstVisitId = getOrCreateClientId(fakeStorage);
  assert.equal(isValidClientId(firstVisitId), true);
  assert.equal(store.get(CLIENT_ID_STORAGE_KEY), firstVisitId);

  const secondVisitId = getOrCreateClientId(fakeStorage);
  assert.equal(secondVisitId, firstVisitId);

  // Malformed value in localStorage is replaced automatically
  store.set(CLIENT_ID_STORAGE_KEY, "bad id!");
  const healedId = getOrCreateClientId(fakeStorage);
  assert.equal(isValidClientId(healedId), true);
  assert.notEqual(healedId, "bad id!");
  assert.equal(store.get(CLIENT_ID_STORAGE_KEY), healedId);

  // Throwing localStorage (e.g. strict private browsing) still returns a valid ID without throwing
  resetMemoryClientIdForTest();
  const throwingStorage = {
    getItem: (): string | null => {
      throw new Error("SecurityError: localStorage disabled");
    },
    setItem: (): void => {
      throw new Error("QuotaExceededError");
    },
  };
  const fallbackId = getOrCreateClientId(throwingStorage);
  assert.equal(isValidClientId(fallbackId), true);

  // getClientHeaders exposes X-Client-Id header
  resetMemoryClientIdForTest();
  const headers = getClientHeaders();
  assert.equal(isValidClientId(headers[CLIENT_ID_HEADER]), true);
});

test("studioReducer marks locally generated recipes as isOwner=true and preserves isOwner=false on shared links", () => {
  let state = studioReducer(INITIAL_STUDIO_STATE, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "session_created",
      recipeId: "rcp_own_01",
      timestamp: "2026-12-24T12:00:00Z",
      payload: { recipeId: "rcp_own_01", prompt: "糖醋排骨" },
    },
  });
  assert.equal(state.activeRecipe?.isOwner, true);

  const sharedManifest: RecipeManifest = {
    recipeId: "rcp_shared_other",
    sourcePrompt: "他人分享的麻婆豆腐",
    status: "partial_completed",
    isPreset: false,
    isOwner: false,
    createdAt: "2026-12-24T12:10:00Z",
    outline: {
      title: "麻婆豆腐",
      subtitle: "麻辣鲜香",
      cuisineTag: "川菜",
      totalTimeLabel: "15 分钟",
      ingredients: [{ id: "ing_01", name: "豆腐", amount: "400g", group: "main" }],
      steps: [
        {
          stepIndex: 1,
          actionBadge: "烧",
          title: "豆瓣烧豆腐",
          summary: "小火烧透",
          keyPoints: [],
          chefTip: "",
          heatLevel: "medium",
          durationLabel: "3 分钟",
          interactionIntent: "点击豆腐下锅",
        },
      ],
    },
    visualSpec: null,
    stepAssets: {},
  };

  state = studioReducer(state, {
    type: "LOAD_MANIFEST_SUCCESS",
    manifest: sharedManifest,
  });
  assert.equal(state.activeRecipe?.isOwner, false);
});

test("studioReducer restores active recipe traces cleanly when HTTP 429 rejects GENERATION_START before session_created", () => {
  const manifestRaw = fs.readFileSync(path.join(PRESET_DIR, "manifest.json"), "utf-8");
  const presetManifest = normalizeManifestStepAssets(JSON.parse(manifestRaw) as RecipeManifest);

  // 1. User is browsing built-in 7-step Kung Pao Chicken preset
  let state = studioReducer(INITIAL_STUDIO_STATE, {
    type: "LOAD_MANIFEST_SUCCESS",
    manifest: presetManifest,
  });
  assert.equal(Object.keys(state.stepTraces).length, 7);
  assert.equal(state.nodeTraces.recipe_planner.status, "completed");

  // 2. User submits a new prompt -> GENERATION_START marks recipe_planner running & awaits session
  state = studioReducer(state, {
    type: "GENERATION_START",
    prompt: "红烧狮子头",
  });
  assert.equal(state.isGenerating, true);
  assert.equal(state.awaitingNewSession, true);
  assert.equal(state.nodeTraces.recipe_planner.status, "running");

  // 3. Backend immediately rejects with HTTP 429 before session_created arrives
  const quotaMessage =
    "今日当前设备生成次数已达上限（3/3），请明日再试；您仍可自由浏览精选示例与历史菜谱。";
  state = studioReducer(state, {
    type: "STREAM_ERROR",
    error: quotaMessage,
  });
  assert.equal(state.isGenerating, false);
  assert.equal(state.awaitingNewSession, false);
  assert.equal(state.streamError, quotaMessage);
  assert.equal(state.streamErrorPhase, "pre_session");
  assert.equal(getStreamErrorTitle(state.streamErrorPhase), "暂无法发起新生成任务");
  // Spinner is NOT stuck in "running", and all 7 preset step traces remain intact!
  assert.equal(state.nodeTraces.recipe_planner.status, "completed");
  assert.equal(Object.keys(state.stepTraces).length, 7);
  assert.equal(state.activeRecipe?.recipeId, presetManifest.recipeId);

  // 4. Mid-stream error AFTER session_created marks running node as failed with phase="stream"
  state = studioReducer(state, {
    type: "GENERATION_START",
    prompt: "清蒸鲈鱼",
  });
  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "session_created",
      recipeId: "rcp_mid_err",
      timestamp: "2026-12-25T09:00:00Z",
      payload: { recipeId: "rcp_mid_err", prompt: "清蒸鲈鱼" },
    },
  });
  state = studioReducer(state, {
    type: "SSE_EVENT_RECEIVED",
    envelope: {
      event: "node_status",
      recipeId: "rcp_mid_err",
      timestamp: "2026-12-25T09:00:01Z",
      payload: { node: "recipe_planner", status: "started" },
    },
  });
  assert.equal(state.nodeTraces.recipe_planner.status, "running");

  state = studioReducer(state, {
    type: "STREAM_ERROR",
    error: "网络连接中断",
  });
  assert.equal(state.isGenerating, false);
  assert.equal(state.streamErrorPhase, "stream");
  assert.equal(getStreamErrorTitle(state.streamErrorPhase), "菜谱生成中断");
  assert.equal(state.nodeTraces.recipe_planner.status, "failed");

  // 5. LOAD_MANIFEST_ERROR sets phase="load_manifest" and maps to "菜谱加载失败"
  state = studioReducer(state, { type: "LOAD_MANIFEST_START" });
  state = studioReducer(state, {
    type: "LOAD_MANIFEST_ERROR",
    error: "加载菜谱「rcp_missing」失败 (HTTP 404)",
  });
  assert.equal(state.isLoadingManifest, false);
  assert.equal(state.streamErrorPhase, "load_manifest");
  assert.equal(getStreamErrorTitle(state.streamErrorPhase), "菜谱加载失败");
});
