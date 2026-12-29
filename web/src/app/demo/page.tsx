"use client";

import { useEffect, useState } from "react";
import { Card, Skeleton } from "@/components/ui/card";
import { fetchDemoCatalog, type DemoCatalogItem } from "@/lib/api-client";

export default function DemoCatalogPage() {
  const [items, setItems] = useState<DemoCatalogItem[] | null>(null);
  const [notice, setNotice] = useState("All catalog entries are synthetic demo records.");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchDemoCatalog(12)
      .then((res) => {
        setNotice(res.fictional_notice);
        setItems(res.items);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load demo catalog"));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Demo Catalog (Fictional)</h1>
        <p className="mt-0.5 text-sm text-slate-600">{notice}</p>
      </div>

      {error && (
        <div role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      {!items ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-28 w-full" />
          ))}
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <Card key={item.slug} className="p-4">
              <p className="text-xs font-medium text-slate-500">{item.category}</p>
              <h2 className="mt-1 text-sm font-semibold text-slate-900">{item.title}</h2>
              <p className="mt-1.5 text-xs text-slate-600">{item.summary}</p>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
