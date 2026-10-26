"use client";

import { useEffect, useState } from "react";
import { GarminConnect } from "@/components/GarminConnect";
import { PasswordRules, passwordOk } from "@/components/PasswordRules";
import { Survey } from "@/components/Survey";
import { type Me, useSession } from "@/components/session";
import { api, ApiError } from "@/lib/api";

const SHARE: { key: string; label: string; hint: string }[] = [
  { key: "activities", label: "Aktywności", hint: "treningi z mapą, brawa i komentarze" },
  { key: "hrv", label: "HRV", hint: "zmienność rytmu serca w nocy" },
  { key: "sleep", label: "Sen", hint: "długość i ocena snu" },
  { key: "rhr", label: "Tętno spoczynkowe", hint: "" },
  { key: "body_battery", label: "Body Battery", hint: "" },
  { key: "steps", label: "Kroki", hint: "" },
  { key: "vo2max", label: "VO2max", hint: "" },
  { key: "weight", label: "Waga", hint: "zastanów się dwa razy 🙂" },
];

function Section({ id, title, children, lead }: { id: string; title: string; lead?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="border-t-2 border-ink pt-6 pb-10 scroll-mt-24">
      <h2 className="font-display text-4xl">{title}</h2>
      {lead && <p className="text-muted mt-1 max-w-prose">{lead}</p>}
      <div className="mt-6">{children}</div>
    </section>
  );
}

function Msg({ ok, text }: { ok?: boolean; text: string | null }) {
  if (!text) return null;
  return <p className={`text-sm mt-3 pop-in ${ok ? "text-go" : "text-halt"}`} role="status">{text}</p>;
}

/* ---------- Garmin ---------- */

function Garmin({ me, reload }: { me: Me; reload: () => void }) {
  const [relink, setRelink] = useState(false);

  const unlink = async () => {
    if (!confirm("Odpiąć Garmina? Pobrane dane zostaną, nowe przestaną spływać.")) return;
    await api("/api/garmin", { method: "DELETE" });
    reload();
  };

  if (me.garmin?.status === "linked" && !relink) {
    return (
      <div className="flex flex-wrap items-center gap-4">
        <span className="inline-flex items-center gap-2 font-semibold text-go">
          <span className="w-3 h-3 rounded-full bg-go" />
          {me.garmin.mode === "personal" ? "Oficjalny klucz" : "Pełny login"} · od {new Date(me.garmin.linked_at).toLocaleDateString("pl-PL")}
        </span>
        <span className="text-sm text-muted">Dane spływają o 7:30 i 21:30, a na stronie Dziś pobierzesz je od razu.</span>
        <div className="ml-auto flex gap-2">
          <button className="btn btn-ghost" onClick={() => setRelink(true)}>Zmień sposób</button>
          <button className="btn btn-ghost" onClick={unlink}>Odepnij</button>
        </div>
      </div>
    );
  }
  return <GarminConnect me={me} onLinked={() => { setRelink(false); reload(); }} />;
}

/* ---------- strona ---------- */

type SessionRow = { id: string; current: boolean; created_at: string; last_seen_at: string; user_agent: string | null; ip: string | null };

function device(ua: string | null): string {
  if (!ua) return "nieznane urządzenie";
  const os = /iPhone|iPad/.test(ua) ? "iPhone/iPad" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows"
    : /Mac OS/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
  const br = /Edg\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox" : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "przeglądarka";
  return `${br}${os ? ` · ${os}` : ""}`;
}

export default function SettingsPage() {
  const { me, reload, setMe } = useSession();
  const [name, setName] = useState("");
  const [share, setShare] = useState<string[]>([]);
  const [hideEnds, setHideEnds] = useState(true);
  const [publicProfile, setPublicProfile] = useState(true);
  const [saved, setSaved] = useState<string | null>(null);
  const [pw, setPw] = useState({ current: "", next: "" });
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [del, setDel] = useState("");
  const [delMsg, setDelMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    setName(me.display_name ?? "");
    setShare(me.share_metrics);
    setHideEnds(me.hide_route_ends);
    setPublicProfile(me.public_profile);
  }, [me]);
  const loadSessions = () => api<SessionRow[]>("/api/auth/sessions").then(setSessions).catch(() => {});
  useEffect(() => { loadSessions(); }, []);

  if (!me) return <main className="max-w-3xl mx-auto px-4 py-12 text-muted">Wczytuję…</main>;

  const save = async (patch: Partial<Me>, label: string) => {
    const r = await api<Me>("/api/auth/me", { method: "PATCH", json: patch });
    setMe(r);
    setSaved(label);
    setTimeout(() => setSaved(null), 2500);
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    try {
      await api("/api/auth/password", { method: "POST", json: { current: pw.current, new: pw.next } });
      setPw({ current: "", next: "" });
      setPwMsg({ ok: true, text: "Hasło zmienione. Inne urządzenia zostały wylogowane." });
      loadSessions();
    } catch (e) {
      setPwMsg({ ok: false, text: (e as ApiError).problems.join(", ") });
    }
  };

  const deleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirm("Na pewno? Konto i wszystkie dane znikną bezpowrotnie.")) return;
    try {
      await api("/api/auth/delete-account", { method: "POST", json: { password: del } });
      window.location.href = "/";
    } catch (e) {
      setDelMsg((e as ApiError).message);
    }
  };

  return (
    <main className="max-w-3xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <p className="label">@{me.username} · {me.email}</p>
      <h1 className="display-xl text-[64px] sm:text-[96px] mt-2 mb-10">Ustawienia</h1>

      <Section id="profil" title="Profil">
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); save({ display_name: name }, "Zapisano"); }}>
          <div className="flex-1 min-w-[220px]">
            <label htmlFor="name" className="label">Imię widoczne dla znajomych</label>
            <input id="name" className="field mt-2" maxLength={60} value={name} onChange={(e) => setName(e.target.value)}
                   placeholder={me.username} />
          </div>
          <button className="btn btn-primary">Zapisz</button>
        </form>
        <Msg ok text={saved === "Zapisano" ? "Zapisano" : null} />
      </Section>

      <Section id="cele" title="Twoje cele" lead="Z tej ankiety Arete układa koszyk treningów na tydzień i liczy kalorie.">
        <Survey compact onSaved={() => { reload(); setSaved("Cele zapisane"); }} />
        <Msg ok text={saved === "Cele zapisane" ? "Zapisane - plan na Dziś już się zmienił." : null} />
      </Section>

      <Section id="garmin" title="Garmin" lead="Skąd Arete bierze Twoje dane: sen, HRV, tętno, aktywności z trasą.">
        <Garmin me={me} reload={reload} />
      </Section>

      <Section id="widocznosc" title="Kto mnie widzi"
               lead="Publiczny profil: inni użytkownicy Arete widzą Twoją nazwę, aktywności w skrócie (sport, czas, dystans, kalorie) i miejsce w rankingu. Mapy, tętno i metryki - tylko obserwujący.">
        <label className="flex items-start gap-3 cursor-pointer">
          <input type="checkbox" className="mt-1 w-5 h-5 accent-[rgb(var(--accent))]" checked={publicProfile}
                 onChange={() => { setPublicProfile(!publicProfile); save({ public_profile: !publicProfile }, "public"); }} />
          <span>
            <b>Publiczny profil i ranking</b>
            <span className="block text-sm text-muted">Wyłączone: widzą Cię tylko zaakceptowani obserwujący, nie ma Cię w rankingu ani na liście ludzi.</span>
          </span>
        </label>
        <Msg ok text={saved === "public" ? "Zapisano" : null} />
      </Section>

      <Section id="udostepnianie" title="Co widzą obserwujący"
               lead="Osoby, których prośbę zaakceptujesz, widzą dodatkowo to, co tu zaznaczysz.">
        <ul className="grid sm:grid-cols-2 gap-3">
          {SHARE.map((s) => {
            const on = share.includes(s.key);
            return (
              <li key={s.key}>
                <label className={`flex items-start gap-3 p-3 border-2 cursor-pointer transition-colors ${on ? "border-ink bg-card" : "border-line"}`}>
                  <input type="checkbox" className="mt-1 w-5 h-5 accent-[rgb(var(--accent))]" checked={on}
                         onChange={() => {
                           const next = on ? share.filter((k) => k !== s.key) : [...share, s.key];
                           setShare(next);
                           save({ share_metrics: next }, "share");
                         }} />
                  <span><b>{s.label}</b>{s.hint && <span className="block text-sm text-muted">{s.hint}</span>}</span>
                </label>
              </li>
            );
          })}
        </ul>
        <label className="flex items-start gap-3 mt-6 cursor-pointer">
          <input type="checkbox" className="mt-1 w-5 h-5 accent-[rgb(var(--accent))]" checked={hideEnds}
                 onChange={() => { setHideEnds(!hideEnds); save({ hide_route_ends: !hideEnds }, "share"); }} />
          <span>
            <b>Ukrywaj początek i koniec trasy</b>
            <span className="block text-sm text-muted">Znajomi nie zobaczą pierwszych i ostatnich 300 m - po nich łatwo trafić pod Twój dom.</span>
          </span>
        </label>
        <Msg ok text={saved === "share" ? "Zapisano" : null} />
      </Section>

      <Section id="haslo" title="Hasło">
        <form onSubmit={changePassword} className="flex flex-col gap-4 max-w-md">
          <div>
            <label htmlFor="pw-cur" className="label">Obecne hasło</label>
            <input id="pw-cur" type="password" className="field mt-2" autoComplete="current-password" required
                   value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
          </div>
          <div>
            <label htmlFor="pw-new" className="label">Nowe hasło</label>
            <input id="pw-new" type="password" className="field mt-2" autoComplete="new-password" required
                   value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            <PasswordRules password={pw.next} />
          </div>
          <button className="btn btn-primary self-start" disabled={!passwordOk(pw.next) || !pw.current}>Zmień hasło</button>
          {pwMsg && <Msg ok={pwMsg.ok} text={pwMsg.text} />}
        </form>
      </Section>

      <Section id="sesje" title="Zalogowane urządzenia">
        <ul className="text-sm">
          {sessions.map((s) => (
            <li key={s.id} className="flex flex-wrap gap-x-4 py-2 border-b border-line">
              <b>{device(s.user_agent)}</b>
              {s.current && <span className="label text-go">to urządzenie</span>}
              <span className="text-muted ml-auto">ostatnio {new Date(s.last_seen_at).toLocaleString("pl-PL")}</span>
            </li>
          ))}
        </ul>
        {sessions.length > 1 && (
          <button className="btn btn-ghost mt-4" onClick={async () => { await api("/api/auth/logout-others", { method: "POST" }); loadSessions(); }}>
            Wyloguj pozostałe
          </button>
        )}
      </Section>

      {me.role !== "owner" && (
        <Section id="usun" title="Usuń konto" lead="Konto, dane z Garmina, aktywności, komentarze i brawa znikną od razu i na zawsze.">
          <form onSubmit={deleteAccount} className="flex flex-wrap items-end gap-3 max-w-md">
            <div className="flex-1 min-w-[200px]">
              <label htmlFor="del" className="label">Potwierdź hasłem</label>
              <input id="del" type="password" className="field mt-2" required value={del} onChange={(e) => setDel(e.target.value)} />
            </div>
            <button className="btn border-2 border-halt text-halt hover:bg-halt hover:text-white">Usuń konto</button>
          </form>
          <Msg text={delMsg} />
        </Section>
      )}
    </main>
  );
}
