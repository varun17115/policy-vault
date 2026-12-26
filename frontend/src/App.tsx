import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { ToastProvider } from "@/components/ui/Toast";
import { AppLayout } from "@/components/layout/AppLayout";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { UploadPage } from "@/pages/UploadPage";
import { UploadHistoryPage } from "@/pages/UploadHistoryPage";
import { PoliciesPage } from "@/pages/PoliciesPage";
import { PolicyDetailPage } from "@/pages/PolicyDetailPage";
import { ManualPolicyPage } from "@/pages/ManualPolicyPage";
import { InsurersPage } from "@/pages/InsurersPage";
import { ExcelImportPage } from "@/pages/ExcelImportPage";
import { DocumentLibraryPage } from "@/pages/DocumentLibraryPage";
import { RemindersPage } from "@/pages/RemindersPage";
import { VaultPage } from "@/pages/VaultPage";
import { EmployeesPage } from "@/pages/EmployeesPage";
import { AuditLogsPage } from "@/pages/AuditLogsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { ProfilePage } from "@/pages/ProfilePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading session...</div>;
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function AdminRoute({ children }: { children: React.ReactNode }) {
  const { isAdmin } = useAuth();
  if (!isAdmin) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route path="/" element={<DashboardPage />} />
                <Route path="/upload" element={<UploadPage />} />
                <Route path="/policies" element={<PoliciesPage />} />
                <Route path="/search" element={<Navigate to="/policies" replace />} />
                <Route path="/library" element={<DocumentLibraryPage />} />
                <Route path="/excel-import" element={<ExcelImportPage />} />
                <Route path="/reminders" element={<RemindersPage />} />
                <Route path="/vault" element={<VaultPage />} />
                <Route path="/needs-review" element={<PoliciesPage needsReviewOnly />} />
                <Route path="/upload-history" element={<UploadHistoryPage />} />
                <Route path="/policies/manual" element={<ManualPolicyPage />} />
                <Route path="/policies/:uuid" element={<PolicyDetailPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route
                  path="/insurers"
                  element={
                    <AdminRoute>
                      <InsurersPage />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/employees"
                  element={
                    <AdminRoute>
                      <EmployeesPage />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/audit-logs"
                  element={
                    <AdminRoute>
                      <AuditLogsPage />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/settings"
                  element={
                    <AdminRoute>
                      <SettingsPage />
                    </AdminRoute>
                  }
                />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}

export default App;
