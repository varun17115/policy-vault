import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, refreshSession, setAccessToken } from "@/api/client";
import type { TokenResponse, UserSummary } from "@/types";

interface AuthContextValue {
  user: UserSummary | null;
  loading: boolean;
  login: (email: string, password: string, mfaCode?: string) => Promise<void>;
  logout: () => Promise<void>;
  isAdmin: boolean;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const token = await refreshSession();
      if (token && mounted) {
        try {
          const res = await api.get<UserSummary>("/auth/me");
          if (mounted) setUser(res.data);
        } catch {
          if (mounted) setUser(null);
        }
      }
      if (mounted) setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string, mfaCode?: string) => {
    const res = await api.post<TokenResponse>("/auth/login", {
      email,
      password,
      mfa_code: mfaCode || undefined,
    });
    setAccessToken(res.data.access_token);
    setUser(res.data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  const isAdmin = Boolean(user?.roles.includes("ADMIN"));
  const hasPermission = useCallback(
    (perm: string) => {
      if (!user) return false;
      if (user.roles.includes("ADMIN")) return true;
      return user.permissions.includes(perm);
    },
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, isAdmin, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
