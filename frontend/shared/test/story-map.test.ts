import { describe, expect, it } from "vitest";
import type { StoryBundle } from "../src/data/story-source";
import { storyMap } from "../src/graph/story-map";

const bundle: StoryBundle = {
  story: { id: "s", title: "Summit", status: "current", lastUpdatedAt: "2026-11-01", entityIds: [] },
  events: [
    { id: "e2", storyId: "s", date: "2026-11-02", headline: "Talks continue in Geneva", sourceIds: [] },
    { id: "e1", storyId: "s", date: "2026-11-01", headline: "Leaders arrive in Paris", sourceIds: [] },
  ],
  claims: [{ id: "c1", storyId: "s", eventId: "e1", claimKey: "k", subject: "Ana Diaz", predicate: "role", value: "envoy", status: "current", sourceIds: [] }],
  sources: [],
  entities: [
    { id: "ana", name: "Ana Diaz", type: "person" },
    { id: "ben", name: "Ben Ito", type: "person" },
    { id: "paris", name: "Paris", type: "place" },
    { id: "geneva", name: "Geneva", type: "place" },
    { id: "loner", name: "Cy Moss", type: "person" },
  ],
  relations: [
    { a: "ana", b: "paris", relation: "co-mentioned", weight: 3 },
    { a: "ben", b: "geneva", relation: "visited", weight: 1 },
    { a: "ana", b: "ben", relation: "negotiates with", weight: 2 },
    { a: "ben", b: "loner", relation: "co-mentioned", weight: 1 },
  ],
};

describe("storyMap", () => {
  const { nodes, edges } = storyMap(bundle);
  const parent = (id: string) => nodes.find((n) => n.id === id)?.parent;

  it("groups people by place and places by event", () => {
    expect(parent("paris")).toBe("e1");
    expect(parent("geneva")).toBe("e2");
    expect(parent("ana")).toBe("paris");
    expect(parent("ben")).toBe("geneva");
    expect(parent("c1")).toBe("e1");
    expect(parent("loner")).toBeUndefined();
    expect(nodes.map((n) => n.id).slice(0, 2)).toEqual(["e1", "e2"]); // events by date
  });

  it("draws people's relations, not the person–place ones shown by grouping", () => {
    expect(edges).toEqual([
      { s: "ana", t: "ben", type: "RELATED_TO", label: "negotiates with" },
      { s: "ben", t: "loner", type: "RELATED_TO", label: "" },
    ]);
    expect(nodes.find((n) => n.id === "ana")?.detail).toContain("Relations: negotiates with Ben Ito");
  });
});
