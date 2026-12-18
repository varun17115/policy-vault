import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, KeyRound, Pencil, Power, Shield, Trash2, UserPlus, X } from "lucide-react";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { formatDate } from "@/lib/utils";

interface EmployeeRow {
  uuid: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  upload_count: number;
  last_login_at: string | null;
  created_at: string;
}

export function EmployeesPage() {
  const { user: currentUser } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState("EMPLOYEE");

  const [editing, setEditing] = useState<EmployeeRow | null>(null);
  const [editName, setEditName] = useState("");
  const [editRole, setEditRole] = useState("EMPLOYEE");

  const [resetTarget, setResetTarget] = useState<EmployeeRow | null>(null);
  const [newPassword, setNewPassword] = useState("");

  const [activityTarget, setActivityTarget] = useState<EmployeeRow | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["employees"],
    queryFn: async () => (await api.get<{ items: EmployeeRow[] }>("/employees")).data,
  });

  const { data: activityData, isLoading: activityLoading } = useQuery({
    queryKey: ["employee-activity", activityTarget?.uuid],
    queryFn: async () => (await api.get(`/employees/${activityTarget!.uuid}/activity`)).data,
    enabled: Boolean(activityTarget),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/employees", { email, full_name: fullName, password, role_name: roleName });
      toast("Employee account created");
      setEmail("");
      setFullName("");
      setPassword("");
      setShowCreate(false);
      queryClient.invalidateQueries({ queryKey: ["employees"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to create employee", "error");
    }
  };

  const openEdit = (u: EmployeeRow) => {
    setEditing(u);
    setEditName(u.full_name);
    setEditRole(u.roles[0] || "EMPLOYEE");
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await api.patch(`/employees/${editing.uuid}`, {
        full_name: editName,
        role_name: editRole,
      });
      toast("Employee updated");
      setEditing(null);
      queryClient.invalidateQueries({ queryKey: ["employees"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to update employee", "error");
    }
  };

  const toggleActive = async (uuid: string, currentActive: boolean) => {
    try {
      await api.patch(`/employees/${uuid}`, { is_active: !currentActive });
      toast(`Employee ${!currentActive ? "activated" : "deactivated"}`);
      queryClient.invalidateQueries({ queryKey: ["employees"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Action failed", "error");
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    try {
      await api.post(`/employees/${resetTarget.uuid}/reset-password`, { new_password: newPassword });
      toast("Password reset successfully");
      setResetTarget(null);
      setNewPassword("");
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to reset password", "error");
    }
  };

  const handleDelete = async (u: EmployeeRow) => {
    if (!window.confirm(`Delete employee "${u.full_name}" (${u.email})?`)) return;
    try {
      await api.delete(`/employees/${u.uuid}`);
      toast("Employee deleted");
      queryClient.invalidateQueries({ queryKey: ["employees"] });
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to delete employee", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Employee Management</h1>
          <p className="text-sm text-slate-500">Create, edit, reset passwords, view activity, and manage access</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(!showCreate)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          <UserPlus className="h-4 w-4" /> New Employee
        </button>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="rounded-xl bg-white border border-slate-200 p-5 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Full Name</label>
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Email</label>
            <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Temporary Password</label>
            <input required type="password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
          <div className="flex gap-2">
            <select value={roleName} onChange={(e) => setRoleName(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
              <option value="EMPLOYEE">EMPLOYEE</option>
              <option value="ADMIN">ADMIN</option>
            </select>
            <button type="submit" className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700">
              Create
            </button>
          </div>
        </form>
      )}

      {editing && (
        <form onSubmit={handleUpdate} className="rounded-xl bg-blue-50/60 border border-blue-200 p-5 flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[180px]">
            <label className="block text-xs font-medium text-slate-600 mb-1">Edit Name ({editing.email})</label>
            <input required value={editName} onChange={(e) => setEditName(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Role</label>
            <select value={editRole} onChange={(e) => setEditRole(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm">
              <option value="EMPLOYEE">EMPLOYEE</option>
              <option value="ADMIN">ADMIN</option>
            </select>
          </div>
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700">
            Save Changes
          </button>
          <button type="button" onClick={() => setEditing(null)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
            Cancel
          </button>
        </form>
      )}

      {resetTarget && (
        <form onSubmit={handleResetPassword} className="rounded-xl bg-amber-50/70 border border-amber-200 p-5 flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[220px]">
            <label className="block text-xs font-medium text-slate-700 mb-1">New Password for {resetTarget.full_name} (min 8 chars)</label>
            <input required type="password" minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm" />
          </div>
          <button type="submit" className="rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700">
            Reset Password
          </button>
          <button type="button" onClick={() => setResetTarget(null)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
            Cancel
          </button>
        </form>
      )}

      <div className="rounded-xl bg-white border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Name & Email</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Uploads</th>
              <th className="px-4 py-3">Last Login</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading employees...
                </td>
              </tr>
            )}
            {data?.items?.map((u) => {
              const isSelf = u.uuid === currentUser?.uuid;
              return (
                <tr key={u.uuid} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{u.full_name}</div>
                    <div className="text-xs text-slate-500">{u.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                      <Shield className="h-3 w-3" /> {u.roles.join(", ")}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-700">{u.upload_count}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{formatDate(u.last_login_at)}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        u.is_active ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"
                      }`}
                    >
                      {u.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() => openEdit(u)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      title="Edit employee"
                    >
                      <Pencil className="h-3.5 w-3.5" /> Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setResetTarget(u);
                        setNewPassword("");
                      }}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      title="Reset password"
                    >
                      <KeyRound className="h-3.5 w-3.5" /> Reset
                    </button>
                    <button
                      type="button"
                      onClick={() => setActivityTarget(u)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      title="View activity"
                    >
                      <Activity className="h-3.5 w-3.5" /> Activity
                    </button>
                    {!isSelf && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleActive(u.uuid, u.is_active)}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Power className="h-3.5 w-3.5" /> {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(u)}
                          className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                          title="Delete employee"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {activityTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-2xl rounded-xl bg-white shadow-xl border border-slate-200 max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
              <div>
                <h2 className="text-sm font-bold text-slate-900">Activity History: {activityTarget.full_name}</h2>
                <p className="text-xs text-slate-500">{activityTarget.email}</p>
              </div>
              <button type="button" onClick={() => setActivityTarget(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-2 text-xs">
              {activityLoading && <div className="text-slate-400">Loading activity...</div>}
              {!activityLoading && activityData?.activities?.length === 0 && (
                <div className="text-slate-400">No recorded activity yet.</div>
              )}
              {activityData?.activities?.map((a: any) => (
                <div key={a.id} className="rounded-lg bg-slate-50 p-3 flex items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-semibold text-slate-800">{a.action}</span>{" "}
                    <span className="text-slate-500">({a.resource_type})</span>
                  </div>
                  <div className="text-slate-400">{new Date(a.created_at).toLocaleString("en-IN")}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
