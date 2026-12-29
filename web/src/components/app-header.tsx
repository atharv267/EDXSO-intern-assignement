"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Studio" },
  { href: "/credits", label: "Credits" },
  { href: "/demo", label: "Demo Catalog" },
];

export function AppHeader() {
  const pathname = usePathname();
  const { me, token, loading, signOut } = useAuth();

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="text-sm font-semibold tracking-tight text-slate-900">
            EDXSO Ad Studio
          </Link>
          <nav aria-label="Main navigation" className="hidden items-center gap-1 sm:flex">
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "rounded px-2.5 py-1.5 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                  pathname === item.href && "bg-slate-100 font-medium text-slate-900",
                )}
              >
                {item.label}
              </Link>
            ))}
            {me?.role === "admin" && (
              <Link
                href="/admin"
                className={cn(
                  "rounded px-2.5 py-1.5 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                  pathname === "/admin" && "bg-slate-100 font-medium text-slate-900",
                )}
              >
                Admin
              </Link>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-3 text-sm">
          {!loading && me && (
            <span className="hidden text-xs text-slate-600 sm:inline">
              {me.balance} credits
              {me.reserved_balance > 0 ? ` (${me.reserved_balance} held)` : ""}
            </span>
          )}
          {!loading && token ? (
            <Button variant="ghost" size="sm" onClick={() => void signOut()}>
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign out</span>
            </Button>
          ) : (
            <Link
              href="/login"
              className="rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
            >
              Sign in
            </Link>
          )}
        </div>
      </div>

      {/* Compact mobile nav keeps layout shift zero */}
      <nav
        aria-label="Mobile navigation"
        className="flex gap-1 overflow-x-auto border-t border-slate-100 px-4 py-1.5 sm:hidden"
      >
        {NAV_ITEMS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={cn(
              "whitespace-nowrap rounded px-2.5 py-1 text-xs text-slate-600",
              pathname === item.href && "bg-slate-100 font-medium text-slate-900",
            )}
          >
            {item.label}
          </Link>
        ))}
        {me?.role === "admin" && (
          <Link
            href="/admin"
            className={cn(
              "whitespace-nowrap rounded px-2.5 py-1 text-xs text-slate-600",
              pathname === "/admin" && "bg-slate-100 font-medium text-slate-900",
            )}
          >
            Admin
          </Link>
        )}
      </nav>
    </header>
  );
}
