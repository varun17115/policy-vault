import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Calendar, Download, Eye, FolderOpen, Search } from "lucide-react";
import { api } from "@/api/client";
import { formatCurrency, formatDate } from "@/lib/utils";
import { useToast } from "@/components/ui/Toast";

export function DocumentLibraryPage() {
  const { toast } = useToast();
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<number | null>(null);
  const [unclassified, setUnclassified] = useState(false);
  const [q, setQ] = useState("");

  const { data: hierarchy } = useQuery({
    queryKey: ["library-hierarchy"],
    queryFn: async () => (await api.get("/library/hierarchy")).data,
  });

  const { data: docs, isLoading } = useQuery({
    queryKey: ["library-docs", selectedYear, selectedMonth, unclassified, q],
    queryFn: async () =>
      (
        await api.get("/library/documents", {
          params: {
            year: unclassified ? undefined : selectedYear ?? undefined,
            month: unclassified ? undefined : selectedMonth ?? undefined,
            unclassified,
            q: q.trim() || undefined,
          },
        })
      ).data,
  });

  const downloadPdf = async (docUuid: string, nameHint: string) => {
    try {
      const res = await api.get(`/documents/${docUuid}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${nameHint || "policy"}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast("Failed to download PDF", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Document Library (Year / Month)</h1>
        <p className="text-sm text-slate-500">Organized by policy start date (separate from upload date)</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="rounded-xl bg-white border border-slate-200 p-4 space-y-3 h-fit">
          <button
            type="button"
            onClick={() => {
              setSelectedYear(null);
              setSelectedMonth(null);
              setUnclassified(false);
            }}
            className={`w-full text-left px-3 py-2 rounded-lg text-xs font-semibold flex items-center gap-2 ${
              !selectedYear && !unclassified ? "bg-blue-50 text-blue-700" : "text-slate-700 hover:bg-slate-50"
            }`}
          >
            <FolderOpen className="h-4 w-4" /> All Policies
          </button>

          {hierarchy?.years?.map((y: any) => (
            <div key={y.year} className="space-y-1">
              <button
                type="button"
                onClick={() => {
                  setSelectedYear(y.year);
                  setSelectedMonth(null);
                  setUnclassified(false);
                }}
                className={`w-full flex items-center justify-between px-3 py-1.5 rounded-lg text-xs font-bold ${
                  selectedYear === y.year && !selectedMonth && !unclassified ? "bg-blue-50 text-blue-700" : "text-slate-800 hover:bg-slate-50"
                }`}
              >
                <span className="flex items-center gap-1.5"><Calendar className="h-3.5 w-3.5" /> {y.year}</span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px]">{y.total}</span>
              </button>
              <div className="pl-5 space-y-0.5">
                {y.months.map((m: any) => (
                  <button
                    key={m.month}
                    type="button"
                    onClick={() => {
                      setSelectedYear(y.year);
                      setSelectedMonth(m.month);
                      setUnclassified(false);
                    }}
                    className={`w-full flex items-center justify-between px-2.5 py-1 rounded text-xs ${
                      selectedYear === y.year && selectedMonth === m.month ? "bg-blue-50 text-blue-700 font-semibold" : "text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    <span>{m.month_name}</span>
                    <span className="text-[10px] text-slate-400">{m.count}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}

          <button
            type="button"
            onClick={() => {
              setSelectedYear(null);
              setSelectedMonth(null);
              setUnclassified(true);
            }}
            className={`w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs font-semibold ${
              unclassified ? "bg-amber-50 text-amber-800" : "text-slate-600 hover:bg-slate-50"
            }`}
          >
            <span>Unclassified (No Start Date)</span>
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px]">{hierarchy?.unclassified_count ?? 0}</span>
          </button>
        </div>

        <div className="lg:col-span-3 space-y-4">
          <div className="relative bg-white rounded-xl border border-slate-200 p-3">
            <Search className="absolute left-6 top-5.5 h-4 w-4 text-slate-400" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter within selected period by policy #, customer, or vehicle..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm"
            />
          </div>

          <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Policy / Quote #</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Insurer</th>
                  <th className="px-4 py-3">Start Date</th>
                  <th className="px-4 py-3">Premium</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {isLoading && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Loading...</td></tr>}
                {!isLoading && docs?.items?.length === 0 && (
                  <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No policies in this period.</td></tr>
                )}
                {docs?.items?.map((p: any) => (
                  <tr key={p.uuid} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-900">{p.policy_number || p.quote_number || "—"}</td>
                    <td className="px-4 py-3">{p.policyholder_name || "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{p.insurer_name || "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{formatDate(p.start_date)}</td>
                    <td className="px-4 py-3 font-medium">{formatCurrency(p.total_premium)}</td>
                    <td className="px-4 py-3 text-right space-x-1.5">
                      <Link to={`/policies/${p.uuid}`} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100">
                        <Eye className="h-3.5 w-3.5" /> View
                      </Link>
                      {p.document_uuid && (
                        <button type="button" onClick={() => downloadPdf(p.document_uuid, p.policy_number || p.uuid)} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100">
                          <Download className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
