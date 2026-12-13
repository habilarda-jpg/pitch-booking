export function parseLocalDate(isoDate: string): Date {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function toIsoDate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function todayIso(): string {
  return toIsoDate(new Date());
}

export function addDays(isoDate: string, days: number): string {
  const date = parseLocalDate(isoDate);
  date.setDate(date.getDate() + days);
  return toIsoDate(date);
}

export function isPast(isoDateTime: string, now: number = Date.now()): boolean {
  return new Date(isoDateTime).getTime() < now;
}

export function secondsUntil(isoDateTime: string, now: number = Date.now()): number {
  return Math.max(0, Math.floor((new Date(isoDateTime).getTime() - now) / 1000));
}
