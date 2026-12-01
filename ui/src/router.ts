// A tiny hash router: the page lives in the URL after "#", for example "#/library" or
// "#/workspace?run=<id>". Hash URLs need no server support, so FastAPI's static mount keeps
// serving one index.html, and the browser's back button works between pages.
import { useEffect, useState } from "react";

export type Page = "home" | "workspace" | "history" | "library" | "judgments" | "dashboard" | "eval" | "about" | "audit";

/** The pages in the navigation bar, in order. */
export const PAGES: { page: Page; label: string }[] = [
  { page: "home", label: "الرئيسية" },
  { page: "workspace", label: "مساحة العمل" },
  { page: "history", label: "السجل" },
  { page: "library", label: "الأنظمة" },
  { page: "judgments", label: "الأحكام" },
  { page: "dashboard", label: "الإحصاءات" },
  { page: "eval", label: "التقييم" },
  { page: "about", label: "عن المشروع" },
];

/** Pages reached from a link, not from the bar (the audit of one run). */
const HIDDEN: Page[] = ["audit"];

export interface Route {
  page: Page;
  params: URLSearchParams;
}

function parse(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const page = [...PAGES.map((item) => item.page), ...HIDDEN].find((item) => item === path) ?? "home";
  return { page, params: new URLSearchParams(query) };
}

/** Build the href of a page, with optional query parameters. */
export function href(page: Page, params: Record<string, string> = {}): string {
  const query = new URLSearchParams(params).toString();
  return `#/${page}${query ? `?${query}` : ""}`;
}

export function go(page: Page, params: Record<string, string> = {}) {
  window.location.hash = href(page, params);
}

/** The current route; re-renders the caller whenever the hash changes. */
export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const update = () => {
      setRoute(parse(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}
