import { accessToken, expireSession } from "./auth";
import { API_URL } from "./config";
import { trackRequest } from "./serverStatus";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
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

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = { "Content-Type": "application/json", ...(await authorizationHeader()), ...init.headers };
  const done = trackRequest();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, `Cannot reach the booking server at ${API_URL}. Is it running?`);
  } finally {
    done();
  }

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = describeDetail((body as { detail?: unknown } | null)?.detail);
    if (response.status === 401) void expireSession();
    throw new ApiError(response.status, detail || `Request failed (${response.status})`);
  }
  return body as T;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

export function isPaymentUnavailable(error: unknown): boolean {
  return error instanceof ApiError && error.status === 503;
}

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}
