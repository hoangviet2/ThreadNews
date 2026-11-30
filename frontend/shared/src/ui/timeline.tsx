import { useState, type ReactNode } from "react";
import { formatDate } from "../format";
import type { ClaimDoc, EventDoc, SourceDoc } from "../schemas";
import { Favicon } from "./article";
import { cx, Pill } from "./primitives";

/** Strike superseded values inside an event headline ("…after a ~~$4M~~ repair"). */
function strike(headline: string, values: string[]): ReactNode {
  const v = values.filter((x) => x && headline.includes(x)).sort((a, b) => headline.indexOf(a) - headline.indexOf(b));
  if (!v.length) return headline;
  const out: ReactNode[] = [];
  let rest = headline;
  v.forEach((x, k) => {
    const i = rest.indexOf(x);
    if (i < 0) return;
    out.push(rest.slice(0, i), <s key={k} className="text-muted" aria-label={`${x}, since revised`}>{x}</s>);
    rest = rest.slice(i + x.length);
  });
  out.push(rest);
  return <>{out}</>;
}

/**
 * The story up to the reader's article: A → B when they read B, with C onwards held back as "next".
 * No article (story page, keywords) → the whole story.
 */
export function threadEvents(events: EventDoc[], articleEventId?: string) {
  const sorted = [...events].sort((a, b) => a.date.localeCompare(b.date));
  const at = articleEventId ? sorted.findIndex((e) => e.id === articleEventId) : -1;
  if (at < 0) return { shown: sorted, later: [] as EventDoc[], here: -1 };
  return { shown: sorted.slice(0, at + 1), later: sorted.slice(at + 1), here: at };
}

/** URLs of the sources the timeline lists, so a separate source list can skip them. */
export function timelineSourceUrls(events: EventDoc[], sources: SourceDoc[], articleEventId?: string): Set<string> {
  const ids = new Set(threadEvents(events, articleEventId).shown.flatMap((e) => e.sourceIds));
  return new Set(sources.filter((s) => ids.has(s.id)).map((s) => s.url));
}

const SHOWN_SOURCES = 2;

function EventSources({ sources, number, anchor }: { sources: SourceDoc[]; number?: (url: string) => number; anchor: (s: SourceDoc) => boolean }) {
  const [open, setOpen] = useState(false);
  if (!sources.length) return null;
  const shown = open ? sources : sources.slice(0, SHOWN_SOURCES);
  return (
    <ul className="m-0 mt-1 flex list-none flex-wrap items-center gap-x-3 gap-y-1 p-0 text-xs text-muted">
      {shown.map((s) => {
        const n = number?.(s.url) ?? -1;
        return (
          <li key={s.id} id={n >= 0 && anchor(s) ? `source-${n}` : undefined} className="flex min-w-0 scroll-mt-24 items-center gap-1.5">
            {n >= 0 && <span className="tnum">{n + 1}</span>}
            <Favicon name={s.publisher} size={14} />
            <a href={s.url} target="_blank" rel="noopener noreferrer" title={s.title} className="max-w-[22ch] truncate text-muted no-underline hover:text-fg hover:underline">
              {s.publisher}
            </a>
          </li>
        );
      })}
      {sources.length > SHOWN_SOURCES && (
        <li>
          <button type="button" onClick={() => setOpen((v) => !v)} className="rounded px-0 text-xs font-medium text-primary hover:underline">
            {open ? "Show fewer" : `+${sources.length - SHOWN_SOURCES} more`}
          </button>
        </li>
      )}
    </ul>
  );
}

/**
 * The thread motif (DESIGN.md §5 Timeline, §9 Brand): the story so far, oldest first, each event with the
 * sources that reported it underneath. Earlier events are yellow (the story moved past them), the reader's
 * article is green ("You are here"). When newer events exist, a dashed purple dot invites them to read on.
 *
 * `sourceNumber` gives a source's place in the numbered source list, so explainer citations (#source-N) land here.
 * `continueHref` turns the next article's URL into a link (e.g. a check of that article).
 */
export function Timeline({
  events,
  claims = [],
  sources = [],
  articleEventId,
  compact = false,
  sourceNumber,
  continueHref = (url) => url,
}: {
  events: EventDoc[];
  claims?: ClaimDoc[];
  sources?: SourceDoc[];
  articleEventId?: string;
  compact?: boolean;
  sourceNumber?: (url: string) => number;
  continueHref?: (url: string) => string;
}) {
  const { shown, later, here } = threadEvents(events, articleEventId);
  if (!shown.length) return <p className="m-0 text-sm text-muted">No events yet.</p>;
  const byId = new Map(sources.map((s) => [s.id, s]));
  const sourcesOf = (e: EventDoc) => byId.size ? e.sourceIds.map((id) => byId.get(id)).filter((s): s is SourceDoc => !!s) : [];
  // A source can report on several events; only its first row carries the #source-N anchor.
  const firstEvent = new Map<string, string>();
  for (const e of shown) for (const id of e.sourceIds) if (!firstEvent.has(id)) firstEvent.set(id, e.id);
  const next = later[0];
  const nextSource = next && byTimelineFirst(sourcesOf(next));

  return (
    <ol className="m-0 flex list-none flex-col p-0">
      {shown.map((e, i) => {
        const last = i === shown.length - 1;
        const isHere = i === here;
        const superseded = claims.filter((c) => c.eventId === e.id && c.status === "superseded").map((c) => c.value);
        const line = !last ? "solid" : next ? "dashed" : null;
        return (
          <li key={e.id} className="flex gap-4">
            <div className="flex w-4 flex-col items-center">
              <span aria-hidden className={cx("shrink-0 rounded-full", last ? "mt-0.5 size-4 bg-g-green" : "mt-1 size-3 bg-g-yellow")} />
              {line === "solid" && <span aria-hidden className="w-0.5 flex-1 bg-g-blue" />}
              {line === "dashed" && <span aria-hidden className="mt-1 flex-1 border-l-2 border-dashed border-g-purple" />}
            </div>
            <div className={cx("flex min-w-0 flex-col gap-0.5", line && (compact ? "pb-4" : "pb-6"))}>
              <span className="text-[13px] font-semibold text-fg-2">
                {formatDate(e.date)}
                {last && !next && <span className="font-normal text-muted"> · latest</span>}
              </span>
              <span className={cx("leading-snug font-bold text-fg", compact ? "text-sm" : "text-[17px]")}>{strike(e.headline, superseded)}</span>
              {isHere && (
                <Pill tone="current" className="mt-1 w-fit">
                  You are here
                </Pill>
              )}
              <EventSources sources={sourcesOf(e)} number={sourceNumber} anchor={(s) => firstEvent.get(s.id) === e.id} />
            </div>
          </li>
        );
      })}
      {next && (
        <li className="flex gap-4">
          <div className="flex w-4 flex-col items-center">
            <span aria-hidden className="mt-0.5 size-4 shrink-0 rounded-full border-2 border-dashed border-g-purple" />
          </div>
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-[13px] font-semibold text-g-purple">
              {later.length} newer {later.length === 1 ? "update" : "updates"} · from {formatDate(next.date)}
            </span>
            {nextSource ? (
              <a href={continueHref(nextSource.url)} className={cx("w-fit font-bold text-g-purple no-underline hover:underline", compact ? "text-sm" : "text-[17px]")}>
                Continue the story →
              </a>
            ) : (
              <span className={cx("font-bold text-g-purple", compact ? "text-sm" : "text-[17px]")}>The story continues</span>
            )}
            {nextSource && <span className="text-xs text-muted">Next: {nextSource.publisher}</span>}
          </div>
        </li>
      )}
    </ol>
  );
}

function byTimelineFirst(s: SourceDoc[]): SourceDoc | undefined {
  return [...s].sort((a, b) => (a.publishedAt ?? "9999").localeCompare(b.publishedAt ?? "9999"))[0];
}
