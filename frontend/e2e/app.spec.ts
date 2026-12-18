import { test, expect } from "@playwright/test";

test("login and view dashboard", async ({ page }) => {
  await page.goto("http://localhost:5173/login");
  await page.getByLabel(/email address/i).fill("admin@policyportal.com");
  await page.getByLabel(/password/i).fill("Admin@123456");
  await page.getByRole("button", { name: /sign in/i }).click();

  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
});
