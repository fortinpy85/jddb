import { test, expect } from "@playwright/test";

test.describe("Smoke Tests", () => {
  test("application loads successfully", async ({ page }) => {
    await page.goto("/");

    // Basic application structure should be present (use first h1 to avoid strict mode)
    await expect(page.locator("h1").first()).toContainText(
      /Job Description Database|JDDB|Dashboard/,
    );
    await expect(page.getByRole("tab", { name: "Dashboard" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Jobs" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Upload" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Search" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Compare" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "Statistics" })).toBeVisible();
  });

  test("all tabs are accessible", async ({ page }) => {
    await page.goto("/");

    // Navigate to each tab and verify they load
    const tabs = ["Jobs", "Upload", "Search", "Compare", "Statistics"];

    for (const tab of tabs) {
      await page.getByRole("tab", { name: tab }).click();
      // Wait for tab to be selected (UI update) rather than network idle
      // React SPAs with lazy loading may not reach networkidle quickly
      await page.waitForTimeout(500); // Allow React Suspense to load
      await expect(page.getByRole("tab", { selected: true })).toContainText(
        tab,
      );
    }
  });

  test("no console errors on page load", async ({ page }) => {
    const consoleErrors: string[] = [];

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });

    await page.goto("/");
    // Wait for initial page load, not full network idle (React SPA with lazy loading)
    await page.waitForTimeout(2000);

    // Allow some common non-critical errors but fail on critical ones
    const criticalErrors = consoleErrors.filter(
      (error) =>
        !error.includes("favicon") &&
        !error.includes("404") &&
        !error.includes("network") &&
        !error.includes("Heading order") &&
        !error.includes("landmarks") &&
        !error.includes("CORS policy") &&
        !error.includes("Failed to load resource") &&
        !error.includes("ARIA role") &&
        !error.includes("banner landmark"),
    );

    expect(criticalErrors).toHaveLength(0);
  });

  test("page is responsive", async ({ page }) => {
    await page.goto("/");

    // Test mobile viewport - hamburger menu should be visible
    await page.setViewportSize({ width: 375, height: 667 });
    const hamburgerButton = page.getByRole("button", {
      name: /open navigation menu/i,
    });
    await expect(hamburgerButton).toBeVisible();

    // Open mobile menu and verify navigation is accessible
    await hamburgerButton.click();
    await expect(
      page.getByRole("heading", { name: /JDDB Navigation/i })
    ).toBeVisible();

    // Close mobile menu
    await page.keyboard.press("Escape");

    // Test tablet viewport - application loads correctly
    await page.setViewportSize({ width: 768, height: 1024 });
    await expect(page.locator("body")).toBeVisible();

    // Test desktop viewport - desktop navigation should be visible
    await page.setViewportSize({ width: 1920, height: 1080 });
    await expect(
      page.locator("#main-navigation").getByRole("tab").first()
    ).toBeVisible();
  });
});
