import type { KeyboardEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import type { StepHotspot, StepInteractionPhase } from "../../types/timeline";

export interface HotspotOverlayProps {
  hotspot: StepHotspot;
  phase: StepInteractionPhase;
  reducedMotion: boolean;
  isHovered: boolean;
  onHoverChange: (hovered: boolean) => void;
  onTrigger: () => void;
}

/**
 * Single-point chili-gold (`#E2A326`) concentric breathing ring rendered inside the 640x460 SVG viewport.
 * Smoothly fades out in 180ms when playback begins.
 */
export function HotspotOverlay({
  hotspot,
  phase,
  reducedMotion,
  isHovered,
  onHoverChange,
  onTrigger,
}: HotspotOverlayProps) {
  const { x, y, radius } = hotspot.anchor;
  const hitRadius = Math.max(radius, 36);
  const ringColor = hotspot.highlightColor || "#E2A326";

  const handleKeyDown = (event: KeyboardEvent<SVGGElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      event.stopPropagation();
      onTrigger();
    }
  };

  return (
    <AnimatePresence>
      {phase === "awaiting_action" ? (
        <motion.g
          key="hotspot-ring"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18, ease: "easeOut" }}
          role="button"
          tabIndex={0}
          aria-label={hotspot.label}
          onClick={onTrigger}
          onKeyDown={handleKeyDown}
          onMouseEnter={() => onHoverChange(true)}
          onMouseLeave={() => onHoverChange(false)}
          className="cursor-pointer outline-none"
        >
          {/* Outer expanding pulse wave */}
          {!reducedMotion ? (
            <motion.circle
              cx={x}
              cy={y}
              r={hitRadius}
              fill="none"
              stroke={ringColor}
              strokeWidth={2}
              style={{ transformBox: "fill-box", transformOrigin: "center" }}
              animate={{
                scale: [1, 1.34],
                opacity: [0.7, 0],
              }}
              transition={{
                duration: 1.7,
                repeat: Infinity,
                ease: "easeOut",
              }}
            />
          ) : null}

          {/* Inner breathing halo */}
          <motion.circle
            cx={x}
            cy={y}
            r={hitRadius}
            fill={isHovered ? "rgba(226, 163, 38, 0.24)" : "rgba(226, 163, 38, 0.13)"}
            stroke={ringColor}
            strokeWidth={isHovered ? 3 : 2.4}
            strokeDasharray={reducedMotion ? "6 4" : undefined}
            style={{ transformBox: "fill-box", transformOrigin: "center" }}
            animate={
              reducedMotion
                ? { scale: isHovered ? 1.05 : 1, opacity: 1 }
                : {
                    scale: isHovered ? 1.06 : [0.96, 1.05, 0.96],
                    opacity: [0.82, 1, 0.82],
                  }
            }
            transition={
              reducedMotion
                ? { duration: 0.15 }
                : { duration: 1.5, repeat: Infinity, ease: "easeInOut" }
            }
          />

          {/* Center tactile target dot */}
          <circle
            cx={x}
            cy={y}
            r={5.5}
            fill={ringColor}
            stroke="#FFF8EA"
            strokeWidth={1.6}
          />

          {/* Enlarged transparent touch target (>= 72px in 640x460 space -> >= 44px on mobile) */}
          <circle cx={x} cy={y} r={Math.max(hitRadius + 8, 40)} fill="transparent" />
        </motion.g>
      ) : null}
    </AnimatePresence>
  );
}
