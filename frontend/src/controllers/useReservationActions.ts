import { useState, type FormEvent } from "react";

import { errorMessage, isPaymentUnavailable } from "../models/http";
import { cancelReservation, getReservation, payReservation } from "../models/reservationModel";
import type { Reservation } from "../models/types";

export const TEST_CARD = "4242 4242 4242 4242";
export const DECLINED_CARD = "4000 0000 0000 0002";

type Busy = "pay" | "cancel" | null;
type Message = { kind: "success" | "error"; text: string };

export function useReservationActions(reservation: Reservation, onChange: (r: Reservation) => void) {
  const [cardNumber, setCardNumber] = useState("");
  const [busy, setBusy] = useState<Busy>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [paymentUnavailable, setPaymentUnavailable] = useState<string | null>(null);
  const [confirmingCancel, setConfirmingCancel] = useState(false);

  const canPay = reservation.status === "PENDING";
  const canCancel = reservation.status === "PENDING" || reservation.status === "CONFIRMED";

  const attemptPayment = async () => {
    setBusy("pay");
    setMessage(null);
    try {
      onChange(await payReservation(reservation.id, cardNumber.replace(/\s+/g, "")));
      setCardNumber("");
      setPaymentUnavailable(null);
      setMessage({ kind: "success", text: "Payment received. Your reservation is confirmed." });
    } catch (e) {
      if (isPaymentUnavailable(e)) {
        setPaymentUnavailable(errorMessage(e));
      } else {
        setPaymentUnavailable(null);
        setMessage({ kind: "error", text: errorMessage(e) });
        void refresh();
      }
    } finally {
      setBusy(null);
    }
  };

  const pay = (event: FormEvent) => {
    event.preventDefault();
    void attemptPayment();
  };

  const cancel = async () => {
    setBusy("cancel");
    setMessage(null);
    try {
      onChange(await cancelReservation(reservation.id));
      setPaymentUnavailable(null);
      setMessage({ kind: "success", text: "Reservation cancelled. The slot is free for others again." });
    } catch (e) {
      setMessage({ kind: "error", text: errorMessage(e) });
    } finally {
      setBusy(null);
      setConfirmingCancel(false);
    }
  };

  const refresh = async () => {
    try {
      onChange(await getReservation(reservation.id));
    } catch {
      return;
    }
  };

  return {
    cardNumber,
    setCardNumber,
    fillTestCard: () => setCardNumber(TEST_CARD),
    busy,
    message,
    dismissMessage: () => setMessage(null),
    paymentUnavailable,
    pay,
    retryPayment: () => void attemptPayment(),
    canPay,
    canCancel,
    confirmingCancel,
    askCancel: () => setConfirmingCancel(true),
    keepReservation: () => setConfirmingCancel(false),
    cancel: () => void cancel(),
    refresh,
  };
}
