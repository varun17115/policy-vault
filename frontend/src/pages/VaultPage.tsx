import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Eye, Lock, Plus, Search, ShieldAlert, Trash2, Upload } from "lucide-react";
import { api } from "@/api/client";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/components/ui/Toast";
import { formatDate } from "@/lib/utils";

export function VaultPage() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [q, setQ] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  const [holderName, setHolderName] = useState("");
  const [holderMobile, setHolderMobile] = useState("");
  const [docType, setDocType] = useState("PAN_CARD");
  const [identifier, setIdentifier] = useState("");
  const [notes, setNotes] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["vault-documents", q, typeFilter],
    queryFn: async () =>
      (
        await api.get("/vault/documents", {
          params: {
            q: q.trim() || undefined,
            document_type: typeFilter || undefined,
          },
        })
      ).data,
  });

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !holderName.trim()) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("holder_name", holderName.trim());
      if (holderMobile.trim()) fd.append("holder_mobile", holderMobile.trim());
      fd.append("document_type", docType);
      if (identifier.trim()) fd.append("identifier", identifier.trim());
      if (notes.trim()) fd.append("notes", notes.trim());
      fd.append("file", file);

      await api.post("/vault/documents", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast("Identity document encrypted and stored in vault");
      setHolderName("");
      setHolderMobile("");
      setIdentifier("");
      setNotes("");
      setFile(null);
      setShowAdd(false);
      queryClient.invalidateQueries({ queryKey: ["vault-documents"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Vault upload failed", "error");
    } finally {
      setUploading(false);
    }
  };

  const openVaultDoc = async (docUuid: string, filename: string, inline: boolean) => {
    try {
      const res = await api.get(`/vault/documents/${docUuid}/download`, {
        params: { inline },
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      if (inline) {
        window.open(url, "_blank", "noopener,noreferrer");
      } else {
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch {
      toast("Access denied or download failed", "error");
    }
  };

  const handleDelete = async (docUuid: string) => {
    if (!window.confirm("Remove this identity document from the vault?")) return;
    try {
      await api.delete(`/vault/documents/${docUuid}`);
      toast("Vault document deleted");
      queryClient.invalidateQueries({ queryKey: ["vault-documents"] });
    } catch {
      toast("Failed to delete document", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <Lock className="h-6 w-6 text-blue-600" /> PAN & Aadhaar Document Vault
          </h1>
          <p className="text-sm text-slate-500">
            Standalone encrypted-at-rest storage for individual PAN, Aadhaar, and KYC documents.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(!showAdd)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Upload Identity Document
        </button>
      </div>

      {showAdd && (
        <form onSubmit={handleUpload} className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">Upload Individual Identity Document</h2>
            <span className="text-[11px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded font-semibold flex items-center gap-1">
              <ShieldAlert className="h-3 w-3" /> AES Encrypted at Rest
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Person Name *</label>
              <input required value={holderName} onChange={(e) => setHolderName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Mobile Number</label>
              <input value={holderMobile} onChange={(e) => setHolderMobile(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Document Type *</label>
              <select value={docType} onChange={(e) => setDocType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
                <option value="PAN_CARD">PAN Card</option>
                <option value="AADHAAR_CARD">Aadhaar Card</option>
                <option value="OTHER_ID">Other Identity Document</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">ID Number (stored masked only)</label>
              <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder="e.g. ABCDE1234F or 1234..." className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Notes</label>
              <input value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Document File (PDF/PNG/JPG) *</label>
              <input type="file" required accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-xs pt-1" />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700">
              Cancel
            </button>
            <button type="submit" disabled={uploading} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
              <Upload className="h-4 w-4" /> {uploading ? "Encrypting..." : "Encrypt & Save"}
            </button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-3 bg-white p-4 rounded-xl border border-slate-200">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by person name, mobile, masked ID, or filename..."
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm"
          />
        </div>
        <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
          <option value="">All Document Types</option>
          <option value="PAN_CARD">PAN Card</option>
          <option value="AADHAAR_CARD">Aadhaar Card</option>
          <option value="OTHER_ID">Other Identity</option>
        </select>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Person</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Masked ID</th>
              <th className="px-4 py-3">File</th>
              <th className="px-4 py-3">Uploaded</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Loading vault...</td></tr>}
            {!isLoading && data?.items?.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No identity documents in vault.</td></tr>
            )}
            {data?.items?.map((d: any) => (
              <tr key={d.uuid} className="hover:bg-slate-50">
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">{d.holder_name}</div>
                  <div className="text-xs text-slate-500">{d.holder_mobile || "—"}</div>
                </td>
                <td className="px-4 py-3 text-xs font-semibold text-slate-700">{d.document_type}</td>
                <td className="px-4 py-3 font-mono text-xs text-slate-800">{d.masked_identifier || "—"}</td>
                <td className="px-4 py-3 text-xs text-slate-600">{d.original_filename} (v{d.version_number})</td>
                <td className="px-4 py-3 text-xs text-slate-500">
                  <div>{d.uploaded_by_name}</div>
                  <div>{formatDate(d.created_at)}</div>
                </td>
                <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                  <button type="button" onClick={() => openVaultDoc(d.uuid, d.original_filename, true)} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100">
                    <Eye className="h-3.5 w-3.5" /> Preview
                  </button>
                  <button type="button" onClick={() => openVaultDoc(d.uuid, d.original_filename, false)} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100">
                    <Download className="h-3.5 w-3.5" /> Download
                  </button>
                  {hasPermission("documents:delete") && (
                    <button type="button" onClick={() => handleDelete(d.uuid)} className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50">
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
