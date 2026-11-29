import { errorCopy, formatPeriod, useAuth, usePatchUsage, usePlatform, type ApiError } from "@threadnews/shared";
import { buttonClass, EmptyState, ErrorState, HistoryTimeline, Skeleton, SourceList, SummaryBlock } from "@threadnews/shared/ui";
import { useQuery } from "@tanstack/react-query";
import { CloudOff, History, Search, SearchX } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Container, usePageTitle } from "../components/site-chrome";

const EXAMPLES = ["Apollo 11 moon landing", "Fall of the Berlin Wall", "2008 financial crisis", "Chilean miners rescue 2010"];

function HistoryInput({ initial }: { initial: string }) {
  const navigate = useNavigate();
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setValue(initial), [initial]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    if (q.length < 2) return setError("Type a few words about the event, like “Apollo 11 moon landing”.");
    navigate(`/history?q=${encodeURIComponent(q.slice(0, 200))}`);
  };
  return (
    <form role="search" onSubmit={submit} className="flex flex-col gap-2.5" noValidate>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex min-w-0 flex-[1_1_280px] items-center gap-2.5 rounded-full border border-line bg-bg px-[18px] py-[13px] focus-within:border-primary">
          <Search size={20} aria-hidden className="shrink-0 text-muted" />
          <input
            id="history-q"
            type="search"
            value={value}
            maxLength={200}
            onChange={(e) => (setValue(e.target.value), setError(null))}
            placeholder="A past event, like “Fall of the Berlin Wall”"
            aria-label="Search past events"
            aria-invalid={!!error}
            aria-describedby={error ? "history-q-error" : "history-q-hint"}
            className="min-w-0 flex-1 border-none bg-transparent text-[15px] text-fg outline-none placeholder:text-muted"
          />
        </div>
        <button type="submit" className={buttonClass("primary", "lg")}>
          Explore
        </button>
      </div>
      {error ? (
        <span id="history-q-error" role="alert" className="text-[13px] text-disputed">
          {error}
        </span>
      ) : (
        <span id="history-q-hint" className="text-xs text-muted">
          We search reports from the time and build a dated timeline with sources. A new search uses one of today's cloud checks; searches someone already ran are free.
        </span>
      )}
    </form>
  );
}

/** History explore: a past event, summarised, mapped on a timeline, with sources for each moment. No status: it's over. */
export function HistoryPage() {
  const [params] = useSearchParams();
  const q = (params.get("q") ?? "").trim();
  const { api } = usePlatform();
  const { user, tier } = useAuth();
  const patchUsage = usePatchUsage();
  const res = useQuery({
    queryKey: ["history", q.toLowerCase()],
    queryFn: async () => {
      const r = await api.history(q);
      if (!r.ok) throw r.error;
      patchUsage(r.data.usage);
      return r.data;
    },
    enabled: !!user && q.length >= 2,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  });
  const h = res.data;
  usePageTitle(h?.title ?? (q ? `“${q}” · History` : "History explore"));
  const err = res.error as ApiError | null;

  return (
    <Container className="flex flex-col gap-8 pt-8 pb-16">
      <div className="flex flex-col gap-5">
        {!h && <h1 className="m-0 text-[32px] leading-tight font-bold tracking-[-0.6px] max-sm:text-[26px]">Explore a past event</h1>}
        <div className="max-w-[720px]">
          <HistoryInput initial={q} />
        </div>
      </div>

      {!q ? (
        <section aria-label="Examples" className="flex flex-col gap-3">
          <span className="text-sm text-muted">Try one of these</span>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((x) => (
              <Link key={x} to={`/history?q=${encodeURIComponent(x)}`} className={buttonClass("quiet", "sm")}>
                <History size={14} aria-hidden /> {x}
              </Link>
            ))}
          </div>
        </section>
      ) : res.isLoading || (!h && res.fetchStatus === "fetching") ? (
        <div className="flex flex-col gap-4" aria-busy>
          <span role="status" className="text-sm text-muted">
            Searching reports about “{q}” and building the timeline…
          </span>
          <Skeleton className="h-10 w-3/4" />
          <Skeleton className="h-4 w-1/3" />
          <div className="mt-4 flex flex-col gap-5">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-16 w-full rounded-xl" />
            ))}
          </div>
        </div>
      ) : err?.code === "not_found" ? (
        <EmptyState icon={SearchX}>We couldn't find a past news event matching “{q}”. Try different or more specific keywords.</EmptyState>
      ) : err ? (
        <ErrorState icon={CloudOff} onRetry={err.code === "quota_exceeded" ? undefined : () => void res.refetch()}>
          {errorCopy(err, tier)}
        </ErrorState>
      ) : h ? (
        <article className="flex flex-col gap-8">
          <header className="flex flex-col gap-3">
            <h1 className="m-0 text-[40px] leading-[1.15] font-bold tracking-[-0.8px] max-sm:text-[30px]">{h.title}</h1>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
              {formatPeriod(h.period.start, h.period.end) && (
                <>
                  <span>{formatPeriod(h.period.start, h.period.end)}</span>
                  <span aria-hidden>·</span>
                </>
              )}
              <span>
                {h.events.length} {h.events.length === 1 ? "moment" : "moments"}
              </span>
              <span aria-hidden>·</span>
              <span>
                {h.sources.length} {h.sources.length === 1 ? "source" : "sources"}
              </span>
            </div>
          </header>

          <div className="flex flex-wrap items-start gap-10">
            <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-10">
              <SummaryBlock text={h.summary} done title="In short" />
              <section className="flex flex-col gap-4">
                <h2 className="m-0 text-2xl font-bold">Timeline</h2>
                <HistoryTimeline events={h.events} />
              </section>
            </div>
            <aside aria-label="Sources" className="flex min-w-0 flex-[1_1_300px] flex-col gap-5 lg:sticky lg:top-6">
              <SourceList variant="rail" sources={h.sources} grounding={h.grounding} />
            </aside>
          </div>
        </article>
      ) : null}
    </Container>
  );
}
