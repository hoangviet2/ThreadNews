/** The landing page ("/"). "Try it" signs people in with Google, then opens the app at /app. */
import { BRAND, demoStories, useAuth } from "@threadnews/shared";
import { Button, buttonClass, LogoMark, Pill } from "@threadnews/shared/ui";
import { History, Search, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Container, usePageTitle } from "../components/site-chrome";

const REPO = "https://github.com/hoangviet2/ThreadNews";
const H2 = "m-0 text-[32px] font-bold tracking-[-0.6px] max-sm:text-[26px]";
const P = "m-0 max-w-[62ch] text-base leading-[1.65] text-fg-2";

export function LandingPage() {
  usePageTitle(BRAND.tagline);
  return (
    <>
      <main id="main">
        <Container className="flex flex-col items-start gap-6 py-20 max-sm:py-12">
          <h1 className="m-0 flex items-center gap-4 text-[56px] leading-[1.05] font-bold tracking-[-1.4px] max-sm:gap-3 max-sm:text-[40px]">
            <span className="inline-flex size-[1em] shrink-0 [&>svg]:size-full">
              <LogoMark size={56} />
            </span>
            {BRAND.name}
          </h1>
          <p className="m-0 text-2xl leading-snug text-fg-2">Is this article still true?</p>
          <div className="flex flex-wrap gap-3">
            <TryIt />
            <a href={`${REPO}/releases`} target="_blank" rel="noopener" className={buttonClass("secondary", "lg")}>
              Get the Chrome extension
            </a>
          </div>
        </Container>

        <section aria-labelledby="how" className="border-y border-line bg-surface-2">
          <Container className="flex flex-col gap-8 py-16">
            <h2 id="how" className={H2}>
              How it works
            </h2>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(260px,1fr))] gap-5">
              <Step icon={<Zap size={20} aria-hidden className="text-current" />} tint="bg-current-soft" title="1. Read the article">
                Gemini Nano in Chrome reads the article and picks out the facts that could change.
              </Step>
              <Step icon={<Search size={20} aria-hidden className="text-primary" />} tint="bg-primary-soft" title="2. Check the knowledge graph">
                If we already know the story, the check runs on your device. If not, we search for newer reports and add them to the graph.
              </Step>
              <Step icon={<History size={20} aria-hidden className="text-moved" />} tint="bg-moved-soft" title="3. See what changed">
                Every changed fact, old value next to new, with the sources that reported it.
              </Step>
            </div>
          </Container>
        </section>

        <section aria-labelledby="graph">
          <Container className="flex flex-wrap items-center gap-12 py-16">
            <div className="flex min-w-0 flex-[1_1_360px] flex-col gap-4">
              <h2 id="graph" className={H2}>
                What the graph remembers
              </h2>
              <p className={P}>Events, people, places and every version of a fact, each tied to its sources. When a number is revised, the old one is kept, so you can see the change.</p>
            </div>
            <ThreadCard />
          </Container>
        </section>

      </main>

      <footer className="border-t border-line">
        <Container className="flex flex-wrap justify-between gap-4 py-6 text-[13px] text-muted">
          <span>{BRAND.name} · Built with Firebase AI Logic</span>
          <nav aria-label="Footer" className="flex gap-4">
            <a href={REPO} target="_blank" rel="noopener" className="text-muted">
              GitHub
            </a>
            <a href={`${REPO}/blob/main/LICENSE`} target="_blank" rel="noopener" className="text-muted">
              MIT license
            </a>
            <Link to="/about#privacy" className="text-muted">
              Privacy
            </Link>
          </nav>
        </Container>
      </footer>
    </>
  );
}

/** Signed in already → straight to the app; otherwise Google sign-in first, then the app. */
function TryIt() {
  const { tier, signIn, unavailableReason } = useAuth();
  const navigate = useNavigate();
  const [wanted, setWanted] = useState(false);
  // Navigate once the auth state says "member" (it lands a moment after the sign-in popup closes).
  useEffect(() => {
    if (wanted && tier === "member") navigate("/app");
  }, [wanted, tier, navigate]);
  return (
    <div className="flex flex-col gap-2">
      <Button
        size="lg"
        loading={signIn.isPending}
        disabled={!!unavailableReason}
        onClick={() => {
          setWanted(true);
          if (tier !== "member") signIn.mutate();
        }}
      >
        Try it
      </Button>
      {signIn.isError && (
        <span role="alert" className="text-[13px] text-disputed">
          Couldn't sign in. Try again.
        </span>
      )}
      {unavailableReason && <span className="text-xs text-muted">{unavailableReason}</span>}
    </div>
  );
}

function Step({ icon, tint, title, children }: { icon: React.ReactNode; tint: string; title: string; children: string }) {
  return (
    <div className="flex flex-col gap-2.5 rounded-2xl border border-line bg-bg p-6">
      <span className={`inline-flex size-10 items-center justify-center rounded-full ${tint}`}>{icon}</span>
      <h3 className="m-0 text-lg font-bold">{title}</h3>
      <p className="m-0 text-[15px] leading-[1.55] text-fg-2">{children}</p>
    </div>
  );
}

/** Illustration of the thread motif, using the Harbor Bridge sample story. */
function ThreadCard() {
  const d = demoStories()[0]!;
  const [ledger, dot, dispatch] = [d.sources[2]!, d.sources[1]!, d.sources[0]!];
  const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" }) : "");
  const rows = [
    { color: "bg-g-red", meta: `${fmt(ledger.publishedAt)} · ${ledger.publisher}`, text: "Bridge to reopen March 3", here: true },
    { color: "bg-g-yellow", meta: `${fmt(dot.publishedAt)} · ${dot.publisher}`, text: "Repair cost rises to $11M" },
    { color: "bg-g-green", meta: `${fmt(dispatch.publishedAt)} · ${dispatch.publisher}`, text: "Reopening moved to June 10", last: true },
  ];
  return (
    <figure aria-label="Example: the thread of a story" className="m-0 flex min-w-0 flex-[1_1_380px] flex-col rounded-[20px] border border-line p-7">
      <figcaption className="mb-[18px] text-xs font-semibold tracking-[0.6px] text-muted uppercase">The thread of a story</figcaption>
      {rows.map((r) => (
        <div key={r.text} className="flex gap-4">
          <div className="flex w-4 flex-col items-center">
            <span aria-hidden className={`shrink-0 rounded-full ${r.color} ${r.last ? "size-4" : "size-3.5"}`} />
            {!r.last && <span aria-hidden className="w-0.5 flex-1 bg-g-blue" />}
          </div>
          <div className={`flex flex-col gap-1 ${r.last ? "" : "pb-[22px]"}`}>
            <span className="text-xs text-muted">{r.meta}</span>
            <span className="text-[15px] font-semibold">{r.text}</span>
            {r.here && <Pill tone="primary">You are here</Pill>}
          </div>
        </div>
      ))}
      <div className="mt-[22px] flex items-center gap-2 rounded-xl bg-moved-soft px-3.5 py-3">
        <History size={18} aria-hidden className="text-moved" />
        <span className="text-sm font-semibold text-moved">Story has moved on — 2 facts changed</span>
      </div>
    </figure>
  );
}
