import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, Save, Upload } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";

const MOTOR_CATEGORIES = new Set(["MOTOR", "CAR", "TWO_WHEELER", "COMMERCIAL_VEHICLE"]);

export function ManualPolicyPage() {
  const navigate = useNavigate();
  const { toast } = useToast();

  const { data: meta } = useQuery({
    queryKey: ["policy-meta"],
    queryFn: async () => (await api.get("/policies/meta")).data,
  });

  const [form, setForm] = useState({
    insurer_code: "ROYAL_SUNDARAM",
    category_code: "CAR",
    product_name: "",
    record_type: "ISSUED_POLICY",
    policy_number: "",
    quote_number: "",
    start_date: "",
    expiry_date: "",
    issue_date: "",
    net_premium: "",
    gst_amount: "",
    total_premium: "",
    policy_status: "ACTIVE",
    policyholder_name: "",
    mobile_number: "",
    email: "",
    address: "",
    dob: "",
    registration_number: "",
    engine_number: "",
    chassis_number: "",
    vehicle_make: "",
    vehicle_model: "",
    variant: "",
    fuel_type: "",
    manufacturing_year: "",
    registration_date: "",
    registration_city: "",
    registration_state: "",
    seating_capacity: "",
    cubic_capacity: "",
    idv: "",
    description: "",
    internal_remarks: "",
    notes: "",
  });

  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [duplicateUuid, setDuplicateUuid] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const isMotor = MOTOR_CATEGORIES.has(form.category_code);

  const submitForm = async (isDraft: boolean) => {
    setErrorMsg(null);
    setDuplicateUuid(null);

    if (!form.policyholder_name.trim()) {
      setErrorMsg("Policyholder full name is required.");
      return;
    }
    if (form.start_date && form.expiry_date && form.expiry_date < form.start_date) {
      setErrorMsg("Policy expiry date cannot be earlier than start date.");
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        insurer_code: form.insurer_code,
        category_code: form.category_code,
        product_name: form.product_name || null,
        record_type: form.record_type,
        policy_number: form.policy_number || null,
        quote_number: form.quote_number || null,
        start_date: form.start_date || null,
        expiry_date: form.expiry_date || null,
        issue_date: form.issue_date || null,
        net_premium: form.net_premium ? parseFloat(form.net_premium) : null,
        gst_amount: form.gst_amount ? parseFloat(form.gst_amount) : null,
        total_premium: form.total_premium ? parseFloat(form.total_premium) : null,
        policy_status: form.policy_status || "ACTIVE",
        policyholder_name: form.policyholder_name.trim(),
        mobile_number: form.mobile_number || null,
        email: form.email || null,
        address: form.address || null,
        dob: form.dob || null,
        registration_number: isMotor ? form.registration_number || null : null,
        engine_number: isMotor ? form.engine_number || null : null,
        chassis_number: isMotor ? form.chassis_number || null : null,
        vehicle_make: isMotor ? form.vehicle_make || null : null,
        vehicle_model: isMotor ? form.vehicle_model || null : null,
        variant: isMotor ? form.variant || null : null,
        fuel_type: isMotor ? form.fuel_type || null : null,
        manufacturing_year: isMotor && form.manufacturing_year ? parseInt(form.manufacturing_year, 10) : null,
        registration_date: isMotor ? form.registration_date || null : null,
        registration_city: isMotor ? form.registration_city || null : null,
        registration_state: isMotor ? form.registration_state || null : null,
        seating_capacity: isMotor && form.seating_capacity ? parseInt(form.seating_capacity, 10) : null,
        cubic_capacity: isMotor && form.cubic_capacity ? parseInt(form.cubic_capacity, 10) : null,
        idv: isMotor && form.idv ? parseFloat(form.idv) : null,
        description: form.description || null,
        internal_remarks: form.internal_remarks || null,
        notes: form.notes || null,
        is_draft: isDraft,
      };

      const fd = new FormData();
      fd.append("data", JSON.stringify(payload));
      if (pdfFile) {
        fd.append("file", pdfFile);
      }

      const res = await api.post("/policies/manual", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast(isDraft ? "Policy draft saved" : "Manual policy created");
      navigate(`/policies/${res.data.uuid}`);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 409 && detail?.existing_policy_uuid) {
        setErrorMsg(detail.message || "Duplicate policy found.");
        setDuplicateUuid(detail.existing_policy_uuid);
      } else {
        setErrorMsg(typeof detail === "string" ? detail : "Failed to save policy.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls = "w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm";

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Manual Add Policy</h1>
        <p className="text-sm text-slate-500">
          Create a policy record manually with or without an attached PDF document.
        </p>
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          {duplicateUuid && (
            <Link to={`/policies/${duplicateUuid}`} className="rounded bg-red-600 px-3 py-1 text-xs font-semibold text-white hover:bg-red-700">
              Review Existing Policy
            </Link>
          )}
        </div>
      )}

      {/* Section A: Insurance Details */}
      <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-800">Section A: Insurance Details</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field label="Insurance Company *">
            <select value={form.insurer_code} onChange={(e) => setForm({ ...form, insurer_code: e.target.value })} className={inputCls}>
              {meta?.insurers?.map((i: any) => (
                <option key={i.code} value={i.code}>{i.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Insurance Category *">
            <select value={form.category_code} onChange={(e) => setForm({ ...form, category_code: e.target.value })} className={inputCls}>
              {meta?.categories?.map((c: any) => (
                <option key={c.code} value={c.code}>{c.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Document Type">
            <select value={form.record_type} onChange={(e) => setForm({ ...form, record_type: e.target.value })} className={inputCls}>
              <option value="ISSUED_POLICY">Issued Policy</option>
              <option value="QUOTATION">Quotation</option>
              <option value="OTHER">Other</option>
            </select>
          </Field>
          <Field label="Insurance Product">
            <input value={form.product_name} onChange={(e) => setForm({ ...form, product_name: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Policy Number">
            <input value={form.policy_number} onChange={(e) => setForm({ ...form, policy_number: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Quote Number">
            <input value={form.quote_number} onChange={(e) => setForm({ ...form, quote_number: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Policy Start Date">
            <input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Policy Expiry Date">
            <input type="date" value={form.expiry_date} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Issue Date">
            <input type="date" value={form.issue_date} onChange={(e) => setForm({ ...form, issue_date: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Premium Amount (₹)">
            <input type="number" step="0.01" value={form.net_premium} onChange={(e) => setForm({ ...form, net_premium: e.target.value })} className={inputCls} />
          </Field>
          <Field label="GST (₹)">
            <input type="number" step="0.01" value={form.gst_amount} onChange={(e) => setForm({ ...form, gst_amount: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Total Premium (₹)">
            <input type="number" step="0.01" value={form.total_premium} onChange={(e) => setForm({ ...form, total_premium: e.target.value })} className={inputCls} />
          </Field>
        </div>
      </div>

      {/* Section B: Policyholder Details */}
      <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-800">Section B: Policyholder Details</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field label="Full Name *">
            <input required value={form.policyholder_name} onChange={(e) => setForm({ ...form, policyholder_name: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Mobile Number">
            <input value={form.mobile_number} onChange={(e) => setForm({ ...form, mobile_number: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Email">
            <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Date of Birth">
            <input type="date" value={form.dob} onChange={(e) => setForm({ ...form, dob: e.target.value })} className={inputCls} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Address">
              <input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} className={inputCls} />
            </Field>
          </div>
        </div>
      </div>

      {/* Section C: Conditional Vehicle Details */}
      {isMotor && (
        <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-800">Section C: Vehicle Details</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Field label="Registration Number">
              <input value={form.registration_number} onChange={(e) => setForm({ ...form, registration_number: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Engine Number">
              <input value={form.engine_number} onChange={(e) => setForm({ ...form, engine_number: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Chassis Number">
              <input value={form.chassis_number} onChange={(e) => setForm({ ...form, chassis_number: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Make">
              <input value={form.vehicle_make} onChange={(e) => setForm({ ...form, vehicle_make: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Model">
              <input value={form.vehicle_model} onChange={(e) => setForm({ ...form, vehicle_model: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Variant">
              <input value={form.variant} onChange={(e) => setForm({ ...form, variant: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Fuel Type">
              <input value={form.fuel_type} onChange={(e) => setForm({ ...form, fuel_type: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Manufacturing Year">
              <input type="number" value={form.manufacturing_year} onChange={(e) => setForm({ ...form, manufacturing_year: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Registration Date">
              <input type="date" value={form.registration_date} onChange={(e) => setForm({ ...form, registration_date: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Registration City">
              <input value={form.registration_city} onChange={(e) => setForm({ ...form, registration_city: e.target.value })} className={inputCls} />
            </Field>
            <Field label="Registration State">
              <input value={form.registration_state} onChange={(e) => setForm({ ...form, registration_state: e.target.value })} className={inputCls} />
            </Field>
            <Field label="IDV (₹)">
              <input type="number" step="0.01" value={form.idv} onChange={(e) => setForm({ ...form, idv: e.target.value })} className={inputCls} />
            </Field>
          </div>
        </div>
      )}

      {/* Section D: Additional Information & Supporting PDF */}
      <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-800">Section D: Additional Information & Supporting PDF</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Description">
            <input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls} />
          </Field>
          <Field label="Internal Remarks">
            <input value={form.internal_remarks} onChange={(e) => setForm({ ...form, internal_remarks: e.target.value })} className={inputCls} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Notes">
              <textarea rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={inputCls} />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-600 mb-1.5">
              Attach Handwritten / Original Policy PDF (Optional — Stored Privately Without OCR)
            </label>
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const dropped = e.dataTransfer.files?.[0];
                if (dropped && dropped.name.toLowerCase().endsWith(".pdf")) {
                  setPdfFile(dropped);
                } else if (dropped) {
                  toast("Only .pdf files are supported", "error");
                }
              }}
              className="rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-5 text-center"
            >
              <Upload className="mx-auto h-6 w-6 text-blue-600 mb-1.5" />
              <p className="text-xs text-slate-700 font-medium">
                {pdfFile ? `Selected: ${pdfFile.name} (${(pdfFile.size / 1024).toFixed(1)} KB)` : "Drag & drop handwritten or scanned PDF here"}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Saved directly to private storage and linked to this policy without running OCR.
              </p>
              <div className="mt-3 flex items-center justify-center gap-2">
                <label className="cursor-pointer rounded-lg bg-white border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100">
                  {pdfFile ? "Change PDF" : "Choose PDF File"}
                  <input type="file" accept=".pdf,application/pdf" className="hidden" onChange={(e) => setPdfFile(e.target.files?.[0] || null)} />
                </label>
                {pdfFile && (
                  <button
                    type="button"
                    onClick={() => setPdfFile(null)}
                    className="rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap justify-end gap-3">
        <button type="button" onClick={() => navigate("/policies")} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50">
          Cancel
        </button>
        <button type="button" disabled={submitting} onClick={() => submitForm(true)} className="rounded-lg border border-blue-600 bg-white px-4 py-2 text-xs font-semibold text-blue-600 hover:bg-blue-50 disabled:opacity-60">
          Save as Draft
        </button>
        <button type="button" disabled={submitting} onClick={() => submitForm(false)} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
          <Save className="h-4 w-4" /> {submitting ? "Saving..." : "Save Policy"}
        </button>
      </div>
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
