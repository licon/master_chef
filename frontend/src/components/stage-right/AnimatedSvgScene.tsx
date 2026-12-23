import { createElement, type KeyboardEvent, type ReactNode } from "react";
import { type MotionStyle, type MotionValue, motion, useTransform } from "framer-motion";
import type {
  AmbientLayerLoop,
  LayerAnimationTrack,
  StepInteractionPhase,
  StepTimeline,
} from "../../types/timeline";
import type { ParsedSvgScene, SvgNodeDescriptor } from "../../utils/svgSceneParser";
import { sampleTrackAtProgress } from "../../utils/timelineInterpolator";

export interface AnimatedSvgSceneProps {
  scene: ParsedSvgScene;
  timeline: StepTimeline;
  phase: StepInteractionPhase;
  progressMv: MotionValue<number>;
  reducedMotion: boolean;
  isHotspotHovered: boolean;
  onHotspotHoverChange: (hovered: boolean) => void;
  onTriggerHotspot: () => void;
}

interface AnimatedLayerGroupProps {
  node: SvgNodeDescriptor;
  track?: LayerAnimationTrack;
  ambient?: AmbientLayerLoop;
  isHotspotTarget: boolean;
  hotspotLabel: string;
  phase: StepInteractionPhase;
  progressMv: MotionValue<number>;
  reducedMotion: boolean;
  isHotspotHovered: boolean;
  onHotspotHoverChange: (hovered: boolean) => void;
  onTriggerHotspot: () => void;
  renderChildren: (children: SvgNodeDescriptor[]) => ReactNode;
}

function AnimatedLayerGroup({
  node,
  track,
  ambient,
  isHotspotTarget,
  hotspotLabel,
  phase,
  progressMv,
  reducedMotion,
  isHotspotHovered,
  onHotspotHoverChange,
  onTriggerHotspot,
  renderChildren,
}: AnimatedLayerGroupProps) {
  const x = useTransform(progressMv, (p) => sampleTrackAtProgress(track, p).x);
  const y = useTransform(progressMv, (p) => sampleTrackAtProgress(track, p).y);
  const rotate = useTransform(progressMv, (p) => sampleTrackAtProgress(track, p).rotate);
  const scale = useTransform(progressMv, (p) => sampleTrackAtProgress(track, p).scale);
  const opacity = useTransform(progressMv, (p) => sampleTrackAtProgress(track, p).opacity);

  const isInteractiveNow = isHotspotTarget && phase === "awaiting_action";
  const shouldRunAmbient = Boolean(ambient) && !reducedMotion && phase !== "paused";

  const baseStyle = (node.attrs.style as MotionStyle | undefined) ?? {};
  const restAttrs: Record<string, unknown> = { ...node.attrs };
  delete restAttrs.style;

  const handleKeyDown = (event: KeyboardEvent<SVGGElement>) => {
    if (!isInteractiveNow) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      event.stopPropagation();
      onTriggerHotspot();
    }
  };

  let innerContent = renderChildren(node.children);

  if (ambient && shouldRunAmbient) {
    const [sMin, sMax] = ambient.scaleRange;
    const [oMin, oMax] = ambient.opacityRange;
    const animateTarget =
      ambient.loopType === "float"
        ? {
            y: [0, -5, 0],
            scale: [sMin, sMax, sMin],
            opacity: [oMin, oMax, oMin],
          }
        : {
            scale: [sMin, sMax, sMin],
            opacity: [oMin, oMax, oMin],
          };

    innerContent = (
      <motion.g
        animate={animateTarget}
        transition={{
          duration: Math.max(ambient.periodSec, 0.3),
          repeat: Infinity,
          ease: "easeInOut",
        }}
      >
        {innerContent}
      </motion.g>
    );
  }

  if (isInteractiveNow) {
    innerContent = (
      <motion.g
        animate={{ scale: isHotspotHovered ? 1.045 : 1 }}
        transition={{ duration: 0.18, ease: "easeOut" }}
        style={{
          filter: isHotspotHovered
            ? "brightness(1.12) drop-shadow(0 0 8px rgba(226, 163, 38, 0.45))"
            : "none",
        }}
      >
        {innerContent}
      </motion.g>
    );
  }

  return (
    <motion.g
      {...(restAttrs as Record<string, never>)}
      role={isInteractiveNow ? "button" : undefined}
      tabIndex={isInteractiveNow ? 0 : undefined}
      aria-label={isInteractiveNow ? hotspotLabel : undefined}
      onClick={isInteractiveNow ? onTriggerHotspot : undefined}
      onKeyDown={isInteractiveNow ? handleKeyDown : undefined}
      onMouseEnter={isInteractiveNow ? () => onHotspotHoverChange(true) : undefined}
      onMouseLeave={isInteractiveNow ? () => onHotspotHoverChange(false) : undefined}
      className={isInteractiveNow ? "cursor-pointer outline-none" : undefined}
      style={{
        ...baseStyle,
        x: track ? x : 0,
        y: track ? y : 0,
        rotate: track ? rotate : 0,
        scale: track ? scale : 1,
        opacity: track ? opacity : 1,
        // NOTE: Do NOT set `transformBox: "fill-box"` here. Framer Motion measures SVG
        // `getBBox()` and writes an absolute user-space `transformOrigin` (e.g. "495px 132px");
        // combined with `fill-box` that origin gets offset by the bbox again, so rotate/scale
        // pivots far away and the layer drifts off-canvas.
      }}
    >
      {innerContent}
    </motion.g>
  );
}

/**
 * Mounts sanitized `ParsedSvgScene` nodes and upgrades `layer_*` groups into Framer Motion tracks.
 */
export function AnimatedSvgScene({
  scene,
  timeline,
  phase,
  progressMv,
  reducedMotion,
  isHotspotHovered,
  onHotspotHoverChange,
  onTriggerHotspot,
}: AnimatedSvgSceneProps) {
  const trackMap = new Map<string, LayerAnimationTrack>();
  for (const track of timeline.tracks) {
    trackMap.set(track.layerId, track);
  }

  const ambientMap = new Map<string, AmbientLayerLoop>();
  for (const amb of timeline.ambientLayers) {
    ambientMap.set(amb.layerId, amb);
  }

  const targetHotspotId = timeline.hotspot.targetLayerId;

  const renderNodes = (nodes: SvgNodeDescriptor[]): ReactNode =>
    nodes.map((node) => {
      if (node.layerId) {
        const track = trackMap.get(node.layerId);
        const ambient = ambientMap.get(node.layerId);
        const isHotspotTarget = node.layerId === targetHotspotId;

        if (track || ambient || isHotspotTarget) {
          return (
            <AnimatedLayerGroup
              key={node.key}
              node={node}
              track={track}
              ambient={ambient}
              isHotspotTarget={isHotspotTarget}
              hotspotLabel={timeline.hotspot.label}
              phase={phase}
              progressMv={progressMv}
              reducedMotion={reducedMotion}
              isHotspotHovered={isHotspotHovered}
              onHotspotHoverChange={onHotspotHoverChange}
              onTriggerHotspot={onTriggerHotspot}
              renderChildren={renderNodes}
            />
          );
        }
      }

      const childElements =
        node.children.length > 0
          ? renderNodes(node.children)
          : node.textContent !== undefined
            ? [node.textContent]
            : [];

      return createElement(
        node.tag,
        { key: node.key, ...node.attrs },
        ...(Array.isArray(childElements) ? childElements : [childElements]),
      );
    });

  return <>{renderNodes(scene.children)}</>;
}
