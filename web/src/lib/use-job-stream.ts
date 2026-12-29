"use client";

import { useEffect, useState } from "react";
import { fetchJob, type JobRecord } from "@/lib/api-client";
import { createRequestId } from "@/lib/utils";

const TERMINAL_STATUSES = new Set(["succeeded", "failed", "abandoned"]);

export type StreamMode = "connecting" | "sse" | "polling" | "done";

/**
 * Streams live job updates via fetch()-based SSE (keeps Bearer JWT out of URL query strings)
 * and falls back automatically to polling if the stream drops or is unavailable.
 */
export function useJobStream(jobId: string, token: string | null) {
  const [job, setJob] = useState<JobRecord | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<StreamMode>("connecting");

  useEffect(() => {
    if (!token || !jobId) return;

    let cancelled = false;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    const controller = new AbortController();

    const startPolling = () => {
      if (cancelled || pollTimer) return;
      setMode("polling");

      const pollOnce = async () => {
        try {
          const latest = await fetchJob(token, jobId);
          if (cancelled) return;
          setJob(latest);
          setError(null);
          if (TERMINAL_STATUSES.has(latest.status)) {
            setMode("done");
            if (pollTimer) clearInterval(pollTimer);
          }
        } catch (err) {
          if (cancelled) return;
          setError(err instanceof Error ? err.message : "Unable to load job status");
        }
      };

      void pollOnce();
      pollTimer = setInterval(() => {
        void pollOnce();
      }, 3000);
    };

    const startSse = async () => {
      try {
        const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/events`, {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
            Accept: "text/event-stream",
            "X-Request-ID": createRequestId(),
          },
          signal: controller.signal,
          cache: "no-store",
        });

        if (!res.ok || !res.body) {
          startPolling();
          return;
        }

        if (cancelled) return;
        setMode("sse");

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!cancelled) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";

          for (const frame of frames) {
            if (!frame.includes("event: status")) continue;
            const dataLine = frame
              .split("\n")
              .find((line) => line.startsWith("data:"));
            if (!dataLine) continue;

            const parsed = JSON.parse(dataLine.slice(5).trim()) as JobRecord;
            if (cancelled) return;
            setJob(parsed);
            setError(null);

            if (TERMINAL_STATUSES.has(parsed.status)) {
              setMode("done");
              return;
            }
          }
        }

        if (!cancelled) startPolling();
      } catch {
        if (!cancelled) startPolling();
      }
    };

    void startSse();

    return () => {
      cancelled = true;
      controller.abort();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [jobId, token]);

  return { job, error, mode };
}
