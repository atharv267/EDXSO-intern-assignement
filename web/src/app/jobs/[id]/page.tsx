"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Download } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge, statusTone } from "@/components/ui/badge";
import { Card, Skeleton } from "@/components/ui/card";
import { useJobStream } from "@/lib/use-job-stream";
import { formatTimestamp } from "@/lib/utils";

const STEPS = ["queued", "running", "terminal"] as const;

function stepState(status: string, step: (typeof STEPS)[number]): "done" | "active" | "pending" {
  if (step === "queued") {
    return status === "queued" ? "active" : "done";
  }
  if (step === "running") {
    if (status === "queued") return "pending";
    if (status === "running") return "active";
    return "done";
  }
  if (status === "succeeded" || status === "failed" || status === "abandoned") {
    return "done";
  }
  return "pending";
}

export default function JobDetailPage() {
  const params = useParams<{ id: string }>();
  const jobId = typeof params?.id === "string" ? params.id : "";
  const { token, loading: authLoading } = useAuth();
  const { job, error, mode } = useJobStream(jobId, token);

  if (authLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  if (!token) {
    return (
      <Card className="p-6">
        <p className="text-sm text-slate-700">
          Sign in to inspect this job.{" "}
          <Link href="/login" className="font-medium underline">
            Go to sign in
          </Link>
          .
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Studio
        </Link>
        <span className="text-xs text-slate-500">Live updates: {mode}</span>
      </div>

      <Card className="p-5">
        {error && (
          <div role="alert" className="mb-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {error}
          </div>
        )}

        {!job ? (
          <div className="space-y-3">
            <Skeleton className="h-6 w-56" />
            <Skeleton className="h-4 w-80" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <h1 className="text-lg font-semibold text-slate-900">Job Status</h1>
                <p className="mt-0.5 font-mono text-xs text-slate-500">{job.id}</p>
              </div>
              <Badge tone={statusTone(job.status)}>{job.status}</Badge>
            </div>

            <ol className="grid grid-cols-3 gap-2" aria-label="Job progress">
              {STEPS.map((step) => {
                const st = stepState(job.status, step);
                const label =
                  step === "queued" ? "Queued" : step === "running" ? "Generating" : job.status === "succeeded" ? "Succeeded" : job.status === "failed" || job.status === "abandoned" ? job.status : "Complete";
                return (
                  <li
                    key={step}
                    className={`rounded border px-3 py-2 text-xs font-medium capitalize ${
                      st === "done"
                        ? "border-green-200 bg-green-50 text-green-800"
                        : st === "active"
                          ? "border-blue-200 bg-blue-50 text-blue-800"
                          : "border-slate-200 bg-slate-50 text-slate-500"
                    }`}
                  >
                    {label}
                  </li>
                );
              })}
            </ol>

            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-slate-500">Description</dt>
                <dd className="mt-0.5 text-slate-900">{job.description}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Credits</dt>
                <dd className="mt-0.5 text-slate-900">
                  {job.credit_cost} ({job.status === "succeeded" ? "captured" : job.status === "failed" || job.status === "abandoned" ? "released" : "reserved"})
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Created</dt>
                <dd className="mt-0.5 text-slate-900">{formatTimestamp(job.created_at)}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Attempts / Request ID</dt>
                <dd className="mt-0.5 font-mono text-xs text-slate-700">
                  {job.attempt_count} · {job.request_id || "—"}
                </dd>
              </div>
            </dl>

            {(job.status === "failed" || job.status === "abandoned") && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-900">
                <p className="font-medium">{job.error_message ?? "Generation did not complete."}</p>
                {job.error_code && (
                  <p className="mt-0.5 font-mono text-xs text-red-700">Code: {job.error_code}</p>
                )}
              </div>
            )}

            {job.status === "succeeded" && job.output_url && (
              <div className="space-y-3 border-t border-slate-100 pt-4">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-900">Generated Placeholder Output</h2>
                  <a
                    href={job.output_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Download (signed link)
                  </a>
                </div>
                <video
                  controls
                  preload="metadata"
                  className="aspect-video w-full rounded border border-slate-200 bg-slate-900"
                  src={job.output_url}
                >
                  Your browser does not support embedded video playback.
                </video>
                <p className="text-xs text-slate-500">
                  Signed links expire automatically. Refresh this page to request a new link.
                </p>
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
