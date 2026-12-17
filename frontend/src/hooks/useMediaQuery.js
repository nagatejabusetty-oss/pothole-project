import { useEffect, useState } from "react";

// true when the CSS media query matches. Used where the LAYOUT changes (table vs cards),
// so tests can set a phone width (jsdom has no CSS).
export function useMediaQuery(query) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const m = window.matchMedia(query);
    const on = () => setMatches(m.matches);
    on();
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, [query]);
  return matches;
}

export const usePhone = () => useMediaQuery("(max-width: 767px)");
