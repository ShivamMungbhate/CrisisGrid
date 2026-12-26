"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ArrowDownLeft, ArrowUpRight, Home, PackagePlus, Plus, X } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { useAuth } from "@/components/AuthContext";
import { DemoTag, EmptyState, ErrorState, LoadingPanel } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { Shelter, ShelterResource } from "@/lib/types";
import { humanize } from "@/lib/utils";

export default function SheltersPage() {
  const { user } = useAuth();
  const [shelters, setShelters] = useState<Shelter[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [txTarget, setTxTarget] = useState<{ shelter: Shelter; resource: ShelterResource } | null>(null);
  const [txType, setTxType] = useState<"incoming" | "distributed" | "adjustment">("incoming");
  const [txQty, setTxQty] = useState(50);
  const [txNotes, setTxNotes] = useState("");
  const [addResShelter, setAddResShelter] = useState<Shelter | null>(null);
  const [resType, setResType] = useState("water");
  const [resName, setResName] = useState("");
  const [resUnit, setResUnit] = useState("litres");
  const [resQty, setResQty] = useState(100);
  const [resMin, setResMin] = useState(50);
  const [resDaily, setResDaily] = useState(40);
  const [occDrafts, setOccDrafts] = useState<Record<string, number>>({});

  const loadShelters = useCallback(async () => {
    try {
      const res = await apiFetch<{ shelters: Shelter[] }>("/shelters");
      setShelters(res.shelters);
      const map: Record<string, number> = {};
      res.shelters.forEach((s) => (map[s.id] = s.current_occupancy));
      setOccDrafts(map);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load shelters";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadShelters();
  }, [loadShelters]);

  const canEditShelter = (s: Shelter) =>
    user?.role === "admin" || (user?.role === "shelter_manager" && user?.assigned_shelter_id === s.id);

  const saveOccupancy = async (s: Shelter) => {
    try {
      await apiFetch(`/shelters/${s.id}`, {
        method: "PATCH",
        body: JSON.stringify({ current_occupancy: occDrafts[s.id] }),
      });
      toast.success(`Updated occupancy for ${s.code}`);
      loadShelters();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  const submitTransaction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!txTarget) return;
    try {
      const res = await apiFetch<{ new_quantity: number; is_low_stock: boolean }>(
        `/shelters/${txTarget.shelter.id}/resources/${txTarget.resource.id}/transactions`,
        {
          method: "POST",
          body: JSON.stringify({ transaction_type: txType, quantity: txQty, notes: txNotes || undefined }),
        }
      );
      toast.success(
        `Stock updated to ${res.new_quantity} ${txTarget.resource.unit}${res.is_low_stock ? " (Low Stock Alert raised)" : ""}`
      );
      setTxTarget(null);
      setTxNotes("");
      await loadShelters();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Transaction failed");
    }
  };

  const submitNewResource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addResShelter) return;
    try {
      await apiFetch(`/shelters/${addResShelter.id}/resources`, {
        method: "POST",
        body: JSON.stringify({
          resource_type: resType,
          item_name: resName,
          unit: resUnit,
          quantity: resQty,
          min_threshold: resMin,
          daily_consumption_estimate: resDaily || null,
        }),
      });
      toast.success(`Added ${resName} to ${addResShelter.code}`);
      setAddResShelter(null);
      setResName("");
      await loadShelters();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to add resource");
    }
  };

  return (
    <CommandShell
      title="Shelters & Relief Resource Management"
      subtitle="Camp occupancy, incoming/distributed supplies, and low-stock shortage alerts"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Shelters & Relief" }]}
      allowedRoles={["admin", "shelter_manager"]}
    >
      {loading ? (
        <LoadingPanel label="Loading shelter inventory..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadShelters} />
      ) : shelters.length === 0 ? (
        <EmptyState
          icon={<Home className="h-5 w-5" />}
          title="No relief shelters registered"
          description="Operational shelters and supply stocks will appear here once registered."
        />
      ) : (
        <div className="space-y-4">
          {shelters.map((s) => {
            const editable = canEditShelter(s);
            return (
              <div key={s.id} className="ops-card p-4 sm:p-5 space-y-4">
                <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4 border-b border-ops-border pb-3.5">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-xs font-bold text-blue-400">{s.code}</span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase leading-none ${
                          s.operational_status === "full"
                            ? "border-red-500/40 bg-red-500/15 text-red-400"
                            : s.operational_status === "near_capacity"
                            ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
                            : "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
                        }`}
                      >
                        {humanize(s.operational_status)}
                      </span>
                      {s.low_stock_count > 0 && (
                        <span className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-500/15 px-2 py-0.5 text-[10px] font-semibold text-red-300 leading-none">
                          <AlertTriangle className="h-3 w-3" /> {s.low_stock_count} Shortage Alert(s)
                        </span>
                      )}
                      {s.is_demo && <DemoTag label="DEMO" />}
                    </div>
                    <h2 className="text-base font-semibold text-white flex items-center gap-2">
                      <Home className="h-4 w-4 text-blue-400 shrink-0" />
                      <span>{s.name}</span>
                    </h2>
                    <div className="text-xs text-ops-muted">
                      {s.address} ({s.district}) &bull; Contact: {s.contact_person} ({s.contact_phone})
                    </div>
                  </div>

                  {/* Occupancy control */}
                  <div className="w-full lg:w-64 space-y-1.5 shrink-0">
                    <div className="flex justify-between text-xs">
                      <span className="text-ops-muted">Occupancy</span>
                      <span className="font-mono text-white font-semibold tabular-nums">
                        {s.current_occupancy} / {s.total_capacity} ({s.occupancy_pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-ops-surface overflow-hidden">
                      <div
                        className={`h-full ${s.occupancy_pct >= 95 ? "bg-red-500" : s.occupancy_pct >= 80 ? "bg-orange-400" : "bg-emerald-500"}`}
                        style={{ width: `${Math.min(100, s.occupancy_pct)}%` }}
                      />
                    </div>
                    {editable && (
                      <div className="flex items-center gap-2 pt-1">
                        <input
                          type="number"
                          min={0}
                          max={Math.round(s.total_capacity * 1.25)}
                          value={occDrafts[s.id] ?? s.current_occupancy}
                          onChange={(e) => setOccDrafts((p) => ({ ...p, [s.id]: Number(e.target.value) }))}
                          className="ops-input py-1.5 text-xs font-mono"
                        />
                        <button onClick={() => saveOccupancy(s)} className="ops-btn-secondary py-1.5 text-xs shrink-0">
                          Update
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {/* Inventory Header (Add Item never wraps awkwardly on mobile) */}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[10.5px] font-mono uppercase tracking-wider text-ops-dim">
                    Resource Inventory
                  </span>
                  {editable && (
                    <button onClick={() => setAddResShelter(s)} className="ops-btn-secondary text-xs py-1.5 px-3 shrink-0">
                      <PackagePlus className="h-3.5 w-3.5" /> Add Item
                    </button>
                  )}
                </div>

                {/* Mobile Stacked Inventory Cards (zero horizontal overflow at 390px!) */}
                <div className="md:hidden space-y-2">
                  {s.resources.map((r) => (
                    <div
                      key={r.id}
                      className={`rounded-md border p-3 text-xs space-y-2 ${
                        r.is_low_stock
                          ? "border-red-500/40 bg-red-500/5"
                          : "border-ops-border bg-ops-surface/50"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-medium text-white">{r.item_name}</div>
                          <div className="text-[11px] text-ops-dim">{humanize(r.resource_type)}</div>
                        </div>
                        {r.is_low_stock && (
                          <span className="shrink-0 rounded border border-red-500/40 bg-red-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-red-300 leading-none">
                            LOW STOCK
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-[11px] font-mono pt-1 border-t border-ops-border/60 tabular-nums">
                        <div>
                          <div className="text-[9.5px] font-sans uppercase text-ops-dim">Actual</div>
                          <div className="font-semibold text-white">{r.quantity} {r.unit}</div>
                        </div>
                        <div>
                          <div className="text-[9.5px] font-sans uppercase text-ops-dim">Min</div>
                          <div className="text-ops-muted">{r.min_threshold} {r.unit}</div>
                        </div>
                        <div>
                          <div className="text-[9.5px] font-sans uppercase text-ops-dim">Est. Left*</div>
                          <div className="text-ops-muted">
                            {r.estimated_days_of_supply !== null ? `~${r.estimated_days_of_supply}d` : "—"}
                          </div>
                        </div>
                      </div>
                      {editable ? (
                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <button
                            onClick={() => { setTxTarget({ shelter: s, resource: r }); setTxType("incoming"); setTxQty(50); }}
                            className="inline-flex min-h-[38px] items-center justify-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/10 text-xs font-medium text-emerald-300"
                          >
                            <ArrowDownLeft className="h-3.5 w-3.5" /> Stock In
                          </button>
                          <button
                            onClick={() => { setTxTarget({ shelter: s, resource: r }); setTxType("distributed"); setTxQty(20); }}
                            className="inline-flex min-h-[38px] items-center justify-center gap-1 rounded border border-orange-500/40 bg-orange-500/10 text-xs font-medium text-orange-300"
                          >
                            <ArrowUpRight className="h-3.5 w-3.5" /> Distribute
                          </button>
                        </div>
                      ) : (
                        <div className="text-[10px] text-ops-dim">View only</div>
                      )}
                    </div>
                  ))}
                </div>

                {/* Desktop Inventory Table */}
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-ops-border text-[10px] uppercase tracking-wider text-ops-dim">
                      <tr>
                        <th className="py-2 pr-3">Item</th>
                        <th className="py-2 pr-3">Type</th>
                        <th className="py-2 pr-3">Actual Stock</th>
                        <th className="py-2 pr-3">Min Threshold</th>
                        <th className="py-2 pr-3">Est. Days Left*</th>
                        <th className="py-2 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-ops-border/70">
                      {s.resources.map((r) => (
                        <tr key={r.id} className={r.is_low_stock ? "bg-red-500/5" : ""}>
                          <td className="py-2.5 pr-3 font-medium text-ops-text">
                            {r.item_name}
                            {r.is_low_stock && (
                              <span className="ml-2 rounded border border-red-500/40 bg-red-500/20 px-1.5 py-0.5 text-[10px] text-red-300 font-semibold">
                                LOW
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 text-ops-muted">{humanize(r.resource_type)}</td>
                          <td className="py-2.5 pr-3 font-mono font-semibold text-white tabular-nums">
                            {r.quantity} {r.unit}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-ops-muted tabular-nums">
                            {r.min_threshold} {r.unit}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-ops-muted tabular-nums">
                            {r.estimated_days_of_supply !== null ? `~${r.estimated_days_of_supply}d (est.)` : "—"}
                          </td>
                          <td className="py-2.5 text-right whitespace-nowrap">
                            {editable ? (
                              <div className="inline-flex gap-1.5">
                                <button
                                  onClick={() => { setTxTarget({ shelter: s, resource: r }); setTxType("incoming"); setTxQty(50); }}
                                  className="inline-flex items-center gap-1 rounded border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-[10.5px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                                >
                                  <ArrowDownLeft className="h-3 w-3" /> In
                                </button>
                                <button
                                  onClick={() => { setTxTarget({ shelter: s, resource: r }); setTxType("distributed"); setTxQty(20); }}
                                  className="inline-flex items-center gap-1 rounded border border-orange-500/35 bg-orange-500/10 px-2.5 py-1 text-[10.5px] font-medium text-orange-300 hover:bg-orange-500/20"
                                >
                                  <ArrowUpRight className="h-3 w-3" /> Out
                                </button>
                              </div>
                            ) : (
                              <span className="text-[10px] text-ops-dim">View only</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <p className="text-[10px] text-ops-dim">
                  * Estimated days left is derived from configured daily consumption estimates and is distinct from actual physical stock counts.
                </p>
              </div>
            );
          })}
        </div>
      )}

      {/* Stock Transaction Modal */}
      {txTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-black/75" onClick={() => setTxTarget(null)} />
          <form onSubmit={submitTransaction} className="relative z-10 w-full max-w-md ops-card p-5 space-y-4 border-ops-borderStrong">
            <div className="flex items-center justify-between border-b border-ops-border pb-3">
              <h3 className="text-sm font-semibold text-white">Record Supply Movement</h3>
              <button type="button" onClick={() => setTxTarget(null)} className="text-ops-muted p-1" aria-label="Close"><X className="h-4 w-4" /></button>
            </div>
            <div className="text-xs text-ops-muted">
              <strong className="text-white">{txTarget.resource.item_name}</strong> at {txTarget.shelter.code} (Current: <span className="font-mono text-white">{txTarget.resource.quantity} {txTarget.resource.unit}</span>)
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-ops-muted mb-1">Type</label>
                <select value={txType} onChange={(e) => setTxType(e.target.value as "incoming" | "distributed" | "adjustment")} className="ops-select w-full py-2">
                  <option value="incoming">Incoming Supply</option>
                  <option value="distributed">Distributed Out</option>
                  <option value="adjustment">Set Exact Count</option>
                </select>
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Quantity ({txTarget.resource.unit})</label>
                <input type="number" min={1} step="any" required value={txQty} onChange={(e) => setTxQty(Number(e.target.value))} className="ops-input py-1.5 font-mono" />
              </div>
            </div>
            <div>
              <label className="block text-xs text-ops-muted mb-1">Notes</label>
              <input value={txNotes} onChange={(e) => setTxNotes(e.target.value)} placeholder="e.g., Delivered by Echo Logistics Convoy" className="ops-input text-xs" />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setTxTarget(null)} className="ops-btn-secondary text-xs">Cancel</button>
              <button type="submit" className="ops-btn-primary text-xs">Save Transaction</button>
            </div>
          </form>
        </div>
      )}

      {/* Add Resource Modal */}
      {addResShelter && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-black/75" onClick={() => setAddResShelter(null)} />
          <form onSubmit={submitNewResource} className="relative z-10 w-full max-w-md ops-card p-5 space-y-3 border-ops-borderStrong text-xs">
            <div className="flex items-center justify-between border-b border-ops-border pb-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
                <Plus className="h-4 w-4 text-blue-400" /> Add Resource — {addResShelter.code}
              </h3>
              <button type="button" onClick={() => setAddResShelter(null)} className="text-ops-muted p-1" aria-label="Close"><X className="h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-ops-muted mb-1">Category</label>
                <select value={resType} onChange={(e) => setResType(e.target.value)} className="ops-select w-full py-2">
                  <option value="food">Food</option>
                  <option value="water">Water</option>
                  <option value="medicines">Medicines</option>
                  <option value="first_aid">First Aid</option>
                  <option value="blankets">Blankets</option>
                  <option value="clothing">Clothing</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Unit</label>
                <input required value={resUnit} onChange={(e) => setResUnit(e.target.value)} className="ops-input py-1.5" />
              </div>
              <div className="col-span-2">
                <label className="block text-ops-muted mb-1">Item Name</label>
                <input required value={resName} onChange={(e) => setResName(e.target.value)} placeholder="e.g., Infant Milk Formula" className="ops-input py-1.5" />
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Initial Qty</label>
                <input type="number" min={0} value={resQty} onChange={(e) => setResQty(Number(e.target.value))} className="ops-input py-1.5 font-mono" />
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Min Threshold</label>
                <input type="number" min={0} value={resMin} onChange={(e) => setResMin(Number(e.target.value))} className="ops-input py-1.5 font-mono" />
              </div>
              <div className="col-span-2">
                <label className="block text-ops-muted mb-1">Daily Consumption Estimate (optional)</label>
                <input type="number" min={0} value={resDaily} onChange={(e) => setResDaily(Number(e.target.value))} className="ops-input py-1.5 font-mono" />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setAddResShelter(null)} className="ops-btn-secondary text-xs">Cancel</button>
              <button type="submit" className="ops-btn-primary text-xs">Add to Inventory</button>
            </div>
          </form>
        </div>
      )}
    </CommandShell>
  );
}
