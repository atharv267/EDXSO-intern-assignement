"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Loader2, Upload } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge, statusTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import {
  ApiError,
  fetchJobs,
  submitGenerateJob,
  type JobRecord,
} from "@/lib/api-client";
import { createRequestId, formatTimestamp } from "@/lib/utils";

const ALLOWED_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
const MAX_BYTES = 5 * 1024 * 1024;

export default function StudioPage() {
  const router = useRouter();
  const { token, me, loading, refreshMe } = useAuth();

  const [file, setFile] = useState<File | null>(null);
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [turnstileToken, setTurnstileToken] = useState("");

  // Stable key per form attempt protects against double clicks / retries
  const idempotencyKeyRef = useRef<string>(createRequestId());

  const loadJobs = useCallback(async () => {
    if (!token) return;
    setJobsLoading(true);
    try {
      const data = await fetchJobs(token, 10);
      setJobs(data.items);
    } catch {
      // Keep UI responsive; user can refresh
    } finally {
      setJobsLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (token) void loadJobs();
  }, [token, loadJobs]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!token) {
      setFormError("Sign in before starting a generation job.");
      return;
    }
    if (!file) {
      setFormError("Choose a PNG, JPEG, or WebP product image.");
      return;
    }
    if (!ALLOWED_TYPES.has(file.type)) {
      setFormError("Only PNG, JPEG, or WebP images are supported.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setFormError("Image must be 5 MiB or smaller.");
      return;
    }
    if (description.trim().length < 3) {
      setFormError("Enter a short product description (at least 3 characters).");
      return;
    }

    setSubmitting(true);
    try {
      const result = await submitGenerateJob(token, {
        file,
        description: description.trim(),
        idempotencyKey: idempotencyKeyRef.current,
        turnstileToken: turnstileToken || undefined,
      });
      // Rotate key only after server accepted the job
      idempotencyKeyRef.current = createRequestId();
      await refreshMe();
      router.push(`/jobs/${encodeURIComponent(result.job_id)}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(`${err.message} (ref: ${err.requestId.slice(0, 8)})`);
      } else {
        setFormError("Unable to reach the server. Please try again.");
      }
      setSubmitting(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <section className="lg:col-span-7">
        <Card className="p-5">
          <div className="mb-4 flex items-start justify-between gap-4 border-b border-slate-100 pb-3">
            <div>
              <h1 className="text-lg font-semibold text-slate-900">Generate Video Ad</h1>
              <p className="mt-0.5 text-sm text-slate-600">
                Upload a product image and brief description. Processing runs asynchronously in the background.
              </p>
            </div>
            {me && (
              <span className="shrink-0 rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700">
                {me.job_credit_cost} credits / job
              </span>
            )}
          </div>

          {loading ? (
            <div className="space-y-4">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-9 w-36" />
            </div>
          ) : (
            <>
              {!token && (
                <div className="mb-4 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                  Sign in with a synthetic test account to submit jobs.{" "}
                  <Link href="/login" className="font-medium underline">
                    Go to sign in
                  </Link>
                  .
                </div>
              )}

              <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
            <div>
              <label htmlFor="product-image" className="mb-1.5 block text-sm font-medium text-slate-800">
                Product image (PNG, JPEG, WebP — max 5 MiB)
              </label>
              <Input
                id="product-image"
                name="image"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={submitting || !token}
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  setFormError(null);
                }}
              />
              {file && (
                <p className="mt-1 text-xs text-slate-500">
                  Selected: {file.name} ({Math.max(1, Math.round(file.size / 1024))} KB)
                </p>
              )}
            </div>

            <div>
              <label htmlFor="product-description" className="mb-1.5 block text-sm font-medium text-slate-800">
                Product description
              </label>
              <Textarea
                id="product-description"
                name="description"
                rows={4}
                maxLength={500}
                placeholder="Example: Fictional solar desk lamp for evening classroom reading."
                value={description}
                disabled={submitting || !token}
                onChange={(e) => {
                  setDescription(e.target.value);
                  setFormError(null);
                }}
              />
              <p className="mt-1 text-right text-xs text-slate-500">{description.length}/500</p>
            </div>

            {/* Turnstile token field is populated automatically when Cloudflare widget is enabled */}
            {process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY &&
              process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY !== "1x00000000000000000000AA" && (
                <div className="text-xs text-slate-500">
                  Bot verification active on submit.
                  <input
                    type="hidden"
                    name="turnstile_token"
                    value={turnstileToken}
                    onChange={(e) => setTurnstileToken(e.target.value)}
                  />
                </div>
              )}

            {formError && (
              <div role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
                {formError}
              </div>
            )}

            <div className="flex items-center justify-between gap-3 pt-1">
              <p className="text-xs text-slate-500">
                Credits are reserved on submit and refunded automatically if generation fails.
              </p>
              <Button type="submit" disabled={submitting || !token}>
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Submitting...</span>
                  </>
                ) : (
                  <>
                    <Upload className="h-4 w-4" aria-hidden="true" />
                    <span>Generate Video</span>
                  </>
                )}
              </Button>
            </div>
          </form>
            </>
          )}
        </Card>
      </section>

      <aside className="lg:col-span-5">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2.5">
            <h2 className="text-sm font-semibold text-slate-900">Recent Jobs</h2>
            {me && (
              <span className="text-xs text-slate-600">
                Balance: <strong className="text-slate-900">{me.balance}</strong>
              </span>
            )}
          </div>

          {!token ? (
            <p className="text-sm text-slate-500">Sign in to view your generation history.</p>
          ) : jobsLoading ? (
            <div className="space-y-2.5">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : jobs.length === 0 ? (
            <p className="text-sm text-slate-500">No jobs yet. Submit your first product above.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {jobs.map((job) => (
                <li key={job.id} className="py-2.5">
                  <Link
                    href={`/jobs/${encodeURIComponent(job.id)}`}
                    className="block rounded px-1 py-0.5 hover:bg-slate-50"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium text-slate-900">
                        {job.description}
                      </span>
                      <Badge tone={statusTone(job.status)}>{job.status}</Badge>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {formatTimestamp(job.created_at)} · {job.credit_cost} credits
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </aside>
    </div>
  );
}
