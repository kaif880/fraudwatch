export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Level = "low" | "medium" | "high" | "critical";

export interface EventRow {
  id: number;
  external_id: string | null;
  source: "api" | "csv";
  amount: number;
  risk_score: number;
  is_anomaly: boolean;
  risk_level: Level;
  unusual_features: { feature: string; deviation: number }[];
  created_at: string;
  acknowledged_at: string | null;
}

export interface Point {
  bucket: string;
  total: number;
  anomalies: number;
  avg_risk: number | null;
  max_risk: number | null;
}

export interface Stats {
  summary: { total: number; anomalies: number; anomaly_rate: number; avg_risk: number | null; open_alerts: number; flagged_amount: number };
  levels: Partial<Record<Level, number>>;
  insights: { severity: "info" | "critical"; message: string }[];
  timeseries: Point[];
  bucket_seconds: number;
  model: { version: string; synthetic: boolean; threshold: number; metrics: { pr_auc: number; precision: number; recall: number } };
}

export interface UploadResult {
  inserted: number;
  anomalies: number;
  duplicates: number;
  rejected: number;
  errors: { row: number; error: string }[];
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// sessionStorage ends with the tab. It is still readable by any script on this
// origin; for production prefer an httpOnly cookie set by a same-site backend.
const KEY = "fraudwatch-token";
export const getToken = () => sessionStorage.getItem(KEY);
export const setToken = (token: string) => sessionStorage.setItem(KEY, token);
export const clearToken = () => sessionStorage.removeItem(KEY);

export async function api<T>(path: string, token: string | null, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const response = await fetch(API_URL + path, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? response.statusText);
    throw new ApiError(response.status, detail);
  }
  return response.json() as Promise<T>;
}
