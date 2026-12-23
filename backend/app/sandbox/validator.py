"""Validator and script-free sanitizer for sandbox artifacts (`scene.svg` and `timeline.json`)."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import ValidationError

from app.schemas.recipe import contains_emoji
from app.schemas.timeline import StepTimeline

EXPECTED_VIEWBOX = "0 0 640 460"
EXPECTED_VIEWBOX_NUMS = (0.0, 0.0, 640.0, 460.0)

FORBIDDEN_SVG_TAGS: frozenset[str] = frozenset(
    {
        "script",
        "foreignobject",
        "iframe",
        "object",
        "embed",
        "image",
        "audio",
        "video",
    }
)

_UNSAFE_STYLE_RE = re.compile(
    r"(javascript\s*:|expression\s*\(|@import|url\s*\(\s*['\"]?\s*(?!#))",
    flags=re.IGNORECASE,
)


class ArtifactValidationError(ValueError):
    """Raised when generated SVG or Timeline JSON violates contract invariants."""


def _parse_and_validate_svg_tree(svg_path: Path) -> tuple[ET.ElementTree, set[str]]:
    """Parse SVG XML safely, enforce 640x460 viewBox, block XSS/bitmaps/emojis, return IDs."""
    if not svg_path.exists():
        raise ArtifactValidationError("Expected output file 'scene.svg' was not created")

    raw_svg = svg_path.read_text(encoding="utf-8", errors="replace")
    upper_header = raw_svg[:2048].upper()
    if "<!DOCTYPE" in upper_header or "<!ENTITY" in upper_header:
        raise ArtifactValidationError(
            "XML DOCTYPE and ENTITY declarations are forbidden in scene.svg"
        )

    try:
        root = ET.fromstring(raw_svg)
    except ET.ParseError as exc:
        raise ArtifactValidationError(f"Malformed SVG XML: {exc}") from exc

    root_local = root.tag.split("}")[-1].lower()
    if root_local != "svg":
        raise ArtifactValidationError(f"Root XML tag must be '<svg>', got '<{root_local}>'")

    view_box_raw = root.attrib.get("viewBox", "").strip()
    parts = view_box_raw.replace(",", " ").split()
    valid_vb = False
    if len(parts) == 4:
        try:
            nums = tuple(float(p) for p in parts)
            valid_vb = all(
                abs(a - b) < 1e-4 for a, b in zip(nums, EXPECTED_VIEWBOX_NUMS, strict=True)
            )
        except ValueError:
            valid_vb = False

    if not valid_vb:
        raise ArtifactValidationError(
            f"SVG root viewBox must be '{EXPECTED_VIEWBOX}', got '{view_box_raw}'"
        )
    root.set("viewBox", EXPECTED_VIEWBOX)

    element_ids: set[str] = set()
    for elem in root.iter():
        local_tag = elem.tag.split("}")[-1].lower()
        if local_tag in FORBIDDEN_SVG_TAGS:
            raise ArtifactValidationError(
                f"Forbidden SVG tag '<{local_tag}>' detected "
                "(no scripts, bitmaps, or foreign objects)"
            )

        for attr_name, attr_val in list(elem.attrib.items()):
            local_attr = attr_name.split("}")[-1].lower()
            if local_attr.startswith("on"):
                raise ArtifactValidationError(
                    f"Forbidden inline event attribute '{attr_name}' detected"
                )
            if local_attr in {"href", "src"}:
                trimmed = attr_val.strip()
                if trimmed and not trimmed.startswith("#"):
                    raise ArtifactValidationError(
                        f"External or non-fragment reference '{attr_name}=\"{trimmed}\"' "
                        "is forbidden; only internal '#id' references are permitted"
                    )
            if local_attr == "style" and _UNSAFE_STYLE_RE.search(attr_val):
                raise ArtifactValidationError(
                    f"Unsafe CSS expression or external URL in style attribute: '{attr_val}'"
                )

        if elem.text and contains_emoji(elem.text):
            raise ArtifactValidationError(
                f"Emoji characters are forbidden inside SVG elements (found in <{local_tag}>)"
            )
        if elem.tail and contains_emoji(elem.tail):
            raise ArtifactValidationError(
                f"Emoji characters are forbidden inside SVG text content (found near <{local_tag}>)"
            )

        elem_id = elem.attrib.get("id")
        if elem_id:
            element_ids.add(elem_id)

    return ET.ElementTree(root), element_ids


def extract_svg_ids_and_validate(svg_path: Path) -> set[str]:
    """Verify SVG XML structure, 640x460 viewBox, script-free safety, and return all element IDs."""
    _, element_ids = _parse_and_validate_svg_tree(svg_path)
    return element_ids


def sanitize_svg_file(source_path: Path, target_path: Path) -> None:
    """Validate `source_path` and write a clean, normalized, script-free SVG to `target_path`."""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    tree, _ = _parse_and_validate_svg_tree(source_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target_path, encoding="utf-8", xml_declaration=True)


def validate_step_artifacts(
    svg_path: Path,
    timeline_path: Path,
    *,
    expected_step_index: int | None = None,
    required_layer_ids: set[str] | None = None,
) -> StepTimeline:
    """Cross-validate `scene.svg` layer IDs against `timeline.json` tracks and hotspot."""
    svg_ids = extract_svg_ids_and_validate(svg_path)
    available_layers = sorted(eid for eid in svg_ids if eid.startswith("layer_"))

    if not timeline_path.exists():
        raise ArtifactValidationError("Expected output file 'timeline.json' was not created")

    try:
        timeline = StepTimeline.model_validate_json(timeline_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise ArtifactValidationError(f"Invalid timeline.json schema: {exc}") from exc

    if expected_step_index is not None and timeline.step_index != expected_step_index:
        raise ArtifactValidationError(
            f"timeline.json stepIndex must be {expected_step_index}, got {timeline.step_index}"
        )

    if contains_emoji(timeline.hotspot.label):
        raise ArtifactValidationError(
            f"Emoji characters are forbidden in hotspot.label: '{timeline.hotspot.label}'"
        )

    target_id = timeline.hotspot.target_layer_id
    if target_id not in svg_ids:
        raise ArtifactValidationError(
            f"Hotspot targetLayerId '{target_id}' does not exist in scene.svg IDs. "
            f"Available layer_* IDs: {available_layers}"
        )

    for track in timeline.tracks:
        if track.layer_id not in svg_ids:
            raise ArtifactValidationError(
                f"Animation track layerId '{track.layer_id}' does not exist in scene.svg IDs. "
                f"Available layer_* IDs: {available_layers}"
            )
        prev_at = -1.0
        for kf in track.keyframes:
            if kf.at < prev_at:
                raise ArtifactValidationError(
                    f"Keyframes in track '{track.layer_id}' must be ordered by non-decreasing 'at' "
                    f"(found {kf.at} after {prev_at})"
                )
            prev_at = kf.at

    for ambient in timeline.ambient_layers:
        if ambient.layer_id not in svg_ids:
            raise ArtifactValidationError(
                f"Ambient loop layerId '{ambient.layer_id}' does not exist in scene.svg IDs. "
                f"Available layer_* IDs: {available_layers}"
            )

    if required_layer_ids:
        missing_required = sorted(lid for lid in required_layer_ids if lid not in svg_ids)
        if missing_required:
            raise ArtifactValidationError(
                f"Required planned layer IDs {missing_required} are missing from scene.svg. "
                f"Available layer_* IDs: {available_layers}"
            )

    return timeline
