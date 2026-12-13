import { createClient, type Session as SupabaseSession } from "@supabase/supabase-js";

import type { AuthProvider, Session } from "./auth";

const FRIENDLY_ERRORS: Record<string, string> = {
  "Invalid login credentials": "Wrong e-mail or password.",
  "Email not confirmed": "Please confirm your e-mail address first. Check your inbox for the link.",
  "User already registered": "An account with this e-mail already exists. Sign in instead.",
};

function toSession(session: SupabaseSession | null): Session | null {
  return session?.user.email ? { email: session.user.email, accessToken: session.access_token } : null;
}

function friendly(message: string): Error {
  return new Error(FRIENDLY_ERRORS[message] ?? message);
}

export function createSupabaseAuth(url: string, anonKey: string): AuthProvider {
  const client = createClient(url, anonKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "pkce" },
  });

  return {
    mode: "supabase",
    async currentSession() {
      const { data } = await client.auth.getSession();
      return toSession(data.session);
    },
    async signIn(email, password) {
      const { data, error } = await client.auth.signInWithPassword({ email: email.trim(), password });
      if (error) throw friendly(error.message);
      const session = toSession(data.session);
      if (!session) throw new Error("Sign-in did not return a session. Please try again.");
      return session;
    },
    async signUp(email, password) {
      const { data, error } = await client.auth.signUp({
        email: email.trim(),
        password,
        options: { emailRedirectTo: window.location.origin },
      });
      if (error) throw friendly(error.message);
      return toSession(data.session);
    },
    async signOut() {
      await client.auth.signOut({ scope: "local" });
    },
    onSessionChange(listener) {
      const { data } = client.auth.onAuthStateChange((_event, session) => listener(toSession(session)));
      return () => data.subscription.unsubscribe();
    },
  };
}
