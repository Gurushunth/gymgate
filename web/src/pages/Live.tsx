import { useQuery } from "@tanstack/react-query";
import { CameraOff, ChevronRight, UserRoundX, WalletCards } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar, ErrorNote, Section, Spinner, Stat, StatusPill, cn, Empty, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, daysLeftText, duration, rupees, time } from "@/lib/format";
import { LIVE_POLL_MS } from "@/lib/live";
import type { Alert, AttendanceEvent, Camera, Dashboard } from "@/lib/types";

function CameraStatus({ cameras }: { cameras: Camera[] }) {
  if (!cameras.length)
    return (
      <Link to="/settings" className="text-sm font-semibold text-plate-blue">
        Add a camera
      </Link>
    );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {cameras.map((c) => (
        <span key={c.id} className="inline-flex items-center gap-1.5">
          <span className={cn("size-2 rounded-full", c.online ? "bg-plate-green" : "bg-plate-red")} aria-hidden />
          <span className="font-semibold">{c.name}</span>
          <span className="text-steel">{c.online ? "watching" : c.last_heartbeat_at ? `offline, last seen ${ago(c.last_heartbeat_at)}` : "not connected yet"}</span>
        </span>
      ))}
    </div>
  );
}

export function alertSentence(a: Alert): string {
  const when = time(a.created_at);
  if (a.type === "unknown_face") return `Someone the camera doesn't know walked in at ${when}.`;
  if (a.type === "expired_member") {
    const st = (a.detail as { membership_status?: string }).membership_status;
    const why = st === "paused" ? "has paused their membership" : st === "none" ? "has no membership" : "has an unpaid membership";
    return `${a.member_name ?? "A member"} ${why} and came in at ${when}.`;
  }
  return `${a.camera_name ?? "A camera"} stopped sending video at ${when}.`;
}

const ALERT_ICON = { unknown_face: UserRoundX, expired_member: WalletCards, camera_offline: CameraOff };

function AlertStrip({ alerts, total }: { alerts: Alert[]; total: number }) {
  if (!total) return null;
  return (
    <Link to="/alerts" className="mt-6 block overflow-hidden rounded-2xl border-l-[6px] border-plate-red bg-paper ring-1 ring-line">
      {alerts.map((a) => {
        const Icon = ALERT_ICON[a.type];
        return (
          <div key={a.id} className="flex items-center gap-3 border-b border-line px-4 py-3 last:border-0">
            {a.snapshot_url ? (
              <img src={a.snapshot_url} alt="" className="size-12 shrink-0 rounded-lg object-cover" />
            ) : (
              <span className="grid size-12 shrink-0 place-items-center rounded-lg bg-plate-red/10 text-plate-red">
                <Icon className="size-6" aria-hidden />
              </span>
            )}
            <p className="flex-1 text-[15px] leading-snug">{alertSentence(a)}</p>
          </div>
        );
      })}
      <div className="flex items-center justify-between bg-plate-red/5 px-4 py-2.5 text-sm font-semibold text-plate-red">
        {total === 1 ? "1 thing needs a look" : `${total} things need a look`}
        <ChevronRight className="size-4" aria-hidden />
      </div>
    </Link>
  );
}

function eventLine(e: AttendanceEvent) {
  const name = e.member_name ?? "Unknown person";
  switch (e.event_type) {
    case "entry":
      return e.outcome === "opened_visit_alert" ? `${name} came in (unpaid)` : `${name} came in`;
    case "exit":
      return `${name} left`;
    case "unknown_entry":
      return "Someone not recognised came in";
    default:
      return e.event_type;
  }
}

export default function LivePage() {
  const { data, error, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
    refetchInterval: LIVE_POLL_MS,
  });
  if (isLoading) return <Spinner />;
  if (error || !data) return <ErrorNote error={error} />;
  const hc = data.headcount;

  return (
    <div>
      <div className="flex flex-col gap-2 pt-2 sm:flex-row sm:items-center sm:justify-between">
        <p className="font-display text-xl font-semibold">{data.gym.name}</p>
        <CameraStatus cameras={data.cameras} />
      </div>

      <div className="mt-6 flex items-end gap-4" aria-live="polite">
        <span key={hc.count} className="scoreboard tick">{hc.count}</span>
        <div className="pb-3">
          <div className="font-display text-3xl font-semibold leading-none">inside now</div>
          <div className="mt-1.5 text-steel">
            {data.today.check_ins} check-ins today
            {hc.method === "line_counts" && <span className="block text-sm">counted at the door line</span>}
          </div>
        </div>
      </div>

      <AlertStrip alerts={data.alerts} total={data.today.open_alerts} />

      <div className="mt-6 grid grid-cols-3 gap-3 border-y border-line py-4">
        <Stat label="Check-ins" value={data.today.check_ins} />
        <Stat label="Collected today" value={rupees(data.today.collections)} />
        <Stat label="Not recognised" value={hc.unknown_entries_today} tone={hc.unknown_entries_today ? "text-plate-red" : undefined} />
      </div>

      <Section title="Inside now">
        {data.inside.length === 0 ? (
          <Empty title="Nobody is inside">Members show up here when the entrance camera sees them come in.</Empty>
        ) : (
          <Panel className="divide-y divide-line">
            {data.inside.map((p) => (
              <Link key={p.member_id} to={`/members/${p.member_id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-rubber/[0.03]">
                <Avatar name={p.name} status={p.membership.status} />
                <div className="min-w-0 flex-1">
                  <div className="truncate font-semibold">{p.name}</div>
                  <div className="text-sm text-steel">
                    since {time(p.check_in_at)}, {duration(p.check_in_at)}
                  </div>
                </div>
                {!p.membership.allowed || p.membership.status === "expiring_soon" ? (
                  <div className="text-right">
                    <StatusPill status={p.membership.status} />
                    <div className="text-xs text-steel">{daysLeftText(p.membership.days_left)}</div>
                  </div>
                ) : null}
              </Link>
            ))}
          </Panel>
        )}
      </Section>

      <Section title="At the door">
        {data.recent_events.length === 0 ? (
          <Empty title="Nothing yet today">Entries appear a few seconds after someone walks in.</Empty>
        ) : (
          <ol className="relative ml-2 border-l-2 border-line">
            {data.recent_events.map((e) => (
              <li key={e.id} className="relative pb-4 pl-5 last:pb-0">
                <span
                  className={cn(
                    "absolute top-1.5 -left-[7px] size-3 rounded-full ring-4 ring-chalk",
                    e.event_type === "unknown_entry" || e.outcome === "opened_visit_alert"
                      ? "bg-plate-red"
                      : e.event_type === "exit"
                        ? "bg-plate-white"
                        : "bg-plate-green",
                  )}
                  aria-hidden
                />
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-medium">{eventLine(e)}</span>
                  <time className="shrink-0 text-sm text-steel tabular">{time(e.occurred_at)}</time>
                </div>
                {e.source === "manual" && <div className="text-xs text-steel">marked by coach</div>}
              </li>
            ))}
          </ol>
        )}
      </Section>
    </div>
  );
}
