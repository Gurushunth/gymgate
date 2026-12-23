import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CameraOff, UserRoundX, WalletCards } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { MemberPicker } from "@/components/MemberPicker";
import { PaymentSheet } from "@/components/PaymentSheet";
import { Button, Chips, Empty, ErrorNote, PageTitle, Panel, Sheet, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, dateTime } from "@/lib/format";
import { LIVE_POLL_MS } from "@/lib/live";
import type { Alert, MemberSummary } from "@/lib/types";
import { alertSentence } from "./Live";

const ICON = { unknown_face: UserRoundX, expired_member: WalletCards, camera_offline: CameraOff };
const RESOLUTION: Record<string, string> = {
  enrolled_member: "Added to a member's face data",
  guest: "Marked as a guest",
  false_alarm: "False alarm",
  payment_collected: "Payment collected",
  dismissed: "Dismissed",
  auto_resolved: "Camera came back online",
};

function useResolve() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, resolution }: { id: string; resolution: string }) =>
      api(`/alerts/${id}/resolve`, { method: "POST", json: { resolution } }),
    onSuccess: (_d, v) => {
      toast.success(RESOLUTION[v.resolution] ?? "Done");
      void qc.invalidateQueries({ queryKey: ["alerts"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

function EnrollSheet({ alert, onClose }: { alert: Alert | null; onClose: () => void }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const m = useMutation({
    mutationFn: (member: MemberSummary) =>
      api<{ enroll: { added: unknown[]; rejected: { reasons: string[] }[] } }>(`/alerts/${alert!.id}/enroll`, {
        method: "POST",
        json: { member_id: member.id, check_in: true },
      }),
    onSuccess: (res, member) => {
      const learned = res.enroll.added.length > 0;
      toast.success(`${member.name} checked in`, {
        description: learned
          ? "This camera photo was added to their face data, so they'll be recognised next time."
          : `The photo wasn't clear enough to learn from${res.enroll.rejected[0] ? ` (${res.enroll.rejected[0].reasons.join(", ")})` : ""}.`,
      });
      void qc.invalidateQueries();
      onClose();
    },
  });
  return (
    <Sheet open={!!alert} onOpenChange={(o) => !o && onClose()} title="Who is this?" description="Pick the member. They'll be checked in, and this photo helps the camera recognise them.">
      {alert?.snapshot_url && <img src={alert.snapshot_url} alt="Camera snapshot" className="mb-4 h-40 w-full rounded-xl bg-rubber/5 object-contain" />}
      <MemberPicker onPick={(member) => m.mutate(member)} filter={(x) => x.has_consent} />
      <ErrorNote error={m.error} />
      <div className="mt-4 border-t border-line pt-4">
        <Button variant="secondary" className="w-full" onClick={() => nav(`/members/new?alert=${alert!.id}`)}>
          It's someone new: add a member
        </Button>
        <p className="mt-2 text-center text-xs text-steel">Members without recorded consent aren't listed.</p>
      </div>
    </Sheet>
  );
}

function AlertCard({ a, onEnroll, onPay }: { a: Alert; onEnroll: (a: Alert) => void; onPay: (a: Alert) => void }) {
  const resolve = useResolve();
  const Icon = ICON[a.type];
  const open = a.status !== "resolved";
  return (
    <Panel className={open ? "border-l-[6px] border-l-plate-red" : ""}>
      <div className="flex gap-4 p-4">
        {a.snapshot_url ? (
          <img src={a.snapshot_url} alt="Camera snapshot" className="size-24 shrink-0 rounded-xl bg-rubber/5 object-cover" />
        ) : (
          <span className="grid size-14 shrink-0 place-items-center rounded-xl bg-rubber/5 text-steel">
            <Icon className="size-7" aria-hidden />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <p className="font-semibold leading-snug">{alertSentence(a)}</p>
          <p className="mt-1 text-sm text-steel">
            {a.camera_name ? `${a.camera_name}, ` : ""}
            {ago(a.created_at)}
          </p>
          {a.type === "camera_offline" && open && (
            <p className="mt-2 text-sm">Check that the gym PC is switched on and connected, and that the camera has power.</p>
          )}
          {!open && <p className="mt-2 text-sm text-steel">{RESOLUTION[a.resolution ?? ""] ?? a.resolution}, {dateTime(a.resolved_at)}</p>}
        </div>
      </div>
      {open && (
        <div className="flex flex-wrap gap-2 border-t border-line px-4 py-3">
          {a.type === "unknown_face" && (
            <>
              <Button size="sm" onClick={() => onEnroll(a)}>It's a member</Button>
              <Button size="sm" variant="secondary" busy={resolve.isPending} onClick={() => resolve.mutate({ id: a.id, resolution: "guest" })}>
                Guest
              </Button>
              <Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: a.id, resolution: "false_alarm" })}>
                False alarm
              </Button>
            </>
          )}
          {a.type === "expired_member" && (
            <>
              <Button size="sm" onClick={() => onPay(a)}>Record payment</Button>
              {a.member_id && (
                <Link to={`/members/${a.member_id}`} className="inline-flex h-9 items-center rounded-xl border border-line bg-paper px-3 text-sm font-semibold">
                  Open profile
                </Link>
              )}
              <Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: a.id, resolution: "dismissed" })}>
                Dismiss
              </Button>
            </>
          )}
          {a.type === "camera_offline" && (
            <Button size="sm" variant="secondary" onClick={() => resolve.mutate({ id: a.id, resolution: "dismissed" })}>
              Dismiss
            </Button>
          )}
        </div>
      )}
    </Panel>
  );
}

export default function AlertsPage() {
  const [tab, setTab] = useState<"open" | "resolved">("open");
  const [enrolling, setEnrolling] = useState<Alert | null>(null);
  const [paying, setPaying] = useState<Alert | null>(null);
  const { data, isLoading, error } = useQuery({
    queryKey: ["alerts", tab],
    queryFn: () => api<Alert[]>(`/alerts?status=${tab}`),
    refetchInterval: tab === "open" ? LIVE_POLL_MS : false,
  });

  return (
    <div>
      <PageTitle title="Alerts" sub="Things the camera thinks you should know about. Nothing is ever blocked automatically." />
      <div className="mt-5">
        <Chips
          value={tab}
          onChange={setTab}
          options={[
            { value: "open", label: "Needs a look" },
            { value: "resolved", label: "Handled" },
          ]}
        />
      </div>
      <div className="mt-4 space-y-3">
        {isLoading && <Spinner />}
        <ErrorNote error={error} />
        {data?.length === 0 &&
          (tab === "open" ? (
            <Empty title="All clear">When someone unknown or unpaid walks in, they'll show up here with a photo.</Empty>
          ) : (
            <Empty title="Nothing handled yet" />
          ))}
        {data?.map((a) => <AlertCard key={a.id} a={a} onEnroll={setEnrolling} onPay={setPaying} />)}
      </div>
      <EnrollSheet alert={enrolling} onClose={() => setEnrolling(null)} />
      <PaymentSheet
        open={!!paying}
        onOpenChange={(o) => !o && setPaying(null)}
        member={paying?.member_id ? { id: paying.member_id, name: paying.member_name ?? "Member" } : null}
      />
    </div>
  );
}
