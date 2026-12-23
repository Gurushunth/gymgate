import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileText, LogIn, LogOut, MessageCircle, Pause, Play, ScanFace, Share2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { FaceCapture } from "@/components/FaceCapture";
import { Heatmap } from "@/components/Heatmap";
import { PaymentSheet } from "@/components/PaymentSheet";
import { Avatar, Button, ErrorNote, Panel, Section, Sheet, Spinner, Stat, StatusPill, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, date, dateTime, daysLeftText, duration, phone, rupees, time } from "@/lib/format";
import type { MemberDetail } from "@/lib/types";

const METHOD: Record<string, string> = { cash: "Cash", upi: "UPI", other: "Other" };

export default function MemberProfilePage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [paying, setPaying] = useState(false);
  const [faces, setFaces] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const member = useQuery({ queryKey: ["member", id], queryFn: () => api<MemberDetail>(`/members/${id}`) });
  const attendance = useQuery({
    queryKey: ["member", id, "attendance"],
    queryFn: () => api<{ start: string; end: string; dates: string[]; working_days: number[]; joined_on: string }>(`/members/${id}/attendance?days=182`),
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["member", id] });
    void qc.invalidateQueries({ queryKey: ["members"] });
    void qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const act = useMutation({
    mutationFn: async (action: string) => {
      switch (action) {
        case "check_in":
        case "check_out":
          return api(`/members/${id}/attendance`, { method: "POST", json: { action } });
        case "remind":
          return api(`/members/${id}/remind`, { method: "POST" });
        case "pause":
        case "resume":
        case "consent":
          return api(`/members/${id}/${action}`, { method: "POST" });
        case "delete_faces":
          return api(`/members/${id}/faces`, { method: "DELETE" });
        case "report": {
          const r = await api<{ url: string }>(`/members/${id}/report`, { method: "POST" });
          window.open(r.url, "_blank", "noopener");
          return r;
        }
        case "share_plan": {
          const r = await api<{ link: string }>(`/members/${id}/plan-link?send=true`, { method: "POST" });
          await navigator.clipboard?.writeText(r.link).catch(() => {});
          return r;
        }
      }
    },
    onSuccess: (res, action) => {
      const messages: Record<string, string> = {
        check_in: "Checked in",
        check_out: "Checked out",
        remind: "Reminder queued on WhatsApp",
        pause: "Membership paused",
        resume: "Membership resumed",
        consent: "Consent recorded",
        delete_faces: "Face data deleted. The gym PC removes it on its next sync.",
        share_plan: "Plan link sent on WhatsApp and copied",
      };
      if (action === "resume" && (res as { extended_days?: number })?.extended_days)
        toast.success(`Membership resumed and extended by ${(res as { extended_days: number }).extended_days} days`);
      else if (messages[action]) toast.success(messages[action]);
      setConfirmDelete(false);
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  if (member.isLoading) return <Spinner />;
  if (!member.data) return <ErrorNote error={member.error} />;
  const m = member.data;
  const st = m.membership;
  const s = m.stats;
  const waLink = `https://wa.me/${m.phone.replace(/\D/g, "")}`;

  return (
    <div>
      <Link to="/members" className="inline-flex items-center gap-1 text-sm font-semibold text-steel">
        <ArrowLeft className="size-4" aria-hidden /> Members
      </Link>

      <header className="mt-4 flex items-start gap-4">
        <Avatar name={m.name} status={st.status} size={64} inside={m.inside} />
        <div className="min-w-0 flex-1">
          <h1 className="text-4xl font-bold">{m.name}</h1>
          <a href={waLink} target="_blank" rel="noreferrer" className="text-steel underline-offset-2 hover:underline">
            {phone(m.phone)}
          </a>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
            <StatusPill status={st.status} />
            <span className="text-sm text-steel">
              {st.plan_name ? `${st.plan_name}, ` : ""}
              {st.end_date ? `${st.days_left !== null && st.days_left >= 0 ? "until" : "ended"} ${date(st.end_date)}` : "no plan yet"}
              {st.days_left !== null && st.status !== "paused" ? ` (${daysLeftText(st.days_left)})` : ""}
            </span>
          </div>
          {m.inside && <p className="mt-1 text-sm font-semibold text-plate-green">Inside now since {time(m.visits[0]?.check_in_at)}</p>}
        </div>
      </header>

      <div className="mt-5 flex flex-wrap gap-2">
        <Button onClick={() => setPaying(true)}>Record payment</Button>
        <Button variant="secondary" busy={act.isPending && act.variables === "remind"} onClick={() => act.mutate("remind")} disabled={!st.end_date}>
          <MessageCircle className="size-4" aria-hidden /> Send reminder
        </Button>
        {m.inside ? (
          <Button variant="secondary" onClick={() => act.mutate("check_out")}>
            <LogOut className="size-4" aria-hidden /> Check out
          </Button>
        ) : (
          <Button variant="secondary" onClick={() => act.mutate("check_in")}>
            <LogIn className="size-4" aria-hidden /> Check in
          </Button>
        )}
        {m.status === "paused" ? (
          <Button variant="ghost" onClick={() => act.mutate("resume")}>
            <Play className="size-4" aria-hidden /> Resume
          </Button>
        ) : (
          <Button variant="ghost" onClick={() => act.mutate("pause")}>
            <Pause className="size-4" aria-hidden /> Pause
          </Button>
        )}
      </div>

      <div className="mt-6 grid grid-cols-2 gap-4 border-y border-line py-4 sm:grid-cols-4">
        <Stat label="Day streak" value={s.current_streak} tone={s.current_streak >= 5 ? "text-plate-green" : undefined} />
        <Stat label="Visits this month" value={s.visits_this_month} />
        <Stat label="Missed this month" value={s.missed_working_days_this_month} tone={s.missed_working_days_this_month > 6 ? "text-plate-red" : undefined} />
        <Stat label="Avg session" value={s.avg_session_minutes ? `${Math.round(s.avg_session_minutes)} min` : "-"} />
      </div>
      <p className="mt-2 text-sm text-steel">
        Best streak {s.best_streak} days, {s.avg_visits_per_week} visits a week lately, last seen {ago(s.last_visit_at)}.
      </p>

      <Section title="Attendance">
        {attendance.data ? (
          <Heatmap
            start={attendance.data.start}
            end={attendance.data.end}
            dates={attendance.data.dates}
            workingDays={attendance.data.working_days}
            joinedOn={attendance.data.joined_on}
          />
        ) : (
          <Spinner />
        )}
        {m.visits.length > 0 && (
          <ul className="mt-4 divide-y divide-line text-sm">
            {m.visits.slice(0, 6).map((v) => (
              <li key={v.id} className="flex justify-between py-2">
                <span>{date(v.check_in_at)}</span>
                <span className="text-steel tabular">
                  {time(v.check_in_at)} to {v.check_out_at ? time(v.check_out_at) : "now"} ({duration(v.check_in_at, v.check_out_at)})
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="Plan"
        action={
          (m.workout || m.diet) && (
            <Button size="sm" variant="secondary" onClick={() => act.mutate("share_plan")}>
              <Share2 className="size-4" aria-hidden /> Send to member
            </Button>
          )
        }
      >
        {m.workout || m.diet ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <Panel className="p-4">
              <div className="text-sm text-steel">Workout</div>
              <div className="font-display text-xl font-semibold">{m.workout?.name ?? "Not assigned"}</div>
              {m.workout && <div className="text-sm text-steel">{m.workout.days.map((d) => d.day).join(", ")}</div>}
            </Panel>
            <Panel className="p-4">
              <div className="text-sm text-steel">Diet</div>
              <div className="font-display text-xl font-semibold">{m.diet?.name ?? "Not assigned"}</div>
              {m.diet && <div className="text-sm text-steel">{m.diet.meals.length} meals a day</div>}
            </Panel>
          </div>
        ) : (
          <Empty title="No plan assigned" action={<Link to="/programs" className="font-semibold text-plate-blue">Assign from Programs</Link>} />
        )}
      </Section>

      <Section title="Payments">
        {m.payments.length === 0 ? (
          <Empty title="No payments recorded" />
        ) : (
          <Panel className="divide-y divide-line">
            {m.payments.map((p) => (
              <div key={p.id} className="flex items-center justify-between px-4 py-3">
                <div>
                  <div className="font-semibold tabular">{rupees(p.amount)}</div>
                  <div className="text-sm text-steel">{dateTime(p.paid_at)}</div>
                </div>
                <div className="text-right text-sm text-steel">
                  {METHOD[p.method]}
                  {p.reference && <div className="text-xs">{p.reference}</div>}
                </div>
              </div>
            ))}
          </Panel>
        )}
      </Section>

      <Section title="Face data">
        <Panel className="p-4">
          {m.has_consent ? (
            <>
              <div className="flex items-start gap-3">
                <ScanFace className="mt-0.5 size-6 text-steel" aria-hidden />
                <div className="flex-1">
                  <p className="font-semibold">{m.faces ? `${m.faces} face photo${m.faces > 1 ? "s" : ""} learned` : "No face data yet"}</p>
                  <p className="text-sm text-steel">
                    Stored as numbers, not photos. Consent recorded {date(m.consent_given_at)} ({m.consent_version}).
                  </p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button size="sm" onClick={() => setFaces(true)}>{m.faces ? "Add more photos" : "Take photos"}</Button>
                {m.faces > 0 && (
                  <Button size="sm" variant="ghost" className="text-plate-red" onClick={() => setConfirmDelete(true)}>
                    Delete face data
                  </Button>
                )}
              </div>
            </>
          ) : (
            <div>
              <p className="font-semibold">No consent recorded</p>
              <p className="text-sm text-steel">The camera can't recognise this member until they agree to face recognition.</p>
              <Button size="sm" className="mt-3" onClick={() => act.mutate("consent")}>Member agrees: record consent</Button>
            </div>
          )}
        </Panel>
      </Section>

      <Section title="Progress report">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" busy={act.isPending && act.variables === "report"} onClick={() => act.mutate("report")}>
            <FileText className="size-4" aria-hidden /> This month's PDF
          </Button>
        </div>
        <p className="mt-2 text-sm text-steel">Reports for last month go out on WhatsApp automatically on the 1st.</p>
      </Section>

      {m.notes && (
        <Section title="Notes">
          <p className="whitespace-pre-line">{m.notes}</p>
        </Section>
      )}

      <PaymentSheet open={paying} onOpenChange={setPaying} member={m} onDone={refresh} />
      <Sheet open={faces} onOpenChange={setFaces} title="Face photos" description={m.name}>
        <FaceCapture memberId={m.id} onSaved={() => { refresh(); }} />
      </Sheet>
      <Sheet open={confirmDelete} onOpenChange={setConfirmDelete} title="Delete face data?" description="The camera will stop recognising this member. This can't be undone, but you can take new photos later.">
        <div className="flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={() => setConfirmDelete(false)}>Keep it</Button>
          <Button variant="danger" className="flex-1" busy={act.isPending} onClick={() => act.mutate("delete_faces")}>Delete face data</Button>
        </div>
      </Sheet>
    </div>
  );
}
