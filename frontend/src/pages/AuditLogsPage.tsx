import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";

export function AuditLogsPage() {
  const [page, setPage] = useState(1);
  const [actionFilter, setActionFilter] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["audit-logs", page, actionFilter],
    queryFn: async () =>
      (
        await api.get("/audit-logs", {
          params: { page, page_size: 30, action: actionFilter || undefined },
        })
      ).data,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Audit Logs</h1>
          <p className="text-sm text-slate-500">Immutable record of authentication, document, and admin events</p>
        </div>
        <select
          value={actionFilter}
          onChange={(e) => {
            setActionFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Actions</option>
          <option value="LOGIN_SUCCESS">LOGIN_SUCCESS</option>
          <option value="LOGIN_FAILED">LOGIN_FAILED</option>
          <option value="DOCUMENT_UPLOADED">DOCUMENT_UPLOADED</option>
          <option value="DOCUMENT_DOWNLOADED">DOCUMENT_DOWNLOADED</option>
          <option value="POLICY_UPDATED">POLICY_UPDATED</option>
          <option value="POLICY_VERIFIED">POLICY_VERIFIED</option>
          <option value="EMPLOYEE_CREATED">EMPLOYEE_CREATED</option>
        </select>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">User</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Resource</th>
              <th className="px-4 py-3">IP Address</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                  Loading audit logs...
                </td>
              </tr>
            )}
            {data?.items?.map((l: any) => (
              <tr key={l.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 text-xs text-slate-500">
                  {new Date(l.created_at).toLocaleString("en-IN")}
                </td>
                <td className="px-4 py-3 text-xs">
                  <div className="font-medium text-slate-800">{l.user_name || "System"}</div>
                  <div className="text-slate-400">{l.user_email || ""}</div>
                </td>
                <td className="px-4 py-3">
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                    {l.action}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-600">
                  {l.resource_type} {l.resource_id ? `(${l.resource_id})` : ""}
                </td>
                <td className="px-4 py-3 font-mono text-xs text-slate-500">{l.ip_address || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
