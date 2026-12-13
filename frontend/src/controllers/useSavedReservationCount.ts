import { useEffect, useState } from "react";

import { loadReservationIds, onSavedReservationsChange } from "../models/savedReservations";

export function useSavedReservationCount(): number {
  const [count, setCount] = useState(() => loadReservationIds().length);

  useEffect(() => onSavedReservationsChange(() => setCount(loadReservationIds().length)), []);

  return count;
}
