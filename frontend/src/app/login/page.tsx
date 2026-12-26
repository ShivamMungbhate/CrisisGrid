"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Info, Lock, Shield } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/AuthContext";
import { apiFetch } from "@/lib/api";
import { DemoTag } from "@/components/ui/Badges";

interface DemoAccount {
  role: string;
  label: string;
  email: string;
  name: string;
}

function LoginContent() {
  const { login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  useEffect(() => {
    apiFetch<{ demo_mode: boolean; accounts: DemoAccount[] }>("/auth/demo-accounts")
      .then((res) => {
        if (res.demo_mode) setDemoAccounts(res.accounts);
      })
      .catch(() => {});
  }, []);

  const redirectForRole = (role: string) => {
    if (nextPath && nextPath.startsWith("/")) return nextPath;
    if (role === "rescue_member") return "/rescue";
    if (role === "shelter_manager") return "/command/shelters";
    if (role === "admin") return "/command";
    return "/track";
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await login(email.trim(), password);
      toast.success(`Signed in as ${user.full_name}`);
      router.replace(redirectForRole(user.role));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sign-in failed";
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-ops-bg flex flex-col justify-center px-4 py-8">
      <div className="mx-auto w-full max-w-md">
        <Link href="/" className="mb-5 inline-flex items-center gap-1.5 text-xs text-ops-muted hover:text-ops-text">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to CrisisGrid
        </Link>

        <div className="ops-card p-6 border-ops-borderStrong">
          <div className="flex items-center gap-3 mb-5">
            <div className="flex h-10 w-10 items-center justify-center rounded-md bg-blue-600/20 border border-blue-500/40 text-blue-400">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-white">CrisisGrid Sign In</h1>
              <p className="text-xs text-ops-muted">Authorized emergency operations access</p>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-xs font-medium text-ops-muted mb-1">
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="operator@agency.gov"
                className="ops-input min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="login-pass" className="block text-xs font-medium text-ops-muted mb-1">
                Password
              </label>
              <input
                id="login-pass"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="ops-input min-h-[44px]"
              />
            </div>
            <button type="submit" disabled={submitting} className="ops-btn-primary w-full min-h-[44px]">
              <Lock className="h-4 w-4" />
              {submitting ? "Authenticating..." : "Sign In to Console"}
            </button>
          </form>

          <div className="mt-4 pt-4 border-t border-ops-border text-center text-xs text-ops-muted">
            Citizens reporting an emergency do not need an account.{" "}
            <Link href="/report" className="text-blue-400 hover:underline font-medium">
              Public Report Portal
            </Link>
          </div>
        </div>

        {demoAccounts.length > 0 && (
          <div className="mt-4 ops-card p-4 border-amber-500/30 bg-amber-500/5">
            <div className="flex items-center justify-between mb-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                <Info className="h-3.5 w-3.5" /> Local Demo Accounts
              </span>
              <DemoTag label="DEMO MODE ONLY" />
            </div>
            <p className="text-[11px] text-ops-muted mb-3">
              Tap to prefill email. Passwords are documented in <code className="text-ops-text">README.md</code>.
            </p>
            <div className="space-y-1.5">
              {demoAccounts.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => setEmail(acc.email)}
                  className="w-full min-h-[44px] flex items-center justify-between rounded border border-ops-borderStrong bg-ops-panel px-3 py-2 text-left text-xs hover:border-blue-500/50 transition"
                >
                  <div className="min-w-0 pr-2">
                    <div className="font-medium text-ops-text truncate">{acc.label}</div>
                    <div className="font-mono text-[11px] text-ops-dim truncate">{acc.email}</div>
                  </div>
                  <span className="text-[10px] font-mono uppercase text-blue-400 shrink-0">Prefill</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-ops-bg" />}>
      <LoginContent />
    </Suspense>
  );
}
