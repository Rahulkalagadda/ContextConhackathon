"use client";

import { useCallback, useEffect, useState } from "react";

export type ResourceState<T> =
  | { status: "loading" }
  | { status: "ready"; data: T; usingOfflineSnapshot: boolean }
  | { status: "error"; message: string };

export function useApiResource<T>(
  fetcher: () => Promise<T>,
  offlineFallback?: T
) {
  const [state, setState] = useState<ResourceState<T>>({ status: "loading" });

  const retry = useCallback(async () => {
    setState({ status: "loading" });
    try {
      const data = await fetcher();
      setState({ status: "ready", data, usingOfflineSnapshot: false });
    } catch (error) {
      setState({
        status: "error",
        message:
          error instanceof Error
            ? error.message
            : "Failed to load data from SentinelX backend.",
      });
    }
  }, [fetcher]);

  const useOfflineSnapshot = useCallback(() => {
    if (offlineFallback !== undefined) {
      setState({
        status: "ready",
        data: offlineFallback,
        usingOfflineSnapshot: true,
      });
    }
  }, [offlineFallback]);

  useEffect(() => {
    let active = true;
    const loadInitial = async () => {
      try {
        const data = await fetcher();
        if (active) {
          setState({ status: "ready", data, usingOfflineSnapshot: false });
        }
      } catch (error) {
        if (active) {
          setState({
            status: "error",
            message:
              error instanceof Error
                ? error.message
                : "Failed to load data from SentinelX backend.",
          });
        }
      }
    };
    void loadInitial();
    return () => {
      active = false;
    };
  }, [fetcher]);

  return {
    state,
    retry,
    useOfflineSnapshot:
      offlineFallback !== undefined ? useOfflineSnapshot : undefined,
  };
}
