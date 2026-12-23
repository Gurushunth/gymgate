import { Plus, Search, ScanFace } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMembers } from "@/components/MemberPicker";
import { Avatar, Chips, Empty, ErrorNote, Input, PageTitle, Panel, Spinner, StatusPill } from "@/components/ui";
import { ago, daysLeftText } from "@/lib/format";
import type { MemberSummary } from "@/lib/types";

type Filter = "all" | "paid" | "expiring" | "unpaid" | "paused" | "noface";

const match: Record<Filter, (m: MemberSummary) => boolean> = {
  all: () => true,
  paid: (m) => m.membership.status === "active" || m.membership.status === "upcoming",
  expiring: (m) => m.membership.status === "expiring_soon" || m.membership.status === "in_grace",
  unpaid: (m) => m.membership.status === "expired" || m.membership.status === "none",
  paused: (m) => m.membership.status === "paused",
  noface: (m) => m.faces === 0,
};

export default function MembersPage() {
  const { data = [], isLoading, error } = useMembers();
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const n = q.trim().toLowerCase();
    return data.filter((m) => match[filter](m) && (!n || m.name.toLowerCase().includes(n) || m.phone.includes(n)));
  }, [data, filter, q]);
  const count = (f: Filter) => data.filter(match[f]).length;

  return (
    <div>
      <PageTitle
        title="Members"
        sub={`${data.length} members`}
        action={
          <Link to="/members/new" className="inline-flex h-11 items-center gap-2 rounded-xl bg-plate-blue px-4 font-semibold text-white">
            <Plus className="size-5" aria-hidden /> Add
          </Link>
        }
      />
      <div className="relative mt-5">
        <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-steel" aria-hidden />
        <Input placeholder="Search by name or phone" value={q} onChange={(e) => setQ(e.target.value)} className="pl-10" aria-label="Search members" />
      </div>
      <div className="mt-3">
        <Chips
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: "All", count: data.length },
            { value: "paid", label: "Paid", count: count("paid") },
            { value: "expiring", label: "Expiring", count: count("expiring") },
            { value: "unpaid", label: "Unpaid", count: count("unpaid") },
            { value: "paused", label: "Paused", count: count("paused") },
            { value: "noface", label: "No face data", count: count("noface") },
          ]}
        />
      </div>
      <div className="mt-4">
        {isLoading && <Spinner />}
        <ErrorNote error={error} />
        {!isLoading && list.length === 0 && (
          <Empty title={data.length ? "No members match" : "No members yet"} action={!data.length && <Link to="/members/new" className="font-semibold text-plate-blue">Add your first member</Link>}>
            {data.length ? "Try another filter or search." : "Add members, record their consent and take a few photos so the camera can recognise them."}
          </Empty>
        )}
        {list.length > 0 && (
          <Panel className="divide-y divide-line">
            {list.map((m) => (
              <Link key={m.id} to={`/members/${m.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-rubber/[0.03]">
                <Avatar name={m.name} status={m.membership.status} inside={m.inside} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-semibold">{m.name}</span>
                    {m.faces === 0 && <ScanFace className="size-4 shrink-0 text-steel" aria-label="No face data" />}
                  </div>
                  <div className="truncate text-sm text-steel">
                    {m.inside ? "Inside now" : `Last visit ${ago(m.last_visit_at)}`}
                  </div>
                </div>
                <div className="text-right">
                  <StatusPill status={m.membership.status} />
                  <div className="text-xs text-steel">{m.membership.status !== "paused" ? daysLeftText(m.membership.days_left) : ""}</div>
                </div>
              </Link>
            ))}
          </Panel>
        )}
      </div>
    </div>
  );
}
