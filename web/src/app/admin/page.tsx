"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/card";
import { fetchAuditEvents, triggerReconcile, type AuditEventItem } from "@/lib/api-client";
import { formatTimestamp } from "@/lib/utils";

export default function AdminPage() {
  const { token, me, loading } = useAuth();
  const [events, setEvents] = useState<AuditEventItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reconcileMsg, setReconcileMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAudit = useCallback(async () => {
    if (!token) return;
    try {
      const res = await fetchAuditEvents(token);
      setEvents(res.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load audit log");
    }
  }, [token]);

  useEffect(() => {
    if (token && me?.role === "admin") {
      void loadAudit();
    }
  }, [token, me, loadAudit]);

  const handleReconcile = async (dryRun: boolean) => {
    if (!token) return;
    setBusy(true);
    setReconcileMsg(null);
    try {
      const res = await triggerReconcile(token, dryRun);
      setReconcileMsg(
        `${dryRun ? "Dry-run" : "Reconciliation"} complete: ${res.actions.length} candidate job(s).`,
      );
      await loadAudit();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <Skeleton className="h-48 w-full" />;
  if (!token || me?.role !== "admin") {
    return (
      <Card className="p-6 text-sm text-slate-700">
        Administrator access is required to view audit logs and run manual reconciliation.
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Admin Operations</h1>
          <p className="text-sm text-slate-600">All actions on this page are written to the append-only audit log.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" disabled={busy} onClick={() => void handleReconcile(true)}>
            Dry-run reconcile
          </Button>
          <Button variant="danger" size="sm" disabled={busy} onClick={() => void handleReconcile(false)}>
            Run reconcile
          </Button>
        </div>
      </div>

      {reconcileMsg && (
        <div className="rounded border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900">
          {reconcileMsg}
        </div>
      )}
      {error && (
        <div role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Audit Events</h2>
        </div>
        {!events ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : events.length === 0 ? (
          <p className="p-4 text-sm text-slate-500">No audit events yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="px-4 py-2 font-medium">Action</th>
                  <th className="px-4 py-2 font-medium">Actor Role</th>
                  <th className="px-4 py-2 font-medium">Target</th>
                  <th className="px-4 py-2 font-medium">Request ID</th>
                  <th className="px-4 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-4 py-2 font-mono text-xs text-slate-900">{ev.action}</td>
                    <td className="px-4 py-2 text-xs text-slate-700">{ev.actor_role}</td>
                    <td className="px-4 py-2 font-mono text-xs text-slate-600">
                      {ev.target_type}:{ev.target_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-2 font-mono text-xs text-slate-500">{ev.request_id || "—"}</td>
                    <td className="px-4 py-2 text-xs text-slate-500">{formatTimestamp(ev.created_at)}</td>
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
