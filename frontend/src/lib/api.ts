// Inlined into the browser bundle at build time: never put a secret in NEXT_PUBLIC_*
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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
