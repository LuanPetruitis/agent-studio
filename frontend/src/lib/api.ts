// Inlined into the browser bundle at build time: never put a secret in NEXT_PUBLIC_*
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** The API answered, but refused the request. Other failures (network, CORS) are TypeErrors. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {
    super(`The API answered with status ${status}`);
  }
}

export async function request<T>(
  path: string,
  options: { method?: "POST" | "PUT"; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const timeout = AbortSignal.timeout(10_000);
  const response = await fetch(`${API_URL}${path}`, {
    method: options.method ?? "GET",
    cache: "no-store",
    headers: options.body === undefined ? undefined : { "Content-Type": "application/json" },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
  });

  // A proxy in the middle may answer an error with HTML, so the body is optional
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as T;
}

/** Mirrors HealthResponse in backend/app/api/health.py */
export type Health = {
  status: "ok" | "unavailable";
  environment: string;
  database: "ok" | "unavailable";
  pgvector_version: string | null;
};

/**
 * Throws when there is no usable answer (API down, blocked by CORS, timeout).
 * A 503 is a valid answer: the API is up and says what is missing.
 */
export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const timeout = AbortSignal.timeout(10_000);
  const response = await fetch(`${API_URL}/health`, {
    cache: "no-store",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });

  if (!response.ok && response.status !== 503) {
    throw new Error(`Unexpected status ${response.status}`);
  }
  return response.json();
}
