import { useCallback, useEffect, useState, type FormEvent } from "react";

import { errorMessage } from "../models/http";
import { changePitchPrice, listMyPitches, registerPitch } from "../models/pitchModel";
import type { Pitch } from "../models/types";

type Message = { kind: "success" | "error"; text: string };

export function useMyPitches() {
  const [pitches, setPitches] = useState<Pitch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPitches(await listMyPitches());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const register = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setMessage(null);
    try {
      const pitch = await registerPitch({ name: name.trim(), hourly_price: price.trim() });
      setPitches((current) => [...current, pitch]);
      setName("");
      setPrice("");
      setMessage({ kind: "success", text: `${pitch.name} is registered and open for bookings.` });
    } catch (e) {
      setMessage({ kind: "error", text: errorMessage(e) });
    } finally {
      setSubmitting(false);
    }
  };

  const replace = useCallback(
    (updated: Pitch) => setPitches((current) => current.map((p) => (p.id === updated.id ? updated : p))),
    [],
  );

  return {
    pitches,
    loading,
    error,
    reload,
    name,
    setName,
    price,
    setPrice,
    submitting,
    message,
    dismissMessage: () => setMessage(null),
    register,
    replace,
  };
}

export function usePriceEditor(pitch: Pitch, onSaved: (pitch: Pitch) => void) {
  const [price, setPrice] = useState(String(Number(pitch.hourly_price)));
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      const updated = await changePitchPrice(pitch.id, price.trim());
      onSaved(updated);
      setMessage({ kind: "success", text: "Price updated. New bookings use it right away." });
    } catch (e) {
      setMessage({ kind: "error", text: errorMessage(e) });
    } finally {
      setSaving(false);
    }
  };

  const unchanged = Number(price) === Number(pitch.hourly_price);

  return { price, setPrice, saving, message, dismissMessage: () => setMessage(null), save, unchanged };
}
