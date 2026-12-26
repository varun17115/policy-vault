import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Download, Eye } from "lucide-react";
import { api } from "@/api/client";
import type { DocumentListItem } from "@/types";
import { formatDate } from "@/lib/utils";
import { useToast } from "@/components/ui/Toast";

export function UploadHistoryPage() {
  const { toast } = useToast();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  const { data, isLoading } = useQuery({
    queryKey: ["upload-history", page, pageSize],
    queryFn: async () => {
      const res = await api.get<{ items: DocumentListItem[]; total: number }>("/documents", {
        params: { page, page_size: pageSize, mine_only: true },
      });
      return res.data;
    },
    refetchInterval: 5000,
  });

  const downloadPdf = async (docUuid: string, filename: string) => {
    try {
      const res = await api.get(`/documents/${docUuid}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast("Failed to download PDF", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">My Upload History</h1>
        <p className="text-sm text-slate-500">Track OCR processing status and access uploaded documents</p>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">File</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Insurer / Policy</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Uploaded</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading upload history...
                </td>
              </tr>
            )}
            {!isLoading && data?.items.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No documents uploaded yet.
                </td>
              </tr>
            )}
            {data?.items.map((d) => (
              <tr key={d.uuid} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-slate-800">{d.original_filename}</td>
                <td className="px-4 py-3 text-xs">{d.document_type}</td>
                <td className="px-4 py-3 text-xs text-slate-600">
                  <div>{d.insurer_name || "—"}</div>
                  <div className="text-slate-400">{d.policy_number || d.quote_number || "—"}</div>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={d.processing_status} />
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">{formatDate(d.created_at)}</td>
                <td className="px-4 py-3 text-right space-x-2">
                  {d.policy_uuid && (
                    <Link
                      to={`/policies/${d.policy_uuid}`}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Eye className="h-3.5 w-3.5" /> View
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={() => downloadPdf(d.uuid, d.original_filename)}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Download className="h-3.5 w-3.5" /> PDF
                  </button>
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
              ? `Showing ${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, data.total)} of ${data.total} uploads`
              : "Showing 0 uploads"}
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

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    VERIFIED: "bg-emerald-100 text-emerald-800",
    EXTRACTED: "bg-blue-100 text-blue-800",
    NEEDS_REVIEW: "bg-amber-100 text-amber-800",
    REJECTED: "bg-red-100 text-red-800",
    FAILED: "bg-red-100 text-red-800",
    PROCESSING: "bg-indigo-100 text-indigo-800",
    QUEUED: "bg-slate-100 text-slate-700",
  };
  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${styles[status] || "bg-slate-100 text-slate-700"}`}>
      {status}
    </span>
  );
}
