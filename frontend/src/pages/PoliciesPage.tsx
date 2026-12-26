import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowUpDown, ChevronLeft, ChevronRight, Download, Eye, FileSpreadsheet, Plus, Search, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import type { PolicyListItem } from "@/types";
import { formatCurrency, formatDate } from "@/lib/utils";
import { StatusBadge } from "@/pages/UploadHistoryPage";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/components/ui/Toast";

export function PoliciesPage({ needsReviewOnly = false }: { needsReviewOnly?: boolean }) {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [q, setQ] = useState("");
  const [recordType, setRecordType] = useState("");
  const [insurerCode, setInsurerCode] = useState("");
  const [categoryCode, setCategoryCode] = useState("");
  const [processingStatus, setProcessingStatus] = useState("");
  const [startFrom, setStartFrom] = useState("");
  const [expiryTo, setExpiryTo] = useState("");
  const [sortBy, setSortBy] = useState<"created_at" | "start_date" | "expiry_date" | "total_premium" | "policy_number">("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [selectedUuids, setSelectedUuids] = useState<string[]>([]);
  const [exporting, setExporting] = useState(false);

  const { data: meta } = useQuery({
    queryKey: ["policy-meta"],
    queryFn: async () => (await api.get("/policies/meta")).data,
  });

  const { data, isLoading } = useQuery({
    queryKey: [
      "policies",
      page,
      pageSize,
      q,
      recordType,
      insurerCode,
      categoryCode,
      processingStatus,
      startFrom,
      expiryTo,
      sortBy,
      sortDir,
      needsReviewOnly,
    ],
    queryFn: async () => {
      const res = await api.get<{ items: PolicyListItem[]; total: number; page: number; page_size: number }>("/policies", {
        params: {
          page,
          page_size: pageSize,
          q: q.trim() || undefined,
          record_type: recordType || undefined,
          insurer_code: insurerCode || undefined,
          category_code: categoryCode || undefined,
          processing_status: needsReviewOnly ? "NEEDS_REVIEW" : processingStatus || undefined,
          start_from: startFrom || undefined,
          expiry_to: expiryTo || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
        },
      });
      return res.data;
    },
  });

  const toggleSort = (col: typeof sortBy) => {
    if (sortBy === col) setSortDir(sortDir === "asc" ? "desc" : "asc");
    else {
      setSortBy(col);
      setSortDir("desc");
    }
  };

  const toggleSelect = (uuid: string) => {
    setSelectedUuids((prev) => (prev.includes(uuid) ? prev.filter((x) => x !== uuid) : [...prev, uuid]));
  };

  const handleExportExcel = async () => {
    setExporting(true);
    try {
      const res = await api.post(
        "/excel/export",
        {
          policy_uuids: selectedUuids.length > 0 ? selectedUuids : null,
          q: q.trim() || null,
          insurer_code: insurerCode || null,
          category_code: categoryCode || null,
          record_type: recordType || null,
          processing_status: needsReviewOnly ? "NEEDS_REVIEW" : processingStatus || null,
        },
        { responseType: "blob" }
      );
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "policies_export.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      toast(selectedUuids.length > 0 ? `Exported ${selectedUuids.length} selected policy(s)` : "Exported policies to Excel");
    } catch {
      toast("Failed to export Excel", "error");
    } finally {
      setExporting(false);
    }
  };

  const downloadPdf = async (docUuid: string, filenameHint: string) => {
    try {
      const res = await api.get(`/documents/${docUuid}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filenameHint || "policy"}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast("Failed to download PDF", "error");
    }
  };

  const handleDelete = async (policyUuid: string) => {
    if (!window.confirm("Move this policy record to trash?")) return;
    try {
      await api.delete(`/policies/${policyUuid}`);
      toast("Policy deleted");
      queryClient.invalidateQueries({ queryKey: ["policies"] });
    } catch {
      toast("Failed to delete policy", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {needsReviewOnly ? "Documents Needing Review" : "Policy Management"}
          </h1>
          <p className="text-sm text-slate-500">
            {needsReviewOnly
              ? "Verify or correct low-confidence OCR extractions"
              : "Unified search, filter, review, and export for all policies and quotations"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {hasPermission("excel:export") && (
            <button
              type="button"
              disabled={exporting}
              onClick={handleExportExcel}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-60"
            >
              <FileSpreadsheet className="h-4 w-4" />
              {exporting ? "Exporting..." : selectedUuids.length > 0 ? `Export Selected (${selectedUuids.length})` : "Export to Excel"}
            </button>
          )}
          <Link
            to="/policies/manual"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> Add Policy
          </Link>
        </div>
      </div>

      {/* Unified Search & Advanced Filters */}
      <div className="rounded-xl bg-white p-4 border border-slate-200 space-y-3">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Search by policy #, quote #, customer name, mobile, vehicle reg, engine #, or chassis #..."
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <select value={recordType} onChange={(e) => { setRecordType(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
            <option value="">All Document Types</option>
            <option value="ISSUED_POLICY">Issued Policies</option>
            <option value="QUOTATION">Quotations</option>
            <option value="OTHER">Other</option>
          </select>

          <select value={insurerCode} onChange={(e) => { setInsurerCode(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
            <option value="">All Insurers</option>
            {meta?.insurers?.map((i: any) => (
              <option key={i.code} value={i.code}>{i.name}</option>
            ))}
          </select>

          <select value={categoryCode} onChange={(e) => { setCategoryCode(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
            <option value="">All Categories</option>
            {meta?.categories?.map((c: any) => (
              <option key={c.code} value={c.code}>{c.name}</option>
            ))}
          </select>

          {!needsReviewOnly && (
            <select value={processingStatus} onChange={(e) => { setProcessingStatus(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
              <option value="">All Statuses</option>
              <option value="VERIFIED">VERIFIED</option>
              <option value="EXTRACTED">EXTRACTED</option>
              <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
              <option value="REJECTED">REJECTED</option>
              <option value="MANUAL_ENTRY">MANUAL_ENTRY</option>
              <option value="FAILED">FAILED</option>
            </select>
          )}

          <input type="date" title="Start Date From" value={startFrom} onChange={(e) => { setStartFrom(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs" />
          <input type="date" title="Expiry Date To" value={expiryTo} onChange={(e) => { setExpiryTo(e.target.value); setPage(1); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs" />
        </div>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-3 w-8">
                <input
                  type="checkbox"
                  checked={Boolean(data?.items.length && selectedUuids.length === data.items.length)}
                  onChange={(e) =>
                    setSelectedUuids(e.target.checked && data ? data.items.map((i) => i.uuid) : [])
                  }
                />
              </th>
              <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("policy_number")}>
                <span className="inline-flex items-center gap-1">Policy / Quote # <ArrowUpDown className="h-3 w-3" /></span>
              </th>
              <th className="px-4 py-3">Policyholder</th>
              <th className="px-4 py-3">Vehicle</th>
              <th className="px-4 py-3">Insurer & Category</th>
              <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("expiry_date")}>
                <span className="inline-flex items-center gap-1">Expiry <ArrowUpDown className="h-3 w-3" /></span>
              </th>
              <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("total_premium")}>
                <span className="inline-flex items-center gap-1">Premium <ArrowUpDown className="h-3 w-3" /></span>
              </th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                  Loading records...
                </td>
              </tr>
            )}
            {!isLoading && data?.items.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                  No matching policy records found.
                </td>
              </tr>
            )}
            {data?.items.map((p) => (
              <tr key={p.uuid} className="hover:bg-slate-50">
                <td className="px-3 py-3">
                  <input
                    type="checkbox"
                    checked={selectedUuids.includes(p.uuid)}
                    onChange={() => toggleSelect(p.uuid)}
                  />
                </td>
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">
                    {p.policy_number || p.quote_number || "—"}
                  </div>
                  <span className="inline-block rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                    {p.record_type}
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-700">{p.policyholder_name || "—"}</td>
                <td className="px-4 py-3 font-mono text-xs text-slate-700">{p.vehicle_reg || "—"}</td>
                <td className="px-4 py-3 text-xs">
                  <div className="font-medium text-slate-800">{p.insurer_name || "—"}</div>
                  <div className="text-slate-500">{p.category_name || "—"}</div>
                </td>
                <td className="px-4 py-3 text-xs text-slate-600">{formatDate(p.expiry_date)}</td>
                <td className="px-4 py-3 font-medium text-slate-900">{formatCurrency(p.total_premium)}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={p.processing_status} />
                </td>
                <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                  <Link
                    to={`/policies/${p.uuid}`}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Eye className="h-3.5 w-3.5" /> Details
                  </Link>
                  {p.document_uuid && (
                    <button
                      type="button"
                      onClick={() => downloadPdf(p.document_uuid!, p.policy_number || p.quote_number || p.uuid)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </button>
                  )}
                  {hasPermission("documents:delete") && (
                    <button
                      type="button"
                      onClick={() => handleDelete(p.uuid)}
                      className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-xl bg-white border border-slate-200 px-4 py-3 text-xs text-slate-600">
        <div className="flex items-center gap-3">
          <span>
            {data && data.total > 0
              ? `Showing ${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, data.total)} of ${data.total} policies`
              : "Showing 0 policies"}
          </span>
          <select
            aria-label="Rows per page"
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(1);
            }}
            className="rounded border border-slate-300 px-2 py-1 text-xs bg-white"
          >
            {[10, 20, 50, 100].map((sz) => (
              <option key={sz} value={sz}>
                {sz} / page
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" /> Prev
          </button>
          <span className="px-2 font-medium text-slate-800">
            Page {page} of {Math.max(1, Math.ceil((data?.total || 0) / pageSize))}
          </span>
          <button
            type="button"
            disabled={!data || page >= Math.ceil(data.total / pageSize)}
            onClick={() => setPage((p) => p + 1)}
            className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
          >
            Next <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
