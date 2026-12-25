import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { DEMO } from "./api";
import { useModelLoading } from "./loading";
import Alerts from "./pages/Alerts";
import CheckFile from "./pages/CheckFile";
import Learn from "./pages/Learn";
import Monitoring from "./pages/Monitoring";
import Overview from "./pages/Overview";
import Tour from "./pages/Tour";
import TryIt from "./pages/TryIt";

const icon = (path: string) => (
  <svg viewBox="0 0 24 24" className="size-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d={path} />
  </svg>
);
const PAGES: { id: string; name: string; icon: ReactNode; page: (rest: string) => ReactNode }[] = [
  { id: "", name: "Overview", icon: icon("M4 13h6V4H4zM14 20h6V4h-6zM4 20h6v-3H4z"), page: () => <Overview /> },
  { id: "alerts", name: "Alerts", icon: icon("M12 4 3 20h18zM12 10v4M12 17v.1"), page: (id) => <Alerts openId={id} /> },
  { id: "try", name: "Try it", icon: icon("M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4"), page: () => <TryIt /> },
  { id: "file", name: "Check a file", icon: icon("M12 15V4M8 8l4-4 4 4M4 15v5h16v-5"), page: () => <CheckFile /> },
  { id: "monitoring", name: "Monitoring", icon: icon("M3 12h4l3-7 4 14 3-7h4"), page: () => <Monitoring /> },
  { id: "learn", name: "Learn", icon: icon("M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v14"), page: () => <Learn /> },
];

/** The address after "#/", so links, reloading and the Back button all work. */
const readHash = () => window.location.hash.replace(/^#\/?/, "");
export function useHash(): string {
  return useSyncExternalStore((changed) => {
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, readHash);
}

function useTheme() {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem("theme");
    return saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  });
  useEffect(() => { document.documentElement.dataset.theme = dark ? "dark" : "light"; }, [dark]);
  const toggle = () => { localStorage.setItem("theme", dark ? "light" : "dark"); setDark(!dark); };
  return { dark, toggle };
}

export default function App() {
  const hash = useHash();
  const [id, ...rest] = hash.split("/");
  const current = PAGES.find((p) => p.id === id) ?? PAGES[0];
  const { dark, toggle } = useTheme();
  const modelLoading = useModelLoading();
  const [tour, setTour] = useState(() => !localStorage.getItem("tour-seen"));
  useEffect(() => {
    document.title = `${current.name} · fraud-stream`;
    window.scrollTo(0, 0);
  }, [current]);

  return (
    <div className="mx-auto flex min-h-dvh max-w-7xl md:gap-10 md:px-8">
      <aside className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface md:sticky md:top-0 md:h-dvh md:w-48 md:shrink-0 md:border-0 md:bg-transparent md:py-10">
        <a href="#/" className="mb-10 hidden items-center gap-2 px-3 font-semibold tracking-tight md:flex">
          <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" className="size-6" /> fraud-stream
        </a>
        <nav aria-label="Pages" className="grid grid-cols-6 md:block md:space-y-1">
          {PAGES.map((p) => (
            <a
              key={p.id} href={`#/${p.id}`} aria-current={p === current ? "page" : undefined}
              className={`flex flex-col items-center gap-1 px-1 py-2.5 text-center text-[11px] leading-tight transition md:flex-row md:gap-3 md:rounded-lg md:px-3 md:py-2 md:text-left md:text-sm ${p === current ? "font-medium text-ink md:bg-hover" : "text-muted hover:text-ink"}`}
            >
              {p.icon} {p.name}
            </a>
          ))}
        </nav>
        <div className="mt-8 hidden space-y-1 px-3 text-sm text-muted md:block">
          <button type="button" className="block py-1 hover:text-ink" onClick={toggle}>{dark ? "Light mode" : "Dark mode"}</button>
          <button type="button" className="block py-1 hover:text-ink" onClick={() => setTour(true)}>Show the tour</button>
        </div>
      </aside>

      <div className="min-w-0 flex-1 px-4 pt-5 pb-28 md:px-0 md:py-10">
        <div className="mb-6 flex items-center justify-between gap-3 text-sm text-muted md:mb-8">
          <p><span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-mark" />Simulated data. No real people or payments.
            {DEMO && <> Public demo: a saved week, not a live stream. Your reviews stay in this browser. <a href="https://github.com/Diptyajeet/fraud-stream" className="text-accent hover:underline">Code on GitHub</a></>}
          </p>
          <button type="button" className="shrink-0 md:hidden" onClick={toggle}>{dark ? "Light" : "Dark"}</button>
        </div>
        <main key={current.id} className="enter">{current.page(decodeURIComponent(rest.join("/")))}</main>
      </div>
      <div role="status" className="fixed inset-x-4 bottom-24 z-20 mx-auto max-w-md md:bottom-8">
        {modelLoading && (
          <p className="enter rounded-xl bg-ink px-5 py-3 text-sm text-page shadow-xl">
            <strong className="font-semibold">{modelLoading}</strong> The real model runs in your browser. The first time, this
            downloads about 15 MB.
          </p>
        )}
      </div>
      {tour && <Tour close={() => { localStorage.setItem("tour-seen", "yes"); setTour(false); }} />}
    </div>
  );
}
