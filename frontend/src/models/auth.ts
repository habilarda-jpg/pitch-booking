import { SUPABASE_ANON_KEY, SUPABASE_URL } from "./config";
import { createDevAuth } from "./devAuth";
import { createSupabaseAuth } from "./supabaseAuth";

export interface Session {
  email: string;
  accessToken: string;
}

export type AuthMode = "supabase" | "dev";

export interface AuthProvider {
  readonly mode: AuthMode;
  currentSession(): Promise<Session | null>;
  signIn(email: string, password: string): Promise<Session>;
  signUp(email: string, password: string): Promise<Session | null>;
  signOut(): Promise<void>;
  onSessionChange(listener: (session: Session | null) => void): () => void;
}

export type AuthStatus = "loading" | "signedIn" | "signedOut";

export interface AuthState {
  status: AuthStatus;
  session: Session | null;
  expired: boolean;
  mode: AuthMode;
}

const provider: AuthProvider =
  SUPABASE_URL && SUPABASE_ANON_KEY ? createSupabaseAuth(SUPABASE_URL, SUPABASE_ANON_KEY) : createDevAuth();

let state: AuthState = { status: "loading", session: null, expired: false, mode: provider.mode };
const listeners = new Set<() => void>();

function update(next: Partial<AuthState>): void {
  state = { ...state, ...next };
  listeners.forEach((listener) => listener());
}

function sessionState(session: Session | null): Partial<AuthState> {
  return { status: session ? "signedIn" : "signedOut", session };
}

provider
  .currentSession()
  .then((session) => update(sessionState(session)))
  .catch(() => update(sessionState(null)));

provider.onSessionChange((session) => {
  if (session?.accessToken !== state.session?.accessToken) update(sessionState(session));
});

export const authStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): AuthState {
    return state;
  },
};

export async function accessToken(): Promise<string | null> {
  const session = await provider.currentSession().catch(() => null);
  return session?.accessToken ?? null;
}

export async function signIn(email: string, password: string): Promise<Session> {
  const session = await provider.signIn(email, password);
  update({ ...sessionState(session), expired: false });
  return session;
}

export async function signUp(email: string, password: string): Promise<Session | null> {
  const session = await provider.signUp(email, password);
  if (session) update({ ...sessionState(session), expired: false });
  return session;
}

export async function signOut(): Promise<void> {
  await provider.signOut().catch(() => undefined);
  update({ ...sessionState(null), expired: false });
}

export async function expireSession(): Promise<void> {
  if (state.status !== "signedIn") return;
  await provider.signOut().catch(() => undefined);
  update({ ...sessionState(null), expired: true });
}
