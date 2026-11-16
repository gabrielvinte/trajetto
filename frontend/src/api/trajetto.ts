import { getCsrfToken, publicMessage } from "./auth";
import type {
  AnalysisFormData,
  AnalysisStartResponse,
  AnalysisStatus,
  InstitutionalReport,
  ReportFilters,
  SaveResponse,
  StudentFilters,
  StudentPage,
  StudentRecord,
} from "../types/trajetto";

function friendlyMessage(data: unknown, status: number) {
  const payload = data as { message?: unknown; error?: unknown };
  if (status === 401)
    return "Sua sessão terminou. Entre novamente para continuar.";
  if (status === 403) return "Esta ação não está disponível para o seu cargo.";
  if (status === 429)
    return publicMessage(
      payload?.message,
      "Muitas solicitações em pouco tempo. Aguarde um momento e tente novamente.",
    );
  return publicMessage(
    payload?.message || payload?.error,
    status >= 500
      ? "Não foi possível concluir esta operação agora. Tente novamente em alguns instantes."
      : "Não foi possível concluir a solicitação. Confira os dados e tente novamente.",
  );
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number } = {},
  responseType: "json" | "blob" = "json",
): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(
    () => controller.abort(),
    options.timeoutMs ?? 45_000,
  );
  const abort = () => controller.abort();
  options.signal?.addEventListener("abort", abort, { once: true });
  if (options.signal?.aborted) controller.abort();
  try {
    const { timeoutMs: _timeout, ...fetchOptions } = options;
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(fetchOptions.headers);
    if (fetchOptions.body) headers.set("Content-Type", "application/json");
    if (!["GET", "HEAD", "OPTIONS"].includes(method))
      headers.set("X-CSRF-Token", getCsrfToken());
    const response = await fetch(path, {
      ...fetchOptions,
      headers,
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (response.ok && responseType === "blob")
      return (await response.blob()) as T;
    let data: unknown = {};
    try {
      data = await response.json();
    } catch {
      if (response.ok)
        throw new Error(
          "O serviço enviou uma resposta incompleta. Tente novamente.",
        );
    }
    if (!response.ok) {
      if (response.status === 401)
        window.dispatchEvent(new CustomEvent("trajetto:unauthorized"));
      throw new ApiError(friendlyMessage(data, response.status), response.status);
    }
    return data as T;
  } catch (error) {
    if (options.signal?.aborted) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error(
        "A operação está demorando mais que o esperado. Tente novamente em alguns instantes.",
      );
    }
    if (error instanceof TypeError)
      throw new Error(
        "Não foi possível acessar o Trajetto. Confira sua conexão e tente novamente.",
      );
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
    options.signal?.removeEventListener("abort", abort);
  }
}

function queryString(filters: StudentFilters | ReportFilters = {}) {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== "") query.set(key, String(value));
  });
  return query.size ? `?${query}` : "";
}

export const trajettoApi = {
  execute(payload: AnalysisFormData) {
    const { additional_networks, ...fields } = payload;
    return apiRequest<AnalysisStartResponse>("/api/execute", {
      method: "POST",
      body: JSON.stringify({
        ...Object.fromEntries(
          Object.entries(fields).map(([name, value]) => [name, value.trim()]),
        ),
        additional_networks: additional_networks
          .map(({ name, url }) => ({ name: name.trim(), url: url.trim() }))
          .filter(({ name, url }) => name || url),
      }),
    });
  },
  status(analysisId: string, signal?: AbortSignal) {
    return apiRequest<AnalysisStatus>(
      `/api/analises/${encodeURIComponent(analysisId)}/status`,
      { signal, timeoutMs: 8_000 },
    );
  },
  clear() {
    return apiRequest<{ success: boolean }>("/api/clear", { method: "POST" });
  },
  save(payload: Record<string, unknown>) {
    return apiRequest<SaveResponse>("/api/save", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  students(filters: StudentFilters = {}, signal?: AbortSignal) {
    return apiRequest<StudentPage>(`/api/students${queryString(filters)}`, {
      signal,
    });
  },
  async student(id: string | number, signal?: AbortSignal) {
    const response = await apiRequest<{ student: StudentRecord }>(
      `/api/students/${encodeURIComponent(String(id))}`,
      { signal },
    );
    return response.student;
  },
  removeStudent(id: string | number) {
    return apiRequest<{ success: boolean }>(
      `/api/students/${encodeURIComponent(String(id))}`,
      { method: "DELETE" },
    );
  },
  report(filters: ReportFilters = {}, signal?: AbortSignal) {
    return apiRequest<InstitutionalReport>(
      `/api/relatorio${queryString(filters)}`,
      { signal },
    );
  },
  reportPdf(filters: ReportFilters = {}) {
    return apiRequest<Blob>(
      `/api/relatorio/pdf${queryString(filters)}`,
      {},
      "blob",
    );
  },
  studentPdf(id: string | number) {
    return apiRequest<Blob>(
      `/api/students/${encodeURIComponent(String(id))}/pdf`,
      {},
      "blob",
    );
  },
  analysisPdf(payload: Record<string, unknown>) {
    return apiRequest<Blob>(
      "/api/relatorio/egresso/pdf",
      { method: "POST", body: JSON.stringify(payload) },
      "blob",
    );
  },
};
