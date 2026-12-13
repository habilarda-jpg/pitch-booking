import { paymentRequest } from "./http";
import type { NewCard, Receipt, SavedCard, Wallet } from "./types";

export function listCards(): Promise<SavedCard[]> {
  return paymentRequest<SavedCard[]>("/v1/cards");
}

export function saveCard(card: NewCard): Promise<SavedCard> {
  return paymentRequest<SavedCard>("/v1/cards", { method: "POST", body: JSON.stringify(card) });
}

export function deleteCard(cardId: string): Promise<void> {
  return paymentRequest<void>(`/v1/cards/${encodeURIComponent(cardId)}`, { method: "DELETE" });
}

export function getWallet(): Promise<Wallet> {
  return paymentRequest<Wallet>("/v1/wallet");
}

export function topUp(cardId: string, amountKurus: number, idempotencyKey: string): Promise<Receipt> {
  return paymentRequest<Receipt>("/v1/wallet/top-ups", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({ card_id: cardId, amount_kurus: amountKurus }),
  });
}

export function newIdempotencyKey(): string {
  return `top-up-${crypto.randomUUID()}`;
}
