import type { AuthProvider, Session } from "./auth";

const STORAGE_KEY = "pitchBooking.devEmail";
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function readEmail(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeEmail(email: string | null): void {
  try {
    if (email) window.localStorage.setItem(STORAGE_KEY, email);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    return;
  }
}

function sessionFor(email: string | null): Session | null {
  return email ? { email, accessToken: `dev:${email}` } : null;
}

export function createDevAuth(): AuthProvider {
  const listeners = new Set<(session: Session | null) => void>();
  const notify = () => listeners.forEach((listener) => listener(sessionFor(readEmail())));

  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) notify();
  });

  const signIn = async (email: string): Promise<Session> => {
    const normalised = email.trim().toLowerCase();
    if (!EMAIL_PATTERN.test(normalised)) throw new Error("Enter a valid e-mail address.");
    writeEmail(normalised);
    notify();
    return sessionFor(normalised)!;
  };

  return {
    mode: "dev",
    currentSession: async () => sessionFor(readEmail()),
    signIn: (email) => signIn(email),
    signUp: (email) => signIn(email),
    signOut: async () => {
      writeEmail(null);
      notify();
    },
    onSessionChange(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
