import { useCallback, useEffect, useState } from "react";

import { errorMessage } from "../models/http";
import { listSlots } from "../models/pitchModel";
import { addDays, todayIso } from "../models/time";
import type { Slot } from "../models/types";

const VISIBLE_DAYS = 7;

export function useSlots(pitchId: number) {
  const today = todayIso();
  const [day, setDay] = useState(today);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    listSlots(pitchId, day)
      .then((result) => active && setSlots(result))
      .catch((e) => active && setError(errorMessage(e)))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [pitchId, day, reloadKey]);

  const reload = useCallback(() => setReloadKey((k) => k + 1), []);

  const changeDay = useCallback(
    (next: string) => {
      if (next && next >= today) setDay(next);
    },
    [today],
  );

  const quickDays = Array.from({ length: VISIBLE_DAYS }, (_, i) => addDays(today, i));

  return { today, day, changeDay, quickDays, slots, loading, error, reload };
}
