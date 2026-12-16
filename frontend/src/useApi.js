import { useEffect, useState } from "react";
import { fetchJson } from "./api.js";

/** Fetches JSON whenever `path` or `params` change; pass a null path to skip. */
export function useApi(path, params) {
  const key = JSON.stringify(params ?? {});
  const [state, setState] = useState({ data: null, error: "", loading: Boolean(path) });

  useEffect(() => {
    if (!path) {
      setState({ data: null, error: "", loading: false });
      return undefined;
    }
    const controller = new AbortController();
    setState((previous) => ({ ...previous, error: "", loading: true }));
    fetchJson(path, JSON.parse(key), controller.signal)
      .then((data) => setState({ data, error: "", loading: false }))
      .catch((error) => {
        if (error.name !== "AbortError") {
          setState({ data: null, error: error.message || "Request failed", loading: false });
        }
      });
    return () => controller.abort();
  }, [path, key]);

  return state;
}
