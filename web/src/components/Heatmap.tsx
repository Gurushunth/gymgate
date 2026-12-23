import { useEffect, useMemo, useRef } from "react";
import { cn } from "./ui";

const DAY_MS = 86_400_000;
const parse = (iso: string) => new Date(iso + "T00:00:00Z");
const iso = (d: Date) => d.toISOString().slice(0, 10);

/** Attendance calendar: one column per week (Mon at the top), plate green for days trained. */
export function Heatmap({ start, end, dates, workingDays, joinedOn }: { start: string; end: string; dates: string[]; workingDays: number[]; joinedOn: string }) {
  const { weeks, months } = useMemo(() => {
    const attended = new Set(dates);
    const s = parse(start);
    const e = parse(end);
    const mondayOffset = (s.getUTCDay() + 6) % 7;
    const first = new Date(s.getTime() - mondayOffset * DAY_MS);
    const weeks: { date: string; state: "on" | "off" | "missed" | "none" }[][] = [];
    const months: { col: number; label: string }[] = [];
    for (let d = first, col = 0; d <= e; col++) {
      const week = [];
      for (let i = 0; i < 7; i++, d = new Date(d.getTime() + DAY_MS)) {
        const key = iso(d);
        const weekday = (d.getUTCDay() + 6) % 7;
        let state: "on" | "off" | "missed" | "none" = "none";
        if (d >= s && d <= e && key >= joinedOn) {
          state = attended.has(key) ? "on" : workingDays.includes(weekday) ? (key === end ? "none" : "missed") : "off";
        }
        if (d.getUTCDate() === 1 && d >= s) months.push({ col, label: d.toLocaleDateString("en-IN", { month: "short", timeZone: "UTC" }) });
        week.push({ date: key, state });
      }
      weeks.push(week);
    }
    return { weeks, months };
  }, [start, end, dates, workingDays, joinedOn]);

  // Show the most recent weeks first on narrow screens.
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (scroller.current) scroller.current.scrollLeft = scroller.current.scrollWidth;
  }, [weeks.length]);

  return (
    <div ref={scroller} className="overflow-x-auto pb-1">
      <div className="inline-block">
        <div className="relative mb-1 h-4 text-xs text-steel">
          {months.map((m) => (
            <span key={m.col + m.label} className="absolute" style={{ left: m.col * 16 }}>
              {m.label}
            </span>
          ))}
        </div>
        <div className="flex gap-1" role="img" aria-label={`Attendance: ${dates.length} days trained`}>
          {weeks.map((w, i) => (
            <div key={i} className="flex flex-col gap-1">
              {w.map((d) => (
                <span
                  key={d.date}
                  title={`${d.date}${d.state === "on" ? ", trained" : d.state === "missed" ? ", missed" : ""}`}
                  className={cn(
                    "size-3 rounded-[3px]",
                    d.state === "on" && "bg-plate-green",
                    d.state === "missed" && "bg-line",
                    d.state === "off" && "bg-transparent ring-1 ring-line ring-inset",
                    d.state === "none" && "bg-transparent",
                  )}
                />
              ))}
            </div>
          ))}
        </div>
      </div>
      <div className="mt-2 flex items-center gap-4 text-xs text-steel">
        <span className="inline-flex items-center gap-1.5"><span className="size-3 rounded-[3px] bg-plate-green" /> trained</span>
        <span className="inline-flex items-center gap-1.5"><span className="size-3 rounded-[3px] bg-line" /> missed</span>
        <span className="inline-flex items-center gap-1.5"><span className="size-3 rounded-[3px] ring-1 ring-line ring-inset" /> gym closed</span>
      </div>
    </div>
  );
}
