import { useEffect, useSyncExternalStore } from "react";

import { authStore } from "../models/auth";
import { toLira } from "../models/money";
import { refreshWallet, walletStore } from "../models/walletStore";

export function useWallet() {
  const state = useSyncExternalStore(walletStore.subscribe, walletStore.getSnapshot);
  const signedIn = useSyncExternalStore(authStore.subscribe, () => authStore.getSnapshot().status === "signedIn");

  useEffect(() => {
    if (signedIn && !walletStore.getSnapshot().wallet) void refreshWallet();
  }, [signedIn]);

  return {
    ...state,
    balance: state.wallet ? toLira(state.wallet.balance_kurus) : null,
    entries: state.wallet?.entries ?? [],
    refresh: () => void refreshWallet(),
  };
}
