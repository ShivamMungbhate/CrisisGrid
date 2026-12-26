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
    setSubmitting(true);
    try {
      const user = await login(email.trim(), password);
      toast.success(`Signed in as ${user.full_name}`);
      router.replace(redirectForRole(user.role));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-ops-bg flex flex-col justify-center px-4 py-10">
      <div className="mx-auto w-full max-w-md">
        <Link href="/" className="mb-6 inline-flex items-center gap-1.5 text-xs text-ops-muted hover:text-ops-text">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to CrisisGrid Home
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

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-ops-muted mb-1">Email address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="operator@agency.gov"
                className="ops-input"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-ops-muted mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="ops-input"
              />
            </div>
            <button type="submit" disabled={submitting} className="ops-btn-primary w-full py-2.5">
              <Lock className="h-4 w-4" />
              {submitting ? "Authenticating..." : "Sign In to Console"}
            </button>
          </form>

          <div className="mt-4 pt-4 border-t border-ops-border text-center text-xs text-ops-muted">
            Citizens reporting an emergency do not need an account.{" "}
            <Link href="/report" className="text-blue-400 hover:underline font-medium">
              Go to Public Reporting Portal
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
              Select an account to prefill its email. Passwords are documented in <code className="text-ops-text">README.md</code> (never use in production).
            </p>
            <div className="space-y-1.5">
              {demoAccounts.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => setEmail(acc.email)}
                  className="w-full flex items-center justify-between rounded border border-ops-border bg-ops-panel px-3 py-2 text-left text-xs hover:border-amber-500/50 transition"
                >
                  <div>
                    <div className="font-medium text-ops-text">{acc.label}</div>
                    <div className="font-mono text-[11px] text-ops-dim">{acc.email}</div>
                  </div>
                  <span className="text-[10px] font-mono uppercase text-blue-400">Prefill</span>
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
