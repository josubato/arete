"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type Me = {
  id: string;
  username: string;
  display_name: string | null;
  email: string;
  role: "owner" | "user";
  share_metrics: string[];
  hide_route_ends: boolean;
  public_profile: boolean;
  watch: string | null;
  onboarded: boolean;
  member_no: number | null;
  survey_done: boolean;
  created_at: string;
  garmin: { status: "linked" | "error"; linked_at: string; error: string | null; mode: "full" | "personal" } | null;
};

type Session = { me: Me | null; reload: () => void; setMe: (m: Me) => void };

const Ctx = createContext<Session>({ me: null, reload: () => {}, setMe: () => {} });

/** Zalogowana osoba. Brak waznej sesji = api() przekierowuje do logowania. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const reload = useCallback(() => {
    api<Me>("/api/auth/me").then(setMe).catch(() => {
      window.location.href = `/logowanie?next=${encodeURIComponent(window.location.pathname)}`;
    });
  }, []);
  useEffect(reload, [reload]);
  return <Ctx.Provider value={{ me, reload, setMe }}>{children}</Ctx.Provider>;
}

export const useSession = () => useContext(Ctx);

export async function logout() {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  window.location.href = "/";
}
