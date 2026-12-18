import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LoginPage } from "@/pages/LoginPage";
import { AuthProvider } from "@/hooks/useAuth";
import { ToastProvider } from "@/components/ui/Toast";

vi.mock("@/api/client", () => ({
  api: {
    get: vi.fn().mockRejectedValue(new Error("unauth")),
    post: vi.fn(),
  },
  refreshSession: vi.fn().mockResolvedValue(null),
  setAccessToken: vi.fn(),
}));

describe("LoginPage", () => {
  it("renders email, password inputs and sign in button", () => {
    render(
      <MemoryRouter>
        <ToastProvider>
          <AuthProvider>
            <LoginPage />
          </AuthProvider>
        </ToastProvider>
      </MemoryRouter>
    );

    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });
});
