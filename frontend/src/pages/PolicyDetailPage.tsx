import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Clock, Download, FileText, RefreshCw, Save, ShieldCheck, Upload, UserCheck, XCircle } from "lucide-react";
import { api } from "@/api/client";
import type { PolicyDetail, TimelineEvent } from "@/types";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/components/ui/Toast";
import { StatusBadge } from "@/pages/UploadHistoryPage";

function fmtDateTime(val: string | null | undefined): string {
  if (!val) return "Not Available";
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return val;
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function PolicyDetailPage() {
  const { uuid } = useParams<{ uuid: string }>();
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"details" | "evidence" | "pdf" | "timeline">("details");
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);

  const { data: policy, isLoading } = useQuery({
    queryKey: ["policy-detail", uuid],
    queryFn: async () => (await api.get<PolicyDetail>(`/policies/${uuid}`)).data,
    enabled: Boolean(uuid),
  });

  const { data: timelineData } = useQuery({
    queryKey: ["policy-timeline", uuid],
    queryFn: async () => (await api.get<{ events: TimelineEvent[] }>(`/policies/${uuid}/timeline`)).data,
    enabled: Boolean(uuid),
  });

  const { data: extractionHist } = useQuery({
    queryKey: ["extraction-history", policy?.document_uuid],
    queryFn: async () => (await api.get(`/documents/${policy!.document_uuid}/extractions`)).data,
    enabled: Boolean(policy?.document_uuid),
  });

  const [form, setForm] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);

  useEffect(() => {
    if (!policy) return;
    setForm({
      record_type: policy.record_type || "QUOTATION",
      policy_number: policy.policy_number || "",
      quote_number: policy.quote_number || "",
      product_name: policy.product_name || "",
      start_date: policy.start_date || "",
      expiry_date: policy.expiry_date || "",
      net_premium: policy.net_premium != null ? String(policy.net_premium) : "",
      gst_amount: policy.gst_amount != null ? String(policy.gst_amount) : "",
      total_premium: policy.total_premium != null ? String(policy.total_premium) : "",
      policyholder_name: policy.policyholder?.full_name || "",
      mobile_number: policy.policyholder?.mobile_number || "",
      email: policy.policyholder?.email || "",
      registration_number: policy.vehicle?.registration_number || "",
      engine_number: policy.vehicle?.engine_number || "",
      chassis_number: policy.vehicle?.chassis_number || "",
      vehicle_make: policy.vehicle?.make || "",
      vehicle_model: policy.vehicle?.model || "",
      variant: policy.vehicle?.variant || "",
      fuel_type: policy.vehicle?.fuel_type || "",
      registration_city: policy.vehicle?.registration_city || "",
      registration_state: policy.vehicle?.registration_state || "",
      correction_note: "",
    });
  }, [policy]);

  useEffect(() => {
    let active = true;
    let objUrl: string | null = null;
    if (activeTab === "pdf" && policy?.document_uuid && !pdfBlobUrl) {
      api
        .get(`/documents/${policy.document_uuid}/download`, { responseType: "blob" })
        .then((res) => {
          if (active) {
            objUrl = URL.createObjectURL(res.data);
            setPdfBlobUrl(objUrl);
          }
        })
        .catch(() => toast("Failed to load PDF preview", "error"));
    }
    return () => {
      active = false;
      if (objUrl) URL.revokeObjectURL(objUrl);
    };
  }, [activeTab, policy?.document_uuid, pdfBlobUrl, toast]);

  if (isLoading || !policy) {
    return <div className="p-8 text-center text-slate-400">Loading policy details...</div>;
  }

  const canEdit = hasPermission("policies:edit");
  const canVerify = hasPermission("policies:verify");
  const own = policy.activity_ownership;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Record<string, any> = {
        record_type: form.record_type,
        policy_number: form.policy_number || null,
        quote_number: form.quote_number || null,
        product_name: form.product_name || null,
        start_date: form.start_date || null,
        expiry_date: form.expiry_date || null,
        net_premium: form.net_premium ? parseFloat(form.net_premium) : null,
        gst_amount: form.gst_amount ? parseFloat(form.gst_amount) : null,
        total_premium: form.total_premium ? parseFloat(form.total_premium) : null,
        policyholder_name: form.policyholder_name || null,
        mobile_number: form.mobile_number || null,
        email: form.email || null,
        registration_number: form.registration_number || null,
        engine_number: form.engine_number || null,
        chassis_number: form.chassis_number || null,
        vehicle_make: form.vehicle_make || null,
        vehicle_model: form.vehicle_model || null,
        variant: form.variant || null,
        fuel_type: form.fuel_type || null,
        registration_city: form.registration_city || null,
        registration_state: form.registration_state || null,
        correction_note: form.correction_note || "Manual correction",
      };
      await api.patch(`/policies/${uuid}`, payload);
      toast("Policy extraction updated");
      queryClient.invalidateQueries({ queryKey: ["policy-detail", uuid] });
      queryClient.invalidateQueries({ queryKey: ["policy-timeline", uuid] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to update policy", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleVerify = async () => {
    try {
      await api.post(`/policies/${uuid}/verify`);
      toast("Policy approved and verified");
      queryClient.invalidateQueries({ queryKey: ["policy-detail", uuid] });
      queryClient.invalidateQueries({ queryKey: ["policy-timeline", uuid] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Verification failed", "error");
    }
  };

  const handleReject = async () => {
    const reason = window.prompt("Enter reason for rejecting this extraction:");
    if (!reason || !reason.trim()) return;
    try {
      await api.post(`/policies/${uuid}/reject`, { reason: reason.trim() });
      toast("Extraction rejected");
      queryClient.invalidateQueries({ queryKey: ["policy-detail", uuid] });
      queryClient.invalidateQueries({ queryKey: ["policy-timeline", uuid] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Rejection failed", "error");
    }
  };

  const handleReprocess = async () => {
    if (!policy.document_uuid) return;
    setReprocessing(true);
    try {
      await api.post(`/documents/${policy.document_uuid}/reprocess`);
      toast("Document queued for reprocessing");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["policy-detail", uuid] });
        queryClient.invalidateQueries({ queryKey: ["policy-timeline", uuid] });
      }, 1500);
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Reprocessing failed", "error");
    } finally {
      setReprocessing(false);
    }
  };

  const handleAttachPdf = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.post(`/policies/${uuid}/attach-pdf`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast("PDF attached without OCR");
      queryClient.invalidateQueries({ queryKey: ["policy-detail", uuid] });
      queryClient.invalidateQueries({ queryKey: ["policy-timeline", uuid] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to attach PDF", "error");
    }
  };

  const downloadPdf = async () => {
    if (!policy.document_uuid) return;
    try {
      const res = await api.get(`/documents/${policy.document_uuid}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = policy.original_filename || "policy.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast("Download failed", "error");
    }
  };

  const confMap = new Map(policy.field_confidences.map((f) => [f.field_name, f]));
  const fieldInputCls = (fieldName: string) => {
    const fc = confMap.get(fieldName);
    const uncertain = fc && (fc.confidence < 0.75 || fc.verification_status === "FLAGGED");
    return `w-full rounded-lg border px-3 py-1.5 text-sm disabled:bg-slate-50 ${
      uncertain ? "border-amber-400 bg-amber-50/40" : "border-slate-300"
    }`;
  };
  const inputCls = "w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm disabled:bg-slate-50";

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold text-slate-900">
              {policy.policy_number || policy.quote_number || policy.original_filename || "Manual Policy"}
            </h1>
            <StatusBadge status={policy.processing_status} />
            <span className="rounded bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
              {policy.creation_source}
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            {policy.insurer_name || "Unclassified Insurer"} • {policy.category_name || "Uncategorized"} •{" "}
            Confidence: {policy.overall_confidence ? `${(policy.overall_confidence * 100).toFixed(1)}%` : "Not Available"} •{" "}
            Engine: {policy.engine_used || "Not Available"}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {!policy.document_uuid && (
            <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg border border-blue-300 bg-blue-50 px-3.5 py-2 text-xs font-semibold text-blue-700 hover:bg-blue-100">
              <Upload className="h-4 w-4" /> Attach PDF (No OCR)
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && handleAttachPdf(e.target.files[0])}
              />
            </label>
          )}
          {policy.document_uuid && (
            <>
              <button
                type="button"
                onClick={downloadPdf}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-4 w-4" /> Download Original PDF
              </button>
              <button
                type="button"
                disabled={reprocessing}
                onClick={handleReprocess}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                <RefreshCw className={`h-4 w-4 ${reprocessing ? "animate-spin" : ""}`} /> Reprocess
              </button>
            </>
          )}
          {canVerify && !policy.is_verified && (
            <>
              <button
                type="button"
                onClick={handleVerify}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                <CheckCircle2 className="h-4 w-4" /> Approve Policy
              </button>
              <button
                type="button"
                onClick={handleReject}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-white px-3.5 py-2 text-xs font-semibold text-red-700 hover:bg-red-50"
              >
                <XCircle className="h-4 w-4" /> Reject
              </button>
            </>
          )}
        </div>
      </div>

      {policy.validation_warnings && policy.validation_warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800 space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <AlertTriangle className="h-4 w-4" /> Validation Warnings (Needs Review)
          </div>
          <ul className="list-disc pl-5">
            {policy.validation_warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-slate-200">
        {[
          { id: "details", label: "Details & Ownership" },
          { id: "evidence", label: "OCR Field Evidence" },
          ...(policy.document_uuid ? [{ id: "pdf", label: "Original PDF Preview" }] : []),
          { id: "timeline", label: "Activity Timeline" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveTab(t.id as any)}
            className={`px-4 py-2 text-xs font-semibold border-b-2 transition-colors ${
              activeTab === t.id
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === "details" && (
        <div className="space-y-6">
          {/* Document Activity & Ownership */}
          <div className="rounded-xl bg-white border border-slate-200 p-5">
            <h2 className="text-sm font-semibold text-slate-800 mb-4 flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-blue-600" /> Document Activity & Ownership
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
              <div className="rounded-lg bg-slate-50 p-3 space-y-1">
                <div className="font-semibold text-slate-700">Document Information</div>
                <div><span className="text-slate-500">Uploaded By:</span> {own?.uploaded_by_name || "Not Available"}</div>
                <div><span className="text-slate-500">Uploaded At:</span> {fmtDateTime(own?.uploaded_at)}</div>
                <div><span className="text-slate-500">PDF Attached:</span> {own?.has_document ? "Yes" : "No (Manual Entry)"}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 space-y-1">
                <div className="font-semibold text-slate-700">Processing Information</div>
                <div><span className="text-slate-500">Method:</span> {own?.processing_method || "Not Available"}</div>
                <div><span className="text-slate-500">OCR Processed By:</span> {own?.ocr_processed_by || "Not Available"}</div>
                <div><span className="text-slate-500">Processed At:</span> {fmtDateTime(own?.ocr_processed_at)}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 space-y-1">
                <div className="font-semibold text-slate-700">Verification Information</div>
                <div><span className="text-slate-500">Verified By:</span> {own?.verified_by_name || "Not Available"}</div>
                <div><span className="text-slate-500">Verified At:</span> {fmtDateTime(own?.verified_at)}</div>
                <div><span className="text-slate-500">Status:</span> {own?.processing_status || "Not Available"}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 space-y-1">
                <div className="font-semibold text-slate-700">Record Information</div>
                <div><span className="text-slate-500">Creation Source:</span> {own?.creation_source || policy.creation_source}</div>
                <div><span className="text-slate-500">Manually Created By:</span> {own?.manually_created_by_name || "Not Available"}</div>
                <div><span className="text-slate-500">Last Modified By:</span> {own?.last_modified_by_name || "Not Available"}</div>
                <div><span className="text-slate-500">Last Modified At:</span> {fmtDateTime(own?.last_modified_at)}</div>
              </div>
            </div>
          </div>

          <form onSubmit={handleSave} className="space-y-6">
            <div className="rounded-xl bg-white border border-slate-200 p-5">
              <h2 className="text-sm font-semibold text-slate-800 mb-4">Insurance Details</h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Field label="Document Type">
                  <select disabled={!canEdit} value={form.record_type || "QUOTATION"} onChange={(e) => setForm({ ...form, record_type: e.target.value })} className={inputCls}>
                    <option value="QUOTATION">QUOTATION</option>
                    <option value="ISSUED_POLICY">ISSUED_POLICY</option>
                    <option value="OTHER">OTHER</option>
                  </select>
                </Field>
                <Field label="Quote Number">
                  <input disabled={!canEdit} value={form.quote_number || ""} onChange={(e) => setForm({ ...form, quote_number: e.target.value })} className={fieldInputCls("quote_number")} />
                </Field>
                <Field label="Policy Number">
                  <input disabled={!canEdit} value={form.policy_number || ""} onChange={(e) => setForm({ ...form, policy_number: e.target.value })} className={fieldInputCls("policy_number")} />
                </Field>
                <Field label="Product Name">
                  <input disabled={!canEdit} value={form.product_name || ""} onChange={(e) => setForm({ ...form, product_name: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Start / Inception Date">
                  <input type="date" disabled={!canEdit} value={form.start_date || ""} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Expiry Date">
                  <input type="date" disabled={!canEdit} value={form.expiry_date || ""} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Net Premium (₹)">
                  <input disabled={!canEdit} value={form.net_premium || ""} onChange={(e) => setForm({ ...form, net_premium: e.target.value })} className={inputCls} />
                </Field>
                <Field label="GST (₹)">
                  <input disabled={!canEdit} value={form.gst_amount || ""} onChange={(e) => setForm({ ...form, gst_amount: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Total Premium (₹)">
                  <input disabled={!canEdit} value={form.total_premium || ""} onChange={(e) => setForm({ ...form, total_premium: e.target.value })} className={fieldInputCls("total_premium")} />
                </Field>
              </div>
            </div>

            <div className="rounded-xl bg-white border border-slate-200 p-5">
              <h2 className="text-sm font-semibold text-slate-800 mb-4">Policyholder Details</h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Field label="Full / Proposer Name">
                  <input disabled={!canEdit} value={form.policyholder_name || ""} onChange={(e) => setForm({ ...form, policyholder_name: e.target.value })} className={fieldInputCls("policyholder_name")} />
                </Field>
                <Field label="Mobile Number">
                  <input disabled={!canEdit} value={form.mobile_number || ""} onChange={(e) => setForm({ ...form, mobile_number: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Email">
                  <input disabled={!canEdit} value={form.email || ""} onChange={(e) => setForm({ ...form, email: e.target.value })} className={inputCls} />
                </Field>
              </div>
            </div>

            <div className="rounded-xl bg-white border border-slate-200 p-5">
              <h2 className="text-sm font-semibold text-slate-800 mb-4">Vehicle Details</h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <Field label="Registration Number">
                  <input disabled={!canEdit} value={form.registration_number || ""} onChange={(e) => setForm({ ...form, registration_number: e.target.value })} className={fieldInputCls("registration_number")} />
                </Field>
                <Field label="Engine Number">
                  <input disabled={!canEdit} value={form.engine_number || ""} onChange={(e) => setForm({ ...form, engine_number: e.target.value })} className={fieldInputCls("engine_number")} />
                </Field>
                <Field label="Chassis Number">
                  <input disabled={!canEdit} value={form.chassis_number || ""} onChange={(e) => setForm({ ...form, chassis_number: e.target.value })} className={fieldInputCls("chassis_number")} />
                </Field>
                <Field label="Make">
                  <input disabled={!canEdit} value={form.vehicle_make || ""} onChange={(e) => setForm({ ...form, vehicle_make: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Model">
                  <input disabled={!canEdit} value={form.vehicle_model || ""} onChange={(e) => setForm({ ...form, vehicle_model: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Variant">
                  <input disabled={!canEdit} value={form.variant || ""} onChange={(e) => setForm({ ...form, variant: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Fuel Type">
                  <input disabled={!canEdit} value={form.fuel_type || ""} onChange={(e) => setForm({ ...form, fuel_type: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Registration City">
                  <input disabled={!canEdit} value={form.registration_city || ""} onChange={(e) => setForm({ ...form, registration_city: e.target.value })} className={inputCls} />
                </Field>
                <Field label="Registration State">
                  <input disabled={!canEdit} value={form.registration_state || ""} onChange={(e) => setForm({ ...form, registration_state: e.target.value })} className={inputCls} />
                </Field>
              </div>
            </div>

            {canEdit && (
              <div className="rounded-xl bg-white border border-slate-200 p-5 flex flex-col sm:flex-row gap-3 items-end">
                <div className="flex-1 w-full">
                  <Field label="Correction Note">
                    <input value={form.correction_note || ""} onChange={(e) => setForm({ ...form, correction_note: e.target.value })} placeholder="Describe any manual OCR corrections..." className={inputCls} />
                  </Field>
                </div>
                <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
                  <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            )}
          </form>
        </div>
      )}

      {activeTab === "evidence" && (
        <div className="space-y-6">
          <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Field</th>
                  <th className="px-4 py-3">Extracted Value</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3">Page</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Source Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {policy.field_confidences.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                      No OCR field evidence available (manual entry or pending OCR).
                    </td>
                  </tr>
                )}
                {policy.field_confidences.map((fc) => (
                  <tr key={fc.field_name} className={fc.confidence < 0.75 ? "bg-amber-50/40" : ""}>
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-800">{fc.field_name}</td>
                    <td className="px-4 py-2.5 text-slate-900">{fc.field_value || "—"}</td>
                    <td className="px-4 py-2.5">{(fc.confidence * 100).toFixed(0)}%</td>
                    <td className="px-4 py-2.5">{fc.source_page || "—"}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-500">{fc.extraction_method || "—"}</td>
                    <td className="px-4 py-2.5">
                      <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${fc.is_corrected ? "bg-blue-100 text-blue-800" : fc.confidence < 0.75 ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800"}`}>
                        {fc.verification_status || (fc.is_corrected ? "CORRECTED" : "PENDING")}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-slate-500 max-w-xs truncate" title={fc.source_snippet || ""}>
                      {fc.source_snippet || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {extractionHist?.attempts?.length > 0 && (
            <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-800">Extraction Attempts History</h3>
              <div className="divide-y divide-slate-100 text-xs">
                {extractionHist.attempts.map((a: any) => (
                  <div key={a.version} className="py-2 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-slate-800">Attempt #{a.processing_attempt}</span> •{" "}
                      <span className="font-mono text-slate-600">{a.engine_used}</span> •{" "}
                      <span>{(a.overall_confidence * 100).toFixed(1)}%</span>
                      {a.is_current && (
                        <span className="ml-2 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">CURRENT</span>
                      )}
                    </div>
                    <div className="text-slate-500">{fmtDateTime(a.created_at)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "pdf" && policy.document_uuid && (
        <div className="rounded-xl bg-white border border-slate-200 p-4">
          {pdfBlobUrl ? (
            <iframe src={pdfBlobUrl} title="Original Policy PDF" className="w-full h-[75vh] rounded-lg border border-slate-200" />
          ) : (
            <div className="p-10 text-center text-sm text-slate-400 flex items-center justify-center gap-2">
              <FileText className="h-4 w-4" /> Loading PDF preview...
            </div>
          )}
        </div>
      )}

      {activeTab === "timeline" && (
        <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
            <Clock className="h-4 w-4 text-blue-600" /> Chronological Activity Timeline
          </h2>
          {!timelineData?.events?.length && (
            <div className="text-sm text-slate-400">No activity recorded yet.</div>
          )}
          <div className="space-y-3">
            {timelineData?.events.map((ev, idx) => (
              <div key={idx} className="flex items-start gap-3 border-l-2 border-blue-200 pl-3 py-1 text-xs">
                <ShieldCheck className="h-4 w-4 text-blue-600 shrink-0 mt-0.5" />
                <div className="flex-1">
                  <div className="font-semibold text-slate-800">{ev.action}</div>
                  <div className="text-slate-500">
                    Actor: <span className="font-medium text-slate-700">{ev.actor}</span> ({ev.actor_type}) • {fmtDateTime(ev.timestamp)}
                  </div>
                  {ev.details && (
                    <pre className="mt-1 rounded bg-slate-50 p-2 text-[11px] text-slate-600 overflow-x-auto">
                      {JSON.stringify(ev.details, null, 2)}
                    </pre>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-500 mb-1">{label}</label>
      {children}
    </div>
  );
}
