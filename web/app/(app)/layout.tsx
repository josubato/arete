import { Nav } from "@/components/Nav";
import { SessionProvider } from "@/components/session";

// strony po zalogowaniu - wspolny pasek i sesja
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider>
      <Nav />
      {children}
    </SessionProvider>
  );
}
