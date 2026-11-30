/**
 * Story map grouping: events hold their places and facts, places hold the people (and organizations) there,
 * and named relations connect people. Pure, so the map and its list view agree.
 */
import type { StoryBundle } from "../data/story-source";
import type { EntityDoc } from "../schemas";

export type MapKind = "event" | "claim" | EntityDoc["type"];
export type MapNode = { id: string; kind: MapKind; label: string; detail: string; status?: string; parent?: string };
export type MapEdge = { s: string; t: string; type: "RELATED_TO" | "SUPERSEDES"; label: string };

/** Relations the backend adds for any two names in the same event; drawn faint and unlabeled. */
export const CO_MENTIONED = "co-mentioned";

const has = (text: string | undefined, name: string) => !!text && name.length > 2 && text.toLowerCase().includes(name.toLowerCase());

export function storyMap(b: StoryBundle): { nodes: MapNode[]; edges: MapEdge[] } {
  const events = [...b.events].sort((x, y) => x.date.localeCompare(y.date));
  const byId = new Map(b.entities.map((e) => [e.id, e]));
  const rels = b.relations.filter((r) => r.a !== r.b && byId.has(r.a) && byId.has(r.b)).sort((x, y) => y.weight - x.weight);

  // Event of each name: the event whose headline, description or facts name it most (earliest wins ties).
  // ponytail: name matching, because the graph doesn't store event→entity links; store INVOLVES rows if it misses.
  const eventOf = new Map<string, string>();
  for (const n of b.entities) {
    let score = 0;
    for (const e of events) {
      const facts = b.claims.filter((c) => c.eventId === e.id && (has(c.subject, n.name) || has(n.name, c.subject))).length;
      const s = (has(e.headline, n.name) ? 2 : 0) + (has(e.description, n.name) ? 1 : 0) + facts;
      if (s > score) {
        score = s;
        eventOf.set(n.id, e.id);
      }
    }
  }

  // Place of each person/organization: its strongest relation to a place; else the only place in its event.
  const placeOf = new Map<string, string>();
  for (const r of rels) {
    const [x, y] = [byId.get(r.a)!, byId.get(r.b)!];
    const [place, other] = x.type === "place" ? [x, y] : [y, x];
    if (place.type === "place" && other.type !== "place" && !placeOf.has(other.id)) placeOf.set(other.id, place.id);
  }
  const places = b.entities.filter((n) => n.type === "place");
  for (const n of b.entities) {
    if (n.type === "place" || placeOf.has(n.id) || !eventOf.has(n.id)) continue;
    const here = places.filter((p) => eventOf.get(p.id) === eventOf.get(n.id));
    if (here.length === 1) placeOf.set(n.id, here[0]!.id);
  }
  // A place no event names sits in the event of the first person there.
  for (const p of places) {
    if (eventOf.has(p.id)) continue;
    const ev = b.entities.map((n) => (placeOf.get(n.id) === p.id ? eventOf.get(n.id) : undefined)).find(Boolean);
    if (ev) eventOf.set(p.id, ev);
  }

  const relText = (id: string) =>
    rels
      .filter((r) => r.relation !== CO_MENTIONED && (r.a === id || r.b === id))
      .map((r) => `${r.relation} ${byId.get(r.a === id ? r.b : r.a)!.name}`);

  const nodes: MapNode[] = events.map((e) => ({ id: e.id, kind: "event", label: `${e.date} · ${e.headline}`, detail: `${e.date} — ${e.headline}${e.description ? `. ${e.description}` : ""}` }));
  const order: MapKind[] = ["place", "person", "org", "thing"];
  for (const n of [...b.entities].sort((x, y) => order.indexOf(x.type) - order.indexOf(y.type))) {
    const r = relText(n.id);
    nodes.push({
      id: n.id,
      kind: n.type,
      label: n.name,
      detail: `${n.name}${n.description ? ` — ${n.description}` : ""}${r.length ? `\nRelations: ${r.join("; ")}` : ""}`,
      // ponytail: one parent each (a person seen in two places shows in the strongest one).
      parent: n.type === "place" ? eventOf.get(n.id) : (placeOf.get(n.id) ?? eventOf.get(n.id)),
    });
  }
  const eventIds = new Set(events.map((e) => e.id));
  const claimIds = new Set(b.claims.map((c) => c.id));
  const edges: MapEdge[] = [];
  for (const c of b.claims) {
    nodes.push({
      id: c.id,
      kind: "claim",
      label: `${c.predicate}: ${c.value}`,
      detail: `${c.subject} — ${c.predicate} = ${c.value}${c.asOf ? ` (as of ${c.asOf})` : ""} · ${c.status}`,
      status: c.status,
      parent: eventIds.has(c.eventId) ? c.eventId : undefined,
    });
    if (c.supersededBy && claimIds.has(c.supersededBy)) edges.push({ s: c.supersededBy, t: c.id, type: "SUPERSEDES", label: "" });
  }
  // People's relations. A person–place relation is already shown by the person sitting inside the place.
  for (const r of rels) {
    if (placeOf.get(r.a) === r.b || placeOf.get(r.b) === r.a) continue;
    edges.push({ s: r.a, t: r.b, type: "RELATED_TO", label: r.relation === CO_MENTIONED ? "" : r.relation });
  }
  return { nodes, edges };
}
