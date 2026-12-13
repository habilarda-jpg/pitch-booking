import { useSyncExternalStore } from "react";

import { authStore, signOut } from "../models/auth";

export function useAuth() {
  const state = useSyncExternalStore(authStore.subscribe, authStore.getSnapshot);
  return {
    ...state,
    email: state.session?.email ?? null,
    signedIn: state.status === "signedIn",
    signOut: () => void signOut(),
  };
}
