import React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import { useToast } from "@/components/ui/Toast";

export function SettingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["system-settings"],
    queryFn: async () => (await api.get("/settings")).data,
  });

  const updateSetting = async (key: string, valStr: string) => {
    const parsed = Number(valStr);
    if (Number.isNaN(parsed)) return;
    try {
      await api.put("/settings", { setting_key: key, setting_value: { value: parsed } });
      toast(`Updated ${key}`);
      queryClient.invalidateQueries({ queryKey: ["system-settings"] });
    } catch {
      toast("Failed to update setting", "error");
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">System Settings</h1>
        <p className="text-sm text-slate-500">Configure upload limits, OCR confidence thresholds, and retention</p>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 divide-y divide-slate-100">
        {isLoading && <div className="p-6 text-sm text-slate-400">Loading settings...</div>}
        {data?.items?.map((s: any) => (
          <div key={s.key} className="p-4 flex items-center justify-between gap-4">
            <div>
              <div className="font-mono text-sm font-semibold text-slate-800">{s.key}</div>
              <div className="text-xs text-slate-400">Current value: {JSON.stringify(s.value)}</div>
            </div>
            <input
              type="number"
              step="any"
              defaultValue={s.value?.value}
              onBlur={(e) => updateSetting(s.key, e.target.value)}
              className="w-32 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
