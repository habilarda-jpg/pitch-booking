import { useEffect, useState } from "react";

export type Route =
  | { name: "pitches" }
  | { name: "pitch"; pitchId: number }
  | { name: "reservations" }
  | { name: "myPitches" }
  | { name: "wallet"; topUp: number | null }
  | { name: "login"; next: string | null }
  | { name: "notFound" };

export const links = {
  pitches: "#/",
  pitch: (pitchId: number) => `#/pitches/${pitchId}`,
  reservations: "#/reservations",
  myPitches: "#/my-pitches",
  wallet: (topUp?: number) => (topUp ? `#/wallet?topup=${topUp}` : "#/wallet"),
  login: (next?: string) => (next ? `#/login?next=${encodeURIComponent(next)}` : "#/login"),
};

export function navigate(hash: string): void {
  window.location.hash = hash;
}

export function currentHash(): string {
  return window.location.hash || links.pitches;
}

export function parseHash(hash: string): Route {
  const [path, query = ""] = (hash.replace(/^#/, "") || "/").split("?");
  if (path === "/") {
    return { name: "pitches" };
  }
  if (path === "/reservations") {
    return { name: "reservations" };
  }
  if (path === "/my-pitches") {
    return { name: "myPitches" };
  }
  if (path === "/wallet") {
    const amount = Number(new URLSearchParams(query).get("topup"));
    return { name: "wallet", topUp: Number.isFinite(amount) && amount > 0 ? amount : null };
  }
  if (path === "/login") {
    const next = new URLSearchParams(query).get("next");
    return { name: "login", next: next && next.startsWith("#/") ? next : null };
  }
  const match = /^\/pitches\/(\d+)$/.exec(path);
  if (match) {
    return { name: "pitch", pitchId: Number(match[1]) };
  }
  return { name: "notFound" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onChange = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo({ top: 0 });
      document.getElementById("main")?.focus({ preventScroll: true });
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return route;
}
