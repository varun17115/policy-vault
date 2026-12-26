import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { FileText, CheckCircle2, FileSpreadsheet, AlertTriangle, XCircle, Users, Calendar, Bell } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { DashboardStats } from "@/types";

const COLORS = ["#2563eb", "#0d9488", "#f59e0b", "#6366f1", "#ec4899", "#64748b"];

const PRESETS = [
  { id: "today", label: "Today" },
  { id: "7d", label: "Last 7 Days" },
  { id: "this_month", label: "This Month" },
  { id: "30d", label: "Last 30 Days" },
  { id: "this_year", label: "This Year" },
];

export function DashboardPage() {
  const [preset, setPreset] = useState("30d");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["dashboard-stats", preset],
    queryFn: async () => {
      const res = await api.get<DashboardStats>("/dashboard/stats", {
        params: { range_preset: preset },
      });
      return res.data;
    },
  });

  const { data: remindersData } = useQuery({
    queryKey: ["dashboard-reminders"],
    queryFn: async () => (await api.get("/reminders", { params: { page_size: 5 } })).data,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-56 bg-slate-200 rounded animate-pulse" />
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {Array.from({ length: 10 }).map((_, idx) => (
            <div key={idx} className="h-24 rounded-xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        Failed to load dashboard statistics. Please try refreshing.
      </div>
    );
  }

  const { cards, charts } = data;

  const statCards = [
    { label: "Total Documents", value: cards.total_documents, icon: FileText, color: "text-blue-600" },
    { label: "Verified Policies", value: cards.total_verified_policies, icon: CheckCircle2, color: "text-emerald-600" },
    { label: "Total Quotations", value: cards.total_quotations, icon: FileSpreadsheet, color: "text-indigo-600" },
    { label: "Uploaded Today", value: cards.uploaded_today, icon: Calendar, color: "text-sky-600" },
    { label: "This Week", value: cards.uploaded_this_week, icon: Calendar, color: "text-cyan-600" },
    { label: "This Month", value: cards.uploaded_this_month, icon: Calendar, color: "text-teal-600" },
    { label: "This Year", value: cards.uploaded_this_year, icon: Calendar, color: "text-violet-600" },
    { label: "Awaiting Review", value: cards.awaiting_review, icon: AlertTriangle, color: "text-amber-600" },
    { label: "Failed OCR", value: cards.failed_ocr, icon: XCircle, color: "text-red-600" },
    ...(cards.total_employees !== null
      ? [{ label: "Active Employees", value: cards.total_employees, icon: Users, color: "text-slate-700" }]
      : []),
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="text-sm text-slate-500">Live insurance document & OCR intelligence overview</p>
        </div>
        <div className="flex flex-wrap gap-1.5 bg-white p-1 rounded-lg border border-slate-200">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPreset(p.id)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                preset === p.id ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="rounded-xl bg-white p-4 border border-slate-200 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">{c.label}</span>
                <Icon className={`h-4 w-4 ${c.color}`} />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">{c.value}</div>
            </div>
          );
        })}
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Daily Document Uploads">
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={charts.daily_uploads_30d}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Line type="monotone" dataKey="count" stroke="#2563eb" strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Monthly Document Uploads">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.monthly_uploads}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#0d9488" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Insurance Company Distribution">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie data={charts.insurer_distribution} dataKey="count" nameKey="name" outerRadius={80} label>
                {charts.insurer_distribution.map((_, idx) => (
                  <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Insurance Category Distribution">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.category_distribution} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
              <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#6366f1" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Document Processing Status">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.status_distribution}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="status" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#f59e0b" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Upcoming Policy Expiries">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.upcoming_expiries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="window" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#ec4899" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Reminders Widget */}
      <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
            <Bell className="h-4 w-4 text-blue-600" /> Reminders & Follow-ups
            <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
              {remindersData?.pending_count ?? 0} Pending • {remindersData?.overdue_count ?? 0} Overdue
            </span>
          </h2>
          <Link to="/reminders" className="text-xs font-semibold text-blue-600 hover:underline">
            View All Reminders
          </Link>
        </div>
        <div className="divide-y divide-slate-100 text-xs">
          {(!remindersData?.items || remindersData.items.length === 0) && (
            <div className="py-3 text-slate-400">No upcoming reminders.</div>
          )}
          {remindersData?.items?.map((r: any) => (
            <div key={r.uuid} className="py-2 flex items-center justify-between gap-2">
              <div className="font-medium text-slate-800">{r.title}</div>
              <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${r.status === "OVERDUE" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>
                {r.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function ChartCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-800 mb-4">{title}</h2>
      {children}
    </div>
  );
}
