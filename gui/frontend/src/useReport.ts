import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import type { Report } from "./analyticsContracts";
import type { Snapshot } from "./contracts";

export function useReport<T extends Report>(
  path: string,
  snapshot: Snapshot,
  onAuthLost: () => void,
) {
  const [state, setState] = useState<{
    path: string;
    snapshot: Snapshot;
    data: T | null;
    error: string;
  } | null>(null);
  useEffect(() => {
    let active = true;
    void api<T>(path)
      .then((data) => {
        if (!active) return;
        if (
          data.contract_version !== "analytics-v1" ||
          data.source !== snapshot.source
        )
          throw Error("Unsupported analytics source or contract");
        setState({ path, snapshot, data, error: "" });
      })
      .catch((e) => {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) onAuthLost();
        else
          setState({
            path,
            snapshot,
            data: null,
            error: e instanceof Error ? e.message : "Unable to load analytics",
          });
      });
    return () => {
      active = false;
    };
  }, [path, snapshot, onAuthLost]);
  const current =
    state?.path === path && state.snapshot === snapshot ? state : null;
  return {
    data: current?.data ?? null,
    error: current?.error ?? "",
    setData: (data: T) => setState({ path, snapshot, data, error: "" }),
  };
}
