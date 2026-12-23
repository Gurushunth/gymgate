import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { supabase } from "./supabase";

/**
 * Refresh live data when the camera reports something. With Supabase configured this listens to
 * Realtime inserts/updates on events, alerts and visits (RLS limits them to the coach's gym).
 * Without it, screens fall back to polling via their query's refetchInterval.
 */
export function useLiveUpdates(gymId: string | undefined) {
  const qc = useQueryClient();
  useEffect(() => {
    if (!supabase || !gymId) return;
    const client = supabase;
    const refresh = () => {
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["alerts"] });
    };
    const channel = client.channel(`gym-${gymId}`);
    for (const table of ["attendance_events", "alerts", "visits"]) {
      channel.on("postgres_changes", { event: "*", schema: "public", table, filter: `gym_id=eq.${gymId}` }, refresh);
    }
    channel.subscribe();
    return () => {
      void client.removeChannel(channel);
    };
  }, [gymId, qc]);
}

export const LIVE_POLL_MS = supabase ? 30_000 : 5_000;
