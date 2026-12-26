import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";
import { formatDate } from "@/lib/utils";

export function ExcelImportPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<any | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [defaultInsurer, setDefaultInsurer] = useState("");
  const [activeBatch, setActiveBatch] = useState<any | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [busy, setBusy] = useState(false);

  const { data: meta } = useQuery({
    queryKey: ["policy-meta"],
    queryFn: async () => (await api.get("/policies/meta")).data,
  });

  const { data: batches } = useQuery({
    queryKey: ["excel-batches"],
    queryFn: async () => (await api.get("/excel/batches")).data,
  });

  const handlePreview = async (selected: File) => {
    setFile(selected);
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", selected);
      const res = await api.post("/excel/preview", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setPreview(res.data);
      // Auto-guess column mapping by header name
      const auto: Record<string, string> = {};
      for (const h of res.data.headers as string[]) {
        const hl = h.toLowerCase();
        if (hl.includes("policy") && hl.includes("no")) auto.policy_number = h;
        else if (hl.includes("insurer") || hl.includes("company")) auto.insurer_name = h;
        else if (hl.includes("customer") || hl.includes("insured") || hl.includes("name")) auto.policyholder_name = h;
        else if (hl.includes("vehicle") || hl.includes("reg")) auto.vehicle_reg = h;
        else if (hl.includes("start")) auto.start_date = h;
        else if (hl.includes("expiry") || hl.includes("end")) auto.expiry_date = h;
        else if (hl.includes("premium")) auto.total_premium = h;
      }
      setMapping(auto);
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to read Excel file", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleImport = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("column_mapping", JSON.stringify(mapping));
      if (defaultInsurer) fd.append("default_insurer_code", defaultInsurer);
      const res = await api.post("/excel/import", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setActiveBatch(res.data);
      setPreview(null);
      setFile(null);
      toast("Excel reconciliation completed");
      queryClient.invalidateQueries({ queryKey: ["excel-batches"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Excel import failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const loadBatch = async (batchUuid: string, trackerStatus?: string) => {
    const res = await api.get(`/excel/batches/${batchUuid}`, {
      params: { tracker_status: trackerStatus || undefined },
    });
    setActiveBatch(res.data);
  };

  const downloadReport = async (batchUuid: string, failedOnly: boolean) => {
    const res = await api.get(`/excel/batches/${batchUuid}/download-reconciliation`, {
      params: { failed_only: failedOnly },
      responseType: "blob",
    });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = failedOnly ? `failed_rows_${batchUuid.slice(0, 8)}.xlsx` : `reconciliation_${batchUuid.slice(0, 8)}.xlsx`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Excel Bulk Upload & Policy Tracker</h1>
        <p className="text-sm text-slate-500">
          Upload .xlsx or .xls sheets, map columns, and reconcile against uploaded policy PDFs.
        </p>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 p-6 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <FileSpreadsheet className="h-8 w-8 text-emerald-600" />
          <div>
            <div className="text-sm font-semibold text-slate-800">Upload Excel Sheet (.xlsx / .xls)</div>
            <div className="text-xs text-slate-500">Rows are reconciled against existing policies & PDFs without creating duplicates</div>
          </div>
        </div>
        <label className="cursor-pointer inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">
          <Upload className="h-4 w-4" /> Select Excel File
          <input
            type="file"
            accept=".xlsx,.xls"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && handlePreview(e.target.files[0])}
          />
        </label>
      </div>

      {preview && (
        <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">
              Map Columns: {preview.filename} ({preview.total_rows} rows)
            </h2>
            <button
              type="button"
              disabled={busy}
              onClick={handleImport}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {busy ? "Reconciling..." : "Run Reconciliation"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {(preview.standard_fields as string[]).map((sf) => (
              <div key={sf}>
                <label className="block text-xs font-medium text-slate-500 mb-1">{sf}</label>
                <select
                  value={mapping[sf] || ""}
                  onChange={(e) => setMapping({ ...mapping, [sf]: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                >
                  <option value="">-- Not Mapped --</option>
                  {(preview.headers as string[]).map((h) => (
                    <option key={h} value={h}>{h}</option>
                  ))}
                </select>
              </div>
            ))}
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Default Insurer (optional)</label>
              <select
                value={defaultInsurer}
                onChange={(e) => setDefaultInsurer(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="">-- From Sheet --</option>
                {meta?.insurers?.map((i: any) => (
                  <option key={i.code} value={i.code}>{i.name}</option>
                ))}
              </select>
            </div>
          </div>
        </div>
      )}

      {activeBatch && (
        <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Reconciliation: {activeBatch.original_filename}</h2>
              <p className="text-xs text-slate-500">Uploaded by {activeBatch.uploaded_by_name} • {formatDate(activeBatch.created_at)}</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => downloadReport(activeBatch.uuid, true)}
                className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
              >
                <Download className="h-3.5 w-3.5" /> Failed / Mismatch Rows
              </button>
              <button
                type="button"
                onClick={() => downloadReport(activeBatch.uuid, false)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Full Report (.xlsx)
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 text-center text-xs">
            {[
              ["Total", activeBatch.total_rows, "bg-slate-100 text-slate-800"],
              ["Valid", activeBatch.valid_rows, "bg-blue-50 text-blue-800"],
              ["Invalid", activeBatch.invalid_rows, "bg-red-50 text-red-800"],
              ["Duplicate", activeBatch.duplicate_rows, "bg-amber-50 text-amber-800"],
              ["Matched", activeBatch.matched_rows, "bg-emerald-50 text-emerald-800"],
              ["Missing PDF", activeBatch.missing_pdf_rows, "bg-orange-50 text-orange-800"],
              ["Mismatch", activeBatch.mismatch_rows, "bg-purple-50 text-purple-800"],
              ["Processed", activeBatch.processed_rows, "bg-teal-50 text-teal-800"],
            ].map(([lbl, val, cls]) => (
              <div key={String(lbl)} className={`rounded-lg p-2.5 ${cls}`}>
                <div className="font-bold text-base">{val}</div>
                <div>{lbl}</div>
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                loadBatch(activeBatch.uuid, e.target.value);
              }}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            >
              <option value="">All Tracker Statuses</option>
              {["MATCHED", "MISSING_PDF", "DATA_MISMATCH", "DUPLICATE", "INVALID", "PENDING_REVIEW"].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Row</th>
                  <th className="px-3 py-2">Policy #</th>
                  <th className="px-3 py-2">Customer</th>
                  <th className="px-3 py-2">Vehicle</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {activeBatch.rows?.map((r: any) => (
                  <tr key={r.row_number}>
                    <td className="px-3 py-2">{r.row_number}</td>
                    <td className="px-3 py-2 font-mono">{r.policy_number || "—"}</td>
                    <td className="px-3 py-2">{r.policyholder_name || "—"}</td>
                    <td className="px-3 py-2 font-mono">{r.vehicle_reg || "—"}</td>
                    <td className="px-3 py-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-semibold">{r.tracker_status}</span>
                    </td>
                    <td className="px-3 py-2 text-slate-600">{r.error_message || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-3">
        <h2 className="text-sm font-semibold text-slate-800">Import Batches</h2>
        <div className="divide-y divide-slate-100 text-xs">
          {batches?.items?.map((b: any) => (
            <div key={b.uuid} className="py-2.5 flex items-center justify-between gap-2">
              <div>
                <span className="font-semibold text-slate-800">{b.original_filename}</span> •{" "}
                {b.total_rows} rows ({b.matched_rows} matched, {b.missing_pdf_rows} missing PDF, {b.mismatch_rows} mismatch)
              </div>
              <button
                type="button"
                onClick={() => loadBatch(b.uuid)}
                className="rounded border border-slate-200 px-3 py-1 font-medium text-blue-600 hover:bg-blue-50"
              >
                View Tracker
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
