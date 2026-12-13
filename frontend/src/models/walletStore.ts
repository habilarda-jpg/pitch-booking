import { authStore } from "./auth";
import { errorMessage } from "./http";
import type { Wallet } from "./types";
import { getWallet } from "./walletModel";

export interface WalletState {
  wallet: Wallet | null;
  loading: boolean;
  error: string | null;
}

let state: WalletState = { wallet: null, loading: false, error: null };
const listeners = new Set<() => void>();
let lastSession = authStore.getSnapshot().session?.accessToken ?? null;

function update(next: Partial<WalletState>): void {
  state = { ...state, ...next };
  listeners.forEach((listener) => listener());
}

authStore.subscribe(() => {
  const session = authStore.getSnapshot().session?.accessToken ?? null;
  if (session === lastSession) return;
  lastSession = session;
  update({ wallet: null, error: null });
  if (session) void refreshWallet();
});

export const walletStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): WalletState {
    return state;
  },
};

export async function refreshWallet(): Promise<void> {
  if (authStore.getSnapshot().status !== "signedIn") return;
  update({ loading: true, error: null });
  try {
    update({ wallet: await getWallet(), loading: false });
  } catch (e) {
    update({ loading: false, error: errorMessage(e) });
  }
}
