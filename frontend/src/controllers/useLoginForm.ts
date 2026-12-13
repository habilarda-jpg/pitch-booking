import { useState, type FormEvent } from "react";

import { signIn, signUp } from "../models/auth";
import { errorMessage } from "../models/http";

export type LoginMode = "signIn" | "signUp";

export const MIN_PASSWORD_LENGTH = 6;

export function useLoginForm(onSignedIn: () => void) {
  const [mode, setMode] = useState<LoginMode>("signIn");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmationSentTo, setConfirmationSentTo] = useState<string | null>(null);

  const switchMode = (next: LoginMode) => {
    setMode(next);
    setError(null);
    setConfirmationSentTo(null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    setConfirmationSentTo(null);
    try {
      if (mode === "signIn") {
        await signIn(email, password);
        onSignedIn();
      } else {
        const session = await signUp(email, password);
        if (session) onSignedIn();
        else {
          setConfirmationSentTo(email.trim());
          setMode("signIn");
          setPassword("");
        }
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSubmitting(false);
    }
  };

  return {
    mode,
    switchMode,
    email,
    setEmail,
    password,
    setPassword,
    submitting,
    error,
    confirmationSentTo,
    submit,
  };
}
