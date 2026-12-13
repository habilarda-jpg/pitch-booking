function setting(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed ? trimmed.replace(/\/+$/, "") : undefined;
}

const LOCAL_API_URL = "http://localhost:8000";

export const API_URL: string = setting(import.meta.env.VITE_API_URL) ?? LOCAL_API_URL;

export const PAYMENT_URL: string | undefined =
  setting(import.meta.env.VITE_PAYMENT_URL) ?? (API_URL === LOCAL_API_URL ? "http://localhost:8001" : undefined);

export const SUPABASE_URL: string | undefined = setting(import.meta.env.VITE_SUPABASE_URL);

export const SUPABASE_ANON_KEY: string | undefined = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim() || undefined;
