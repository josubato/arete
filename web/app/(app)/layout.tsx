import { Nav } from "@/components/Nav";
import { Onboarding } from "@/components/Onboarding";
import { SessionProvider } from "@/components/session";

// strony po zalogowaniu - wspolny pasek, sesja i powitanie przy pierwszym wejsciu
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider>
      <Nav />
      {children}
      <Onboarding />
    </SessionProvider>
  );
}
