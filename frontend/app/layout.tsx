import Sidebar from "@/components/Sidebar";
import Footer from "@/components/Footer";
import SortableTables from "@/components/SortableTables";
import LeaderboardTools from "@/components/leaderboard/LeaderboardTools";
import ExportHost from "@/components/leaderboard/ExportPanel";
import CommandPalette from "@/components/CommandPalette";
import DeviceFacts from "@/components/DeviceFacts";
import NotOnSignIn from "@/components/NotOnSignIn";
import { SIGN_IN_GUARD } from "@/lib/signInGuard";
import "./globals.css";

export const metadata = {
  title: "El Dorado (The Golden One)",
  description: "Live NSE market data dashboard",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        {/* Applies the saved theme BEFORE first paint. Without this a dark-mode user gets
            a full-white flash on every navigation, because React only reaches the toggle
            after hydration. Deliberately tiny, deliberately blocking, and it must stay in
            sync with the key ThemeToggle writes. */}
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem('tradingai-theme');if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}}catch(e){}})();`,
          }}
        />
        {/* Before any page code asks the server for data: a browser without a sign-in goes to the sign-in form. */}
        <script dangerouslySetInnerHTML={{ __html: SIGN_IN_GUARD }} />
      </head>
      <body style={{ display: "flex" }}>
        <DeviceFacts />
        <NotOnSignIn>
          <SortableTables />
          {/* Every strategy leaderboard's filter bar and Export button, and the one export panel they open (7 Dec 2026) */}
          <LeaderboardTools />
          <ExportHost />
          {/* One instance for the whole app: ⌘K anywhere. Mounting it per page
              would mean several listeners racing for the same shortcut. */}
          <CommandPalette />
          <Sidebar />
        </NotOnSignIn>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
          {/* The page fills the space beside the sidebar. It used to stop at 1320px and centre itself, so on a
              wide screen or a zoomed-out browser it floated away from the sidebar with an empty band between
              them (the owner's 13 Dec 2026 report). */}
          <main className="app-main" style={{ flex: 1, minWidth: 0, padding: "32px 40px 0", width: "100%" }}>
            {children}
          </main>
          <NotOnSignIn>
            <div className="app-footer-wrap" style={{ width: "100%", padding: "0 40px" }}>
              <Footer />
            </div>
          </NotOnSignIn>
        </div>
      </body>
    </html>
  );
}
