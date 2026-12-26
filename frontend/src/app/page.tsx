"use client";

import React from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Globe2,
  Home,
  Radio,
  Search,
  Shield,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { DemoTag } from "@/components/ui/Badges";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-ops-bg text-ops-text flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-ops-border bg-ops-panel/95 backdrop-blur sticky top-0 z-20">
        <div className="mx-auto flex h-12 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-600/20 border border-blue-500/40 text-blue-400">
              <Shield className="h-3.5 w-3.5" />
            </div>
            <span className="text-sm font-bold tracking-tight text-white">CrisisGrid</span>
            <DemoTag label="MVP • DEMO SCENARIO" className="hidden sm:inline-flex ml-1" />
          </div>
          <div className="flex items-center gap-2">
            <Link href="/track" className="hidden sm:inline-flex ops-btn-secondary text-xs py-1.5 px-3">
              Track Report
            </Link>
            <Link href="/report" className="ops-btn-danger text-xs py-1.5 px-3">
              Report Emergency
            </Link>
            <Link href="/login" className="ops-btn-primary text-xs py-1.5 px-3">
              Sign In
            </Link>
          </div>
        </div>
      </header>

      {/* Main Hero & Cards (tuned to fit cleanly within 1440x800 laptop viewport!) */}
      <main className="flex-1">
        <section className="mx-auto max-w-7xl px-4 sm:px-6 py-7 lg:py-9">
          <div className="grid gap-8 lg:grid-cols-12 items-center">
            <div className="lg:col-span-7 space-y-4">
              <div className="inline-flex items-center gap-2 rounded-full border border-ops-borderStrong bg-ops-panel px-3 py-1 text-[11px] font-medium text-ops-muted">
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
                Unified Disaster Response, AI Triage &amp; Geospatial Intelligence
              </div>
              <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-semibold tracking-tight text-white leading-[1.12]">
                Coordinated emergency operations from citizen report to field resolution.
              </h1>
              <p className="max-w-2xl text-sm text-ops-muted leading-relaxed">
                CrisisGrid centralises public emergency reporting, explainable AI-assisted triage,
                duplicate detection, satellite hazard overlays, human-approved rescue dispatch, and
                relief shelter inventory into one operational picture.
              </p>
              <div className="flex flex-col sm:flex-row flex-wrap gap-2.5 pt-1">
                <Link href="/report" className="ops-btn-danger min-h-[42px] px-5 text-sm">
                  <AlertTriangle className="h-4 w-4" />
                  Submit Emergency Report
                </Link>
                <Link href="/command" className="ops-btn-primary min-h-[42px] px-5 text-sm">
                  Open Command Centre
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link href="/track" className="ops-btn-secondary min-h-[42px] px-5 text-sm">
                  <Search className="h-4 w-4" />
                  Track Report Status
                </Link>
              </div>
              <p className="text-[11px] text-ops-dim pt-0.5 flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                Decision-support only: AI never autonomously dispatches rescue teams or deletes reports.
              </p>
            </div>

            <div className="lg:col-span-5">
              <div className="ops-card p-4 border-ops-borderStrong">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[10.5px] font-mono uppercase tracking-wider text-blue-400">
                    Active Interfaces
                  </span>
                  <DemoTag label="ASSAM FLOOD EXERCISE" />
                </div>
                <div className="space-y-2">
                  {[
                    {
                      href: "/report",
                      icon: AlertTriangle,
                      title: "Public Citizen Reporting Portal",
                      desc: "No login required. Capture GPS or map pin, upload photo, get tracking ID.",
                    },
                    {
                      href: "/command",
                      icon: Globe2,
                      title: "Disaster Command Centre",
                      desc: "Admin map, AI triage queue, duplicate alerts, satellite layers, dispatch approval.",
                    },
                    {
                      href: "/rescue",
                      icon: Radio,
                      title: "Rescue Team Field Portal",
                      desc: "Assigned incidents, status updates, notes, and active-session GPS.",
                    },
                    {
                      href: "/command/shelters",
                      icon: Home,
                      title: "Shelter & Relief Management",
                      desc: "Camp occupancy, incoming/distributed stock, low-stock alerts.",
                    },
                  ].map((card) => {
                    const Icon = card.icon;
                    return (
                      <Link
                        key={card.href}
                        href={card.href}
                        className="group flex items-start gap-3 rounded-md border border-ops-border bg-ops-surface/70 p-2.5 hover:border-blue-500/50 hover:bg-ops-surface transition"
                      >
                        <div className="rounded-md border border-blue-500/25 bg-blue-500/10 p-2 text-blue-400 shrink-0">
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between">
                            <span className="text-xs sm:text-sm font-medium text-white group-hover:text-blue-300 transition">
                              {card.title}
                            </span>
                            <ArrowRight className="h-3.5 w-3.5 text-ops-dim group-hover:text-blue-400 transition shrink-0" />
                          </div>
                          <p className="mt-0.5 text-[11.5px] text-ops-muted leading-snug">{card.desc}</p>
                        </div>
                      </Link>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>

          <div className="mt-7 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: Sparkles,
                title: "Explainable AI Triage",
                desc: "Scikit-learn TF-IDF + Logistic Regression with transparent 0–100 priority factors.",
              },
              {
                icon: Activity,
                title: "Duplicate Detection",
                desc: "Text similarity, Haversine distance, time proximity, and optional image dHash.",
              },
              {
                icon: Globe2,
                title: "Satellite Adapters",
                desc: "Modular NASA FIRMS, Copernicus CDSE, and ISRO/NRSC Bhuvan adapters with provenance.",
              },
              {
                icon: ShieldCheck,
                title: "RBAC & Audit Logs",
                desc: "Strict role enforcement, Supabase SQL/RLS migration, and full action audit trail.",
              },
            ].map((feat) => {
              const Icon = feat.icon;
              return (
                <div key={feat.title} className="ops-card p-3.5">
                  <Icon className="h-4 w-4 text-blue-400 mb-2" />
                  <h3 className="text-xs sm:text-sm font-semibold text-white">{feat.title}</h3>
                  <p className="mt-1 text-xs text-ops-muted leading-relaxed">{feat.desc}</p>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-ops-border bg-ops-panel/60 py-3 text-center text-[11px] text-ops-dim px-4">
        CrisisGrid Decision-Support MVP &bull; Simulated records are explicitly labeled DEMO DATA. Not connected to live emergency dispatch networks.
      </footer>
    </div>
  );
}
