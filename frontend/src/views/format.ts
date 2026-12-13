import { parseLocalDate } from "../models/time";

const currency = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

export function formatPrice(amount: string | number): string {
  return currency.format(Number(amount));
}

export function formatTime(isoDateTime: string): string {
  return isoDateTime.slice(11, 16);
}

export function formatDate(isoDateOrDateTime: string): string {
  return parseLocalDate(isoDateOrDateTime).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function formatLongDate(isoDateOrDateTime: string): string {
  return parseLocalDate(isoDateOrDateTime).toLocaleDateString("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

export function dateParts(isoDateOrDateTime: string) {
  const date = parseLocalDate(isoDateOrDateTime);
  return {
    weekday: date.toLocaleDateString("en-GB", { weekday: "short" }),
    day: String(date.getDate()),
    month: date.toLocaleDateString("en-GB", { month: "short" }),
  };
}

export function formatCountdown(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

export function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}
