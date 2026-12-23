import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, UserPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { useMembers } from "@/components/MemberPicker";
import { Avatar, Button, Chips, Empty, ErrorNote, Field, Input, PageTitle, Panel, Select, Sheet, Spinner, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import type { DietTemplate, Exercise, Meal, WorkoutTemplate } from "@/lib/types";

const DIET_LABEL = { veg: "Vegetarian", "non-veg": "Non-veg", eggetarian: "Eggetarian", vegan: "Vegan" };

type Kind = "workouts" | "diets";

function blankWorkout(): Omit<WorkoutTemplate, "id"> {
  return { name: "", split_type: "Custom", level: "beginner", days: [{ day: "Day 1", exercises: [{ name: "", sets: 3, reps: "10" }] }] };
}
function blankDiet(): Omit<DietTemplate, "id"> {
  return { name: "", diet_type: "veg", calorie_target: 2000, meals: [{ meal: "Breakfast", time: "08:00", items: [] }] };
}

function WorkoutEditor({ value, onChange }: { value: Omit<WorkoutTemplate, "id">; onChange: (v: Omit<WorkoutTemplate, "id">) => void }) {
  const setDay = (i: number, patch: Partial<WorkoutTemplate["days"][number]>) =>
    onChange({ ...value, days: value.days.map((d, j) => (j === i ? { ...d, ...patch } : d)) });
  const setEx = (i: number, k: number, patch: Partial<Exercise>) =>
    setDay(i, { exercises: value.days[i]!.exercises.map((e, j) => (j === k ? { ...e, ...patch } : e)) });
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Name" className="sm:col-span-3">
          <Input value={value.name} onChange={(e) => onChange({ ...value, name: e.target.value })} required placeholder="Push Pull Legs" />
        </Field>
        <Field label="Split">
          <Input value={value.split_type} onChange={(e) => onChange({ ...value, split_type: e.target.value })} />
        </Field>
        <Field label="Level">
          <Select value={value.level ?? ""} onChange={(e) => onChange({ ...value, level: e.target.value })}>
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
          </Select>
        </Field>
      </div>
      {value.days.map((d, i) => (
        <div key={i} className="rounded-2xl border border-line p-3">
          <div className="flex gap-2">
            <Input value={d.day} onChange={(e) => setDay(i, { day: e.target.value })} aria-label="Day name" className="font-semibold" />
            <Button type="button" variant="ghost" size="sm" aria-label="Remove day" onClick={() => onChange({ ...value, days: value.days.filter((_, j) => j !== i) })}>
              <Trash2 className="size-4" />
            </Button>
          </div>
          <div className="mt-2 space-y-2">
            {d.exercises.map((ex, k) => (
              <div key={k} className="grid grid-cols-[1fr_3.5rem_4.5rem_auto] gap-1.5">
                <Input value={ex.name} onChange={(e) => setEx(i, k, { name: e.target.value })} placeholder="Exercise" aria-label="Exercise" className="h-10" />
                <Input value={ex.sets ?? ""} inputMode="numeric" onChange={(e) => setEx(i, k, { sets: Number(e.target.value) || null })} placeholder="Sets" aria-label="Sets" className="h-10 px-2 text-center" />
                <Input value={ex.reps ?? ""} onChange={(e) => setEx(i, k, { reps: e.target.value })} placeholder="Reps" aria-label="Reps" className="h-10 px-2 text-center" />
                <button type="button" className="px-1 text-steel" aria-label="Remove exercise" onClick={() => setDay(i, { exercises: d.exercises.filter((_, j) => j !== k) })}>
                  <Trash2 className="size-4" />
                </button>
              </div>
            ))}
          </div>
          <button type="button" className="mt-2 text-sm font-semibold text-plate-blue" onClick={() => setDay(i, { exercises: [...d.exercises, { name: "", sets: 3, reps: "10" }] })}>
            Add exercise
          </button>
        </div>
      ))}
      <Button type="button" variant="secondary" size="sm" onClick={() => onChange({ ...value, days: [...value.days, { day: `Day ${value.days.length + 1}`, exercises: [] }] })}>
        <Plus className="size-4" aria-hidden /> Add day
      </Button>
    </div>
  );
}

function DietEditor({ value, onChange }: { value: Omit<DietTemplate, "id">; onChange: (v: Omit<DietTemplate, "id">) => void }) {
  const setMeal = (i: number, patch: Partial<Meal>) => onChange({ ...value, meals: value.meals.map((m, j) => (j === i ? { ...m, ...patch } : m)) });
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Name" className="sm:col-span-3">
          <Input value={value.name} onChange={(e) => onChange({ ...value, name: e.target.value })} required placeholder="Vegetarian 2000 kcal" />
        </Field>
        <Field label="Type">
          <Select value={value.diet_type} onChange={(e) => onChange({ ...value, diet_type: e.target.value as DietTemplate["diet_type"] })}>
            {Object.entries(DIET_LABEL).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </Select>
        </Field>
        <Field label="Calories a day">
          <Input inputMode="numeric" value={value.calorie_target ?? ""} onChange={(e) => onChange({ ...value, calorie_target: Number(e.target.value) || null })} />
        </Field>
      </div>
      {value.meals.map((m, i) => (
        <div key={i} className="rounded-2xl border border-line p-3">
          <div className="grid grid-cols-[1fr_6rem_auto] gap-2">
            <Input value={m.meal} onChange={(e) => setMeal(i, { meal: e.target.value })} aria-label="Meal" className="font-semibold" />
            <Input type="time" value={m.time ?? ""} onChange={(e) => setMeal(i, { time: e.target.value })} aria-label="Time" className="px-2" />
            <Button type="button" variant="ghost" size="sm" aria-label="Remove meal" onClick={() => onChange({ ...value, meals: value.meals.filter((_, j) => j !== i) })}>
              <Trash2 className="size-4" />
            </Button>
          </div>
          <Textarea className="mt-2" rows={3} placeholder={"One item per line\n3 idli\nsambar"} value={m.items.join("\n")} onChange={(e) => setMeal(i, { items: e.target.value.split("\n") })} aria-label="Items" />
        </div>
      ))}
      <Button type="button" variant="secondary" size="sm" onClick={() => onChange({ ...value, meals: [...value.meals, { meal: "Meal", time: "", items: [] }] })}>
        <Plus className="size-4" aria-hidden /> Add meal
      </Button>
    </div>
  );
}

function AssignSheet({ target, onClose }: { target: { kind: Kind; id: string; name: string } | null; onClose: () => void }) {
  const { data: members = [] } = useMembers();
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [notify, setNotify] = useState(true);
  const [q, setQ] = useState("");
  const qc = useQueryClient();
  useEffect(() => setPicked(new Set()), [target?.id]);
  const m = useMutation({
    mutationFn: () =>
      api<{ assigned: number }>("/programs/assign", {
        method: "POST",
        json: {
          member_ids: [...picked],
          [target!.kind === "workouts" ? "workout_template_id" : "diet_template_id"]: target!.id,
          notify,
        },
      }),
    onSuccess: (r) => {
      toast.success(`${target!.name} assigned to ${r.assigned} member${r.assigned > 1 ? "s" : ""}`, {
        description: notify ? "They'll get a WhatsApp link to their plan." : undefined,
      });
      void qc.invalidateQueries({ queryKey: ["programs"] });
      onClose();
    },
  });
  const list = members.filter((x) => x.status !== "archived" && x.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <Sheet open={!!target} onOpenChange={(o) => !o && onClose()} title={`Assign ${target?.name ?? ""}`} description="Replaces each member's current plan of this kind.">
      <Input placeholder="Search members" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search members" />
      <ul className="mt-2 max-h-[40dvh] divide-y divide-line overflow-y-auto px-1">
        {list.map((x) => (
          <li key={x.id}>
            <label className="flex cursor-pointer items-center gap-3 py-2">
              <input type="checkbox" className="size-5 accent-plate-blue" checked={picked.has(x.id)}
                onChange={(e) => setPicked((s) => { const n = new Set(s); if (e.target.checked) n.add(x.id); else n.delete(x.id); return n; })} />
              <Avatar name={x.name} status={x.membership.status} size={32} />
              <span className="font-medium">{x.name}</span>
            </label>
          </li>
        ))}
      </ul>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" className="size-5 accent-plate-blue" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
        Send each member their plan on WhatsApp
      </label>
      <ErrorNote error={m.error} />
      <Button className="mt-4 w-full" disabled={!picked.size} busy={m.isPending} onClick={() => m.mutate()}>
        Assign to {picked.size || ""} member{picked.size === 1 ? "" : "s"}
      </Button>
    </Sheet>
  );
}

export default function ProgramsPage() {
  const qc = useQueryClient();
  const [kind, setKind] = useState<Kind>("workouts");
  const [editing, setEditing] = useState<{ id?: string; workout?: Omit<WorkoutTemplate, "id">; diet?: Omit<DietTemplate, "id"> } | null>(null);
  const [assigning, setAssigning] = useState<{ kind: Kind; id: string; name: string } | null>(null);
  const workouts = useQuery({ queryKey: ["programs", "workouts"], queryFn: () => api<WorkoutTemplate[]>("/programs/workouts") });
  const diets = useQuery({ queryKey: ["programs", "diets"], queryFn: () => api<DietTemplate[]>("/programs/diets") });

  const save = useMutation({
    mutationFn: () => {
      const isW = !!editing?.workout;
      const body = isW
        ? editing!.workout
        : { ...editing!.diet!, meals: editing!.diet!.meals.map((m) => ({ ...m, items: m.items.map((x) => x.trim()).filter(Boolean) })) };
      const path = `/programs/${isW ? "workouts" : "diets"}${editing!.id ? `/${editing!.id}` : ""}`;
      return api(path, { method: editing!.id ? "PUT" : "POST", json: body });
    },
    onSuccess: () => {
      toast.success("Template saved");
      void qc.invalidateQueries({ queryKey: ["programs"] });
      setEditing(null);
    },
  });
  const remove = useMutation({
    mutationFn: () => api(`/programs/${editing?.workout ? "workouts" : "diets"}/${editing!.id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Template deleted");
      void qc.invalidateQueries({ queryKey: ["programs"] });
      setEditing(null);
    },
  });

  const loading = kind === "workouts" ? workouts.isLoading : diets.isLoading;

  return (
    <div>
      <PageTitle
        title="Programs"
        sub="Ready-made workouts and diet charts to hand out."
        action={
          <Button onClick={() => setEditing(kind === "workouts" ? { workout: blankWorkout() } : { diet: blankDiet() })}>
            <Plus className="size-5" aria-hidden /> New
          </Button>
        }
      />
      <div className="mt-5">
        <Chips value={kind} onChange={setKind} options={[{ value: "workouts", label: "Workouts" }, { value: "diets", label: "Diet charts" }]} />
      </div>
      <div className="mt-4 space-y-3">
        {loading && <Spinner />}
        {kind === "workouts" &&
          workouts.data?.map((t) => (
            <Panel key={t.id} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <button className="text-left" onClick={() => setEditing({ id: t.id, workout: { name: t.name, split_type: t.split_type, level: t.level, days: t.days } })}>
                  <div className="font-display text-2xl font-semibold">{t.name}</div>
                  <div className="text-sm text-steel">
                    {t.days.length} days: {t.days.map((d) => d.day).join(", ")}
                  </div>
                </button>
                <Button size="sm" variant="secondary" onClick={() => setAssigning({ kind, id: t.id, name: t.name })}>
                  <UserPlus className="size-4" aria-hidden /> Assign
                </Button>
              </div>
              <div className="mt-2 text-sm text-steel">{t.assigned ? `${t.assigned} members on this` : "Not assigned yet"}</div>
            </Panel>
          ))}
        {kind === "diets" &&
          diets.data?.map((t) => (
            <Panel key={t.id} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <button className="text-left" onClick={() => setEditing({ id: t.id, diet: { name: t.name, diet_type: t.diet_type, calorie_target: t.calorie_target, meals: t.meals } })}>
                  <div className="font-display text-2xl font-semibold">{t.name}</div>
                  <div className="text-sm text-steel">
                    {DIET_LABEL[t.diet_type]}, {t.meals.length} meals{t.calorie_target ? `, ${t.calorie_target} kcal` : ""}
                  </div>
                </button>
                <Button size="sm" variant="secondary" onClick={() => setAssigning({ kind, id: t.id, name: t.name })}>
                  <UserPlus className="size-4" aria-hidden /> Assign
                </Button>
              </div>
              <div className="mt-2 text-sm text-steel">{t.assigned ? `${t.assigned} members on this` : "Not assigned yet"}</div>
            </Panel>
          ))}
        {!loading && (kind === "workouts" ? workouts.data : diets.data)?.length === 0 && (
          <Empty title="No templates yet">Create one and assign it to members in a couple of taps.</Empty>
        )}
      </div>

      <Sheet open={!!editing} onOpenChange={(o) => !o && setEditing(null)} title={editing?.id ? "Edit template" : "New template"}>
        {editing && (
          <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            {editing.workout ? (
              <WorkoutEditor value={editing.workout} onChange={(w) => setEditing({ ...editing, workout: w })} />
            ) : (
              <DietEditor value={editing.diet!} onChange={(d) => setEditing({ ...editing, diet: d })} />
            )}
            <ErrorNote error={save.error} />
            <div className="mt-5 flex gap-2">
              {editing.id && (
                <Button type="button" variant="ghost" className="text-plate-red" busy={remove.isPending} onClick={() => remove.mutate()}>
                  Delete
                </Button>
              )}
              <Button type="submit" className="flex-1" busy={save.isPending}>Save template</Button>
            </div>
          </form>
        )}
      </Sheet>
      <AssignSheet target={assigning} onClose={() => setAssigning(null)} />
    </div>
  );
}
