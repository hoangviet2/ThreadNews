/** Story map key: one color and one shape per kind of node (DESIGN.md §5 GraphView). Shared by the map page and the mini map. */
export type NodeKind = "story" | "event" | "claim" | "person" | "org" | "place" | "thing";

export const KINDS: Record<NodeKind, { color: string; shape: string; label: string; one: string }> = {
  story: { color: "#4285F4", shape: "diamond", label: "The story", one: "the story" },
  event: { color: "#FBBC04", shape: "ellipse", label: "Events", one: "event" },
  claim: { color: "#34A853", shape: "round-rectangle", label: "Facts", one: "fact" },
  person: { color: "#EA4335", shape: "hexagon", label: "People", one: "person" },
  org: { color: "#A142F4", shape: "pentagon", label: "Organizations", one: "organization" },
  place: { color: "#24C1E0", shape: "triangle", label: "Places", one: "place" },
  thing: { color: "#F538A0", shape: "rhomboid", label: "Other things", one: "other thing" },
};
export const REPLACED = "#9AA0A6";
export const isEntity = (k: NodeKind) => k === "person" || k === "org" || k === "place" || k === "thing";

/** Small SVG of a node shape, for the legend and the story page's mini map. */
export function ShapeIcon({ kind, size = 14, color, dashed = false, ring = false }: { kind: NodeKind; size?: number; color?: string; dashed?: boolean; ring?: boolean }) {
  const fill = color ?? KINDS[kind].color;
  const stroke = dashed ? { stroke: "#5F6368", strokeWidth: 1.5, strokeDasharray: "2 1.5" } : ring ? { stroke: "var(--tn-fg)", strokeWidth: 2 } : {};
  const poly = (n: number, rot = -Math.PI / 2) =>
    Array.from({ length: n }, (_, i) => {
      const a = rot + (i / n) * 2 * Math.PI;
      return `${8 + 6.5 * Math.cos(a)},${8 + 6.5 * Math.sin(a)}`;
    }).join(" ");
  const shape = {
    story: <polygon points="8,1 15,8 8,15 1,8" />,
    event: <circle cx="8" cy="8" r="6.5" />,
    claim: <rect x="1.5" y="1.5" width="13" height="13" rx="3.5" />,
    person: <polygon points={poly(6, 0)} />,
    org: <polygon points={poly(5)} />,
    place: <polygon points={poly(3)} />,
    thing: <polygon points="5,2.5 15,2.5 11,13.5 1,13.5" />,
  }[kind];
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden className="shrink-0">
      <g fill={fill} {...stroke}>
        {shape}
      </g>
    </svg>
  );
}
