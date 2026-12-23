import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Button, Chips, Empty, ErrorNote, PageTitle, Panel, Section, Spinner, cn } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Notification } from "@/lib/types";

type Filter = "all" | "queued" | "sent" | "failed";

const STATUS_STYLE: Record<Notification["status"], string> = {
  queued: "text-steel",
  sent: "text-plate-blue",
  delivered: "text-plate-green",
  read: "text-plate-green",
  failed: "text-plate-red",
};
const STATUS_LABEL: Record<Notification["status"], string> = { queued: "Waiting", sent: "Sent", delivered: "Delivered", read: "Read", failed: "Failed" };
const TEMPLATE_LABEL: Record<string, string> = {
  payment_reminder: "Payment reminder",
  membership_expired: "Membership ended",
  monthly_report: "Monthly report",
  plan_assigned: "Workout and diet plan",
  welcome: "Welcome",
};

export default function RemindersPage() {
  const qc = useQueryClient();
  const { mode } = useAuth();
  const [filter, setFilter] = useState<Filter>("all");
  const { data, isLoading, error } = useQuery({
    queryKey: ["notifications", filter],
    queryFn: () => api<Notification[]>(`/notifications${filter === "all" ? "" : `?status=${filter}`}`),
    refetchInterval: 15_000,
  });
  const templates = useQuery({ queryKey: ["templates"], queryFn: () => api<{ name: string; text: string; params: string[] }[]>("/notifications/templates") });
  const retry = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/retry`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Queued again");
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
  const runNow = useMutation({
    mutationFn: async () => {
      const r = await api<{ result: Record<string, number> }>("/dev/jobs/reminders", { method: "POST" });
      await api("/dev/jobs/send_notifications", { method: "POST" });
      return r;
    },
    onSuccess: (r) => {
      const n = Object.values(r.result).reduce((a, b) => a + b, 0);
      toast.success(n ? `${n} reminder${n > 1 ? "s" : ""} queued and sent` : "No reminders due today");
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  return (
    <div>
      <PageTitle title="Reminders" sub="WhatsApp messages GymGate sends for you. Payment reminders go out every morning at 9." />
      {mode === "dev" && (
        <Button variant="secondary" size="sm" className="mt-4" busy={runNow.isPending} onClick={() => runNow.mutate()}>
          Run today's reminders now
        </Button>
      )}
      <div className="mt-5">
        <Chips
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: "All" },
            { value: "queued", label: "Waiting" },
            { value: "sent", label: "Sent" },
            { value: "failed", label: "Failed" },
          ]}
        />
      </div>
      <div className="mt-4">
        {isLoading && <Spinner />}
        <ErrorNote error={error} />
        {data?.length === 0 && <Empty title="No messages yet">Reminders appear here 3 days before a membership ends.</Empty>}
        {data && data.length > 0 && (
          <Panel className="divide-y divide-line">
            {data.map((n) => (
              <div key={n.id} className="px-4 py-3">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold">
                    {n.member_id ? <Link to={`/members/${n.member_id}`}>{n.member_name}</Link> : n.to_phone}
                    <span className="font-normal text-steel">, {TEMPLATE_LABEL[n.template_name] ?? n.template_name}</span>
                  </span>
                  <span className={cn("shrink-0 text-sm font-semibold", STATUS_STYLE[n.status])}>{STATUS_LABEL[n.status]}</span>
                </div>
                <p className="mt-1 rounded-xl bg-chalk px-3 py-2 text-sm">{n.preview}</p>
                <div className="mt-1 flex items-center justify-between text-xs text-steel">
                  <span>{dateTime(n.sent_at ?? n.created_at)}</span>
                  {n.status === "failed" && (
                    <button className="font-semibold text-plate-blue" onClick={() => retry.mutate(n.id)}>
                      Try again
                    </button>
                  )}
                </div>
                {n.error && <p className="mt-1 text-xs text-plate-red">{n.error}</p>}
              </div>
            ))}
          </Panel>
        )}
      </div>

      <Section title="Message templates">
        <p className="mb-3 text-sm text-steel">
          WhatsApp only delivers pre-approved templates. Create these in WhatsApp Manager with the same names, using {"{{1}}"}, {"{{2}}"} for the values in this order.
        </p>
        <div className="space-y-2">
          {templates.data?.map((t) => (
            <Panel key={t.name} className="p-3">
              <div className="font-semibold">{t.name}</div>
              <p className="text-sm text-steel">{t.text}</p>
              <p className="mt-1 text-xs text-steel">Values: {t.params.map((p, i) => `{{${i + 1}}} ${p}`).join(", ")}</p>
            </Panel>
          ))}
        </div>
      </Section>
    </div>
  );
}
