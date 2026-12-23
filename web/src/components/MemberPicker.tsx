import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { MemberSummary } from "@/lib/types";
import { Avatar, Input, StatusPill } from "./ui";

export function useMembers() {
  return useQuery({ queryKey: ["members"], queryFn: () => api<MemberSummary[]>("/members"), staleTime: 15_000 });
}

export function MemberPicker({ onPick, filter }: { onPick: (m: MemberSummary) => void; filter?: (m: MemberSummary) => boolean }) {
  const { data = [] } = useMembers();
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const n = q.trim().toLowerCase();
    return data.filter((m) => (!filter || filter(m)) && (!n || m.name.toLowerCase().includes(n) || m.phone.includes(n))).slice(0, 30);
  }, [data, q, filter]);
  return (
    <div>
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-steel" aria-hidden />
        <Input autoFocus placeholder="Search by name or phone" value={q} onChange={(e) => setQ(e.target.value)} className="pl-10" aria-label="Search members" />
      </div>
      <ul className="mt-3 max-h-[50dvh] divide-y divide-line overflow-y-auto px-1">
        {list.map((m) => (
          <li key={m.id}>
            <button type="button" onClick={() => onPick(m)} className="flex w-full items-center gap-3 py-2.5 text-left hover:bg-rubber/[0.03]">
              <Avatar name={m.name} status={m.membership.status} size={36} />
              <span className="flex-1 font-semibold">{m.name}</span>
              <StatusPill status={m.membership.status} />
            </button>
          </li>
        ))}
        {list.length === 0 && <li className="py-6 text-center text-sm text-steel">No member matches "{q}".</li>}
      </ul>
    </div>
  );
}
