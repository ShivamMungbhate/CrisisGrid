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
      <header className="border-b border-ops-border bg-ops-panel/90 backdrop-blur sticky top-0 z-20">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-600/20 border border-blue-500/40 text-blue-400">
              <Shield className="h-4 w-4" />
            </div>
            <span className="font-bold tracking-tight text-white">CrisisGrid</span>
            <DemoTag label="MVP • DEMO SCENARIO" className="hidden sm:inline-flex ml-1" />
          </div>
          <div className="flex items-center gap-2.5">
            <Link href="/track" className="ops-btn-secondary text-xs py-1.5 px-3">
              Track Report
            </Link>
            <Link href="/report" className="ops-btn-danger text-xs py-1.5 px-3">
              Report Emergency
            </Link>
            <Link href="/login" className="ops-btn-primary text-xs py-1.5 px-3">
              Command Sign In
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main className="flex-1">
        <section className="mx-auto max-w-7xl px-4 sm:px-6 py-12 sm:py-16">
          <div className="grid gap-10 lg:grid-cols-12 items-center">
            <div className="lg:col-span-7 space-y-5">
              <div className="inline-flex items-center gap-2 rounded-full border border-ops-borderStrong bg-ops-panel px-3 py-1 text-[11px] font-medium text-ops-muted">
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
                Unified Disaster Response, AI Triage &amp; Geospatial Intelligence
              </div>
              <h1 className="text-3xl sm:text-4xl lg:text-5xl font-semibold tracking-tight text-white leading-[1.12]">
                Coordinated emergency operations from citizen report to field resolution.
              </h1>
              <p className="max-w-2xl text-sm sm:text-base text-ops-muted leading-relaxed">
                CrisisGrid centralises public emergency reporting, explainable AI-assisted triage,
                duplicate detection, satellite hazard overlays, human-approved rescue dispatch, and
                relief shelter inventory into one operational picture.
              </p>
              <div className="flex flex-wrap gap-3 pt-1">
                <Link href="/report" className="ops-btn-danger px-5 py-2.5 text-sm">
                  <AlertTriangle className="h-4 w-4" />
                  Submit Emergency Report
                </Link>
                <Link href="/command" className="ops-btn-primary px-5 py-2.5 text-sm">
                  Open Command Centre
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link href="/track" className="ops-btn-secondary px-5 py-2.5 text-sm">
                  <Search className="h-4 w-4" />
                  Track Report Status
                </Link>
              </div>
              <p className="text-[11px] text-ops-dim pt-1 flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                Decision-support system only: AI never autonomously dispatches rescue teams or deletes reports.
              </p>
            </div>

            {/* Operational Interfaces Panel */}
            <div className="lg:col-span-5 grid gap-3">
              <div className="ops-card p-4 border-ops-borderStrong">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-mono uppercase tracking-wider text-blue-400">
                    Active Interfaces
                  </span>
                  <DemoTag label="ASSAM FLOOD EXERCISE" />
                </div>
                <div className="space-y-2.5">
                  {[
                    {
                      href: "/report",
                      icon: AlertTriangle,
                      title: "Public Citizen Reporting Portal",
                      desc: "No login required. Capture GPS or pin location, upload photos, get instant tracking ID.",
                      accent: "text-red-400 bg-red-500/10 border-red-500/25",
                    },
                    {
                      href: "/command",
                      icon: Globe2,
                      title: "Disaster Command Centre",
                      desc: "Admin map, AI triage queue, duplicate alerts, satellite layers, dispatch approval.",
                      accent: "text-blue-400 bg-blue-500/10 border-blue-500/25",
                    },
                    {
                      href: "/rescue",
                      icon: Radio,
                      title: "Rescue Team Field Portal",
                      desc: "View assigned incidents, update progress, submit notes and active GPS.",
                      accent: "text-cyan-400 bg-cyan-500/10 border-cyan-500/25",
                    },
                    {
                      href: "/command/shelters",
                      icon: Home,
                      title: "Shelter & Relief Management",
                      desc: "Track camp occupancy, incoming/distributed stock, low-stock alerts.",
                      accent: "text-emerald-400 bg-emerald-500/10 border-emerald-500/25",
                    },
                  ].map((card) => {
                    const Icon = card.icon;
                    return (
                      <Link
                        key={card.href}
                        href={card.href}
                        className="group flex items-start gap-3 rounded-md border border-ops-border bg-ops-surface/70 p-3 hover:border-blue-500/50 hover:bg-ops-surface transition"
                      >
                        <div className={`rounded-md border p-2 shrink-0 ${card.accent}`}>
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-medium text-white group-hover:text-blue-300 transition">
                              {card.title}
                            </span>
                            <ArrowRight className="h-3.5 w-3.5 text-ops-dim group-hover:text-blue-400 transition" />
                          </div>
                          <p className="mt-0.5 text-xs text-ops-muted leading-snug">{card.desc}</p>
                        </div>
                      </Link>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>

          {/* Core Capabilities Grid */}
          <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: Sparkles,
                title: "Explainable AI Triage",
                desc: "Scikit-learn TF-IDF + Logistic Regression classification with transparent 0–100 priority factor breakdown.",
              },
              {
                icon: Activity,
                title: "Duplicate Detection",
                desc: "Combines text similarity, Haversine distance, time proximity, and optional OpenCV perceptual image hashing.",
              },
              {
                icon: Globe2,
                title: "Satellite Adapters",
                desc: "Modular adapters for NASA FIRMS, Copernicus Sentinel-1/2 CDSE, and ISRO/NRSC Bhuvan WMS with strict provenance.",
              },
              {
                icon: ShieldCheck,
                title: "RBAC & Audit Logs",
                desc: "Strict role separation (Admin, Rescue, Shelter Manager, Citizen), Supabase RLS migration, and full audit trail.",
              },
            ].map((feat) => {
              const Icon = feat.icon;
              return (
                <div key={feat.title} className="ops-card p-4">
                  <Icon className="h-4 w-4 text-blue-400 mb-2.5" />
                  <h3 className="text-sm font-semibold text-white">{feat.title}</h3>
                  <p className="mt-1 text-xs text-ops-muted leading-relaxed">{feat.desc}</p>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-ops-border bg-ops-panel/60 py-4 text-center text-[11px] text-ops-dim">
        CrisisGrid Decision-Support MVP • Simulated disaster scenario records are explicitly labeled DEMO DATA. Not connected to live emergency dispatch networks.
      </footer>
    </div>
  );
}
