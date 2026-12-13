import { request } from "./http";
import type { NewPitch, Pitch, Slot } from "./types";

export function listPitches(): Promise<Pitch[]> {
  return request<Pitch[]>("/pitches");
}

export async function getPitch(pitchId: number): Promise<Pitch | undefined> {
  const pitches = await listPitches();
  return pitches.find((pitch) => pitch.id === pitchId);
}

export function listSlots(pitchId: number, day: string): Promise<Slot[]> {
  return request<Slot[]>(`/pitches/${pitchId}/slots?day=${encodeURIComponent(day)}`);
}

export function listMyPitches(): Promise<Pitch[]> {
  return request<Pitch[]>("/me/pitches");
}

export function registerPitch(data: NewPitch): Promise<Pitch> {
  return request<Pitch>("/pitches", { method: "POST", body: JSON.stringify(data) });
}

export function changePitchPrice(pitchId: number, hourlyPrice: string): Promise<Pitch> {
  return request<Pitch>(`/pitches/${pitchId}/price`, {
    method: "PATCH",
    body: JSON.stringify({ hourly_price: hourlyPrice }),
  });
}
