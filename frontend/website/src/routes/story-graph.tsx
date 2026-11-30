import { storyMap, useStory, type MapNode } from "@threadnews/shared";
import { Button, EmptyState, Skeleton } from "@threadnews/shared/ui";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { ArrowLeft, List, Network, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Link, useParams } from "react-router";
import { glyphUri, KINDS, REPLACED, ShapeIcon, type NodeKind } from "../components/graph-key";
import { Container, usePageTitle } from "../components/site-chrome";

/**
 * Fixed layout (boxes size themselves around their children): one column per event in date order; in it,
 * each place box with its people in rows, then people with no place, then facts. Names tied to no event last.
 */
function columns(nodes: MapNode[]): Record<string, { x: number; y: number }> {
  const [COL, ROW, FACT] = [130, 105, 85];
  const pos: Record<string, { x: number; y: number }> = {};
  const inside = (id: string | undefined) => nodes.filter((n) => n.parent === id);
  let x0 = 0;
  const column = (members: MapNode[]) => {
    let y = 0;
    let width = COL;
    const rows = (items: MapNode[], per: number, h: number) => {
      items.forEach((n, i) => (pos[n.id] = { x: x0 + (i % per) * COL, y: y + Math.floor(i / per) * h }));
      if (!items.length) return;
      y += Math.ceil(items.length / per) * h;
      width = Math.max(width, Math.min(items.length, per) * COL);
    };
    for (const p of members.filter((n) => n.kind === "place")) {
      const people = inside(p.id);
      if (!people.length) {
        rows([p], 1, ROW);
        continue;
      }
      y += 30; // room for the place box's label
      rows(people, 3, ROW);
      y += 30; // and its padding
    }
    rows(members.filter((n) => n.kind !== "place" && n.kind !== "claim"), 3, ROW);
    rows(members.filter((n) => n.kind === "claim"), 2, FACT);
    x0 += width + 130;
  };
  for (const e of nodes.filter((n) => n.kind === "event")) {
    const kids = inside(e.id);
    if (kids.length) {
      column(kids);
    } else {
      pos[e.id] = { x: x0, y: 0 };
      x0 += COL + 40;
    }
  }
  const loose = nodes.filter((n) => !n.parent && n.kind !== "event");
  if (loose.length) column(loose);
  return pos;
}

/** Story map: event boxes hold their places and facts, place boxes hold the people there, lines relate people (DESIGN.md §5 GraphView). */
export default function StoryGraphPage() {
  const { storyId } = useParams();
  const story = useStory(storyId);
  const [asList, setAsList] = useState(false);
  const [selected, setSelected] = useState<MapNode | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const graph = useMemo(() => (story.data ? storyMap(story.data) : null), [story.data]);
  usePageTitle(story.data ? `Story map: ${story.data.story.title}` : "Story map");

  useEffect(() => {
    if (!graph || asList || !box.current) return;
    const css = getComputedStyle(document.documentElement);
    const fg = css.getPropertyValue("--tn-fg").trim() || "#202124";
    const muted = css.getPropertyValue("--tn-muted").trim() || "#5F6368";
    const line = css.getPropertyValue("--tn-border").trim() || "#DADCE0";
    const bg = css.getPropertyValue("--tn-surface-2").trim() || "#F8F9FA";
    const pin = glyphUri("place", KINDS.place.color);
    const short = (t: string, n: number) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);
    const elements: ElementDefinition[] = [
      ...graph.nodes.map((n) => ({
        data: { id: n.id, parent: n.parent, label: short(n.label, n.kind === "event" ? 60 : 32), color: n.status === "superseded" ? REPLACED : KINDS[n.kind].color, shape: KINDS[n.kind].shape, kind: n.kind, status: n.status ?? "" },
      })),
      ...graph.edges.map((e, i) => ({ data: { id: `x${i}`, source: e.s, target: e.t, type: e.type, label: e.label, co: e.type === "RELATED_TO" && !e.label ? 1 : 0 } })),
    ];
    const inst = cytoscape({
      container: box.current,
      elements,
      layout: { name: "preset", positions: columns(graph.nodes), fit: true, padding: 40, animate: false } as cytoscape.LayoutOptions,
      style: [
        { selector: "node", style: { "background-color": "data(color)", shape: "data(shape)" as never, label: "data(label)", color: fg, "font-size": 12, "font-family": "Inter Variable, Inter, sans-serif", "text-valign": "bottom", "text-halign": "center", "text-margin-y": 4, "text-wrap": "wrap", "text-max-width": "120px", "text-background-color": bg, "text-background-opacity": 0.9, "text-background-padding": "2px", "min-zoomed-font-size": 8, width: 20, height: 20 } },
        { selector: 'node[kind = "person"]', style: { shape: "ellipse", width: 30, height: 30, "background-image": glyphUri("person", "#FFFFFF"), "background-width": "62%", "background-height": "62%" } },
        { selector: 'node[kind = "place"]:childless', style: { "background-opacity": 0, "background-image": pin, "background-width": "100%", "background-height": "100%", width: 26, height: 26 } },
        // Boxes: label on top, a tinted fill in the kind's color.
        { selector: ":parent", style: { shape: "round-rectangle", "text-valign": "top", "text-margin-y": -4, "text-max-width": "170px", "font-weight": 600, padding: "18px", "background-opacity": 0.07, "border-width": 1.5, "border-color": "data(color)" } },
        { selector: 'node[kind = "place"]:parent', style: { "border-style": "dashed", "background-opacity": 0.1, "background-image": pin, "background-width": "15px", "background-height": "15px", "background-position-x": "5px", "background-position-y": "5px" } },
        { selector: 'node[status = "superseded"]', style: { "border-width": 2, "border-style": "dashed", "border-color": "#5F6368" } },
        { selector: 'node[status = "disputed"]', style: { "border-width": 3, "border-color": fg } },
        { selector: "edge", style: { width: 1.25, "line-color": line, "curve-style": "bezier", label: "data(label)", color: muted, "font-size": 10, "text-rotation": "autorotate", "text-background-color": bg, "text-background-opacity": 0.9, "text-background-padding": "1px" } },
        // Arcs: people often share a row, and a straight line would run through them and hide its label.
        { selector: 'edge[type = "RELATED_TO"]', style: { width: 2, "line-color": KINDS.person.color, opacity: 0.8, "curve-style": "unbundled-bezier", "control-point-distances": [-45] as never, "control-point-weights": [0.5] as never, color: fg, "font-size": 11 } },
        { selector: "edge[co = 1]", style: { width: 1.25, "line-style": "dotted", opacity: 0.5 } },
        { selector: 'edge[type = "SUPERSEDES"]', style: { "line-style": "dashed", "target-arrow-shape": "triangle", "target-arrow-color": line } },
        { selector: "node:selected", style: { "border-width": 4, "border-color": "#1A73E8" } },
      ],
    });
    inst.on("tap", "node", (ev) => setSelected(graph.nodes.find((n) => n.id === ev.target.id()) ?? null));
    cy.current = inst;
    return () => {
      inst.destroy();
      cy.current = null;
    };
  }, [graph, asList]);

  // Keyboard: arrows move focus between nodes, Enter opens details, Esc closes.
  const [focusIdx, setFocusIdx] = useState(0);
  const onKey = (e: KeyboardEvent) => {
    if (!graph) return;
    if (e.key === "Escape") return setSelected(null);
    const delta = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (delta) {
      e.preventDefault();
      const next = (focusIdx + delta + graph.nodes.length) % graph.nodes.length;
      setFocusIdx(next);
      cy.current?.elements().unselect();
      cy.current?.getElementById(graph.nodes[next]!.id).select();
    } else if (e.key === "Enter") setSelected(graph.nodes[focusIdx] ?? null);
  };

  if (story.isLoading)
    return (
      <Container className="py-8">
        <Skeleton className="h-[520px] rounded-2xl" />
      </Container>
    );
  if (!graph || !story.data)
    return (
      <Container className="py-10">
        <EmptyState icon={Network}>We don't know this story yet.</EmptyState>
      </Container>
    );

  return (
    <Container className="flex flex-col gap-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <Link to={`/story/${story.data.story.id}`} className="inline-flex items-center gap-1 text-sm no-underline">
            <ArrowLeft size={14} aria-hidden /> Back to the story
          </Link>
          <h1 className="m-0 text-2xl font-bold">Story map</h1>
          <p className="m-0 text-sm text-fg-2">{story.data.story.title}</p>
        </div>
        <Button variant="quiet" size="sm" aria-pressed={asList} onClick={() => (setAsList((v) => !v), setSelected(null))}>
          {asList ? <Network size={16} aria-hidden /> : <List size={16} aria-hidden />}
          {asList ? "View as map" : "View as list"}
        </Button>
      </div>
      <Legend kinds={[...new Set(graph.nodes.map((n) => n.kind))]} related={graph.edges.some((e) => e.type === "RELATED_TO")} replaced={graph.nodes.some((n) => n.status === "superseded")} disputed={graph.nodes.some((n) => n.status === "disputed")} />

      <div className="relative">
        {asList ? (
          <GroupedList nodes={graph.nodes} relations={graph.edges.filter((e) => e.type === "RELATED_TO")} />
        ) : (
          <div
            ref={box}
            tabIndex={0}
            role="application"
            aria-label="Story map. Use arrow keys to move between nodes and Enter to open details."
            onKeyDown={onKey}
            className="h-[560px] w-full rounded-2xl border border-line bg-surface-2 max-sm:h-[420px]"
          />
        )}
        {selected && !asList && (
          <aside aria-label="Node details" className="absolute top-3 right-3 flex w-72 max-w-[calc(100%-24px)] flex-col gap-2 rounded-xl border border-line bg-bg p-4 shadow-lg">
            <div className="flex items-start justify-between gap-2">
              <span className="text-xs font-semibold text-muted uppercase">{KINDS[selected.kind].label}</span>
              <button type="button" aria-label="Close details" onClick={() => setSelected(null)} className="-m-1 inline-flex size-8 items-center justify-center rounded-full hover:bg-surface">
                <X size={16} aria-hidden />
              </button>
            </div>
            <p className="m-0 text-sm whitespace-pre-line text-fg">{selected.detail}</p>
          </aside>
        )}
      </div>
    </Container>
  );
}

/** What each color and shape means; only the kinds this story has. */
function Legend({ kinds, related, replaced, disputed }: { kinds: NodeKind[]; related: boolean; replaced: boolean; disputed: boolean }) {
  const order = Object.keys(KINDS) as NodeKind[];
  return (
    <div className="flex flex-col gap-2">
    <ul aria-label="Map key" className="m-0 flex list-none flex-wrap gap-x-5 gap-y-2 p-0 text-[13px] text-fg-2">
      {order
        .filter((k) => kinds.includes(k))
        .map((k) => (
          <li key={k} className="flex items-center gap-1.5">
            <ShapeIcon kind={k} />
            {KINDS[k].label}
          </li>
        ))}
      {replaced && (
        <li className="flex items-center gap-1.5">
          <ShapeIcon kind="claim" color={REPLACED} dashed />
          Fact replaced by a newer report
        </li>
      )}
      {disputed && (
        <li className="flex items-center gap-1.5">
          <ShapeIcon kind="claim" ring />
          Disputed fact
        </li>
      )}
      {related && (
        <li className="flex items-center gap-1.5">
          <svg width="18" height="14" viewBox="0 0 18 14" aria-hidden className="shrink-0">
            <line x1="1" y1="7" x2="17" y2="7" stroke={KINDS.person.color} strokeWidth="2" />
          </svg>
          How people are related
        </li>
      )}
    </ul>
    <p className="m-0 text-[13px] text-muted">Each event box holds its places and facts; each place holds the people there.</p>
    </div>
  );
}

/** The map as nested lists (same grouping): event → place → people, then the relations. */
function GroupedList({ nodes, relations }: { nodes: MapNode[]; relations: { s: string; t: string; label: string }[] }) {
  const name = (id: string) => nodes.find((n) => n.id === id)?.label ?? id;
  const loose = entitiesIn(nodes, undefined);
  return (
    <div className="grid gap-6 sm:grid-cols-3">
      <section className="flex flex-col gap-2 sm:col-span-2">
        <h2 className="m-0 text-sm font-semibold">Events, places and people</h2>
        <ul className="m-0 flex list-none flex-col gap-3 p-0 text-sm">
          {nodes
            .filter((n) => n.kind === "event")
            .map((e) => (
              <li key={e.id}>
                <span className="font-semibold">{e.label}</span>
                <Entities nodes={nodes} parent={e.id} />
                <ul className="m-0 flex list-none flex-col gap-1 pl-5 text-fg-2">
                  {nodes
                    .filter((n) => n.kind === "claim" && n.parent === e.id)
                    .map((c) => (
                      <li key={c.id} className={c.status === "superseded" ? "text-muted line-through" : undefined}>
                        {c.detail}
                      </li>
                    ))}
                </ul>
              </li>
            ))}
          {loose.length > 0 && (
            <li>
              <span className="font-semibold">Not tied to one event</span>
              <ul className="m-0 flex list-none flex-col gap-1 py-1 pl-5">
                {loose.map((n) => (
                  <li key={n.id}>
                    <span className="inline-flex items-center gap-1.5">
                      <ShapeIcon kind={n.kind as NodeKind} size={13} />
                      {n.label}
                    </span>
                    {n.kind === "place" && <Entities nodes={nodes} parent={n.id} />}
                  </li>
                ))}
              </ul>
            </li>
          )}
        </ul>
      </section>
      <section className="flex flex-col gap-2">
        <h2 className="m-0 text-sm font-semibold">How people are related</h2>
        {relations.length ? (
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-sm">
            {relations.map((r) => (
              <li key={`${r.s}|${r.t}`}>
                {name(r.s)} — <span className="text-fg-2">{r.label || "mentioned together"}</span> — {name(r.t)}
              </li>
            ))}
          </ul>
        ) : (
          <p className="m-0 text-sm text-muted">No relations recorded yet.</p>
        )}
      </section>
    </div>
  );
}

const entitiesIn = (nodes: MapNode[], parent: string | undefined) => nodes.filter((n) => n.parent === parent && n.kind !== "event" && n.kind !== "claim");

/** People, places and organizations directly inside `parent`; a place lists the people in it. */
function Entities({ nodes, parent }: { nodes: MapNode[]; parent: string }) {
  const items = entitiesIn(nodes, parent);
  if (!items.length) return null;
  return (
    <ul className="m-0 flex list-none flex-col gap-1 py-1 pl-5">
      {items.map((n) => (
        <li key={n.id}>
          <span className="inline-flex items-center gap-1.5">
            <ShapeIcon kind={n.kind as NodeKind} size={13} />
            {n.label}
          </span>
          {n.kind === "place" && <Entities nodes={nodes} parent={n.id} />}
        </li>
      ))}
    </ul>
  );
}
