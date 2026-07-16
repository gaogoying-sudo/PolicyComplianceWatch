import { useCallback, useEffect, useState, type DependencyList } from "react";

type ResourceState<T> = {
  data: T | null;
  error: unknown;
  loading: boolean;
  refresh: () => void;
  replace: (value: T) => void;
};

export function useResource<T>(
  loader: () => Promise<T>,
  dependencies: DependencyList,
  enabled = true,
): ResourceState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(enabled);
  const [revision, setRevision] = useState(0);

  const refresh = useCallback(() => setRevision((value) => value + 1), []);
  const replace = useCallback((value: T) => {
    setData(value);
    setError(null);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (!enabled) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    setData(null);
    loader()
      .then((value) => {
        if (active) setData(value);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // The caller supplies a stable, explicit dependency list for its request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...dependencies, revision, enabled]);

  return { data, error, loading, refresh, replace };
}
