import { useCallback, useEffect, useMemo, useState } from "react";

import { errorMessage } from "../models/http";
import { listPitches } from "../models/pitchModel";
import { listMyReservations } from "../models/reservationModel";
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

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pitches, mine] = await Promise.all([listPitches(), listMyReservations()]);
      setPitchNames(Object.fromEntries(pitches.map((p) => [p.id, p.name])));
      setReservations(mine);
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
    reload,
    replace,
  };
}
