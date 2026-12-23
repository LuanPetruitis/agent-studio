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

type Listener = () => void;
const signedOutListeners = new Set<Listener>();

/** Be told when the API says that the session ended. Returns the function that stops it. */
export function onSignedOut(listener: Listener): () => void {
  signedOutListeners.add(listener);
  return () => signedOutListeners.delete(listener);
}

/** Read the refusal of the API. Every request passes here, so none misses the end of a session. */
export async function toApiError(response: Response): Promise<ApiError> {
  // A proxy in the middle may answer an error with HTML, so the body is optional
  const body: unknown = await response.json().catch(() => null);
  if (response.status === 401 && (body as { code?: string } | null)?.code === "not_signed_in") {
    signedOutListeners.forEach((listener) => listener());
  }
  return new ApiError(response.status, body);
}

export async function request<T>(
  path: string,
  options: {
    method?: "POST" | "PUT" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
    timeout?: number;
  } = {},
): Promise<T> {
  const timeout = AbortSignal.timeout(options.timeout ?? 10_000);
  // A form with a file needs a header that only the browser can write
  const isJson = options.body !== undefined && !(options.body instanceof FormData);
  const response = await fetch(`${API_URL}${path}`, {
    method: options.method ?? "GET",
    cache: "no-store",
    credentials: "include", // the session cookie
    headers: isJson ? { "Content-Type": "application/json" } : undefined,
    body: isJson ? JSON.stringify(options.body) : (options.body as FormData | undefined),
    signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
  });

  if (!response.ok) throw await toApiError(response);
  // 204: done, with nothing to say
  return (response.status === 204 ? undefined : await response.json()) as T;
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
