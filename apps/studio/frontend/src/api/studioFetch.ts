/**
 * Canon Write Access Hardening A3: every Studio request to its backend
 * carries `X-Numeria-Request: 1` and the session cookie.
 *
 * The backend refuses any write that doesn't carry the header (a page on
 * another origin can only add it after a CORS preflight, which the backend
 * refuses), so this is installed once, in `main.tsx`, around the global
 * `fetch`. Every `api/*.ts` module keeps calling `fetch` as before; only
 * requests to the Studio backend are changed. `credentials: "include"` is
 * the default there (a caller can still set it explicitly), so the Canon
 * write guard sees who is signed in.
 */

export const STUDIO_REQUEST_HEADER = "X-Numeria-Request";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://127.0.0.1:8001";

function originOf(url: string): string | null {
  try {
    const base = typeof window !== "undefined" ? window.location.href : API_BASE_URL;
    return new URL(url, base).origin;
  } catch {
    return null;
  }
}

export function isStudioApiUrl(url: string, apiBase: string = API_BASE_URL): boolean {
  const target = originOf(url);
  return target !== null && target === originOf(apiBase);
}

function urlOf(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.href;
  return input.url;
}

/** The `init` a Studio backend request is sent with. */
export function studioRequestInit(input: RequestInfo | URL, init?: RequestInit): RequestInit {
  const headers = new Headers(
    init?.headers ?? (typeof Request !== "undefined" && input instanceof Request ? input.headers : undefined),
  );
  headers.set(STUDIO_REQUEST_HEADER, "1");
  return { ...init, headers, credentials: init?.credentials ?? "include" };
}

type FetchTarget = { fetch: typeof fetch; __numeriaStudioFetch?: boolean };

export function installStudioFetch(
  target: FetchTarget = globalThis as unknown as FetchTarget,
  apiBase: string = API_BASE_URL,
): void {
  if (target.__numeriaStudioFetch) return;
  const original = target.fetch.bind(target);
  target.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
    if (!isStudioApiUrl(urlOf(input), apiBase)) return original(input, init);
    return original(input, studioRequestInit(input, init));
  }) as typeof fetch;
  target.__numeriaStudioFetch = true;
}
