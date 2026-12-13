import { addDays } from "../../models/time";
import { dateParts, formatLongDate } from "../format";

interface DayPickerProps {
  day: string;
  today: string;
  quickDays: string[];
  onChange: (day: string) => void;
}

export function DayPicker({ day, today, quickDays, onChange }: DayPickerProps) {
  return (
    <div className="day-picker">
      <ul className="day-strip" aria-label="Choose a day">
        {quickDays.map((option) => {
          const parts = dateParts(option);
          const selected = option === day;
          return (
            <li key={option}>
              <button
                type="button"
                className="day-chip"
                aria-pressed={selected}
                aria-label={formatLongDate(option)}
                onClick={() => onChange(option)}
              >
                <span className="day-chip__weekday">{option === today ? "Today" : parts.weekday}</span>
                <span className="day-chip__day">{parts.day}</span>
                <span className="day-chip__month">{parts.month}</span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="day-picker__controls">
        <button
          type="button"
          className="icon-btn"
          onClick={() => onChange(addDays(day, -1))}
          disabled={day <= today}
          aria-label="Previous day"
        >
          ‹
        </button>
        <label className="day-picker__label" htmlFor="day">
          Other date
        </label>
        <input id="day" type="date" value={day} min={today} onChange={(e) => onChange(e.target.value)} />
        <button type="button" className="icon-btn" onClick={() => onChange(addDays(day, 1))} aria-label="Next day">
          ›
        </button>
      </div>
    </div>
  );
}
