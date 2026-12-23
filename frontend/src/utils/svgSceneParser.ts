/**
 * Client-side controlled SVG XML parser, script-free XSS sanitizer, and `<defs>` ID scoper.
 * Defense-in-depth mirror of `backend/app/sandbox/validator.py`.
 */

export class SvgSecurityError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SvgSecurityError";
  }
}

export interface SvgNodeDescriptor {
  key: string;
  tag: string;
  /** Canonical `layer_*` identifier used by StepTimeline tracks, ambientLayers, and hotspot */
  layerId?: string;
  /** React-compatible attributes (camelCase props, scoped internal IDs, parsed style object) */
  attrs: Record<string, unknown>;
  textContent?: string;
  children: SvgNodeDescriptor[];
}

export interface ParsedSvgScene {
  viewBox: string;
  children: SvgNodeDescriptor[];
  layerIds: Set<string>;
}

const FORBIDDEN_SVG_TAGS = new Set([
  "script",
  "foreignobject",
  "iframe",
  "object",
  "embed",
  "image",
  "audio",
  "video",
]);

const UNSAFE_STYLE_PATTERN = /(javascript\s*:|expression\s*\(|@import|url\s*\(\s*['"]?\s*(?!#))/i;

const EXACT_ATTR_MAP: Record<string, string> = {
  class: "className",
  "xlink:href": "xlinkHref",
  "xml:lang": "xmlLang",
  viewbox: "viewBox",
  preserveaspectratio: "preserveAspectRatio",
  gradientunits: "gradientUnits",
  gradienttransform: "gradientTransform",
  patternunits: "patternUnits",
  patterntransform: "patternTransform",
  clippathunits: "clipPathUnits",
  filterunits: "filterUnits",
  primitiveunits: "primitiveUnits",
  maskunits: "maskUnits",
  maskcontentunits: "maskContentUnits",
  spreadmethod: "spreadMethod",
  stddeviation: "stdDeviation",
  basefrequency: "baseFrequency",
  numoctaves: "numOctaves",
  pathlength: "pathLength",
  markerwidth: "markerWidth",
  markerheight: "markerHeight",
  markerunits: "markerUnits",
  refx: "refX",
  refy: "refY",
};

function toReactSvgAttrName(rawName: string): string | null {
  const trimmed = rawName.trim();
  const lower = trimmed.toLowerCase();

  if (lower === "xmlns" || lower.startsWith("xmlns:") || lower === "xml:space") {
    return null;
  }
  if (lower.startsWith("data-") || lower.startsWith("aria-")) {
    return lower;
  }
  if (EXACT_ATTR_MAP[lower]) {
    return EXACT_ATTR_MAP[lower];
  }
  if (trimmed.includes("-")) {
    return trimmed.replace(/-([a-z])/g, (_, ch: string) => ch.toUpperCase());
  }
  return trimmed;
}

function rewriteIdReferences(value: string, idRenameMap: Map<string, string>): string {
  if (idRenameMap.size === 0) return value;

  let rewritten = value.replace(/url\(\s*['"]?#([^)'"\s]+)['"]?\s*\)/g, (full, refId: string) => {
    const mapped = idRenameMap.get(refId);
    return mapped ? `url(#${mapped})` : full;
  });

  if (rewritten.startsWith("#")) {
    const target = rewritten.slice(1).trim();
    const mapped = idRenameMap.get(target);
    if (mapped) {
      rewritten = `#${mapped}`;
    }
  }

  return rewritten;
}

function parseInlineStyle(
  rawStyle: string,
  idRenameMap: Map<string, string>,
): Record<string, string> {
  if (UNSAFE_STYLE_PATTERN.test(rawStyle)) {
    throw new SvgSecurityError(`Unsafe CSS expression detected in SVG style attribute`);
  }

  const styleObj: Record<string, string> = {};
  for (const decl of rawStyle.split(";")) {
    const colonIdx = decl.indexOf(":");
    if (colonIdx <= 0) continue;
    const rawProp = decl.slice(0, colonIdx).trim();
    const rawVal = decl.slice(colonIdx + 1).trim();
    if (!rawProp || !rawVal) continue;
    const camelProp = rawProp.startsWith("--")
      ? rawProp
      : rawProp.replace(/-([a-z])/g, (_, ch: string) => ch.toUpperCase());
    styleObj[camelProp] = rewriteIdReferences(rawVal, idRenameMap);
  }
  return styleObj;
}

function collectAndValidateTree(
  elem: Element,
  scopePrefix: string,
  idRenameMap: Map<string, string>,
  layerIds: Set<string>,
): void {
  const localTag = (elem.localName || elem.tagName.split(":").pop() || "").toLowerCase();
  if (FORBIDDEN_SVG_TAGS.has(localTag)) {
    throw new SvgSecurityError(`Forbidden SVG tag '<${localTag}>' blocked by client sanitizer`);
  }

  for (const attr of Array.from(elem.attributes)) {
    const localAttr = (attr.localName || attr.name.split(":").pop() || "").toLowerCase();
    if (localAttr.startsWith("on")) {
      throw new SvgSecurityError(`Forbidden inline event attribute '${attr.name}' blocked`);
    }
    if (localAttr === "href" || localAttr === "src") {
      const val = attr.value.trim();
      if (val && !val.startsWith("#")) {
        throw new SvgSecurityError(`External SVG reference '${attr.name}="${val}"' blocked`);
      }
    }
    if (localAttr === "style" && UNSAFE_STYLE_PATTERN.test(attr.value)) {
      throw new SvgSecurityError(`Unsafe CSS URL/expression in '${attr.name}' blocked`);
    }
  }

  const origId = elem.getAttribute("id")?.trim();
  if (origId) {
    idRenameMap.set(origId, `${scopePrefix}_${origId}`);
    if (origId.startsWith("layer_")) {
      layerIds.add(origId);
    }
  }

  for (const child of Array.from(elem.children)) {
    collectAndValidateTree(child, scopePrefix, idRenameMap, layerIds);
  }
}

function buildDescriptor(
  elem: Element,
  keyPath: string,
  idRenameMap: Map<string, string>,
): SvgNodeDescriptor {
  const tag = elem.localName || elem.tagName.split(":").pop() || "g";
  const origId = elem.getAttribute("id")?.trim();
  const layerId = origId && origId.startsWith("layer_") ? origId : undefined;

  const attrs: Record<string, unknown> = {};
  for (const attr of Array.from(elem.attributes)) {
    if (attr.name === "id" && origId) {
      attrs.id = idRenameMap.get(origId) ?? origId;
      if (layerId) {
        attrs["data-layer-id"] = layerId;
      }
      continue;
    }

    const reactProp = toReactSvgAttrName(attr.name);
    if (!reactProp) continue;

    if (reactProp === "style") {
      attrs.style = parseInlineStyle(attr.value, idRenameMap);
    } else {
      attrs[reactProp] = rewriteIdReferences(attr.value, idRenameMap);
    }
  }

  const children = Array.from(elem.children).map((child, idx) =>
    buildDescriptor(child, `${keyPath}.${idx}`, idRenameMap),
  );

  let textContent: string | undefined;
  if (children.length === 0 && elem.textContent && elem.textContent.trim()) {
    textContent = elem.textContent;
  }

  return {
    key: layerId ? `${keyPath}:${layerId}` : keyPath,
    tag,
    layerId,
    attrs,
    textContent,
    children,
  };
}

/**
 * Parse and sanitize raw `step_XX.svg` XML into a React & Framer Motion ready AST.
 */
export function parseAndSanitizeSvgScene(
  rawSvg: string,
  scopePrefix: string,
  customDomParser?: { parseFromString(str: string, type: DOMParserSupportedType): Document },
): ParsedSvgScene {
  const headerSlice = rawSvg.slice(0, 2048).toUpperCase();
  if (headerSlice.includes("<!DOCTYPE") || headerSlice.includes("<!ENTITY")) {
    throw new SvgSecurityError("XML DOCTYPE and ENTITY declarations are forbidden in scene.svg");
  }

  const parser = customDomParser ?? new DOMParser();
  const doc = parser.parseFromString(rawSvg, "image/svg+xml");

  const parserError = doc.querySelector("parsererror");
  if (parserError) {
    throw new SvgSecurityError(`Malformed SVG XML: ${parserError.textContent?.slice(0, 180) ?? ""}`);
  }

  const root = doc.documentElement;
  const rootTag = (root?.localName || root?.tagName || "").toLowerCase();
  if (!root || rootTag !== "svg") {
    throw new SvgSecurityError(`Expected '<svg>' root element, got '<${rootTag || "empty"}>'`);
  }

  const rawViewBox = root.getAttribute("viewBox")?.trim() || "0 0 640 460";
  const vbNums = rawViewBox
    .replace(/,/g, " ")
    .split(/\s+/)
    .map(Number);
  if (
    vbNums.length !== 4 ||
    vbNums.some((n) => Number.isNaN(n)) ||
    Math.abs(vbNums[0]) > 1e-3 ||
    Math.abs(vbNums[1]) > 1e-3 ||
    Math.abs(vbNums[2] - 640) > 1e-2 ||
    Math.abs(vbNums[3] - 460) > 1e-2
  ) {
    throw new SvgSecurityError(`Invalid SVG viewBox '${rawViewBox}', expected '0 0 640 460'`);
  }

  const safePrefix = scopePrefix.replace(/[^A-Za-z0-9_-]/g, "_");
  const idRenameMap = new Map<string, string>();
  const layerIds = new Set<string>();

  collectAndValidateTree(root, safePrefix, idRenameMap, layerIds);

  const children = Array.from(root.children).map((child, idx) =>
    buildDescriptor(child, `${safePrefix}.root.${idx}`, idRenameMap),
  );

  return {
    viewBox: "0 0 640 460",
    children,
    layerIds,
  };
}
