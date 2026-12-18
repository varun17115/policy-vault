import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Search, Download, Eye } from "lucide-react";
import { api } from "@/api/client";
import type { PolicyListItem } from "@/types";
import { formatCurrency, formatDate } from "@/lib/utils";
import { StatusBadge } from "@/pages/UploadHistoryPage";
import { useToast } from "@/components/ui/Toast";

export function SearchPage() {
  const { toast } = useToast();
  const [q, setQ] = useState("");
  const [vehicleReg, setVehicleReg] = useState("");
  const [quoteNumber, setQuoteNumber] = useState("");
  const [policyNumber, setPolicyNumber] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [chassisNumber, setChassisNumber] = useState("");
  const [submittedParams, setSubmittedParams] = useState<Record<string, string>>({});

  const { data, isFetching } = useQuery({
    queryKey: ["policy-search", submittedParams],
    queryFn: async () => {
      const res = await api.get<{ items: PolicyListItem[]; total: number }>("/search/policies", {
        params: submittedParams,
      });
      return res.data;
    },
  });

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const params: Record<string, string> = {};
    if (q.trim()) params.q = q.trim();
    if (vehicleReg.trim()) params.vehicle_reg = vehicleReg.trim();
    if (quoteNumber.trim()) params.quote_number = quoteNumber.trim();
    if (policyNumber.trim()) params.policy_number = policyNumber.trim();
    if (mobileNumber.trim()) params.mobile_number = mobileNumber.trim();
    if (chassisNumber.trim()) params.chassis_number = chassisNumber.trim();
    setSubmittedParams(params);
  };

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
        <h1 className="text-2xl font-bold text-slate-900">Search Policies & Quotations</h1>
        <p className="text-sm text-slate-500">
          Search by policy number, quote number, vehicle registration, customer name, mobile, chassis, or engine number.
        </p>
      </div>

      <form onSubmit={handleSearch} className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Global search (e.g. QVP003508853, GJ03KC4898, customer name)..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            Search
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <input
            type="text"
            value={policyNumber}
            onChange={(e) => setPolicyNumber(e.target.value)}
            placeholder="Policy Number"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            value={quoteNumber}
            onChange={(e) => setQuoteNumber(e.target.value)}
            placeholder="Quote Number"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            value={vehicleReg}
            onChange={(e) => setVehicleReg(e.target.value)}
            placeholder="Vehicle Reg (e.g. GJ03KC4898)"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            value={mobileNumber}
            onChange={(e) => setMobileNumber(e.target.value)}
            placeholder="Mobile Number"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            value={chassisNumber}
            onChange={(e) => setChassisNumber(e.target.value)}
            placeholder="Chassis Number"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
        </div>
      </form>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <div className="px-4 py-3 border-b border-slate-100 text-xs font-medium text-slate-500">
          {isFetching ? "Searching..." : `${data?.total ?? 0} matching record(s)`}
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Policy / Quote #</th>
              <th className="px-4 py-3">Policyholder</th>
              <th className="px-4 py-3">Vehicle Reg</th>
              <th className="px-4 py-3">Insurer / Category</th>
              <th className="px-4 py-3">Dates</th>
              <th className="px-4 py-3">Total Premium</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data?.items.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                  No matching policies found.
                </td>
              </tr>
            )}
            {data?.items.map((p) => (
              <tr key={p.uuid} className="hover:bg-slate-50">
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">{p.policy_number || p.quote_number || "—"}</div>
                  <div className="text-[11px] text-slate-500">{p.record_type}</div>
                </td>
                <td className="px-4 py-3">{p.policyholder_name || "—"}</td>
                <td className="px-4 py-3 font-mono text-xs">{p.vehicle_reg || "—"}</td>
                <td className="px-4 py-3 text-xs">
                  <div>{p.insurer_name || "—"}</div>
                  <div className="text-slate-400">{p.category_name || "—"}</div>
                </td>
                <td className="px-4 py-3 text-xs text-slate-600">
                  <div>{formatDate(p.start_date)}</div>
                  <div className="text-slate-400">to {formatDate(p.expiry_date)}</div>
                </td>
                <td className="px-4 py-3 font-medium">{formatCurrency(p.total_premium)}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={p.processing_status} />
                </td>
                <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                  <Link
                    to={`/policies/${p.uuid}`}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Eye className="h-3.5 w-3.5" /> View
                  </Link>
                  {p.document_uuid && (
                    <button
                      type="button"
                      onClick={() => downloadPdf(p.document_uuid!, p.policy_number || p.quote_number || p.uuid)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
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
