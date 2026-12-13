import { useCallback, useEffect, useState } from "react";

import { errorMessage } from "../models/http";
import { getPitch, listPitches } from "../models/pitchModel";
import type { Pitch } from "../models/types";

export function usePitches() {
  const [pitches, setPitches] = useState<Pitch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPitches(await listPitches());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { pitches, loading, error, reload };
}

export function usePitch(pitchId: number) {
  const [pitch, setPitch] = useState<Pitch | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setPitch(null);
    setError(null);
    getPitch(pitchId)
      .then((found) => {
        if (!active) return;
        if (found) setPitch(found);
        else setError("This pitch does not exist (anymore).");
      })
      .catch((e) => active && setError(errorMessage(e)));
    return () => {
      active = false;
    };
  }, [pitchId]);

  return { pitch, error };
}
