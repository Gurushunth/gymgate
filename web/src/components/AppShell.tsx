import { useQuery } from "@tanstack/react-query";
import { Activity, BellRing, Dumbbell, IndianRupee, LogOut, MessageCircle, Settings, Users, Ellipsis } from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { LIVE_POLL_MS, useLiveUpdates } from "@/lib/live";
import type { Alert } from "@/lib/types";
import { cn } from "./ui";

type NavItem = { to: string; label: string; icon: typeof Activity; end?: boolean };

const primary: NavItem[] = [
  { to: "/", label: "Live", icon: Activity, end: true },
  { to: "/members", label: "Members", icon: Users },
  { to: "/alerts", label: "Alerts", icon: BellRing },
  { to: "/payments", label: "Payments", icon: IndianRupee },
];
const secondary: NavItem[] = [
  { to: "/programs", label: "Programs", icon: Dumbbell },
  { to: "/reminders", label: "Reminders", icon: MessageCircle },
  { to: "/settings", label: "Settings", icon: Settings },
];

function useOpenAlertCount() {
  const { data } = useQuery({
    queryKey: ["alerts", "open"],
    queryFn: () => api<Alert[]>("/alerts?status=open"),
    refetchInterval: LIVE_POLL_MS,
  });
  return data?.filter((a) => a.status === "open").length ?? 0;
}

function Badge({ n }: { n: number }) {
  if (!n) return null;
  return (
    <span className="absolute -top-1 left-1/2 ml-1.5 min-w-5 rounded-full bg-plate-red px-1.5 text-center text-xs font-bold leading-5 text-white tabular">
      {n > 9 ? "9+" : n}
    </span>
  );
}

export function AppShell() {
  const { gym, staff, signOut } = useAuth();
  useLiveUpdates(gym?.id);
  const alerts = useOpenAlertCount();
  const loc = useLocation();
  const moreActive = secondary.some((s) => loc.pathname.startsWith(s.to)) || loc.pathname === "/more";

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[232px_1fr]">
      {/* Side rail (tablet and desktop) */}
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-paper px-4 py-6 md:flex">
        <div className="px-2">
          <div className="font-display text-2xl font-bold">GymGate</div>
          <div className="truncate text-sm text-steel">{gym?.name}</div>
        </div>
        <nav className="mt-8 flex flex-col gap-1" aria-label="Main">
          {[...primary, ...secondary].map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn("flex items-center gap-3 rounded-xl px-3 py-2.5 font-semibold transition",
                  isActive ? "bg-rubber text-chalk" : "text-rubber hover:bg-rubber/5")
              }
            >
              <Icon className="size-5" aria-hidden />
              <span className="flex-1">{label}</span>
              {to === "/alerts" && alerts > 0 && (
                <span className="rounded-full bg-plate-red px-2 text-xs font-bold leading-5 text-white tabular">{alerts}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto border-t border-line px-2 pt-4 text-sm">
          <div className="font-semibold">{staff?.name}</div>
          <div className="truncate text-steel">{staff?.email}</div>
          <button onClick={() => void signOut()} className="mt-3 inline-flex items-center gap-2 text-steel hover:text-rubber">
            <LogOut className="size-4" aria-hidden /> Sign out
          </button>
        </div>
      </aside>

      <main className="mx-auto w-full max-w-3xl px-4 pt-4 pb-28 md:px-8 md:pt-8 md:pb-12">
        <Outlet />
      </main>

      {/* Bottom tabs (phones) */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-paper/95 pb-safe backdrop-blur md:hidden" aria-label="Main">
        <div className="mx-auto grid max-w-lg grid-cols-5">
          {primary.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn("relative flex flex-col items-center gap-0.5 pt-2.5 pb-1 text-xs font-semibold",
                  isActive ? "text-plate-blue" : "text-steel")
              }
            >
              <Icon className="size-6" aria-hidden />
              {label}
              {to === "/alerts" && <Badge n={alerts} />}
            </NavLink>
          ))}
          <NavLink
            to="/more"
            className={cn("flex flex-col items-center gap-0.5 pt-2.5 pb-1 text-xs font-semibold", moreActive ? "text-plate-blue" : "text-steel")}
          >
            <Ellipsis className="size-6" aria-hidden />
            More
          </NavLink>
        </div>
      </nav>
    </div>
  );
}

export function MorePage() {
  const { gym, staff, signOut } = useAuth();
  return (
    <div>
      <h1 className="pt-2 text-4xl font-bold">More</h1>
      <p className="text-steel">{gym?.name}</p>
      <div className="mt-6 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-paper">
        {secondary.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className="flex items-center gap-3 px-4 py-4 font-semibold hover:bg-rubber/5">
            <Icon className="size-5 text-steel" aria-hidden /> {label}
          </NavLink>
        ))}
      </div>
      <div className="mt-6 text-sm text-steel">
        Signed in as {staff?.name} ({staff?.email})
      </div>
      <button onClick={() => void signOut()} className="mt-3 inline-flex items-center gap-2 font-semibold text-plate-red">
        <LogOut className="size-4" aria-hidden /> Sign out
      </button>
    </div>
  );
}
