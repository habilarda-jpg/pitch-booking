const TARIFFS = [
  { label: "Weekdays", hours: "09–18", factor: "×1.0", note: "base price" },
  { label: "Weekday evenings", hours: "18–24", factor: "×1.3", note: "peak hours" },
  { label: "Weekends", hours: "09–24", factor: "×1.5", note: "all day" },
];

export function TariffBoard() {
  return (
    <dl className="tariffs" aria-label="How prices work">
      {TARIFFS.map((tariff) => (
        <div className="tariffs__row" key={tariff.label}>
          <dt>
            <span className="tariffs__label">{tariff.label}</span>
            <span className="tariffs__hours">{tariff.hours}</span>
          </dt>
          <dd>
            <span className="tariffs__factor">{tariff.factor}</span>
            <span className="tariffs__note">{tariff.note}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}
