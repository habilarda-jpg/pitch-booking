export const MIN_TOP_UP_LIRA = 10;
export const MAX_TOP_UP_LIRA = 20000;

export function toKurus(lira: number): number {
  return Math.round(lira * 100);
}

export function toLira(kurus: number): number {
  return kurus / 100;
}

export function topUpFor(missingLira: number): number {
  return Math.min(MAX_TOP_UP_LIRA, Math.max(MIN_TOP_UP_LIRA, Math.ceil(missingLira)));
}
