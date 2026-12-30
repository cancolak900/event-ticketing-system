import { useMemo } from "react";

/** The fine line pattern printed on tickets against copying. Every seed gives its own rosette. */
export function Guilloche({ seed, className = "" }: { seed: string; className?: string }) {
  const lines = useMemo(() => {
    const hash = [...seed].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
    const petals = 7 + (hash % 6);
    const depth = 0.24 + ((hash >> 4) % 10) / 60;
    return Array.from({ length: 12 }, (_, ring) => {
      const points = [];
      for (let step = 0; step <= 360; step += 1.5) {
        const t = (step * Math.PI) / 180;
        const r = 100 * (1 - depth + depth * Math.cos(petals * t + ring * 0.52)) * (0.98 - (ring % 4) * 0.13);
        points.push(`${(100 + r * Math.cos(t)).toFixed(1)} ${(100 + r * Math.sin(t)).toFixed(1)}`);
      }
      return "M" + points.join("L") + "Z";
    });
  }, [seed]);
  return (
    <svg viewBox="0 0 200 200" aria-hidden className={`pointer-events-none absolute ${className}`} fill="none"
      stroke="currentColor" strokeWidth={0.45}>
      {lines.map((d) => <path key={d.slice(0, 40)} d={d} />)}
    </svg>
  );
}
