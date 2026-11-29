import { formatHistoryDate } from "../format";
import type { HistoryEvent } from "../schemas";
import { Favicon } from "./article";
import { cx } from "./primitives";

/**
 * Timeline of a past event (history explore): the same thread motif as `Timeline`, oldest first,
 * each moment with its own sources. No "latest" or "You are here": the story is over.
 */
export function HistoryTimeline({ events }: { events: HistoryEvent[] }) {
  if (!events.length) return <p className="m-0 text-sm text-muted">No events found.</p>;
  return (
    <ol className="m-0 flex list-none flex-col p-0">
      {events.map((e, i) => {
        const first = i === 0;
        const last = i === events.length - 1;
        return (
          <li key={`${e.date}-${i}`} className="flex gap-4">
            <div className="flex w-4 flex-col items-center">
              <span aria-hidden className={cx("mt-1 shrink-0 rounded-full", first || last ? "size-3.5 bg-g-blue" : "size-3 bg-dot-past")} />
              {!last && <span aria-hidden className="w-0.5 flex-1 bg-g-blue" />}
            </div>
            <div className={cx("flex min-w-0 flex-col gap-1.5", !last && "pb-6")}>
              <time dateTime={e.date} className="tnum text-[13px] font-medium text-muted">
                {formatHistoryDate(e.date)}
              </time>
              <span className="text-base font-semibold">{e.headline}</span>
              {e.detail && <p className="m-0 max-w-[68ch] text-[15px] leading-normal text-fg-2">{e.detail}</p>}
              {e.sources.length > 0 ? (
                <ul aria-label={`Sources for ${formatHistoryDate(e.date)}`} className="m-0 flex list-none flex-wrap gap-x-3 gap-y-1.5 p-0 text-[13px]">
                  {e.sources.map((s) => (
                    <li key={s.url} className="flex min-w-0 items-center gap-1.5">
                      <Favicon name={s.publisher} />
                      <a href={s.url} target="_blank" rel="noopener noreferrer" title={s.title} className="truncate font-medium text-fg no-underline hover:underline">
                        {s.publisher}
                      </a>
                    </li>
                  ))}
                </ul>
              ) : (
                <span className="text-[13px] text-muted">No source found for this moment</span>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
