"use client";

import { useMemo, useState } from "react";
import { C, Footer } from "@/components/ui";
import { CATEGORIES, TERMS, type Term } from "@/lib/glossary";

const norm = (s: string) =>
  s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

export default function Slownik() {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const results = useMemo(() => {
    const needle = norm(q.trim());
    return TERMS.filter((t) => {
      if (cat && t.category !== cat) return false;
      if (!needle) return true;
      const hay = norm([t.term, ...(t.aliases ?? []), t.short, t.full ?? ""].join(" "));
      return hay.includes(needle);
    });
  }, [q, cat]);

  const grouped = useMemo(() => {
    const by: Record<string, Term[]> = {};
    for (const t of results) (by[t.category] ??= []).push(t);
    return CATEGORIES.filter((c) => by[c]?.length).map((c) => [c, by[c]] as const);
  }, [results]);

  return (
    <main className="max-w-3xl mx-auto px-5 py-8">
      <header className="mb-6">
        <h1 className="font-display text-3xl">Słownik</h1>
        <p className="text-muted text-sm mt-1">
          {TERMS.length} pojęć używanych w planie i w metrykach
        </p>
      </header>

      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Szukaj pojęcia, skrótu albo opisu"
        className="w-full bg-panel border border-line rounded-lg px-4 py-3 text-sm mb-4
                   placeholder:text-muted focus:outline-none focus:border-laurel transition-colors"
      />

      <div className="flex flex-wrap gap-2 mb-6">
        <button onClick={() => setCat(null)}
          className={`px-3 py-1 rounded text-sm border transition-colors ${
            cat === null ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
          }`}>Wszystko</button>
        {CATEGORIES.map((c) => (
          <button key={c} onClick={() => setCat(cat === c ? null : c)}
            className={`px-3 py-1 rounded text-sm border transition-colors ${
              cat === c ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
            }`}>{c}</button>
        ))}
      </div>

      {results.length === 0 && (
        <p className="text-muted text-sm">
          Nic nie pasuje do „{q}”. Spróbuj krótszego hasła albo skrótu.
        </p>
      )}

      {grouped.map(([category, terms]) => (
        <section key={category} className="mb-8">
          <h2 className="font-display text-lg mb-3">{category}</h2>
          <div className="space-y-2">
            {terms.map((t) => {
              const isOpen = open === t.term;
              return (
                <div key={t.term}
                     className="bg-panel border border-line rounded-lg overflow-hidden">
                  <button
                    onClick={() => setOpen(isOpen ? null : t.term)}
                    className="w-full text-left px-4 py-3 focus:outline-none
                               focus-visible:ring-2 focus-visible:ring-laurel">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="font-display">{t.term}</span>
                      {t.aliases && (
                        <span className="text-muted text-xs shrink-0">
                          {t.aliases.join(", ")}
                        </span>
                      )}
                    </div>
                    <p className="text-muted text-sm mt-1">{t.short}</p>
                  </button>
                  {isOpen && t.full && (
                    <div className="px-4 pb-4 pop-in">
                      <p className="text-sm leading-relaxed border-t border-line pt-3">
                        {t.full}
                      </p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      ))}

      <Footer />
    </main>
  );
}
