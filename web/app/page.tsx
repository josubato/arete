import { Landing } from "./Landing";

// strona startowa dla niezalogowanych (zalogowanych middleware przenosi do /dzis)
export default function Home() {
  return <Landing />;
}
