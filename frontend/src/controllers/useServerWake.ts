import { useEffect, useSyncExternalStore } from "react";

import { serverStatusStore, wakeServers } from "../models/serverStatus";

export function useServerWake(): boolean {
  useEffect(() => {
    wakeServers();
  }, []);
  return useSyncExternalStore(serverStatusStore.subscribe, serverStatusStore.getSnapshot);
}
