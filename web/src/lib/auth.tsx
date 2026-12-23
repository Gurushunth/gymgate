import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, configureApi } from "./api";
import { supabase } from "./supabase";
import type { Gym, Staff } from "./types";

interface AuthState {
  loading: boolean;
  staff: Staff | null;
  gym: Gym | null;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
  mode: "supabase" | "dev";
}

const Ctx = createContext<AuthState | null>(null);
const DEV_TOKEN_KEY = "gymgate.devToken";

function readDevToken(): string | null {
  try {
    return localStorage.getItem(DEV_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [staff, setStaff] = useState<Staff | null>(null);
  const [gym, setGym] = useState<Gym | null>(null);
  const mode = supabase ? "supabase" : "dev";

  const clear = useCallback(() => {
    setStaff(null);
    setGym(null);
    try {
      localStorage.removeItem(DEV_TOKEN_KEY);
    } catch {
      /* storage blocked */
    }
  }, []);

  useEffect(() => {
    configureApi(async () => {
      if (supabase) return (await supabase.auth.getSession()).data.session?.access_token ?? null;
      return readDevToken();
    }, clear);
  }, [clear]);

  const refresh = useCallback(async () => {
    try {
      const me = await api<{ staff: Staff; gym: Gym }>("/me");
      setStaff(me.staff);
      setGym(me.gym);
    } catch {
      setStaff(null);
      setGym(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (supabase) {
      const { data } = supabase.auth.onAuthStateChange((_e, session) => {
        if (session) void refresh();
        else {
          clear();
          setLoading(false);
        }
      });
      return () => data.subscription.unsubscribe();
    }
    if (readDevToken()) void refresh();
    else setLoading(false);
  }, [refresh, clear]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      if (supabase) {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw new Error(error.message);
        await refresh();
        return;
      }
      const res = await api<{ access_token: string; staff: Staff; gym: Gym }>("/dev/login", {
        method: "POST",
        json: { email, password },
        auth: false,
      });
      try {
        localStorage.setItem(DEV_TOKEN_KEY, res.access_token);
      } catch {
        /* storage blocked */
      }
      setStaff(res.staff);
      setGym(res.gym);
    },
    [refresh],
  );

  const signOut = useCallback(async () => {
    if (supabase) await supabase.auth.signOut();
    clear();
  }, [clear]);

  const value = useMemo(
    () => ({ loading, staff, gym, signIn, signOut, refresh, mode }) as AuthState,
    [loading, staff, gym, signIn, signOut, refresh, mode],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
