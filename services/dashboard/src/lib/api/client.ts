const ML_URL  = process.env.NEXT_PUBLIC_ML_URL  ?? "http://localhost:8000";
const REC_URL = process.env.NEXT_PUBLIC_REC_URL ?? "http://localhost:8011";
const NOT_URL = process.env.NEXT_PUBLIC_NOT_URL ?? "http://localhost:8002";

async function apiFetch<T>(base: string, path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${base}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${path}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const mlFetch  = <T>(path: string, init?: RequestInit) => apiFetch<T>(ML_URL,  path, init);
export const recFetch = <T>(path: string, init?: RequestInit) => apiFetch<T>(REC_URL, path, init);
export const notFetch = <T>(path: string, init?: RequestInit) => apiFetch<T>(NOT_URL, path, init);
