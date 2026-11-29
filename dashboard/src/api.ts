import { useCallback, useEffect, useState } from "react";

async function parse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    throw new Error(`${response.url} ${response.status.toString()}`);
  }
  return (await response.json()) as T;
}

export async function getJson<T>(path: string): Promise<T> {
  return parse<T>(await fetch(path));
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  return parse<T>(
    await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

interface Loaded<T> {
  path: string;
  data?: T;
  error?: string;
}

interface Api<T> {
  data: T | undefined;
  error: string | undefined;
  reload: () => void;
}

/** Fetch a path, refetching every refreshMs when it is above 0. */
export function useApi<T>(path: string, refreshMs = 0): Api<T> {
  const [loaded, setLoaded] = useState<Loaded<T>>({ path });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let live = true;
    const load = () => {
      getJson<T>(path).then(
        (data) => {
          if (live) setLoaded({ path, data });
        },
        (error: unknown) => {
          if (live) setLoaded({ path, error: String(error) });
        },
      );
    };
    load();
    const timer = refreshMs > 0 ? setInterval(load, refreshMs) : undefined;
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [path, refreshMs, version]);

  const reload = useCallback(() => {
    setVersion((v) => v + 1);
  }, []);
  const current = loaded.path === path ? loaded : { path };
  return { data: current.data, error: current.error, reload };
}

export function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", update);
    return () => {
      window.removeEventListener("hashchange", update);
    };
  }, []);
  return hash;
}
