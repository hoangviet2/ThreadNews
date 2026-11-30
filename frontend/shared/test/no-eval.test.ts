import { describe, expect, it } from "vitest";
import { z } from "zod";

/** Extension pages forbid eval (CLAUDE.md hard rule 8): after the no-eval import, defining and parsing never builds a Function. */
describe("no-eval", () => {
  it("defines and parses object schemas without new Function", async () => {
    const real = globalThis.Function;
    let built = 0;
    globalThis.Function = new Proxy(real, {
      construct: (t, a) => (built++, Reflect.construct(t, a)),
      apply: (t, self, a) => (built++, Reflect.apply(t, self, a)),
    });
    try {
      await import("../src/no-eval");
      const S = z.object({ a: z.string(), b: z.number() });
      for (let i = 0; i < 5; i++) expect(S.parse({ a: "x", b: i })).toEqual({ a: "x", b: i });
    } finally {
      globalThis.Function = real;
      z.config({ jitless: false });
    }
    expect(built).toBe(0);
  });
});
