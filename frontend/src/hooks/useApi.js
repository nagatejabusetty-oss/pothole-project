// Load data from the API: { data, error, loading, reload }. path = null -> do nothing.
// pollMs: reload every N ms (keeps old data while reloading).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";

export function useApi(path, { pollMs } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: !!path });
  const alive = useRef(true);

  const load = useCallback(async () => {
    if (!path) return;
    try {
      const data = await api(path);
      if (alive.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (alive.current) setState((s) => ({ ...s, error, loading: false }));
    }
  }, [path]);

  useEffect(() => {
    alive.current = true;
    setState((s) => ({ ...s, loading: !!path }));
    load();
    const t = pollMs ? setInterval(load, pollMs) : null;
    return () => {
      alive.current = false;
      if (t) clearInterval(t);
    };
  }, [load, path, pollMs]);

  return { ...state, reload: load };
}
