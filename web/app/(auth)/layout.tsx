import Link from "next/link";
import { ThemeToggle } from "@/components/ThemeToggle";
import { BibPanel } from "./BibPanel";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-[1.05fr_1fr]">
      <BibPanel />
      <div className="flex flex-col">
        <header className="px-5 sm:px-10 h-16 flex items-center justify-between lg:justify-end border-b-2 border-ink lg:border-0">
          <Link href="/" className="display-xl text-[28px] lg:hidden" style={{ fontStretch: "70%" }}>
            Arete<span className="text-accent">.</span>
          </Link>
          <span className="flex items-center gap-4">
            <ThemeToggle />
            <Link href="/" className="label hover:text-ink">← strona główna</Link>
          </span>
        </header>
        <main className="flex-1 flex items-center px-5 sm:px-10 py-10">
          <div className="w-full max-w-md mx-auto">{children}</div>
        </main>
        <footer className="px-5 sm:px-10 py-6 label normal-case">
          Połączenie szyfrowane (TLS) · hasła jako skrót Argon2id ·{" "}
          <Link href="/prywatnosc" className="underline">prywatność</Link>
        </footer>
      </div>
    </div>
  );
}
