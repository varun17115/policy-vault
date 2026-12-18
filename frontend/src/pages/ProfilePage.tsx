import React, { useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/components/ui/Toast";

export function ProfilePage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      toast("Password updated successfully");
    } catch (err: any) {
      toast(err?.response?.data?.detail || "Failed to update password", "error");
    }
  };

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">User Profile</h1>
        <p className="text-sm text-slate-500">Account details, roles, and security</p>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 p-5 space-y-2 text-sm">
        <div><strong>Name:</strong> {user?.full_name}</div>
        <div><strong>Email:</strong> {user?.email}</div>
        <div><strong>Roles:</strong> {user?.roles.join(", ")}</div>
        <div><strong>Permissions:</strong> {user?.permissions.join(", ")}</div>
      </div>

      <form onSubmit={handleChangePassword} className="rounded-xl bg-white border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-800">Change Password</h2>
        <div>
          <label className="block text-xs font-medium text-slate-500 mb-1">Current Password</label>
          <input
            type="password"
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-500 mb-1">New Password (min 8 chars)</label>
          <input
            type="password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <button
          type="submit"
          className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          Update Password
        </button>
      </form>
    </div>
  );
}
