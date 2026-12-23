import { ApiError, request } from "@/lib/api";
import { describeFields } from "@/lib/validation";

/** Mirrors UserResponse in backend/app/schemas/auth.py */
export type User = { id: string; email: string; created_at: string };

export type Credentials = { email: string; password: string };

/** null when nobody is signed in in this browser. */
export async function getUser(signal?: AbortSignal): Promise<User | null> {
  try {
    return await request<User>("/auth/me", { signal });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function signUp(credentials: Credentials): Promise<User> {
  return request("/auth/signup", { method: "POST", body: credentials });
}

export function logIn(credentials: Credentials): Promise<User> {
  return request("/auth/login", { method: "POST", body: credentials });
}

export function logOut(): Promise<void> {
  return request("/auth/logout", { method: "POST" });
}

/** Start again from zero, so nothing of the previous person stays in the memory of the page. */
export function restartApp() {
  // The router would keep the pages already open, with their data
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/");
}

export type SignInError = {
  fields: Partial<Record<keyof Credentials, string>>;
  message: string;
};

export function describeSignInError(error: unknown): SignInError {
  if (!(error instanceof ApiError)) {
    return { fields: {}, message: "Não foi possível falar com a API. Tente de novo." };
  }
  const fields = describeFields(error, ["email", "password"]);
  if (fields) {
    // The backend checks the format in a way that has no parameters to turn into a sentence
    if (fields.email === "Valor inválido.") fields.email = "Digite um e-mail válido.";
    return { fields, message: "Confira os campos destacados." };
  }
  switch ((error.body as { code?: string } | null)?.code) {
    case "invalid_credentials":
      return { fields: {}, message: "E-mail ou senha incorretos." };
    case "email_taken":
      return { fields: {}, message: "Já existe uma conta com este e-mail. Entre com ela." };
    default:
      return { fields: {}, message: "A API recusou o pedido. Tente de novo em instantes." };
  }
}
