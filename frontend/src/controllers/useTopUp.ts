import { useEffect, useRef, useState, type FormEvent } from "react";

import { errorMessage } from "../models/http";
import { MAX_TOP_UP_LIRA, MIN_TOP_UP_LIRA, toKurus } from "../models/money";
import type { Receipt, SavedCard } from "../models/types";
import { newIdempotencyKey, topUp } from "../models/walletModel";
import { refreshWallet } from "../models/walletStore";

export const QUICK_AMOUNTS = [250, 500, 1000, 2000];

export function useTopUp(cards: SavedCard[], initialAmount: number | null, onTopUp?: (receipt: Receipt) => void) {
  const [cardId, setCardId] = useState("");
  const [amount, setAmountText] = useState(initialAmount ? String(initialAmount) : "");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const attemptKey = useRef<string | null>(null);

  useEffect(() => {
    if (!cards.some((card) => card.card_id === cardId)) setCardId(cards[0]?.card_id ?? "");
  }, [cards, cardId]);

  useEffect(() => {
    if (initialAmount) setAmountText(String(initialAmount));
  }, [initialAmount]);

  const setAmount = (value: string) => {
    attemptKey.current = null;
    setAmountText(value);
  };

  const chooseCard = (value: string) => {
    attemptKey.current = null;
    setCardId(value);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const lira = Number(amount);
    if (!cardId) {
      setError("Add a card first.");
      return;
    }
    if (!(lira >= MIN_TOP_UP_LIRA && lira <= MAX_TOP_UP_LIRA)) {
      setError(`Choose an amount between ${MIN_TOP_UP_LIRA} and ${MAX_TOP_UP_LIRA} TL.`);
      return;
    }
    attemptKey.current ??= newIdempotencyKey();
    setSubmitting(true);
    setError(null);
    setReceipt(null);
    try {
      const result = await topUp(cardId, toKurus(lira), attemptKey.current);
      attemptKey.current = null;
      setReceipt(result);
      await refreshWallet();
      onTopUp?.(result);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSubmitting(false);
    }
  };

  return {
    cardId,
    chooseCard,
    amount,
    setAmount,
    submitting,
    error,
    receipt,
    dismissReceipt: () => setReceipt(null),
    submit,
  };
}
