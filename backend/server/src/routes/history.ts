/** POST /v1/history — explore a past event: summary, dated timeline, sources per moment (docs/API.md). Not ingested into the graph. */
import { Hono } from "hono";
import { HistoryRequest, type HistoryResponse, type Source } from "@threadnews/shared/schemas";
import { sha } from "@threadnews/graph";
import { ApiError } from "../errors";
import { db } from "../firebase";
import { grounded, json, type Found } from "../gemini";
import { body, charge, type AppEnv } from "../middleware";
import { HISTORY_RESEARCH_V1, HistoryOutput, STRUCTURE_HISTORY_V1 } from "../prompts";
import { rc } from "../rc";

/** Same cost as a cloud check (research + structure), counted against the `check` quota. */
export const HISTORY_COST = { calls: 2, grounded: 1 };

export const historyKey = (query: string) => sha(query.toLowerCase().replace(/\s+/g, " ").trim());

const host = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
};

/** Grounding chunks → sources. Chunk titles are usually the outlet's domain. */
const toSource = (f: Found): Source => ({ url: f.url, publisher: f.title || host(f.url) || "Source" });

/** Structured output + the grounded source list → API response body (indices outside the list are dropped). */
export function toHistory(query: string, out: HistoryOutput, found: Found[]): Omit<HistoryResponse, "grounding" | "cached" | "generatedAt" | "usage"> {
  const sources = found.map(toSource);
  const events = [...out.events]
    .sort((a, b) => a.date.localeCompare(b.date))
    .map((e) => {
      const seen = new Set<string>();
      const evSources = e.sources.flatMap((i) => {
        const s = sources[i];
        if (!s || seen.has(s.url)) return [];
        seen.add(s.url);
        return [s];
      });
      return { date: e.date, headline: e.headline, detail: e.detail, sources: evSources };
    });
  const summary = [out.tldr, `Who: ${out.who}`, `What: ${out.what}`, `When: ${out.when}`, `Where: ${out.where}`, `Why: ${out.why}`].filter((l) => !/:\s*$/.test(l)).join("\n");
  return {
    query,
    title: out.title,
    summary,
    period: { start: out.start || events[0]?.date || "", end: out.end || events.at(-1)?.date || "" },
    events,
    sources: sources.filter((s, i) => sources.findIndex((x) => x.url === s.url) === i),
  };
}

export const history = new Hono<AppEnv>().post("/", async (c) => {
  const { query } = await body(c, HistoryRequest);
  const ref = db().doc(`kg_history/${historyKey(query)}`);

  // Past events don't move on: a stored result is reused for everyone, free.
  const hit = await ref.get();
  if (hit.exists) {
    const { model: _model, ...cached } = hit.data() as Omit<HistoryResponse, "cached"> & { model?: string };
    return c.json({ ...cached, cached: true } satisfies HistoryResponse);
  }

  const { usage, refund } = await charge(c, "check", HISTORY_COST);
  const cfg = await rc();
  const { research, out } = await (async () => {
    const research = await grounded(cfg.model_cloud, HISTORY_RESEARCH_V1.build({ query }));
    const out = await json(HistoryOutput, cfg.model_fallback, STRUCTURE_HISTORY_V1.build({ notes: research.text, found: research.found }));
    return { research, out };
  })().catch(async (e) => {
    await refund();
    throw e;
  });
  // The search ran (and was billed), so "no such event" keeps the charge.
  if (!out.found || !out.events.length) throw new ApiError("not_found", undefined, "No past news event matches this search.");

  const res: Omit<HistoryResponse, "cached" | "usage"> = { ...toHistory(query, out, research.found), grounding: research.grounding, generatedAt: new Date().toISOString() };
  await ref.set({ ...res, model: cfg.model_cloud }).catch((e) => console.error(JSON.stringify({ msg: "history cache write failed", err: String(e) })));
  return c.json({ ...res, cached: false, usage } satisfies HistoryResponse);
});
