"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { getSupabaseClient } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const { configured } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);

    const supabase = getSupabaseClient();
    if (!supabase) {
      setError("Authentication environment variables are not configured yet.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "signin") {
        const { error: signInErr } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (signInErr) {
          setError("Invalid email or password.");
          setSubmitting(false);
          return;
        }
        router.push("/");
      } else {
        const { error: signUpErr } = await supabase.auth.signUp({
          email: email.trim(),
          password,
        });
        if (signUpErr) {
          setError(signUpErr.message);
          setSubmitting(false);
          return;
        }
        setNotice("Account created. Check confirmation settings or sign in.");
        setSubmitting(false);
      }
    } catch {
      setError("Authentication request failed. Try again.");
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md py-6">
      <Card className="p-6">
        <h1 className="text-lg font-semibold text-slate-900">
          {mode === "signin" ? "Sign in" : "Create test account"}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Use synthetic credentials only. Do not enter real personal information.
        </p>

        {!configured && (
          <div className="mt-4 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
            Supabase public env vars (<code>NEXT_PUBLIC_SUPABASE_URL</code>,{" "}
            <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code>) are not set in this build.
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium text-slate-800">
              Email
            </label>
            <Input
              id="email"
              type="email"
              required
              autoComplete="email"
              placeholder="tester@fictional.edxso.invalid"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium text-slate-800">
              Password
            </label>
            <Input
              id="password"
              type="password"
              required
              minLength={8}
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {error && (
            <div role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </div>
          )}
          {notice && (
            <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
              {notice}
            </div>
          )}

          <Button type="submit" className="w-full" disabled={submitting || !configured}>
            {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>{mode === "signin" ? "Sign in" : "Create account"}</span>
          </Button>
        </form>

        <div className="mt-4 border-t border-slate-100 pt-3 text-center text-xs text-slate-600">
          {mode === "signin" ? (
            <button type="button" className="underline" onClick={() => setMode("signup")}>
              Need a synthetic test account? Sign up
            </button>
          ) : (
            <button type="button" className="underline" onClick={() => setMode("signin")}>
              Already have an account? Sign in
            </button>
          )}
        </div>
      </Card>
    </div>
  );
}
