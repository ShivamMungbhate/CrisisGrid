"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Crosshair,
  Droplets,
  HeartPulse,
  MapPin,
  Search,
  Shield,
  Upload,
  Users,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { DISASTER_CATEGORIES, humanize } from "@/lib/utils";
import { PriorityBadge } from "@/components/ui/Badges";

const LocationPickerMap = dynamic(() => import("@/components/LocationPickerMap"), {
  ssr: false,
  loading: () => <div className="h-56 w-full rounded-md border border-ops-border bg-ops-surface animate-pulse" />,
});

interface SubmitResponse {
  id: string;
  tracking_code: string;
  status: string;
  submitted_at: string;
  ai_triage_preview: {
    predicted_category: string;
    recommended_priority: string;
    priority_score: number;
    potential_duplicate_count: number;
    disclaimer: string;
  };
  message: string;
}

export default function PublicReportPage() {
  const [category, setCategory] = useState("flood");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [address, setAddress] = useState("");
  const [district, setDistrict] = useState("");
  const [lat, setLat] = useState<number | null>(null);
  const [lng, setLng] = useState<number | null>(null);
  const [locationSource, setLocationSource] = useState<"browser_gps" | "manual_map" | "manual_text">("manual_text");
  const [gpsStatus, setGpsStatus] = useState<string>("");
  const [peopleAffected, setPeopleAffected] = useState(1);
  const [anyoneTrapped, setAnyoneTrapped] = useState(false);
  const [medicalRequired, setMedicalRequired] = useState(false);
  const [foodWaterRequired, setFoodWaterRequired] = useState(false);
  const [reporterName, setReporterName] = useState("");
  const [reporterContact, setReporterContact] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<SubmitResponse | null>(null);

  const captureGps = () => {
    if (!navigator.geolocation) {
      setGpsStatus("Geolocation unavailable in this browser. Please pin your location manually.");
      return;
    }
    setGpsStatus("Requesting GPS permission...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const cLat = Number(pos.coords.latitude.toFixed(6));
        const cLng = Number(pos.coords.longitude.toFixed(6));
        setLat(cLat);
        setLng(cLng);
        setLocationSource("browser_gps");
        setGpsStatus(`GPS captured (±${Math.round(pos.coords.accuracy)}m).`);
        toast.success("GPS coordinates captured");
      },
      (err) => {
        setGpsStatus(`GPS denied or unavailable (${err.message}). Enter an address or click the map.`);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 8 * 1024 * 1024) {
      setFieldErrors((prev) => ({ ...prev, image: "Image must be smaller than 8 MB." }));
      toast.error("Image must be smaller than 8 MB.");
      return;
    }
    setFieldErrors((prev) => {
      const next = { ...prev };
      delete next.image;
      return next;
    });
    setImageFile(f);
    setImagePreview(URL.createObjectURL(f));
  };

  const validate = () => {
    const errs: Record<string, string> = {};
    if (title.trim().length < 4) errs.title = "Enter a short headline (at least 4 characters).";
    if (description.trim().length < 10) errs.description = "Please describe the situation (at least 10 characters).";
    if (address.trim().length < 3) errs.address = "Provide a street, landmark, or ward.";
    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    if (!validate()) {
      toast.error("Please fix the highlighted fields.");
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("reported_category", category);
      fd.append("title", title.trim());
      fd.append("description", description.trim());
      fd.append("location_address", address.trim());
      if (district.trim()) fd.append("district", district.trim());
      if (lat !== null && lng !== null) {
        fd.append("lat", String(lat));
        fd.append("lng", String(lng));
      }
      fd.append("location_source", locationSource);
      fd.append("people_affected", String(peopleAffected));
      fd.append("anyone_trapped", String(anyoneTrapped));
      fd.append("medical_required", String(medicalRequired));
      fd.append("food_water_required", String(foodWaterRequired));
      if (reporterName.trim()) fd.append("reporter_name", reporterName.trim());
      if (reporterContact.trim()) fd.append("reporter_contact", reporterContact.trim());
      if (imageFile) fd.append("image", imageFile);

      const res = await apiFetch<SubmitResponse>("/incidents/submit", {
        method: "POST",
        body: fd,
      });
      setResult(res);
      toast.success(`Report submitted: ${res.tracking_code}`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Submission failed. Please retry.";
      setSubmitError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-ops-bg text-ops-text">
      <header className="sticky top-0 z-20 border-b border-ops-border bg-ops-panel/95 backdrop-blur">
        <div className="mx-auto flex h-12 max-w-4xl items-center justify-between px-4">
          <Link href="/" className="flex items-center gap-2 text-sm font-semibold text-white">
            <Shield className="h-4 w-4 text-blue-400" />
            <span>CrisisGrid</span>
            <span className="hidden sm:inline text-xs font-normal text-ops-dim">| Citizen Portal</span>
          </Link>
          <div className="flex items-center gap-2">
            <Link href="/track" className="ops-btn-secondary text-xs py-1.5 px-3">
              <Search className="h-3.5 w-3.5" /> Track ID
            </Link>
            <Link href="/login" className="text-xs text-ops-muted hover:text-ops-text px-2">
              Ops Login
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-6 sm:py-8">
        {result ? (
          <div className="ops-card p-5 sm:p-8 border-emerald-500/40 bg-ops-panel space-y-5">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="h-7 w-7 text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <h1 className="text-xl font-semibold text-white">Emergency Report Received</h1>
                <p className="mt-1 text-sm text-ops-muted">{result.message}</p>
              </div>
            </div>

            <div className="rounded-lg border border-ops-borderStrong bg-ops-surface p-4 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-[11px] uppercase tracking-wider text-ops-dim">Your Unique Tracking ID</div>
                <div className="mt-1 font-mono text-2xl font-bold text-blue-400">{result.tracking_code}</div>
                <div className="text-[11px] text-ops-muted mt-0.5">Save this ID to check verification and rescue progress.</div>
              </div>
              <div className="sm:text-right space-y-1">
                <div className="text-[11px] uppercase tracking-wider text-ops-dim">AI Initial Triage (Advisory)</div>
                <div className="flex items-center sm:justify-end gap-2">
                  <span className="text-xs text-ops-text font-medium">{humanize(result.ai_triage_preview.predicted_category)}</span>
                  <PriorityBadge priority={result.ai_triage_preview.recommended_priority} />
                </div>
                <div className="text-[11px] text-ops-dim font-mono">
                  Score {result.ai_triage_preview.priority_score}/100
                  {result.ai_triage_preview.potential_duplicate_count > 0 &&
                    ` • ${result.ai_triage_preview.potential_duplicate_count} similar report(s) flagged`}
                </div>
              </div>
            </div>

            <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
              {result.ai_triage_preview.disclaimer} If you are in immediate life-threatening danger, please also dial <strong>112</strong>.
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <Link href={`/track?code=${encodeURIComponent(result.tracking_code)}`} className="ops-btn-primary min-h-[44px]">
                <Search className="h-4 w-4" /> Track Report Status
              </Link>
              <button
                onClick={() => {
                  setResult(null);
                  setTitle("");
                  setDescription("");
                  setImageFile(null);
                  setImagePreview(null);
                  setFieldErrors({});
                }}
                className="ops-btn-secondary min-h-[44px]"
              >
                Submit Another Report
              </button>
              <Link href="/" className="ops-btn-secondary min-h-[44px]">
                <ArrowLeft className="h-4 w-4" /> Home
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-xl sm:text-2xl font-semibold text-white">Report an Emergency</h1>
                <p className="mt-1 text-xs sm:text-sm text-ops-muted">
                  Share clear details so command officers can verify and coordinate help. Contact info is optional.
                </p>
              </div>
              <div className="rounded-md border border-red-500/35 bg-red-500/10 px-3 py-1.5 text-xs text-red-300 font-medium">
                Immediate danger? Call <strong>112</strong>
              </div>
            </div>

            {submitError && (
              <div className="rounded-md border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
                {submitError}
              </div>
            )}

            {/* Category */}
            <section className="ops-card p-4 sm:p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-red-400" /> 1. Emergency Category
              </h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2">
                {DISASTER_CATEGORIES.map((cat) => (
                  <button
                    key={cat.value}
                    type="button"
                    onClick={() => setCategory(cat.value)}
                    className={`min-h-[44px] rounded-md border px-3 py-2 text-xs font-medium text-left transition ${
                      category === cat.value
                        ? "border-blue-500 bg-blue-600/20 text-white"
                        : "border-ops-borderStrong bg-ops-surface text-ops-muted hover:border-blue-500/40 hover:text-ops-text"
                    }`}
                  >
                    {cat.label}
                  </button>
                ))}
              </div>
            </section>

            {/* Details */}
            <section className="ops-card p-4 sm:p-5 space-y-4">
              <h2 className="text-sm font-semibold text-white">2. What is happening?</h2>
              <div>
                <label htmlFor="report-title" className="block text-xs font-medium text-ops-muted mb-1">
                  Short headline *
                </label>
                <input
                  id="report-title"
                  value={title}
                  onChange={(e) => {
                    setTitle(e.target.value);
                    if (fieldErrors.title) setFieldErrors((p) => ({ ...p, title: "" }));
                  }}
                  placeholder="e.g., Flooded house, family stranded"
                  className={`ops-input min-h-[44px] ${fieldErrors.title ? "border-red-500" : ""}`}
                  maxLength={140}
                />
                {fieldErrors.title && <p className="mt-1 text-xs text-red-400">{fieldErrors.title}</p>}
              </div>
              <div>
                <label htmlFor="report-desc" className="block text-xs font-medium text-ops-muted mb-1">
                  Emergency description *
                </label>
                <textarea
                  id="report-desc"
                  rows={4}
                  value={description}
                  onChange={(e) => {
                    setDescription(e.target.value);
                    if (fieldErrors.description) setFieldErrors((p) => ({ ...p, description: "" }));
                  }}
                  placeholder="Water level, injuries, blocked roads, landmarks..."
                  className={`ops-input resize-y ${fieldErrors.description ? "border-red-500" : ""}`}
                  maxLength={2500}
                />
                {fieldErrors.description && <p className="mt-1 text-xs text-red-400">{fieldErrors.description}</p>}
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="report-people" className="flex items-center gap-1.5 text-xs font-medium text-ops-muted mb-1">
                    <Users className="h-3.5 w-3.5" /> Estimated people affected
                  </label>
                  <input
                    id="report-people"
                    type="number"
                    min={0}
                    max={50000}
                    value={peopleAffected}
                    onChange={(e) => setPeopleAffected(Math.max(0, Number(e.target.value) || 0))}
                    className="ops-input min-h-[44px] font-mono"
                  />
                </div>
                <div className="grid grid-cols-1 gap-2 sm:pt-5">
                  <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-md border border-ops-borderStrong bg-ops-surface px-3 py-2 text-xs hover:border-red-500/50">
                    <input type="checkbox" checked={anyoneTrapped} onChange={(e) => setAnyoneTrapped(e.target.checked)} className="h-4 w-4 accent-red-500" />
                    <span className="font-medium text-red-300">Someone is trapped / stranded</span>
                  </label>
                  <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-md border border-ops-borderStrong bg-ops-surface px-3 py-2 text-xs hover:border-orange-500/50">
                    <input type="checkbox" checked={medicalRequired} onChange={(e) => setMedicalRequired(e.target.checked)} className="h-4 w-4 accent-orange-500" />
                    <HeartPulse className="h-3.5 w-3.5 text-orange-400 shrink-0" />
                    <span>Medical assistance required</span>
                  </label>
                  <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-md border border-ops-borderStrong bg-ops-surface px-3 py-2 text-xs hover:border-blue-500/50">
                    <input type="checkbox" checked={foodWaterRequired} onChange={(e) => setFoodWaterRequired(e.target.checked)} className="h-4 w-4 accent-blue-500" />
                    <Droplets className="h-3.5 w-3.5 text-blue-400 shrink-0" />
                    <span>Food / drinking water urgently needed</span>
                  </label>
                </div>
              </div>
            </section>

            {/* Location */}
            <section className="ops-card p-4 sm:p-5 space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                  <MapPin className="h-4 w-4 text-blue-400" /> 3. Location
                </h2>
                <button type="button" onClick={captureGps} className="ops-btn-secondary min-h-[44px] sm:min-h-[36px] text-xs">
                  <Crosshair className="h-3.5 w-3.5 text-blue-400" /> Use Current GPS
                </button>
              </div>
              {gpsStatus && <p className="text-xs text-ops-muted">{gpsStatus}</p>}

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="report-addr" className="block text-xs font-medium text-ops-muted mb-1">
                    Street / Landmark / Ward *
                  </label>
                  <input
                    id="report-addr"
                    value={address}
                    onChange={(e) => {
                      setAddress(e.target.value);
                      if (fieldErrors.address) setFieldErrors((p) => ({ ...p, address: "" }));
                    }}
                    placeholder="e.g., Palasbari Ferry Ghat, Ward 3"
                    className={`ops-input min-h-[44px] ${fieldErrors.address ? "border-red-500" : ""}`}
                  />
                  {fieldErrors.address && <p className="mt-1 text-xs text-red-400">{fieldErrors.address}</p>}
                </div>
                <div>
                  <label htmlFor="report-district" className="block text-xs font-medium text-ops-muted mb-1">
                    District / Area
                  </label>
                  <input
                    id="report-district"
                    value={district}
                    onChange={(e) => setDistrict(e.target.value)}
                    placeholder="e.g., Kamrup Metropolitan"
                    className="ops-input min-h-[44px]"
                  />
                </div>
              </div>

              <LocationPickerMap
                lat={lat}
                lng={lng}
                onPick={(pickedLat, pickedLng) => {
                  setLat(pickedLat);
                  setLng(pickedLng);
                  setLocationSource("manual_map");
                }}
              />
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-ops-dim">
                <span>
                  {lat !== null && lng !== null
                    ? `Pin: ${lat.toFixed(5)}, ${lng.toFixed(5)} (${locationSource})`
                    : "Optional pin — manual address entry is accepted."}
                </span>
                {lat !== null && (
                  <button
                    type="button"
                    onClick={() => {
                      setLat(null);
                      setLng(null);
                      setLocationSource("manual_text");
                    }}
                    className="text-red-400 hover:underline"
                  >
                    Clear pin
                  </button>
                )}
              </div>
            </section>

            {/* Photo & Optional Contact */}
            <section className="ops-card p-4 sm:p-5 space-y-3.5">
              <h2 className="text-sm font-semibold text-white">4. Photo Evidence &amp; Contact (Optional)</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-ops-muted mb-1.5">
                    Scene photo (JPEG/PNG/WebP, max 8 MB)
                  </label>
                  <label className="flex min-h-[88px] cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-ops-borderStrong bg-ops-surface/60 px-4 py-4 text-center hover:border-blue-500/60 transition">
                    <Upload className="h-5 w-5 text-ops-muted mb-1" />
                    <span className="text-xs text-ops-text">{imageFile ? imageFile.name : "Tap to attach image"}</span>
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleFileChange} className="hidden" />
                  </label>
                  {fieldErrors.image && <p className="mt-1 text-xs text-red-400">{fieldErrors.image}</p>}
                  {imagePreview && (
                    <img src={imagePreview} alt="Upload preview" className="mt-2 h-28 w-full rounded-md object-cover border border-ops-border" />
                  )}
                </div>
                <div className="space-y-3">
                  <div>
                    <label htmlFor="report-name" className="block text-xs font-medium text-ops-muted mb-1">
                      Your name (optional)
                    </label>
                    <input id="report-name" value={reporterName} onChange={(e) => setReporterName(e.target.value)} placeholder="Anonymous allowed" className="ops-input min-h-[44px]" />
                  </div>
                  <div>
                    <label htmlFor="report-contact" className="block text-xs font-medium text-ops-muted mb-1">
                      Phone / Contact (optional)
                    </label>
                    <input id="report-contact" value={reporterContact} onChange={(e) => setReporterContact(e.target.value)} placeholder="Follow-up verification only" className="ops-input min-h-[44px]" />
                  </div>
                </div>
              </div>
            </section>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
              <span className="text-[11px] text-ops-dim">
                Reports are analysed by AI for triage assistance and verified by human officers.
              </span>
              <button type="submit" disabled={submitting} className="ops-btn-danger min-h-[48px] px-6 text-sm font-semibold w-full sm:w-auto">
                {submitting ? "Submitting & Analysing..." : "Submit Emergency Report"}
              </button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
