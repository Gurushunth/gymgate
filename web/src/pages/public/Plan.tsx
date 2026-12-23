import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { Chips, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { DietTemplate, WorkoutTemplate } from "@/lib/types";
import { LinkProblem, PublicFrame } from "./Pay";

interface PlanInfo {
  gym_name: string;
  member_name: string;
  workout: WorkoutTemplate | null;
  diet: DietTemplate | null;
}

function rest(sec?: number | null) {
  if (!sec) return "";
  return sec >= 60 ? `${Math.round(sec / 6) / 10} min rest` : `${sec}s rest`;
}

export default function PlanPage() {
  const { token = "" } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["plan", token],
    queryFn: () => api<PlanInfo>(`/public/plan/${token}`, { auth: false }),
    retry: false,
  });
  const [tab, setTab] = useState<"workout" | "diet">("workout");
  if (isLoading) return <Spinner />;
  if (error || !data) return <LinkProblem message={(error as Error)?.message ?? ""} />;

  return (
    <PublicFrame gym={data.gym_name}>
      <h1 className="mt-2 text-4xl font-bold">{data.member_name}'s plan</h1>
      <div className="mt-5">
        <Chips value={tab} onChange={setTab} options={[{ value: "workout", label: "Workout" }, { value: "diet", label: "Diet" }]} />
      </div>
      {tab === "workout" &&
        (data.workout ? (
          <div className="mt-4">
            <h2 className="text-3xl font-semibold">{data.workout.name}</h2>
            <p className="text-steel">Train the days in order, then start again.</p>
            {data.workout.days.map((d) => (
              <section key={d.day} className="mt-5">
                <h3 className="text-2xl font-semibold">{d.day}</h3>
                <ul className="mt-2 divide-y divide-line rounded-2xl bg-paper ring-1 ring-line">
                  {d.exercises.map((e, i) => (
                    <li key={i} className="flex items-baseline justify-between gap-3 px-4 py-3">
                      <span className="font-medium">{e.name}</span>
                      <span className="shrink-0 text-right text-sm text-steel tabular">
                        {e.sets ? `${e.sets} x ${e.reps ?? ""}` : e.reps}
                        <span className="block text-xs">{rest(e.rest_sec)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        ) : (
          <p className="mt-6 text-steel">Your coach hasn't assigned a workout yet.</p>
        ))}
      {tab === "diet" &&
        (data.diet ? (
          <div className="mt-4">
            <h2 className="text-3xl font-semibold">{data.diet.name}</h2>
            {data.diet.calorie_target && <p className="text-steel">About {data.diet.calorie_target} kcal a day</p>}
            <ol className="mt-4 space-y-3">
              {data.diet.meals.map((m, i) => (
                <li key={i} className="rounded-2xl bg-paper p-4 ring-1 ring-line">
                  <div className="flex items-baseline justify-between">
                    <span className="font-display text-xl font-semibold">{m.meal}</span>
                    {m.time && <span className="text-sm text-steel tabular">{m.time}</span>}
                  </div>
                  <ul className="mt-1 list-disc pl-5">
                    {m.items.map((it) => (
                      <li key={it}>{it}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          </div>
        ) : (
          <p className="mt-6 text-steel">Your coach hasn't assigned a diet chart yet.</p>
        ))}
    </PublicFrame>
  );
}
