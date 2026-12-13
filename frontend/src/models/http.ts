import { accessToken, expireSession } from "./auth";
import { API_URL, PAYMENT_URL } from "./config";
import { trackRequest } from "./serverStatus";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly body: Record<string, unknown>;

  constructor(status: number, message: string, body: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
    this.code = typeof body.code === "string" ? body.code : null;
  }
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

function describeDetail(detail: unknown): string | null {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return (detail as ValidationIssue[])
      .map((issue) => {
        const field = issue.loc?.filter((part) => part !== "body").join(".");
        return field ? `${field}: ${issue.msg}` : issue.msg;
      })
      .filter(Boolean)
      .join("; ");
  }
  return null;
}

async function authorizationHeader(): Promise<Record<string, string>> {
  const token = await accessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function send<T>(baseUrl: string, service: string, path: string, init: RequestInit): Promise<T> {
  const headers = { "Content-Type": "application/json", ...(await authorizationHeader()), ...init.headers };
  const done = trackRequest();
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, `Cannot reach the ${service} at ${baseUrl}. Is it running?`);
  } finally {
    done();
  }

  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const details = (body && typeof body === "object" ? body : {}) as Record<string, unknown>;
    const detail = describeDetail(details.detail);
    if (response.status === 401) void expireSession();
    throw new ApiError(response.status, detail || `Request failed (${response.status})`, details);
  }
  return body as T;
}

export function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  return send<T>(API_URL, "booking server", path, init);
}

export function paymentRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  return send<T>(PAYMENT_URL, "payment service", path, init);
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

export function isPaymentUnavailable(error: unknown): boolean {
  return error instanceof ApiError && error.status === 503;
}

export interface Shortfall {
  balance: number;
  required: number;
}

export function insufficientBalance(error: unknown): Shortfall | null {
  if (!(error instanceof ApiError) || error.code !== "INSUFFICIENT_BALANCE") return null;
  return { balance: Number(error.body.balance), required: Number(error.body.required) };
}

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}
