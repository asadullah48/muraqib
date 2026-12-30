import type { Metadata } from "next";

import { AppShell } from "@/components/app-shell";
import { sessionToken } from "@/lib/session";

import "./globals.css";

export const metadata: Metadata = {
  title: "Muraqib · Governed invoice exceptions",
  description: "Synthetic evidence and approval demo",
  robots: { index: false, follow: false }
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const loggedIn = Boolean(await sessionToken());
  return (
    <html lang="en">
      <body>
        <AppShell loggedIn={loggedIn}>{children}</AppShell>
      </body>
    </html>
  );
}
