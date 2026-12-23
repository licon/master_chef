"""Validator for sandbox artifacts (`scene.svg` and `timeline.json`)."""

import xml.etree.ElementTree as ET
from pathlib import Path

from app.schemas.timeline import StepTimeline

EXPECTED_VIEWBOX = "0 0 640 460"


class ArtifactValidationError(ValueError):
    """Raised when generated SVG or Timeline JSON violates contract invariants."""


def extract_svg_ids_and_validate(svg_path: Path) -> set[str]:
    """Verify SVG XML structure, 640x460 viewBox, script-free safety, and return all element IDs."""
    if not svg_path.exists():
        raise ArtifactValidationError("Expected output file 'scene.svg' was not created")

    try:
        tree = ET.parse(svg_path)
    except ET.ParseError as exc:
        raise ArtifactValidationError(f"Malformed SVG XML: {exc}") from exc

    root = tree.getroot()
    view_box = root.attrib.get("viewBox", "").strip()
    if view_box != EXPECTED_VIEWBOX:
        raise ArtifactValidationError(
            f"SVG root viewBox must be '{EXPECTED_VIEWBOX}', got '{view_box}'"
        )

    element_ids: set[str] = set()
    for elem in root.iter():
        local_tag = elem.tag.split("}")[-1].lower()
        if local_tag in {"script", "foreignobject", "iframe"}:
            raise ArtifactValidationError(f"Forbidden SVG tag '<{local_tag}>' detected")
        for attr_name in elem.attrib:
            if attr_name.lower().startswith("on"):
                raise ArtifactValidationError(f"Forbidden inline event attribute '{attr_name}'")
        elem_id = elem.attrib.get("id")
        if elem_id:
            element_ids.add(elem_id)

    return element_ids


def validate_step_artifacts(svg_path: Path, timeline_path: Path) -> StepTimeline:
    """Cross-validate `scene.svg` layer IDs against `timeline.json` tracks and hotspot."""
    svg_ids = extract_svg_ids_and_validate(svg_path)
    if not timeline_path.exists():
        raise ArtifactValidationError("Expected output file 'timeline.json' was not created")

    timeline = StepTimeline.model_validate_json(timeline_path.read_text(encoding="utf-8"))

    target_id = timeline.hotspot.target_layer_id
    if target_id not in svg_ids:
        raise ArtifactValidationError(
            f"Hotspot targetLayerId '{target_id}' does not exist in scene.svg IDs"
        )

    for track in timeline.tracks:
        if track.layer_id not in svg_ids:
            raise ArtifactValidationError(
                f"Animation track layerId '{track.layer_id}' does not exist in scene.svg IDs"
            )

    for ambient in timeline.ambient_layers:
        if ambient.layer_id not in svg_ids:
            raise ArtifactValidationError(
                f"Ambient loop layerId '{ambient.layer_id}' does not exist in scene.svg IDs"
            )

    return timeline
