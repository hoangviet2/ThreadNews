import {
  articleEventId,
  articleSource,
  articleStatus,
  formatDate,
  formatDateTime,
  storyChanges,
  useAuth,
  useExplainer,
  usePlatform,
  useStory,
  type Explainer,
  type ExplainerSection,
  type Source,
} from "@threadnews/shared";
import {
  AskBox,
  byTimeline,
  ChangeCard,
  EmptyState,
  ErrorState,
  FollowButton,
  Button,
  MEMBER_BENEFITS,
  Pill,
  Skeleton,
  SourceList,
  StatusBadge,
  Timeline,
  UpgradePrompt,
} from "@threadnews/shared/ui";
import { CloudOff, Network, Share2 } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { Container, usePageTitle } from "../components/site-chrome";

/** `ids` are explainer citations (grounding-chunk order); `at` maps one to its position in the timeline-sorted rail. */
function Cites({ ids, at }: { ids: number[]; at: (i: number) => number }) {
  const shown = ids.map(at).filter((i) => i >= 0);
  if (!shown.length) return null;
  return (
    <>
      {shown.map((i) => (
        <a key={i} href={`#source-${i}`} className="tnum ml-1 text-[0.85em] no-underline hover:underline" aria-label={`Source ${i + 1}`}>
          [{i + 1}]
        </a>
      ))}
    </>
  );
}

function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="m-0 text-2xl font-bold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

const Body = ({ children }: { children: ReactNode }) => <p className="m-0 max-w-[68ch] text-[17px] leading-[1.65] text-fg-2">{children}</p>;

function section<T extends ExplainerSection["id"]>(e: Explainer | undefined, id: T) {
  return e?.sections.find((s): s is Extract<ExplainerSection, { id: T }> => s.id === id);
}

export function StoryPage() {
  const { storyId } = useParams();
  const [params] = useSearchParams();
  const articleUrl = params.get("u");
  const { config } = usePlatform();
  const { tier } = useAuth();
  const story = useStory(storyId);
  const explainer = useExplainer(storyId);
  const [shared, setShared] = useState<string | null>(null);
  usePageTitle(story.data?.story.title ?? "Story");

  // No explainer yet → write it right away (any tier, any status); the reader never has to ask for it.
  const notGenerated = explainer.error?.code === "not_generated";
  const { generate } = explainer;
  const asked = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!notGenerated || asked.current === storyId) return;
    asked.current = storyId; // once per story, also under StrictMode's double effects
    generate.mutate();
  }, [notGenerated, storyId, generate]);

  if (story.isLoading || (!story.data && story.fetchStatus === "fetching"))
    return (
      <Container className="flex flex-col gap-4 py-10" >
        <Skeleton className="h-7 w-40 rounded-full" />
        <Skeleton className="h-10 w-3/4" />
        <Skeleton className="h-4 w-1/2" />
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      </Container>
    );
  if (story.isError)
    return (
      <Container className="py-10">
        <ErrorState icon={CloudOff} onRetry={() => void story.refetch()}>
          Couldn't load this story. Check your connection and try again.
        </ErrorState>
      </Container>
    );
  if (!story.data)
    return (
      <Container className="py-10">
        <EmptyState icon={Network} action={<Link to="/app">Check an article</Link>}>
          We don't know this story yet.
        </EmptyState>
      </Container>
    );

  const b = story.data;
  const e = explainer.data;
  const changes = storyChanges(b);
  const you = articleSource(b, articleUrl);
  // With `?u=` (opened from a check) the status is the reader's article's, so it matches the check result.
  const status = articleStatus(b, articleUrl);

  // Rail: grounding chunks (explainer citation order) + graph sources, then sorted like the timeline, oldest first.
  const chunks: Source[] = (e?.grounding?.chunks ?? []).map((c) => ({ url: c.uri, publisher: c.title, ...(b.sources.find((s) => s.url === c.uri) ?? {}) }));
  const rail = byTimeline([...chunks, ...b.sources.filter((s) => !chunks.some((c) => c.url === s.url))]);
  const railIndex = (url?: string) => (url ? rail.findIndex((r) => r.url === url) : -1);
  const cite = (i: number) => railIndex(chunks[i]?.url);
  const hereId = articleEventId(b, articleUrl);

  const share = async () => {
    const url = `${location.origin}/story/${b.story.id}`;
    try {
      if (navigator.share) await navigator.share({ title: b.story.title, url });
      else {
        await navigator.clipboard.writeText(url);
        setShared("Link copied");
      }
    } catch {
      /* cancelled */
    }
  };

  const bg = section(e, "background");
  const bigger = section(e, "bigger_picture");
  const known = section(e, "known_disputed");
  const glossary = section(e, "glossary");
  const whatChanged = section(e, "what_changed");
  const disputedFromGraph = b.claims.filter((c) => c.status === "disputed");
  const current = status === "current";
  const generating = notGenerated && !generate.isError;

  return (
    <Container className="flex flex-col gap-7 pt-8 pb-16">
      <div className="flex flex-col gap-3.5">
        <StatusBadge status={status} size="lg" />
        <h1 className="m-0 text-[40px] leading-[1.15] font-bold tracking-[-0.8px] max-sm:text-[30px]">{b.story.title}</h1>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span>Updated {formatDateTime(b.story.lastUpdatedAt)}</span>
          <span aria-hidden>·</span>
          <span>
            {b.sources.length} {b.sources.length === 1 ? "source" : "sources"}
          </span>
          {you && (
            <>
              <span aria-hidden>·</span>
              <span>
                You read: {you.publisher}, {formatDate(you.publishedAt)}
              </span>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-start gap-2.5">
          {tier === "member" && <FollowButton storyId={b.story.id} articleUrl={articleUrl ?? ""} />}
          <Button variant="quiet" className="h-10" onClick={() => void share()}>
            <Share2 size={16} aria-hidden /> Share
          </Button>
          {shared && (
            <span role="status" className="self-center text-[13px] text-muted">
              {shared}
            </span>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-start gap-10">
        <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-10">
          {!current && (
          <Section title={you ? "What changed since your article" : "What changed"}>
            {changes.length ? (
              <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-3">
                {changes.map((c, i) => (
                  <ChangeCard key={i} change={c} sources={rail} size="lg" citeIndex={railIndex(c.sourceUrl) >= 0 ? railIndex(c.sourceUrl) : undefined} />
                ))}
              </div>
            ) : (
              <Body>No major changes since this story was first reported.</Body>
            )}
            {whatChanged && (
              <Body>
                {whatChanged.body}
                <Cites ids={whatChanged.citations} at={cite} />
              </Body>
            )}
          </Section>
          )}

          {(explainer.isLoading || generating) && (
            <div className="flex flex-col gap-3" aria-busy>
              {generating && (
                <span role="status" className="text-sm text-muted">
                  Writing the explainer for this story…
                </span>
              )}
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-5/6" />
            </div>
          )}

          {notGenerated &&
            generate.isError &&
            (generate.error.code === "quota_exceeded" && tier === "guest" ? (
              <UpgradePrompt title="Sign in to keep reading full explainers — background, the bigger picture and what's disputed" benefits={MEMBER_BENEFITS} />
            ) : (
              <div className="flex flex-col items-start gap-3 rounded-xl border border-line p-5">
                <span className="text-sm text-fg-2">
                  {generate.error.code === "quota_exceeded" ? "You've used today's explainers. They reset tomorrow." : "Couldn't write the explainer right now. The timeline and sources still come from the story map."}
                </span>
                {generate.error.code !== "quota_exceeded" && (
                  <Button variant="secondary" size="sm" onClick={() => generate.mutate()}>
                    Try again
                  </Button>
                )}
              </div>
            ))}
          {explainer.isError && !notGenerated && (
            <ErrorState icon={CloudOff} onRetry={() => void explainer.refetch()}>
              Couldn't load the explainer. The timeline and changes above still come from the story map.
            </ErrorState>
          )}

          {bg && (
            <Section title={bg.title}>
              <Body>
                {bg.body}
                <Cites ids={bg.citations} at={cite} />
              </Body>
            </Section>
          )}

          {bigger && (
            <Section title={bigger.title} aside={bigger.topic && <Pill tone="primary" className="px-2.5 py-[3px] text-xs">Topic: {bigger.topic.toLowerCase()}</Pill>}>
              <Body>
                {bigger.body}
                <Cites ids={bigger.citations} at={cite} />
              </Body>
            </Section>
          )}

          {/* Timeline + sources in one; numbering follows `rail`, so citations (#source-N) land on the timeline. */}
          {b.events.length > 0 ? (
            <Section title="Timeline">
              <Timeline
                events={b.events}
                claims={b.claims}
                sources={b.sources}
                articleEventId={hereId}
                list={rail}
                numbered
                searchHtml={e?.grounding?.searchEntryPointHtml}
                continueHref={(url) => `/check?u=${encodeURIComponent(url)}`}
              />
            </Section>
          ) : (
            <SourceList variant="rail" sources={rail} grounding={e?.grounding ?? null} />
          )}

          {(known || disputedFromGraph.length > 0) && (
            <Section title={known?.title ?? "What's known and what's disputed"}>
              <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
                {(known?.items ?? disputedFromGraph.map((c) => ({ text: `${c.subject} — ${c.predicate}: sources report ${c.value.replace(" | ", " and ")}.`, state: "disputed" as const }))).map((it, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-base leading-normal">
                    <Pill tone={it.state === "known" ? "current" : "disputed"} className="mt-0.5 px-2.5 py-[3px] text-xs">
                      {it.state === "known" ? "Known" : "Disputed"}
                    </Pill>
                    {it.text}
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {glossary && glossary.items.length > 0 && (
            <Section title={glossary.title}>
              <dl className="m-0 grid gap-3 sm:grid-cols-[180px_minmax(0,1fr)]">
                {glossary.items.map((g) => (
                  <div key={g.term} className="contents">
                    <dt className="font-semibold">{g.term}</dt>
                    <dd className="m-0 text-fg-2">{g.definition}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          )}
        </div>

        {/* Right rail, sticky while the story scrolls: ask first, then the story map. Scrolls itself if an answer is long. */}
        <aside aria-label="Ask and story map" className="flex min-w-0 flex-[1_1_300px] flex-col gap-5 lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:overflow-y-auto">
          <section className="flex flex-col gap-3 rounded-2xl border border-line p-5">
            <h2 className="m-0 text-base font-bold">Ask about this story</h2>
            <AskBox storyId={b.story.id} />
          </section>
          {config.enable_graph_view && (
            <section className="flex flex-col gap-3 rounded-2xl border border-line p-5">
              <h2 className="m-0 text-base font-bold">Story map</h2>
              <MiniMap />
              <span className="text-[13px] text-muted">
                {b.events.length} events · {b.claims.length} facts · {b.entities.length} people and places
              </span>
              <Link to={`/story/${b.story.id}/graph`} className="text-sm font-semibold">
                Open story map
              </Link>
            </section>
          )}
        </aside>
      </div>
    </Container>
  );
}

function MiniMap() {
  return (
    <svg viewBox="0 0 260 150" className="h-auto w-full" aria-hidden="true">
      <path d="M40 75 L130 40 M40 75 L130 110 M130 40 L220 30 M130 40 L220 80 M130 110 L220 80 M130 110 L220 125" stroke="var(--tn-border)" strokeWidth="2" />
      <circle cx="40" cy="75" r="14" fill="var(--tn-g-blue)" />
      <circle cx="130" cy="40" r="10" fill="var(--tn-g-yellow)" />
      <circle cx="130" cy="110" r="10" fill="var(--tn-g-green)" />
      <rect x="211" y="21" width="18" height="18" rx="4" fill="var(--tn-g-red)" />
      <rect x="211" y="71" width="18" height="18" rx="4" fill="var(--tn-g-yellow)" />
      <rect x="211" y="116" width="18" height="18" rx="4" fill="var(--tn-g-green)" />
    </svg>
  );
}
