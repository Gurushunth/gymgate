import { useMutation, useQuery } from "@tanstack/react-query";
import { MessageCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { PaymentSheet } from "@/components/PaymentSheet";
import { Avatar, Button, Chips, Empty, ErrorNote, PageTitle, Panel, Section, Spinner, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, daysLeftText, rupees } from "@/lib/format";
import type { Dues, MembershipStatus, Payment } from "@/lib/types";

type DueFilter = "soon" | "unpaid";
const METHOD: Record<string, string> = { cash: "Cash", upi: "UPI", other: "Other" };

export default function PaymentsPage() {
  const [paying, setPaying] = useState<{ id: string; name: string; membership?: MembershipStatus } | null | undefined>(undefined);
  const [filter, setFilter] = useState<DueFilter>("soon");
  const summary = useQuery({ queryKey: ["payments", "summary"], queryFn: () => api<Dues>("/payments/summary") });
  const recent = useQuery({ queryKey: ["payments", "list"], queryFn: () => api<Payment[]>("/payments") });
  const remind = useMutation({
    mutationFn: (id: string) => api(`/members/${id}/remind`, { method: "POST" }),
    onSuccess: () => toast.success("Reminder queued on WhatsApp"),
    onError: (e) => toast.error((e as Error).message),
  });

  const dues = summary.data?.dues ?? [];
  const soon = dues.filter((d) => d.status === "expiring_soon" || d.status === "in_grace");
  const unpaid = dues.filter((d) => d.status === "expired");
  const shown = filter === "soon" ? soon : unpaid;
  const owed = unpaid.reduce((sum, d) => sum + (d.plan_price ?? 0), 0);

  return (
    <div>
      <PageTitle title="Payments" action={<Button onClick={() => setPaying(null)}>Record payment</Button>} />
      {summary.isLoading ? (
        <Spinner />
      ) : (
        <div className="mt-5 grid grid-cols-3 gap-3 border-y border-line py-4">
          <Stat label="Collected today" value={rupees(summary.data?.today_total)} />
          <Stat label="This month" value={rupees(summary.data?.month_total)} />
          <Stat label="Owed by lapsed members" value={rupees(owed)} tone={owed ? "text-plate-red" : undefined} />
        </div>
      )}
      <ErrorNote error={summary.error} />

      <Section title="Who to follow up">
        <Chips
          value={filter}
          onChange={setFilter}
          options={[
            { value: "soon", label: "Ending soon", count: soon.length },
            { value: "unpaid", label: "Unpaid", count: unpaid.length },
          ]}
        />
        <div className="mt-3">
          {shown.length === 0 ? (
            <Empty title={filter === "soon" ? "Nobody's membership ends this week" : "Nobody owes money"} />
          ) : (
            <Panel className="divide-y divide-line">
              {shown.map((d) => (
                <div key={d.member_id} className="flex items-center gap-3 px-4 py-3">
                  <Avatar name={d.name} status={d.status} size={36} />
                  <Link to={`/members/${d.member_id}`} className="min-w-0 flex-1">
                    <div className="truncate font-semibold">{d.name}</div>
                    <div className="text-sm text-steel">
                      {daysLeftText(d.days_left)}, {d.plan_name ?? "plan"} {rupees(d.plan_price)}
                    </div>
                  </Link>
                  <div className="flex gap-1">
                    <Button size="sm" variant="ghost" aria-label={`Remind ${d.name}`} onClick={() => remind.mutate(d.member_id)}>
                      <MessageCircle className="size-4" aria-hidden />
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setPaying({ id: d.member_id, name: d.name, membership: d })}>
                      Paid
                    </Button>
                  </div>
                </div>
              ))}
            </Panel>
          )}
        </div>
      </Section>

      <Section title="Last 30 days">
        {recent.data?.length === 0 && <Empty title="No payments recorded in the last 30 days" />}
        {recent.data && recent.data.length > 0 && (
          <Panel className="divide-y divide-line">
            {recent.data.map((p) => (
              <Link key={p.id} to={`/members/${p.member_id}`} className="flex items-center justify-between px-4 py-3 hover:bg-rubber/[0.03]">
                <div>
                  <div className="font-semibold">{p.member_name}</div>
                  <div className="text-sm text-steel">{dateTime(p.paid_at)}</div>
                </div>
                <div className="text-right">
                  <div className="font-semibold tabular">{rupees(p.amount)}</div>
                  <div className="text-xs text-steel">{METHOD[p.method]}</div>
                </div>
              </Link>
            ))}
          </Panel>
        )}
      </Section>

      <PaymentSheet open={paying !== undefined} onOpenChange={(o) => !o && setPaying(undefined)} member={paying ?? null} />
    </div>
  );
}
