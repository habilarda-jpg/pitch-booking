import { useCallback, useEffect, useState, type FormEvent } from "react";

import { errorMessage } from "../models/http";
import type { SavedCard } from "../models/types";
import { deleteCard, listCards, saveCard } from "../models/walletModel";

export const TEST_CARD = "4242 4242 4242 4242";
export const DECLINED_CARD = "4000 0000 0000 0002";

type Message = { kind: "success" | "error"; text: string };

export function expiryYears(from: number = new Date().getFullYear()): number[] {
  return Array.from({ length: 12 }, (_, i) => from + i);
}

export function useCards() {
  const [cards, setCards] = useState<SavedCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cardNumber, setCardNumber] = useState("");
  const [holderName, setHolderName] = useState("");
  const [expiryMonth, setExpiryMonth] = useState(12);
  const [expiryYear, setExpiryYear] = useState(new Date().getFullYear() + 3);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setCards(await listCards());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const add = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      const card = await saveCard({
        card_number: cardNumber.replace(/\s+/g, ""),
        holder_name: holderName.trim(),
        expiry_month: expiryMonth,
        expiry_year: expiryYear,
      });
      setCards((current) => [...current, card]);
      setCardNumber("");
      setMessage({ kind: "success", text: `${card.brand} ${card.masked} saved. Only the last four digits are kept.` });
    } catch (e) {
      setMessage({ kind: "error", text: errorMessage(e) });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (card: SavedCard) => {
    setRemoving(card.card_id);
    setMessage(null);
    try {
      await deleteCard(card.card_id);
      setCards((current) => current.filter((c) => c.card_id !== card.card_id));
      setMessage({ kind: "success", text: `${card.masked} removed.` });
    } catch (e) {
      setMessage({ kind: "error", text: errorMessage(e) });
    } finally {
      setRemoving(null);
    }
  };

  return {
    cards,
    loading,
    error,
    reload,
    form: {
      cardNumber,
      setCardNumber,
      holderName,
      setHolderName,
      expiryMonth,
      setExpiryMonth,
      expiryYear,
      setExpiryYear,
      fillTestCard: () => setCardNumber(TEST_CARD),
      fillDeclinedCard: () => setCardNumber(DECLINED_CARD),
    },
    saving,
    removing,
    message,
    dismissMessage: () => setMessage(null),
    add,
    remove: (card: SavedCard) => void remove(card),
  };
}
