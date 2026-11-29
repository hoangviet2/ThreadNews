import { lazy, Suspense } from "react";
import { createBrowserRouter, Outlet, ScrollRestoration, useNavigate } from "react-router";
import { useApplyTheme } from "@threadnews/shared";
import { OfflineBanner } from "@threadnews/shared/ui";
import { DemoBanner, SiteFooter, SiteHeader } from "./components/site-chrome";
import { AboutPage } from "./routes/about";
import { CheckPage } from "./routes/check";
import { ExplorePage } from "./routes/explore";
import { FollowingPage } from "./routes/following";
import { HistoryPage } from "./routes/history";
import { HomePage } from "./routes/home";
import { LandingPage } from "./routes/landing";
import { NotFoundPage } from "./routes/not-found";
import { SettingsPage } from "./routes/settings";
import { StoryPage } from "./routes/story";

const StoryGraphPage = lazy(() => import("./routes/story-graph"));

/** Shared components render plain <a>; keep same-origin clicks inside the SPA. */
function useInternalLinks() {
  const navigate = useNavigate();
  return (e: React.MouseEvent) => {
    const a = (e.target as HTMLElement).closest("a");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || a.target || a.hasAttribute("download")) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    e.preventDefault();
    navigate(url.pathname + url.search + url.hash);
  };
}

/** `bare`: the landing page brings its own header and footer (and must not touch auth). */
function Layout({ bare = false }: { bare?: boolean }) {
  useApplyTheme();
  const onClick = useInternalLinks();
  return (
    <div className="flex min-h-screen flex-col bg-bg text-fg" onClick={onClick}>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-bg focus:px-3 focus:py-2">
        Skip to content
      </a>
      <DemoBanner />
      <OfflineBanner />
      {bare ? (
        <Outlet />
      ) : (
        <>
          <SiteHeader />
          <main id="main" className="flex-1">
            <Outlet />
          </main>
          <SiteFooter />
        </>
      )}
      <ScrollRestoration />
    </div>
  );
}

export const router = createBrowserRouter([
  { element: <Layout bare />, children: [{ path: "/", element: <LandingPage /> }] },
  {
    element: <Layout />,
    children: [
      { path: "/app", element: <HomePage /> },
      { path: "/check", element: <CheckPage /> },
      { path: "/explore", element: <ExplorePage /> },
      { path: "/history", element: <HistoryPage /> },
      { path: "/story/:storyId", element: <StoryPage /> },
      { path: "/app/story/:storyId", element: <StoryPage /> }, // the extension links here
      {
        path: "/story/:storyId/graph",
        element: (
          <Suspense fallback={<div className="mx-auto max-w-[1120px] px-6 py-10 text-sm text-muted">Loading story map…</div>}>
            <StoryGraphPage />
          </Suspense>
        ),
      },
      { path: "/following", element: <FollowingPage /> },
      { path: "/settings", element: <SettingsPage /> },
      { path: "/about", element: <AboutPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
