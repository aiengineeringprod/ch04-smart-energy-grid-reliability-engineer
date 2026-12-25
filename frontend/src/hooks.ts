import { useCallback, useEffect, useState } from 'react';
import { useAuth } from './auth';

/** Loads data once the demo session is ready, and again whenever role, tenant or reload changes. */
export function useLoader<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const { ready, role, tenant } = useAuth();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!ready) return undefined;
    let alive = true;
    setLoading(true);
    load()
      .then((value) => {
        if (alive) {
          setData(value);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (alive) setError(err);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, role, tenant, tick, ...deps]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload, setData, setError };
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
