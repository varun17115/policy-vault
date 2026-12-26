import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCircle2, Plus, RefreshCw, Trash2, XCircle } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";

export function RemindersPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  const [title, setTitle] = useState("");
  const [reminderType, setReminderType] = useState("CUSTOM");
  const [dueAt, setDueAt] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [description, setDescription] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["reminders", statusFilter, typeFilter],
    queryFn: async () =>
      (
        await api.get("/reminders", {
          params: {
            status: statusFilter || undefined,
            reminder_type: typeFilter || undefined,
          },
        })
      ).data,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/reminders", {
        title,
        reminder_type: reminderType,
        due_at: new Date(dueAt).toISOString(),
        priority,
        description: description || null,
      });
      toast("Reminder created");
      setTitle("");
      setDescription("");
      setShowAdd(false);
      queryClient.invalidateQueries({ queryKey: ["reminders"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to create reminder", "error");
    }
  };

  const updateStatus = async (uuid: string, newStatus: string) => {
    try {
      await api.patch(`/reminders/${uuid}`, { status: newStatus });
      toast(`Reminder marked ${newStatus}`);
      queryClient.invalidateQueries({ queryKey: ["reminders"] });
    } catch {
      toast("Update failed", "error");
    }
  };

  const handleDelete = async (uuid: string) => {
    if (!window.confirm("Delete this reminder?")) return;
    try {
      await api.delete(`/reminders/${uuid}`);
      toast("Reminder deleted");
      queryClient.invalidateQueries({ queryKey: ["reminders"] });
    } catch {
      toast("Delete failed", "error");
    }
  };

  const generateExpiry = async () => {
    try {
      const res = await api.post("/reminders/generate-expiry");
      toast(`Generated ${res.data.created_count} expiry reminder(s) (30/15/7 days)`);
      queryClient.invalidateQueries({ queryKey: ["reminders"] });
    } catch {
      toast("Failed to generate expiry reminders", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Reminder Management</h1>
          <p className="text-sm text-slate-500">
            Pending: {data?.pending_count ?? 0} • Overdue: {data?.overdue_count ?? 0}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={generateExpiry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" /> Generate 30/15/7d Expiry Reminders
          </button>
          <button
            type="button"
            onClick={() => setShowAdd(!showAdd)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> New Reminder
          </button>
        </div>
      </div>

      {showAdd && (
        <form onSubmit={handleCreate} className="rounded-xl bg-white border border-slate-200 p-5 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-500 mb-1">Title *</label>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Type</label>
            <select value={reminderType} onChange={(e) => setReminderType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
              <option value="CUSTOM">Custom</option>
              <option value="POLICY_EXPIRY">Policy Expiry</option>
              <option value="RENEWAL_FOLLOW_UP">Renewal Follow-up</option>
              <option value="PENDING_DOC_COLLECTION">Pending Doc Collection</option>
              <option value="POLICY_VERIFICATION">Policy Verification</option>
              <option value="CUSTOMER_FOLLOW_UP">Customer Follow-up</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Priority</label>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="URGENT">URGENT</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Due Date & Time *</label>
            <input required type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-500 mb-1">Description</label>
            <input value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">Save Reminder</button>
        </form>
      )}

      <div className="flex flex-wrap gap-3 bg-white p-4 rounded-xl border border-slate-200">
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
          <option value="">All Statuses</option>
          <option value="PENDING">PENDING</option>
          <option value="OVERDUE">OVERDUE</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>
        <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
          <option value="">All Types</option>
          <option value="POLICY_EXPIRY">Policy Expiry</option>
          <option value="RENEWAL_FOLLOW_UP">Renewal Follow-up</option>
          <option value="PENDING_DOC_COLLECTION">Pending Doc Collection</option>
          <option value="POLICY_VERIFICATION">Policy Verification</option>
          <option value="CUSTOMER_FOLLOW_UP">Customer Follow-up</option>
          <option value="CUSTOM">Custom</option>
        </select>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 divide-y divide-slate-100">
        {isLoading && <div className="p-8 text-center text-sm text-slate-400">Loading reminders...</div>}
        {!isLoading && data?.items?.length === 0 && <div className="p-8 text-center text-sm text-slate-400">No reminders found.</div>}
        {data?.items?.map((r: any) => (
          <div key={r.uuid} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Bell className="h-4 w-4 text-blue-600" />
                <span className="font-semibold text-sm text-slate-900">{r.title}</span>
                <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                  r.status === "OVERDUE" ? "bg-red-100 text-red-800" :
                  r.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800" :
                  "bg-amber-100 text-amber-800"
                }`}>{r.status}</span>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-700">{r.priority}</span>
              </div>
              <div className="text-xs text-slate-500">
                Due: {new Date(r.due_at).toLocaleString("en-IN")} • Assigned: {r.assigned_to_name || "Unassigned"} • Type: {r.reminder_type}
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              {r.status !== "COMPLETED" && (
                <button type="button" onClick={() => updateStatus(r.uuid, "COMPLETED")} className="inline-flex items-center gap-1 rounded border border-emerald-200 px-2.5 py-1 text-xs text-emerald-700 hover:bg-emerald-50">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Complete
                </button>
              )}
              {r.status === "PENDING" && (
                <button type="button" onClick={() => updateStatus(r.uuid, "CANCELLED")} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50">
                  <XCircle className="h-3.5 w-3.5" /> Cancel
                </button>
              )}
              <button type="button" onClick={() => handleDelete(r.uuid)} className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
