import type {
  AuditEvent,
  AuthSession,
  PermissionOption,
  UserRole,
  UsersResult,
} from "../types/auth";

let csrfToken = "";
let csrfRevision = 0;
let pendingSession: Promise<AuthSession> | null = null;

export function getCsrfToken(): string {
  return csrfToken;
}

export function publicMessage(
  value: unknown,
  fallback = "Não foi possível concluir a solicitação. Tente novamente.",
): string {
  if (typeof value !== "string" || !value.trim()) return fallback;
  if (
    /json|schema|traceback|sqlite|iflow|csrf|exception|webhook|supabase|backend|api[-_ ]?key|\btoken\b|HTTP\s*\d|<html|\bSELECT\b/i.test(
      value,
    )
  )
    return fallback;
  return value.length <= 350 ? value : fallback;
}

async function request<T>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const controller = new AbortController();
  const currentCsrfRevision = csrfRevision;
  const timer = window.setTimeout(() => controller.abort(), 20_000);
  try {
    const response = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        ...(method !== "GET" ? { "X-CSRF-Token": csrfToken } : {}),
      },
      body: data === undefined ? undefined : JSON.stringify(data),
      signal: controller.signal,
    });
    const payload = await response.json().catch(() => ({}));
    if (
      typeof payload.csrf_token === "string" &&
      (method !== "GET" || currentCsrfRevision === csrfRevision)
    ) {
      csrfToken = payload.csrf_token;
      if (method !== "GET") csrfRevision += 1;
    }
    if (!response.ok) {
      if (response.status === 401) {
        window.dispatchEvent(new CustomEvent("trajetto:unauthorized"));
      }
      throw new Error(
        publicMessage(
          payload.message,
          response.status === 401
            ? "Sua sessão terminou. Entre novamente para continuar."
            : response.status === 403
              ? "Você não tem permissão para esta ação."
              : undefined,
        ),
      );
    }
    return payload as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error(
        "A resposta está demorando mais que o esperado. Tente novamente em instantes.",
      );
    }
    if (error instanceof TypeError)
      throw new Error(
        "Não foi possível conectar ao Trajetto. Verifique sua conexão e tente novamente.",
      );
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}

export const authApi = {
  session: () => {
    pendingSession ??= request<AuthSession>("/auth/session").finally(() => {
      pendingSession = null;
    });
    return pendingSession;
  },
  google: () =>
    request<{ authorization_url: string }>("/auth/google/start", "POST", {}),
  logout: () => request<AuthSession>("/auth/logout", "POST", {}),
  users: (page = 1, q = "") =>
    request<UsersResult>(
      `/users?${new URLSearchParams({ page: String(page), page_size: "25", q })}`,
    ),
  roles: () =>
    request<{ roles: UserRole[]; permissions: PermissionOption[] }>("/roles"),
  createUser: (data: {
    name: string;
    email: string;
    role_id: string | number;
  }) => request("/users", "POST", data),
  updateUser: (
    id: string | number,
    data: {
      name?: string;
      email?: string;
      role_id?: string | number;
      active?: boolean;
    },
  ) => request(`/users/${encodeURIComponent(id)}`, "PATCH", data),
  createRole: (data: { name: string; permissions: string[] }) =>
    request("/roles", "POST", data),
  updateRole: (
    id: string | number,
    data: { name: string; permissions: string[] },
  ) => request(`/roles/${encodeURIComponent(id)}`, "PATCH", data),
  audit: (page = 1) =>
    request<{
      events: AuditEvent[];
      page: number;
      total_pages: number;
      total: number;
    }>(`/audit?page=${page}&page_size=25`),
};
