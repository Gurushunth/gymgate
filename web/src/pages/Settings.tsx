import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { usePlans } from "@/components/PaymentSheet";
import { Button, ErrorNote, Field, Input, PageTitle, Panel, Section, Select, Sheet, Spinner, cn } from "@/components/ui";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ago, rupees, WEEKDAYS } from "@/lib/format";
import type { Camera, Gym, Plan } from "@/lib/types";

function GymForm({ gym }: { gym: Gym }) {
  const qc = useQueryClient();
  const { refresh } = useAuth();
  const [g, setG] = useState(gym);
  useEffect(() => setG(gym), [gym]);
  const save = useMutation({
    mutationFn: () =>
      api<Gym>("/settings/gym", {
        method: "PATCH",
        json: {
          name: g.name,
          address: g.address,
          phone: g.phone,
          opening_time: g.opening_time,
          closing_time: g.closing_time,
          working_days: g.working_days,
          upi_id: g.upi_id || null,
          upi_payee_name: g.upi_payee_name || null,
          reminder_days_before: Number(g.reminder_days_before),
          grace_days: Number(g.grace_days),
          match_threshold: Number(g.match_threshold),
          cooldown_minutes: Number(g.cooldown_minutes),
          max_visit_minutes: Number(g.max_visit_minutes),
          snapshot_retention_days: Number(g.snapshot_retention_days),
        },
      }),
    onSuccess: () => {
      toast.success("Settings saved");
      void qc.invalidateQueries();
      void refresh();
    },
  });
  const set = <K extends keyof Gym>(k: K, v: Gym[K]) => setG((x) => ({ ...x, [k]: v }));
  const toggleDay = (d: number) =>
    set("working_days", g.working_days.includes(d) ? g.working_days.filter((x) => x !== d) : [...g.working_days, d].sort());

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-8">
      <Section title="Gym" className="mt-6">
        <div className="space-y-4">
          <Field label="Gym name">
            <Input value={g.name} onChange={(e) => set("name", e.target.value)} required />
          </Field>
          <Field label="Address">
            <Input value={g.address ?? ""} onChange={(e) => set("address", e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Opens at">
              <Input type="time" value={g.opening_time} onChange={(e) => set("opening_time", e.target.value)} />
            </Field>
            <Field label="Closes at" hint="Anyone still checked in is checked out at closing.">
              <Input type="time" value={g.closing_time} onChange={(e) => set("closing_time", e.target.value)} />
            </Field>
          </div>
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">Open on</legend>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((d, i) => (
                <button
                  type="button"
                  key={d}
                  aria-pressed={g.working_days.includes(i)}
                  onClick={() => toggleDay(i)}
                  className={cn(
                    "h-10 w-12 rounded-xl border font-semibold",
                    g.working_days.includes(i) ? "border-rubber bg-rubber text-chalk" : "border-line bg-paper text-steel",
                  )}
                >
                  {d}
                </button>
              ))}
            </div>
            <p className="mt-1 text-sm text-steel">Closed days don't break a member's streak.</p>
          </fieldset>
        </div>
      </Section>

      <Section title="Getting paid">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="UPI ID" hint="Members pay to this from the reminder link.">
            <Input value={g.upi_id ?? ""} onChange={(e) => set("upi_id", e.target.value.trim())} placeholder="yourgym@okaxis" />
          </Field>
          <Field label="Name shown in the UPI app">
            <Input value={g.upi_payee_name ?? ""} onChange={(e) => set("upi_payee_name", e.target.value)} />
          </Field>
          <Field label="Remind this many days before expiry">
            <Input type="number" min={0} max={30} value={g.reminder_days_before} onChange={(e) => set("reminder_days_before", Number(e.target.value))} />
          </Field>
          <Field label="Grace days after expiry" hint="No unpaid alert during these days.">
            <Input type="number" min={0} max={30} value={g.grace_days} onChange={(e) => set("grace_days", Number(e.target.value))} />
          </Field>
        </div>
      </Section>

      <Section title="Camera recognition">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Match strictness" hint="Higher means fewer wrong matches but more 'not recognised'. SFace's suggested value is 0.36; start around 0.40.">
            <Input type="number" step={0.01} min={0.2} max={0.9} value={g.match_threshold} onChange={(e) => set("match_threshold", Number(e.target.value))} />
          </Field>
          <Field label="Ignore repeat entries for (minutes)">
            <Input type="number" min={1} max={240} value={g.cooldown_minutes} onChange={(e) => set("cooldown_minutes", Number(e.target.value))} />
          </Field>
          <Field label="Check people out after (minutes)" hint="Most people leave facing away from the camera, so visits close on a timer.">
            <Input type="number" min={30} max={600} value={g.max_visit_minutes} onChange={(e) => set("max_visit_minutes", Number(e.target.value))} />
          </Field>
          <Field label="Keep alert photos for (days)">
            <Input type="number" min={1} max={90} value={g.snapshot_retention_days} onChange={(e) => set("snapshot_retention_days", Number(e.target.value))} />
          </Field>
        </div>
      </Section>
      <ErrorNote error={save.error} />
      <Button type="submit" size="lg" busy={save.isPending}>Save settings</Button>
    </form>
  );
}

function Plans() {
  const qc = useQueryClient();
  const { data = [] } = usePlans();
  const [edit, setEdit] = useState<Partial<Plan> | null>(null);
  const save = useMutation({
    mutationFn: () =>
      api(edit!.id ? `/plans/${edit!.id}` : "/plans", {
        method: edit!.id ? "PATCH" : "POST",
        json: { name: edit!.name, duration_days: Number(edit!.duration_days), price: Number(edit!.price), active: edit!.active ?? true },
      }),
    onSuccess: () => {
      toast.success("Plan saved");
      void qc.invalidateQueries({ queryKey: ["plans"] });
      setEdit(null);
    },
  });
  return (
    <Section title="Membership plans" action={<Button size="sm" variant="secondary" onClick={() => setEdit({ name: "", duration_days: 30, price: 1000 })}>Add plan</Button>}>
      <Panel className="divide-y divide-line">
        {data.map((p) => (
          <button key={p.id} onClick={() => setEdit(p)} className={cn("flex w-full items-center justify-between px-4 py-3 text-left hover:bg-rubber/[0.03]", !p.active && "opacity-50")}>
            <span>
              <span className="font-semibold">{p.name}</span>
              <span className="text-steel">, {p.duration_days} days{p.active ? "" : ", hidden"}</span>
            </span>
            <span className="font-semibold tabular">{rupees(p.price)}</span>
          </button>
        ))}
      </Panel>
      <Sheet open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit?.id ? "Edit plan" : "New plan"}>
        {edit && (
          <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-4">
            <Field label="Name"><Input value={edit.name ?? ""} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required /></Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="Days"><Input type="number" min={1} value={edit.duration_days ?? ""} onChange={(e) => setEdit({ ...edit, duration_days: Number(e.target.value) })} /></Field>
              <Field label="Price (₹)"><Input type="number" min={0} value={edit.price ?? ""} onChange={(e) => setEdit({ ...edit, price: Number(e.target.value) })} /></Field>
            </div>
            {edit.id && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-5 accent-plate-blue" checked={edit.active ?? true} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />
                Offer this plan
              </label>
            )}
            <ErrorNote error={save.error} />
            <Button type="submit" className="w-full" busy={save.isPending}>Save plan</Button>
          </form>
        )}
      </Sheet>
    </Section>
  );
}

function Cameras() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["cameras"], queryFn: () => api<Camera[]>("/cameras"), refetchInterval: 30_000 });
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("Entrance");
  const [role, setRole] = useState<Camera["role"]>("entry");
  const [newKey, setNewKey] = useState<{ name: string; key: string } | null>(null);
  const create = useMutation({
    mutationFn: () => api<{ device_key: string; camera: Camera }>("/cameras", { method: "POST", json: { name, role } }),
    onSuccess: (r) => {
      setAdding(false);
      setNewKey({ name: r.camera.name, key: r.device_key });
      void qc.invalidateQueries({ queryKey: ["cameras"] });
    },
  });
  const rotate = useMutation({
    mutationFn: (c: Camera) => api<{ device_key: string; camera: Camera }>(`/cameras/${c.id}/rotate-key`, { method: "POST" }),
    onSuccess: (r) => setNewKey({ name: r.camera.name, key: r.device_key }),
  });
  const apiBase = (import.meta.env.VITE_API_URL as string | undefined) || window.location.origin;
  const snippet = newKey ? `api:\n  url: "${apiBase}"\n  device_key: "${newKey.key}"` : "";

  return (
    <Section title="Cameras" action={<Button size="sm" variant="secondary" onClick={() => setAdding(true)}>Add camera</Button>}>
      {isLoading && <Spinner />}
      <Panel className="divide-y divide-line">
        {data?.map((c) => (
          <div key={c.id} className="flex items-center gap-3 px-4 py-3">
            <span className={cn("size-2.5 rounded-full", c.online ? "bg-plate-green" : "bg-plate-red")} aria-hidden />
            <div className="flex-1">
              <div className="font-semibold">{c.name} <span className="font-normal text-steel">({c.role})</span></div>
              <div className="text-sm text-steel">
                {c.last_heartbeat_at
                  ? `${c.online ? "Online" : "Offline"}, last seen ${ago(c.last_heartbeat_at)}${c.last_heartbeat.fps ? `, ${c.last_heartbeat.fps} fps` : ""}${c.last_heartbeat.queue_depth ? `, ${c.last_heartbeat.queue_depth} events waiting to upload` : ""}`
                  : "Not connected yet"}
              </div>
            </div>
            <Button size="sm" variant="ghost" onClick={() => rotate.mutate(c)}>New key</Button>
          </div>
        ))}
        {data?.length === 0 && <p className="px-4 py-6 text-center text-sm text-steel">No cameras yet. Add one, then run the GymGate edge program on the gym PC.</p>}
      </Panel>
      <Sheet open={adding} onOpenChange={setAdding} title="Add camera" description="Each camera gets its own key for the gym PC.">
        <form onSubmit={(e) => { e.preventDefault(); create.mutate(); }} className="space-y-4">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <Field label="What it watches">
            <Select value={role} onChange={(e) => setRole(e.target.value as Camera["role"])}>
              <option value="entry">People coming in</option>
              <option value="exit">People leaving</option>
              <option value="both">Both directions</option>
            </Select>
          </Field>
          <Button type="submit" className="w-full" busy={create.isPending}>Create camera key</Button>
        </form>
      </Sheet>
      <Sheet open={!!newKey} onOpenChange={(o) => !o && setNewKey(null)} title={`Key for ${newKey?.name ?? ""}`} description="Copy this into edge/config.yaml on the gym PC now. It isn't shown again.">
        <pre className="overflow-x-auto rounded-xl bg-rubber p-3 text-sm text-chalk">{snippet}</pre>
        <Button className="mt-3 w-full" onClick={() => { void navigator.clipboard?.writeText(snippet); toast.success("Copied"); }}>
          <Copy className="size-4" aria-hidden /> Copy
        </Button>
      </Sheet>
    </Section>
  );
}

export default function SettingsPage() {
  const { gym } = useAuth();
  const q = useQuery({ queryKey: ["gym"], queryFn: () => api<Gym>("/settings/gym"), initialData: gym ?? undefined });
  return (
    <div>
      <PageTitle title="Settings" />
      {q.data ? <GymForm gym={q.data} /> : <Spinner />}
      <Plans />
      <Cameras />
      <Section title="Export">
        <div className="flex flex-wrap gap-2">
          {(["members", "payments", "attendance"] as const).map((k) => (
            <Button key={k} variant="secondary" size="sm" onClick={() => void download(`/export/${k}.csv`, `${k}.csv`).catch((e) => toast.error(e.message))}>
              <Download className="size-4" aria-hidden /> {k[0]!.toUpperCase() + k.slice(1)} CSV
            </Button>
          ))}
        </div>
      </Section>
    </div>
  );
}
