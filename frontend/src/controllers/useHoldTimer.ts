import { useEffect, useRef, useState } from "react";

import { secondsUntil } from "../models/time";

export const HOLD_SECONDS = 15 * 60;

export function useHoldTimer(expiresAt: string, active: boolean, onExpired: () => void) {
  const [secondsLeft, setSecondsLeft] = useState(() => secondsUntil(expiresAt));
  const expiredRef = useRef(onExpired);
  expiredRef.current = onExpired;

  useEffect(() => {
    if (!active) return;
    setSecondsLeft(secondsUntil(expiresAt));
    const timer = window.setInterval(() => {
      const left = secondsUntil(expiresAt);
      setSecondsLeft(left);
      if (left === 0) {
        window.clearInterval(timer);
        expiredRef.current();
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt, active]);

  return {
    secondsLeft,
    fractionLeft: Math.min(1, secondsLeft / HOLD_SECONDS),
    urgent: secondsLeft <= 120,
  };
}
