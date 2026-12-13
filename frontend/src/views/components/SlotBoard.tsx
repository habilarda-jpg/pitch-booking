import { isBookable } from "../../controllers/useBooking";
import { isPast } from "../../models/time";
import type { Slot } from "../../models/types";
import { formatPrice, formatTime } from "../format";

interface SlotBoardProps {
  slots: Slot[];
  selectedStart: string | null;
  isInSelection: (index: number) => boolean;
  onSelect: (slot: Slot) => void;
}

const GROUPS = [
  { title: "Day", hint: "09:00–18:00", from: 9, to: 18 },
  { title: "Evening", hint: "18:00–24:00", from: 18, to: 24 },
];

function hourOf(slot: Slot): number {
  return Number(slot.start.slice(11, 13));
}

export function SlotBoard({ slots, selectedStart, isInSelection, onSelect }: SlotBoardProps) {
  return (
    <div className="slot-board">
      {GROUPS.map((group) => (
        <section className="slot-group" key={group.title} aria-labelledby={`group-${group.title}`}>
          <h3 className="slot-group__title" id={`group-${group.title}`}>
            {group.title} <span className="slot-group__hint">{group.hint}</span>
          </h3>
          <ul className="slot-grid">
            {slots.map((slot, index) => {
              const hour = hourOf(slot);
              if (hour < group.from || hour >= group.to) return null;
              const bookable = isBookable(slot);
              const tag = !slot.available ? "Booked" : isPast(slot.start) ? "Past" : null;
              const state = !bookable ? "off" : isInSelection(index) ? "selected" : "free";
              return (
                <li key={slot.start}>
                  <button
                    type="button"
                    className={`slot slot--${state}`}
                    disabled={!bookable}
                    aria-pressed={bookable ? slot.start === selectedStart : undefined}
                    aria-label={`${formatTime(slot.start)} to ${formatTime(slot.end)}, ${formatPrice(slot.price)}${tag ? `, ${tag}` : ""}`}
                    onClick={() => onSelect(slot)}
                  >
                    <span className="slot__time">{formatTime(slot.start)}</span>
                    <span className="slot__price">{tag ?? formatPrice(slot.price)}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
