import { API_URL, PAYMENT_URL } from "./config";

const SLOW_AFTER_MS = 2500;

let slowRequests = 0;
const listeners = new Set<() => void>();

function notify(): void {
  listeners.forEach((listener) => listener());
}

export function trackRequest(): () => void {
  let slow = false;
  const timer = window.setTimeout(() => {
    slow = true;
    slowRequests += 1;
    notify();
  }, SLOW_AFTER_MS);
  return () => {
    window.clearTimeout(timer);
    if (slow) {
      slowRequests -= 1;
      notify();
    }
  };
}

export const serverStatusStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): boolean {
    return slowRequests > 0;
  },
};

export function wakeServers(): void {
  const done = trackRequest();
  fetch(`${API_URL}/health`)
    .catch(() => undefined)
    .finally(done);
  const paymentDone = trackRequest();
  fetch(`${PAYMENT_URL}/health`)
    .catch(() => undefined)
    .finally(paymentDone);
}
