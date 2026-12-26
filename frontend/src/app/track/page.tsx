"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, Clock, MapPin, Search, Shield } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Incident } from "@/lib/types";
import { formatDateTime, humanize } from "@/lib/utils";
import { DemoTag, PriorityBadge, StatusBadge } from "@/components/ui/Badges";

function TrackContent() {
  const params = useSearchParams();
  const [code, setCode] = useState(params.get("code") || "");
  const [incident, setIncident] = useState<Incident | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const lookup = useCallback(async (target: string) => {
    const clean = target.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch<{ incident: Incident }>(`/incidents/track/${encodeURIComponent(clean)}`);
      setIncident(res.incident);
    } catch (err) {
      setIncident(null);
      setError(err instanceof Error ? err.message : "Report not found.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const initial = params.get("code");
    if (initial) lookup(initial);
  }, [params, lookup]);

  return (
    <div className="min-h-screen bg-ops-bg text-ops-text">
      <header className="sticky top-0 z-20 border-b border-ops-border bg-ops-panel/95 backdrop-blur">
        <div className="mx-auto flex h-12 max-w-3xl items-center justify-between px-4">
          <Link href="/" className="flex items-center gap-2 text-sm font-semibold text-white">
            <Shield className="h-4 w-4 text-blue-400" />
            <span>CrisisGrid</span>
            <span className="hidden sm:inline text-xs font-normal text-ops-dim">| Status Tracker</span>
          </Link>
          <Link href="/report" className="ops-btn-danger text-xs py-1.5 px-3">
            Report Emergency
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-4 py-7 sm:py-9 space-y-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold text-white">Track Emergency Report</h1>
          <p className="mt-1 text-xs sm:text-sm text-ops-muted">
            Enter your tracking ID (e.g., <code className="text-blue-400">CG-2026-1001</code>) to check verified status updates.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            lookup(code);
          }}
          className="flex flex-col sm:flex-row gap-2"
        >
          <input
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="CG-2026-XXXX"
            className="ops-input min-h-[44px] font-mono uppercase"
          />
          <button type="submit" disabled={loading} className="ops-btn-primary min-h-[44px] shrink-0 px-5">
            <Search className="h-4 w-4" />
            {loading ? "Searching..." : "Track"}
          </button>
        </form>

        {error && (
          <div className="rounded-md border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {incident && (
          <div className="ops-card p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-ops-border pb-3.5">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-sm font-bold text-blue-400">{incident.tracking_code}</span>
                  {incident.is_demo && <DemoTag />}
                </div>
                <h2 className="mt-1 text-base sm:text-lg font-semibold text-white leading-snug">{incident.title}</h2>
                <div className="mt-1 flex items-center gap-1.5 text-xs text-ops-muted">
                  <MapPin className="h-3.5 w-3.5 text-blue-400 shrink-0" /> {incident.location_address}
                </div>
              </div>
              <div className="flex sm:flex-col items-center sm:items-end gap-1.5">
                <StatusBadge status={incident.status} />
                <PriorityBadge priority={incident.final_priority} />
              </div>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-3 text-xs">
              <div className="rounded-md bg-ops-surface p-3 border border-ops-border">
                <div className="text-[10.5px] text-ops-dim">Reported Category</div>
                <div className="mt-0.5 font-medium text-ops-text">{humanize(incident.reported_category)}</div>
              </div>
              <div className="rounded-md bg-ops-surface p-3 border border-ops-border">
                <div className="text-[10.5px] text-ops-dim">Submitted</div>
                <div className="mt-0.5 font-mono text-ops-text tabular-nums">{formatDateTime(incident.submitted_at)}</div>
              </div>
              <div className="rounded-md bg-ops-surface p-3 border border-ops-border">
                <div className="text-[10.5px] text-ops-dim">People Affected</div>
                <div className="mt-0.5 font-mono text-ops-text tabular-nums">{incident.people_affected}</div>
              </div>
            </div>

            {incident.assignments.length > 0 && (
              <div className="rounded-md border border-blue-500/30 bg-blue-500/10 p-3 text-xs">
                <div className="font-semibold text-blue-300">Assigned Response Unit</div>
                <div className="mt-1 text-ops-text">
                  {incident.assignments[0].team_name} ({incident.assignments[0].team_code}) — Status:{" "}
                  <strong>{humanize(incident.assignments[0].assignment_status)}</strong>
                </div>
              </div>
            )}

            {incident.resolution_notes && (
              <div className="rounded-md border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Resolution Summary
                </div>
                <p className="mt-1 text-ops-text">{incident.resolution_notes}</p>
              </div>
            )}

            <div>
              <h3 className="text-[10.5px] font-semibold uppercase tracking-wider text-ops-dim mb-2.5">
                Status Timeline
              </h3>
              <ol className="space-y-2.5 border-l border-ops-borderStrong pl-4">
                {incident.status_history.map((h) => (
                  <li key={h.id} className="relative text-xs">
                    <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-blue-500 border-2 border-ops-panel" />
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-white">{humanize(h.to_status)}</span>
                      <span className="flex items-center gap-1 text-[10px] font-mono text-ops-dim tabular-nums">
                        <Clock className="h-3 w-3" /> {formatDateTime(h.created_at)}
                      </span>
                    </div>
                    {h.reason && <p className="mt-0.5 text-ops-muted">{h.reason}</p>}
                  </li>
                ))}
              </ol>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default function TrackPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-ops-bg" />}>
      <TrackContent />
    </Suspense>
  );
}
