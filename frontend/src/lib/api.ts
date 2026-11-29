// Same-origin by default (Vercel rewrites /api/* to the Render API). Local
// Docker Compose may set NEXT_PUBLIC_API_URL to reach its published API port.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "";
let csrfToken = "";

export function setCsrf(token: string) { csrfToken = token; }
export function makeIdempotencyKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

export async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes((init.method ?? "GET").toUpperCase()) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const res = await fetch(`${API}${path}`, { ...init, headers, credentials: "include", cache: "no-store" });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const validation = Array.isArray(data.errors)
      ? data.errors
          .map((item: { field?: unknown; message?: unknown }) => {
            const field = typeof item.field === "string" ? item.field : "request";
            const message = typeof item.message === "string" ? item.message : "Invalid value";
            return `${field}: ${message}`;
          })
          .join("; ")
      : "";
    const detail = validation || data.detail || data.title || `Request failed (${res.status})`;
    const requestId = typeof data.request_id === "string" ? ` (request ${data.request_id})` : "";
    throw new Error(`${detail}${requestId}`);
  }
  return data as T;
}

export async function restoreSession() {
  const user = await json<User>("/api/v1/auth/me");
  const csrf = await json<{ csrf_token: string }>("/api/v1/auth/csrf");
  setCsrf(csrf.csrf_token);
  return user;
}

export type User = { id: string; role: "ADMIN" | "EVALUATOR"; display_name: string; evaluator_code?: string; must_change_password: boolean };
export type EventItem = { id: string; name: string; description: string; lifecycle_state: string; evaluation_state: string; criteria_configured?: boolean };
export type TeamItem = { id: string; team_code: string; name: string; project_title: string; project_description: string; my_evaluation_state?: string | null };
export type Criterion = { id: string; key: string; name: string; description: string; max_score: string; decimal_places: number; required: boolean };
export type Evaluation = { id: string; team_id: string; state: string; revision: number; total: string; scores: { criterion_id: string; score: string; comment: string }[] };
export type BoardRow = { rank: number; team_id: string; team_code: string; team_name: string; evaluation_count: number; average_score: string | null };
