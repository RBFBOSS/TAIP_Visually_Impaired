import type { AuthService, Session, SessionPersistence } from "./types";

const KEY = "evis-auth-session-v1";
export const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000";

function getSession(): Session | null {
  for (const storage of [sessionStorage, localStorage]) {
    try {
      const value = JSON.parse(
        storage.getItem(KEY) ?? "null",
      ) as Session | null;
      if (
        value?.token &&
        value.id &&
        ["admin", "student", "validator"].includes(value.role)
      )
        return value;
    } catch {
      /* Ignore invalid storage. */
    }
  }
  return null;
}
function clearSession() {
  sessionStorage.removeItem(KEY);
  localStorage.removeItem(KEY);
}
function saveSession(session: Session, persistence: SessionPersistence) {
  clearSession();
  (persistence === "device" ? localStorage : sessionStorage).setItem(
    KEY,
    JSON.stringify(session),
  );
}
export function authHeaders(): Record<string, string> {
  const token = getSession()?.token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}
export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(API_BASE + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      typeof body?.detail === "string" ? body.detail : "Request failed",
    );
  }
  return response.status === 204
    ? (undefined as T)
    : ((await response.json()) as T);
}
class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}
const message = (error: unknown) =>
  error instanceof Error ? error.message : "Unable to contact the server";

export const apiAuthService: AuthService = {
  getSession,
  async signIn(email, password, persistence) {
    try {
      const session = await apiRequest<Session>("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          keep_signed_in: persistence === "device",
        }),
      });
      saveSession(session, persistence);
      return { status: "success", session };
    } catch (error) {
      if (error instanceof ApiError && error.status === 401)
        return { status: "invalid-credentials" };
      return { status: "error", message: message(error) };
    }
  },
  async createAccount(fullName, email, password, role) {
    try {
      const result = await apiRequest<
        { status: "pending" } | { status: "success"; session: Session }
      >("/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, password, role }),
      });
      if (result.status === "success") saveSession(result.session, "tab");
      return result;
    } catch (error) {
      if (error instanceof ApiError && error.status === 409)
        return { status: "email-taken" };
      return { status: "error", message: message(error) };
    }
  },
  async signOut() {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      /* Clear local session even if the backend is unreachable. */
    } finally {
      clearSession();
    }
  },
};
