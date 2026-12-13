import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError, errorMessage } from "../models/http";
import { listPitches } from "../models/pitchModel";
import { getReservation } from "../models/reservationModel";
import { loadReservationIds, saveReservationIds } from "../models/savedReservations";
import type { Reservation } from "../models/types";

const CLOSED = new Set(["CANCELLED", "EXPIRED"]);

function byRelevance(a: Reservation, b: Reservation): number {
  const aClosed = CLOSED.has(a.status) ? 1 : 0;
  const bClosed = CLOSED.has(b.status) ? 1 : 0;
  return aClosed - bClosed || a.start.localeCompare(b.start);
}

export function useReservations() {
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [pitchNames, setPitchNames] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [removedCount, setRemovedCount] = useState(0);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    const ids = loadReservationIds();
    try {
      const [pitches, results] = await Promise.all([
        listPitches(),
        Promise.allSettled(ids.map((id) => getReservation(id))),
      ]);
      setPitchNames(Object.fromEntries(pitches.map((p) => [p.id, p.name])));

      const found: Reservation[] = [];
      const missing: number[] = [];
      let firstError: unknown = null;
      results.forEach((result, index) => {
        if (result.status === "fulfilled") found.push(result.value);
        else if (result.reason instanceof ApiError && result.reason.status === 404) missing.push(ids[index]);
        else firstError ??= result.reason;
      });

      if (missing.length) saveReservationIds(ids.filter((id) => !missing.includes(id)));
      setRemovedCount(missing.length);
      setReservations(found);
      if (firstError) setError(errorMessage(firstError));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const replace = useCallback(
    (updated: Reservation) =>
      setReservations((current) => current.map((r) => (r.id === updated.id ? updated : r))),
    [],
  );

  const sorted = useMemo(() => [...reservations].sort(byRelevance), [reservations]);
  const pitchName = (pitchId: number) => pitchNames[pitchId] ?? `Pitch #${pitchId}`;

  return {
    reservations: sorted,
    pitchName,
    loading,
    error,
    removedCount,
    dismissRemoved: () => setRemovedCount(0),
    reload,
    replace,
  };
}
