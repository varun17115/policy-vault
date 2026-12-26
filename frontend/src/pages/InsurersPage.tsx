import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Pencil, Plus, Power, Search } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";

export function InsurersPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [showAdd, setShowAdd] = useState(false);

  const [companyName, setCompanyName] = useState("");
  const [shortName, setShortName] = useState("");
  const [companyCode, setCompanyCode] = useState("");

  const [editing, setEditing] = useState<any | null>(null);
  const [editName, setEditName] = useState("");
  const [editShort, setEditShort] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["insurers-master", q, statusFilter],
    queryFn: async () =>
      (
        await api.get("/insurers", {
          params: {
            q: q.trim() || undefined,
            is_active: statusFilter === "" ? undefined : statusFilter === "true",
          },
        })
      ).data,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/insurers", {
        company_name: companyName,
        short_name: shortName || null,
        company_code: companyCode,
      });
      toast("Insurance company added");
      setCompanyName("");
      setShortName("");
      setCompanyCode("");
      setShowAdd(false);
      queryClient.invalidateQueries({ queryKey: ["insurers-master"] });
      queryClient.invalidateQueries({ queryKey: ["policy-meta"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to add company", "error");
    }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await api.patch(`/insurers/${editing.id}`, {
        company_name: editName,
        short_name: editShort || null,
      });
      toast("Insurance company updated");
      setEditing(null);
      queryClient.invalidateQueries({ queryKey: ["insurers-master"] });
      queryClient.invalidateQueries({ queryKey: ["policy-meta"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to update company", "error");
    }
  };

  const toggleActive = async (ins: any) => {
    try {
      await api.patch(`/insurers/${ins.id}`, { is_active: !ins.is_active });
      toast(`Company ${!ins.is_active ? "activated" : "deactivated"}`);
      queryClient.invalidateQueries({ queryKey: ["insurers-master"] });
    } catch {
      toast("Action failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Insurance Company Master</h1>
          <p className="text-sm text-slate-500">Manage insurers used across OCR, manual entry, and Excel reconciliation</p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(!showAdd)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Add Company
        </button>
      </div>

      {showAdd && (
        <form onSubmit={handleCreate} className="rounded-xl bg-white border border-slate-200 p-5 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Company Name *</label>
            <input required value={companyName} onChange={(e) => setCompanyName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Short Name</label>
            <input value={shortName} onChange={(e) => setShortName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Company Code *</label>
            <input required placeholder="e.g. TATA_AIG" value={companyCode} onChange={(e) => setCompanyCode(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">
            Save Company
          </button>
        </form>
      )}

      {editing && (
        <form onSubmit={handleUpdate} className="rounded-xl bg-blue-50/60 border border-blue-200 p-5 flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs font-medium text-slate-600 mb-1">Company Name ({editing.company_code})</label>
            <input required value={editName} onChange={(e) => setEditName(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Short Name</label>
            <input value={editShort} onChange={(e) => setEditShort(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm" />
          </div>
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">Save</button>
          <button type="button" onClick={() => setEditing(null)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs">Cancel</button>
        </form>
      )}

      <div className="flex flex-wrap gap-3 bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company name or code..."
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm"
          />
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
          <option value="">All Statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive</option>
        </select>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Company</th>
              <th className="px-4 py-3">Short Name</th>
              <th className="px-4 py-3">Code</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-400">Loading companies...</td></tr>}
            {data?.items?.map((ins: any) => (
              <tr key={ins.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-slate-900 flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-blue-600" /> {ins.company_name}
                </td>
                <td className="px-4 py-3 text-slate-600">{ins.short_name || "—"}</td>
                <td className="px-4 py-3 font-mono text-xs text-slate-700">{ins.company_code}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${ins.is_active ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"}`}>
                    {ins.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-right space-x-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setEditing(ins);
                      setEditName(ins.company_name);
                      setEditShort(ins.short_name || "");
                    }}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100"
                  >
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleActive(ins)}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100"
                  >
                    <Power className="h-3.5 w-3.5" /> {ins.is_active ? "Deactivate" : "Activate"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
