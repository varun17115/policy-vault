import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Download, Eye, Plus, Trash2 } from "lucide-react";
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
  const [recordType, setRecordType] = useState("");
  const [insurerCode, setInsurerCode] = useState("");
  const [categoryCode, setCategoryCode] = useState("");

  const { data: meta } = useQuery({
    queryKey: ["policy-meta"],
    queryFn: async () => (await api.get("/policies/meta")).data,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["policies", page, recordType, insurerCode, categoryCode, needsReviewOnly],
    queryFn: async () => {
      const res = await api.get<{ items: PolicyListItem[]; total: number }>("/policies", {
        params: {
          page,
          page_size: 20,
          record_type: recordType || undefined,
          insurer_code: insurerCode || undefined,
          category_code: categoryCode || undefined,
          processing_status: needsReviewOnly ? "NEEDS_REVIEW" : undefined,
        },
      });
      return res.data;
    },
  });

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

  const handleDelete = async (docUuid: string) => {
    if (!window.confirm("Move this document and policy record to trash?")) return;
    try {
      await api.delete(`/documents/${docUuid}`);
      toast("Document deleted");
      queryClient.invalidateQueries({ queryKey: ["policies"] });
    } catch {
      toast("Failed to delete document", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {needsReviewOnly ? "Documents Needing Review" : "All Policies & Quotations"}
          </h1>
          <p className="text-sm text-slate-500">
            {needsReviewOnly
              ? "Verify or correct low-confidence OCR extractions"
              : "Manage issued policies and quotations separately"}
          </p>
        </div>
        <Link
          to="/policies/manual"
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Add Policy
        </Link>
      </div>

      <div className="flex flex-wrap gap-3 bg-white p-4 rounded-xl border border-slate-200">
        <select
          value={recordType}
          onChange={(e) => {
            setRecordType(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All Document Types</option>
          <option value="ISSUED_POLICY">Issued Policies</option>
          <option value="QUOTATION">Quotations</option>
          <option value="OTHER">Other</option>
        </select>

        <select
          value={insurerCode}
          onChange={(e) => {
            setInsurerCode(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All Insurers</option>
          {meta?.insurers?.map((i: any) => (
            <option key={i.code} value={i.code}>
              {i.name}
            </option>
          ))}
        </select>

        <select
          value={categoryCode}
          onChange={(e) => {
            setCategoryCode(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All Categories</option>
          {meta?.categories?.map((c: any) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Policy / Quote #</th>
              <th className="px-4 py-3">Policyholder</th>
              <th className="px-4 py-3">Vehicle</th>
              <th className="px-4 py-3">Insurer & Category</th>
              <th className="px-4 py-3">Expiry</th>
              <th className="px-4 py-3">Premium</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                  Loading records...
                </td>
              </tr>
            )}
            {!isLoading && data?.items.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                  No matching policy records found.
                </td>
              </tr>
            )}
            {data?.items.map((p) => (
              <tr key={p.uuid} className="hover:bg-slate-50">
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
                  {p.document_uuid && hasPermission("documents:delete") && (
                    <button
                      type="button"
                      onClick={() => handleDelete(p.document_uuid!)}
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
    </div>
  );
}
