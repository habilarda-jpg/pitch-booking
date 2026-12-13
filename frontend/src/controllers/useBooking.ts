import { useMemo, useState, type FormEvent } from "react";

import { ApiError, errorMessage } from "../models/http";
import { createReservation } from "../models/reservationModel";
import { loadEmail, rememberReservation, saveEmail } from "../models/savedReservations";
import { isPast } from "../models/time";
import type { Reservation, Slot } from "../models/types";

export const MAX_HOURS = 3;

export function isBookable(slot: Slot): boolean {
  return slot.available && !isPast(slot.start);
}

export function useBooking(pitchId: number, slots: Slot[], reloadSlots: () => void) {
  const [selectedStart, setSelectedStart] = useState<string | null>(null);
  const [hours, setHours] = useState(1);
  const [email, setEmail] = useState(loadEmail);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<Reservation | null>(null);

  const selectedIndex = slots.findIndex((slot) => slot.start === selectedStart);
  const selectedSlot = selectedIndex >= 0 ? slots[selectedIndex] : null;

  const maxHours = useMemo(() => {
    if (selectedIndex < 0) return 1;
    let count = 0;
    while (count < MAX_HOURS && slots[selectedIndex + count] && isBookable(slots[selectedIndex + count])) {
      count += 1;
    }
    return Math.max(count, 1);
  }, [slots, selectedIndex]);

  const chosenSlots = selectedIndex >= 0 ? slots.slice(selectedIndex, selectedIndex + hours) : [];
  const total = chosenSlots.reduce((sum, slot) => sum + Number(slot.price), 0);
  const endTime = chosenSlots.length ? chosenSlots[chosenSlots.length - 1].end : null;

  const isInSelection = (index: number) =>
    selectedIndex >= 0 && index >= selectedIndex && index < selectedIndex + hours;

  const selectSlot = (slot: Slot) => {
    setSelectedStart(slot.start === selectedStart ? null : slot.start);
    setHours(1);
    setError(null);
    setCreated(null);
  };

  const clearSelection = () => {
    setSelectedStart(null);
    setError(null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedSlot) return;
    setSubmitting(true);
    setError(null);
    try {
      const reservation = await createReservation({
        pitch_id: pitchId,
        customer_email: email.trim(),
        start: selectedSlot.start,
        hours,
      });
      rememberReservation(reservation.id);
      saveEmail(email.trim());
      setCreated(reservation);
      setSelectedStart(null);
      reloadSlots();
    } catch (e) {
      setError(errorMessage(e));
      if (e instanceof ApiError && e.status === 409) reloadSlots();
    } finally {
      setSubmitting(false);
    }
  };

  return {
    selectedSlot,
    selectedStart,
    hours: Math.min(hours, maxHours),
    setHours,
    maxHours,
    email,
    setEmail,
    total,
    endTime,
    submitting,
    error,
    created,
    dismissCreated: () => setCreated(null),
    isInSelection,
    selectSlot,
    clearSelection,
    submit,
  };
}
