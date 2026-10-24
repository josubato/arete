"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Avatar, type PublicUser } from "@/components/social";
import { api, ApiError } from "@/lib/api";

type Person = PublicUser & { since?: string };
type Found = PublicUser & { following: "none" | "pending" | "accepted"; follows_you: "none" | "pending" | "accepted" };
type Lists = { following: Person[]; followers: Person[]; requests: Person[]; sent: Person[] };

function Row({ u, children }: { u: PublicUser; children?: React.ReactNode }) {
  return (
    <li className="flex items-center gap-3 py-3 border-b border-line last:border-0 pop-in">
      <Link href={`/u/${u.username}`}><Avatar user={u} size={40} /></Link>
      <Link href={`/u/${u.username}`} className="min-w-0 flex-1">
        <b className="block truncate">{u.display_name}</b>
        <span className="label normal-case">@{u.username}</span>
      </Link>
      <div className="flex gap-2 shrink-0">{children}</div>
    </li>
  );
}

export default function FriendsPage() {
  const [people, setPeople] = useState<Found[]>([]);
  const [peopleMore, setPeopleMore] = useState(false);
  const [peoplePage, setPeoplePage] = useState(0);
  const [q, setQ] = useState("");
  const [found, setFound] = useState<Found[]>([]);
  const [lists, setLists] = useState<Lists | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = () => api<Lists>("/api/follows").then(setLists).catch(() => {});
  const loadPeople = async (page: number) => {
    const r = await api<{ items: Found[]; more: boolean }>(`/api/users?page=${page}`);
    setPeople((prev) => (page === 0 ? r.items : [...prev, ...r.items]));
    setPeopleMore(r.more);
    setPeoplePage(page);
  };
  useEffect(() => { load(); loadPeople(0).catch(() => {}); }, []);

  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) { setFound([]); return; }
    const t = setTimeout(() => {
      api<Found[]>(`/api/users/search?q=${encodeURIComponent(term)}`).then(setFound)
        .catch((e: ApiError) => setErr(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  const act = async (path: string, method: "POST" | "DELETE") => {
    setErr(null);
    try {
      await api(path, { method });
      await load();
      await loadPeople(0);
      if (q.trim().length >= 2) setFound(await api<Found[]>(`/api/users/search?q=${encodeURIComponent(q.trim())}`));
    } catch (e) {
      setErr((e as ApiError).message);
    }
  };

  const small = "btn !min-h-[38px] !px-3 text-sm";

  return (
    <main className="max-w-3xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <p className="label">Obserwujesz za zgodą - zawsze</p>
      <h1 className="display-xl text-[72px] sm:text-[104px] mt-2">Znajomi</h1>

      <section className="mt-8">
        <label htmlFor="search" className="label">Szukaj po nazwie użytkownika</label>
        <input id="search" className="field mt-2 text-lg" placeholder="@nazwa" value={q} autoComplete="off"
               onChange={(e) => setQ(e.target.value)} />
        {err && <p className="text-halt text-sm mt-2">{err}</p>}
        {found.length > 0 && (
          <ul className="mt-3 border-2 border-ink bg-card px-4">
            {found.map((u) => (
              <Row key={u.username} u={u}>
                {u.follows_you === "accepted" && <span className="label self-center hidden sm:inline">obserwuje Cię</span>}
                {u.following === "none" && (
                  <button className={`${small} btn-primary`} onClick={() => act(`/api/follows/${u.username}`, "POST")}>
                    Obserwuj
                  </button>
                )}
                {u.following === "pending" && (
                  <button className={`${small} btn-ghost`} onClick={() => act(`/api/follows/${u.username}`, "DELETE")}>
                    Wysłano · cofnij
                  </button>
                )}
                {u.following === "accepted" && (
                  <button className={`${small} btn-ghost`} onClick={() => act(`/api/follows/${u.username}`, "DELETE")}>
                    Obserwujesz ✓
                  </button>
                )}
              </Row>
            ))}
          </ul>
        )}
        {q.trim().length >= 2 && found.length === 0 && <p className="mt-3 text-muted text-sm">Nikogo takiego.</p>}
      </section>

      {lists && lists.requests.length > 0 && (
        <section className="mt-12">
          <h2 className="font-display text-4xl">Chcą Cię obserwować <span className="text-accent">{lists.requests.length}</span></h2>
          <p className="text-sm text-muted mt-1">Po akceptacji zobaczą to, co udostępniasz w <Link href="/ustawienia#udostepnianie" className="underline">ustawieniach</Link>.</p>
          <ul className="mt-4 border-t-2 border-ink">
            {lists.requests.map((u) => (
              <Row key={u.username} u={u}>
                <button className={`${small} btn-primary`} onClick={() => act(`/api/follows/requests/${u.username}/accept`, "POST")}>
                  Akceptuj
                </button>
                <button className={`${small} btn-ghost`} onClick={() => act(`/api/followers/${u.username}`, "DELETE")}>
                  Odrzuć
                </button>
              </Row>
            ))}
          </ul>
        </section>
      )}

      {people.length > 0 && (
        <section className="mt-12">
          <h2 className="font-display text-4xl">Ludzie w Arete</h2>
          <p className="text-sm text-muted mt-1">Każdy widzi ich aktywności w skrócie. Po zaakceptowaniu prośby - także mapy i szczegóły.</p>
          <ul className="mt-4 border-t-2 border-ink">
            {people.map((u) => (
              <Row key={u.username} u={u}>
                {u.following === "none" && (
                  <button className={`${small} btn-primary`} onClick={() => act(`/api/follows/${u.username}`, "POST")}>Obserwuj</button>
                )}
                {u.following === "pending" && <span className="label self-center">prośba wysłana</span>}
                {u.following === "accepted" && <span className="label self-center text-go">obserwujesz</span>}
              </Row>
            ))}
          </ul>
          {peopleMore && (
            <button className="btn btn-ghost mt-4" onClick={() => loadPeople(peoplePage + 1)}>Więcej osób</button>
          )}
        </section>
      )}

      <div className="grid sm:grid-cols-2 gap-10 mt-12">
        <section>
          <h2 className="font-display text-3xl">Obserwujesz <span className="text-muted">{lists?.following.length ?? 0}</span></h2>
          <ul className="mt-3 border-t-2 border-ink">
            {lists?.following.map((u) => (
              <Row key={u.username} u={u}>
                <button className="label hover:text-halt" onClick={() => act(`/api/follows/${u.username}`, "DELETE")}>przestań</button>
              </Row>
            ))}
            {lists?.sent.map((u) => (
              <Row key={u.username} u={u}><span className="label">czeka</span></Row>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="font-display text-3xl">Obserwują Cię <span className="text-muted">{lists?.followers.length ?? 0}</span></h2>
          <ul className="mt-3 border-t-2 border-ink">
            {lists?.followers.map((u) => (
              <Row key={u.username} u={u}>
                <button className="label hover:text-halt" onClick={() => act(`/api/followers/${u.username}`, "DELETE")}>usuń</button>
              </Row>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
