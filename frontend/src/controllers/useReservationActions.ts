import { useState } from "react";

import { errorMessage, insufficientBalance, isPaymentUnavailable, type Shortfall } from "../models/http";
import { topUpFor } from "../models/money";
import { cancelReservation, getReservation, payReservation } from "../models/reservationModel";
import type { Reservation } from "../models/types";
import { refreshWallet } from "../models/walletStore";

type Busy = "pay" | "cancel" | null;
type Message = { kind: "success" | "error"; text: string };

export function useReservationActions(reservation: Reservation, onChange: (r: Reservation) => void) {
  const [busy, setBusy] = useState<Busy>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [paymentUnavailable, setPaymentUnavailable] = useState<string | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);
  const [toppingUp, setToppingUp] = useState(false);
  const [toppedUp, setToppedUp] = useState(false);
  const [confirmingCancel, setConfirmingCancel] = useState(false);

  const canPay = reservation.status === "PENDING";
  const canCancel = reservation.status === "PENDING" || reservation.status === "CONFIRMED";

  const pay = async () => {
    setBusy("pay");
    setMessage(null);
    try {
      onChange(await payReservation(reservation.id));
      setPaymentUnavailable(null);
      setShortfall(null);
      setToppingUp(false);
      setToppedUp(false);
      setMessage({ kind: "success", text: "Paid from your balance. Your reservation is confirmed." });
      void refreshWallet();
    } catch (e) {
      const missing = insufficientBalance(e);
      if (missing) {
        setShortfall(missing);
        setToppedUp(false);
        setPaymentUnavailable(null);
      } else if (isPaymentUnavailable(e)) {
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

  const cancel = async () => {
    const wasPaid = reservation.status === "CONFIRMED";
    setBusy("cancel");
    setMessage(null);
    try {
      onChange(await cancelReservation(reservation.id));
      setPaymentUnavailable(null);
      setShortfall(null);
      setMessage({
        kind: "success",
        text: wasPaid
          ? "Reservation cancelled and the full amount was refunded to your balance."
          : "Reservation cancelled. The slot is free for others again.",
      });
      if (wasPaid) void refreshWallet();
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
    busy,
    message,
    dismissMessage: () => setMessage(null),
    paymentUnavailable,
    shortfall,
    missingAmount: shortfall ? topUpFor(shortfall.required - shortfall.balance) : null,
    toppingUp,
    openTopUp: () => setToppingUp(true),
    closeTopUp: () => setToppingUp(false),
    toppedUp,
    afterTopUp: () => {
      setToppingUp(false);
      setToppedUp(true);
    },
    pay: () => void pay(),
    canPay,
    canCancel,
    confirmingCancel,
    askCancel: () => setConfirmingCancel(true),
    keepReservation: () => setConfirmingCancel(false),
    cancel: () => void cancel(),
    refresh,
  };
}
