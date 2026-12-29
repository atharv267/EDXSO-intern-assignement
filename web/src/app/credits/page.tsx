"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Card, Skeleton } from "@/components/ui/card";
import { fetchCredits, type CreditsResponse } from "@/lib/api-client";
import { formatTimestamp } from "@/lib/utils";

function entryTone(type: string) {
  if (type === "grant" || type === "release" || type === "refund") return "success" as const;
  if (type === "reserve") return "warn" as const;
  return "neutral" as const;
}

export default function CreditsPage() {
  const { token, loading: authLoading } = useAuth();
  const [data, setData] = useState<CreditsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    void fetchCredits(token)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load credits"));
  }, [token]);

  if (authLoading) return <Skeleton className="h-48 w-full" />;
  if (!token) {
    return (
      <Card className="p-6 text-sm text-slate-700">
        Sign in to view your credit ledger.{" "}
        <Link href="/login" className="font-medium underline">
          Go to sign in
        </Link>
        .
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Card className="p-4">
          <p className="text-xs text-slate-500">Available credits</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">
            {data ? data.balance : <Skeleton className="h-8 w-16" />}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Reserved for active jobs</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">
            {data ? data.reserved_balance : <Skeleton className="h-8 w-16" />}
          </p>
        </Card>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-4 py-3">
          <h1 className="text-sm font-semibold text-slate-900">Append-Only Credit Ledger</h1>
        </div>
        {error && <p className="p-4 text-sm text-red-700">{error}</p>}
        {!data ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : data.ledger.length === 0 ? (
          <p className="p-4 text-sm text-slate-500">No ledger entries recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="px-4 py-2 font-medium">Type</th>
                  <th className="px-4 py-2 font-medium">Amount</th>
                  <th className="px-4 py-2 font-medium">Reason</th>
                  <th className="px-4 py-2 font-medium">Job ID</th>
                  <th className="px-4 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.ledger.map((row) => (
                  <tr key={row.id}>
                    <td className="px-4 py-2.5">
                      <Badge tone={entryTone(row.entry_type)}>{row.entry_type}</Badge>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-900">{row.amount}</td>
                    <td className="px-4 py-2.5 text-slate-700">{row.reason}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">
                      {row.job_id ? (
                        <Link href={`/jobs/${encodeURIComponent(row.job_id)}`} className="underline">
                          {row.job_id.slice(0, 8)}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{formatTimestamp(row.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
