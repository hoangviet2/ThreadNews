/**
 * Read-only story subgraph for the explainer / graph pages. Live mode runs the SQL Connect queries in
 * dataconnect/connector/queries.gql (no quota); clients never write the graph (hard rule 7).
 */
import type { FirebaseApp } from "firebase/app";
import { ClaimDoc, EntityDoc, EntityEdgeDoc, EventDoc, SourceDoc, StoryDoc } from "../schemas";
import { demoStories, demoStory } from "../demo/data";

export type StoryBundle = { story: StoryDoc; events: EventDoc[]; claims: ClaimDoc[]; sources: SourceDoc[]; entities: EntityDoc[]; relations: EntityEdgeDoc[] };
export type StorySource = {
  getStory(storyId: string): Promise<StoryBundle | null>;
  /** Most recently updated stories (homepage). One query. */
  recent(n: number): Promise<StoryDoc[]>;
};

export const demoStorySource: StorySource = {
  async getStory(id) {
    const d = demoStory(id);
    return d ? { story: d.story, events: d.events, claims: d.claims, sources: d.sources, entities: d.entities, relations: [] } : null;
  },
  async recent(n) {
    return demoStories().map((d) => d.story).slice(0, n);
  },
};

/** SQL returns null for empty columns; the Zod schemas expect them to be absent. */
const parseAll = <T>(schema: { safeParse(v: unknown): { success: boolean; data?: T } }, rows: readonly object[]): T[] =>
  rows
    .map((row) => schema.safeParse(Object.fromEntries(Object.entries(row).filter(([, v]) => v !== null))))
    .flatMap((r) => (r.success && r.data ? [r.data] : []));

/** The SDK is loaded on first use (keeps it out of the initial bundle). */
export function createSqlStorySource(app: FirebaseApp): StorySource {
  let sdk: Promise<{ dc: import("firebase/data-connect").DataConnect; q: typeof import("../dataconnect-sdk") }> | undefined;
  const load = () =>
    (sdk ??= Promise.all([import("firebase/data-connect"), import("../dataconnect-sdk")]).then(([{ getDataConnect }, q]) => ({ q, dc: getDataConnect(app, q.connectorConfig) })));

  return {
    async getStory(id) {
      const { q, dc } = await load();
      const { data } = await q.storyBundle(dc, { id });
      const [story] = parseAll(StoryDoc, data.story ? [data.story] : []);
      if (!story) return null;
      const ids = story.entityIds.slice(0, 30);
      // One round trip for both: the story's entities and the relations among them (story map).
      const [entities, relations] = ids.length
        ? await Promise.all([q.entitiesByIds(dc, { ids }).then((r) => r.data.entities), q.entityEdges(dc, { ids }).then((r) => r.data.entityEdges, () => [])])
        : [[], []];
      return {
        story,
        events: parseAll(EventDoc, data.events),
        claims: parseAll(ClaimDoc, data.claims),
        sources: parseAll(SourceDoc, data.sources),
        entities: parseAll(EntityDoc, entities),
        relations: parseAll(EntityEdgeDoc, relations),
      };
    },
    async recent(n) {
      const { q, dc } = await load();
      return parseAll(StoryDoc, (await q.recentStories(dc, { limit: n })).data.stories);
    },
  };
}
