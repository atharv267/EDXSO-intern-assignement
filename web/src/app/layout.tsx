import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppHeader } from "@/components/app-header";
import { AuthProvider } from "@/components/auth-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "EDXSO Ad Studio (Fictional Demo)",
  description: "Synthetic AI video-ad generation studio for the EDXSO DevSecOps internship assignment.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#f6f7f9] text-[#16181d]">
        <AuthProvider>
          <AppHeader />
          <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6">{children}</main>
          <footer className="mx-auto max-w-5xl px-4 pb-8 pt-4 text-xs text-slate-500 sm:px-6">
            Fictional demo application using synthetic test data and simulated video generation (30–90s).
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
