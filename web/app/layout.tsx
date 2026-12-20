import type { Metadata, Viewport } from "next";
import "./tokens.css";
import "./globals.css";
import "./frame.css";
import "./x.css";
import "./screens-home.css";
import "./landing.css";
import "./screens-a.css";
import "./screens-b.css";
import "./screens-c.css";
import "./desk.css";
import { DealProvider } from "../lib/deal-context";
import { RoleProvider } from "../lib/role-context";

export const metadata: Metadata = {
  title: "Aura IPO · AI Banks IPO Agent",
  description: "Prepares IPO review papers from the offer document. A draft for review, not investment advice.",
  icons: { icon: "/brand/aura-icon-64.png", apple: "/brand/aura-icon-192.png" },
};

export const viewport: Viewport = { themeColor: "#f6f2fc" };

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* An external file, because the page CSP blocks inline scripts. It must run before paint. */}
        {/* eslint-disable-next-line @next/next/no-sync-scripts -- sets the saved theme before the first paint */}
        <script src="/theme-boot.js" />
      </head>
      <body>
        <RoleProvider>
          <DealProvider>{children}</DealProvider>
        </RoleProvider>
      </body>
    </html>
  );
}
