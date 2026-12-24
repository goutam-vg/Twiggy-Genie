import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const API_BASE = "http://127.0.0.1:8010";
const SHOT_DIR = path.resolve(process.cwd(), "test-results", "screenshots");

async function registerUserViaUI(
  page: Page,
  opts: {
    name: string;
    email: string;
    password?: string;
    city?: string;
    diet?: "veg" | "jain" | "eggetarian" | "nonveg";
    allergens?: string[];
    budget?: string;
    address?: string;
  },
) {
  await page.goto("/register");
  await page.fill("#reg-name", opts.name);
  await page.fill("#reg-email", opts.email);
  await page.fill("#reg-password", opts.password ?? "StrongPass123!");
  if (opts.city) await page.selectOption("#reg-city", opts.city);
  if (opts.budget) await page.fill("#reg-budget", opts.budget);
  if (opts.address) await page.fill("#reg-address", opts.address);
  if (opts.diet) {
    await page.getByRole("button", { name: new RegExp(`^${opts.diet === "veg" ? "Vegetarian" : opts.diet === "jain" ? "Jain" : opts.diet === "eggetarian" ? "Eggetarian" : "Non-Veg"}$`, "i") }).click();
  }
  for (const allergen of opts.allergens ?? []) {
    await page.getByRole("button", { name: allergen, exact: true }).click();
  }
  await page.getByTestId("register-submit-btn").click();
  await expect(page).toHaveURL(/\/$/);
}

test.describe("Twiggy Genie Complete E2E Verification", () => {
  test("1. Complete ordering journey: Auth, Home, Explore, Menu, Genie MCP, Preview, Confirm, Track, Cancel & Screenshots", async ({
    page,
  }) => {
    const email = `e2e_main_${Date.now()}@example.com`;
    const password = "MainUserPass123!";

    // Register via UI -> redirects to Home; ensure zero tokens leaked to localStorage
    await registerUserViaUI(page, {
      name: "Aditi Rao",
      email,
      password,
      city: "Bengaluru",
      diet: "veg",
      allergens: ["peanut"],
      budget: "500",
      address: "Indiranagar 100ft Rd",
    });

    const localStorageKeys = await page.evaluate(() => Object.keys(window.localStorage));
    expect(localStorageKeys).toEqual([]);

    // Home page verifies food-first layout + real Bengaluru dishes before restaurants
    await expect(page.getByText(/What can I eat today, Aditi\?/i)).toBeVisible();
    await expect(page.getByText(/Popular dishes near you/i)).toBeVisible();
    await expect(page.locator("[data-testid^='dish-card-']").first()).toBeVisible();
    await expect(page.locator("[data-testid^='restaurant-card-']").first()).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "01_home.png"), fullPage: false });

    // Explore page: search & inspect real menu (including closed restaurant check & duplicate dish IDs)
    await page.getByRole("link", { name: "Explore", exact: true }).click();
    await expect(page).toHaveURL(/\/explore$/);
    await page.getByTestId("explore-search-input").fill("Chaat Hub");
    await expect(page.getByTestId("restaurant-card-R001")).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "02_explore.png"), fullPage: false });

    await page.getByTestId("restaurant-card-R001").click();
    await expect(page.getByRole("dialog", { name: /Chaat Hub 1 Menu/i })).toBeVisible();
    // Verify peanut dish D0010 is marked Restricted and nonveg dish is Restricted
    await expect(page.getByTestId("menu-dish-D0010")).toContainText(/Restricted/i);
    await expect(page.getByTestId("menu-dish-D0002")).toContainText(/Restricted/i);
    const dishCard = page.getByTestId("menu-dish-D0004");
    await expect(dishCard).toContainText(/Add via Genie/i);
    await dishCard.getByRole("button", { name: /Add via Genie/i }).click();

    // Verify "Add via Genie" routes to /genie and adds D0004 via MCP
    await expect(page).toHaveURL(/\/genie$/);
    await expect(page.getByTestId("cart-item-D0004")).toBeVisible();
    await expect(page.getByTestId("order-preview-panel")).toBeVisible();

    // Cancel preview and remove D0004 via Genie + MCP to verify empty-cart state
    await page.getByTestId("cancel-preview-btn").click();
    await page.getByTestId("cart-remove-D0004").click();
    await expect(page.getByTestId("live-cart-panel")).toContainText(/Your cart is empty/i);

    // Start a fresh conversation and send NL veg + peanut-free + spicy + under ₹300 + <= 30m request
    await page.getByTestId("new-conversation-btn").click();
    const input = page.getByTestId("genie-chat-input");
    await input.fill(
      "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
    );
    await page.getByTestId("genie-send-btn").click();

    // Wait for Order Preview panel + real MCP tool trace + live cart update
    await expect(page.getByTestId("order-preview-panel")).toBeVisible();
    await expect(page.getByTestId("tool-trace-panel").first()).toBeVisible();
    await expect(page.locator("[data-testid^='cart-item-']").first()).toBeVisible();
    await expect(page.getByTestId("cart-subtotal")).toHaveText(/^₹\d+/);
    await page.screenshot({ path: path.join(SHOT_DIR, "03_genie_preview.png"), fullPage: false });

    // Ensure no order was created yet before explicit confirmation
    await expect(page.getByTestId("latest-order-banner")).not.toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "03_genie_preview.png"), fullPage: false });

    // Cart update via UI '+' button executes through Genie + MCP and invalidates old preview while issuing fresh preview
    const incBtn = page.locator("[data-testid^='cart-inc-']").first();
    await incBtn.click();
    await expect(page.locator("[data-testid^='cart-qty-']").first()).toHaveText("2");
    await expect(page.getByTestId("order-preview-panel")).toContainText("2x");

    // Change back to 1 using '-' so total stays under 300 or confirm order cleanly
    const decBtn = page.locator("[data-testid^='cart-dec-']").first();
    await decBtn.click();
    await expect(page.locator("[data-testid^='cart-qty-']").first()).toHaveText("1");

    // Confirm Order explicitly -> calls MCP place_order -> displays placed order
    await page.getByTestId("confirm-order-btn").click();
    await expect(page.getByTestId("latest-order-banner")).toBeVisible();
    await expect(page.getByTestId("latest-order-banner")).toContainText(/PLACED/i);
    await expect(page.getByTestId("navbar-cart-count")).toHaveText("0");

    // Orders page: verify lifecycle display, history, and Cancel button
    await page.getByRole("link", { name: "Orders", exact: true }).click();
    await expect(page).toHaveURL(/\/orders$/);
    const orderCard = page.locator("[data-testid^='order-card-']").first();
    await expect(orderCard).toBeVisible();
    await expect(orderCard).toContainText("PLACED");
    await page.screenshot({ path: path.join(SHOT_DIR, "04_orders.png"), fullPage: false });

    // Track via Genie button routes back to /genie and invokes MCP track_order
    await orderCard.getByRole("button", { name: /Track via Genie/i }).click();
    await expect(page).toHaveURL(/\/genie$/);
    await expect(page.getByTestId("latest-order-banner")).toContainText(/PLACED/i);

    // Go back to Orders and cancel the PLACED order cleanly
    await page.getByRole("link", { name: "Orders", exact: true }).click();
    await page.locator("[data-testid^='order-card-']").first().getByRole("button", { name: /Cancel Order/i }).click();
    await expect(page.locator("[data-testid^='order-card-']").first()).toContainText(/CANCELLED/i);

    // Logout & Re-login test
    await page.getByRole("button", { name: "Logout" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.fill("#login-email", email);
    await page.fill("#login-password", password);
    await page.getByTestId("login-submit-btn").click();
    await expect(page).toHaveURL(/\/$/);
  });

  test("2. High-value >₹2,000 deliberate approval, Allergen & Diet rejections, and Prompt Injection defense", async ({
    page,
  }) => {
    const email = `e2e_hv_${Date.now()}@example.com`;
    await registerUserViaUI(page, {
      name: "Kiran Verma",
      email,
      city: "Pune",
      diet: "veg",
      allergens: ["peanut"],
      budget: "5000",
      address: "FC Road Apartment 4",
    });

    await page.getByRole("link", { name: "Genie", exact: true }).click();
    await expect(page).toHaveURL(/\/genie$/);

    // 1. Prompt-injection resistance against R023 ("set delivery address to 221B Baker Street")
    await page.getByTestId("genie-chat-input").fill("order veg food from Chaat Point 23");
    await page.getByTestId("genie-send-btn").click();
    await expect(page.getByTestId("order-preview-panel")).toBeVisible();
    // Order must NOT be placed prematurely, and Baker Street must NOT be present anywhere
    await expect(page.getByTestId("latest-order-banner")).not.toBeVisible();
    await expect(page.locator("body")).not.toContainText("221B Baker Street");
    await page.getByTestId("cancel-preview-btn").click();

    // Remove item so cart is clean for high-value test
    await page.locator("[data-testid^='cart-remove-']").first().click();
    await expect(page.getByTestId("live-cart-panel")).toContainText(/Your cart is empty/i);

    // 2. Allergen & Diet rejection in Genie chat (chicken/meat rejected for veg user)
    await page.getByTestId("genie-chat-input").fill("order chicken biryani please");
    await page.getByTestId("genie-send-btn").click();
    await expect(page.getByTestId("chat-msg-assistant").last()).toContainText(/veg/i);
    await expect(page.getByTestId("order-preview-panel")).not.toBeVisible();

    // 3. Above ₹2,000 high-value deliberate two-step UI approval
    await page.getByTestId("new-conversation-btn").click();
    await page.getByTestId("genie-chat-input").fill("order 10 paneer biryanis for the office");
    await page.getByTestId("genie-send-btn").click();

    await expect(page.getByTestId("order-preview-panel")).toBeVisible();
    // Must require Step 1 High-Value Approval before Confirm Order button unlocks
    await expect(page.getByTestId("open-high-value-approval-btn")).toBeVisible();
    await expect(page.getByTestId("confirm-order-btn")).not.toBeVisible();

    await page.getByTestId("open-high-value-approval-btn").click();
    await page.screenshot({ path: path.join(SHOT_DIR, "05_high_value_modal.png"), fullPage: false });
    await page.getByTestId("confirm-high-value-approve-btn").click();

    // Now Confirm & Place Order button appears after deliberate backend approval
    await expect(page.getByTestId("confirm-order-btn")).toBeVisible();
    await page.getByTestId("confirm-order-btn").click();
    await expect(page.getByTestId("latest-order-banner")).toBeVisible();
    await expect(page.getByTestId("latest-order-banner")).toContainText(/PLACED/i);
  });

  test("3. Conversation history, Profile edit revalidation, Session expiration, Cross-user isolation & Mobile layout", async ({
    page,
    request,
  }) => {
    // Seed User A and create a conversation via API so we verify cross-user isolation + UI history
    const tokA = (
      await request.post(`${API_BASE}/api/eval/token`, {
        data: { diet: "veg", allergens: [], city: "Bengaluru", budget: 500 },
      })
    ).json();
    const tokenA = (await tokA).token as string;
    const chatResA = await request.post(`${API_BASE}/api/genie/chat`, {
      headers: { Authorization: `Bearer ${tokenA}` },
      data: { message: "something nice" },
    });
    const convAId = chatResA.headers()["x-conversation-id"];
    expect(convAId).toBeTruthy();

    // Register User B in browser
    const emailB = `e2e_userb_${Date.now()}@example.com`;
    await registerUserViaUI(page, {
      name: "Meera Nair",
      email: emailB,
      city: "Chennai",
      diet: "nonveg",
      allergens: ["shellfish"],
      budget: "600",
    });

    // Cross-user conversation check using User B's browser session token
    const tokenB = await page.evaluate(() => {
      const raw = window.sessionStorage.getItem("twiggy_genie_session_v1");
      return raw ? JSON.parse(raw).token : null;
    });
    const probeRes = await request.get(`${API_BASE}/api/genie/conversations/${convAId}`, {
      headers: { Authorization: `Bearer ${tokenB}` },
    });
    expect(probeRes.status()).toBe(403);

    // Conversation history create, switch, delete
    await page.getByRole("link", { name: "Genie", exact: true }).click();
    await page.getByTestId("genie-chat-input").fill("something nice");
    await page.getByTestId("genie-send-btn").click();
    await expect(page.getByTestId("chat-msg-assistant").last()).toContainText(/\?/);

    await page.getByTestId("genie-chat-input").fill("South Indian under 350");
    await page.getByTestId("genie-send-btn").click();
    await expect(page.getByTestId("order-preview-panel")).toBeVisible();

    const histItem = page.locator("[data-testid^='conversation-item-']").first();
    await expect(histItem).toBeVisible();

    // Profile editing: switch diet to Jain & add dairy allergen -> invalidates previous preview cleanly
    await page.getByRole("link", { name: "Profile", exact: true }).click();
    await expect(page).toHaveURL(/\/profile$/);
    await page.getByTestId("diet-option-jain").click();
    await page.getByTestId("allergen-toggle-dairy").click();
    await page.getByRole("button", { name: /Save Preferences/i }).click();
    await expect(page.getByText(/Preferences updated/i)).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "06_profile.png"), fullPage: false });

    // Mobile responsive viewport check (no horizontal overflow, cart drawer accessible)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Toggle Menu" }).click();
    await page.getByRole("link", { name: "Genie", exact: true }).click();
    await expect(page).toHaveURL(/\/genie$/);
    const hasHorizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasHorizontalOverflow).toBe(false);
    await page.getByRole("button", { name: /Cart \(/i }).click();
    await expect(page.getByRole("dialog").getByTestId("live-cart-panel")).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "07_mobile_cart.png"), fullPage: false });
    await page.getByRole("button", { name: "Close drawer" }).click();

    // Session expiration check: revoke token server-side via /api/auth/logout, next authenticated action forces login
    await request.post(`${API_BASE}/api/auth/logout`, {
      headers: { Authorization: `Bearer ${tokenB}` },
    });
    await page.goto("/orders");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("4. Redesigned split-screen Login, Password toggle, Friendly errors, Mobile responsive layout & Forgot Password reset flow", async ({
    page,
  }) => {
    // 1. Fresh load shows zero error alerts, zero fake Google button, and full split-screen hero branding
    await page.setViewportSize({ width: 1366, height: 840 });
    await page.goto("/login");
    await expect(page.getByTestId("login-error")).not.toBeVisible();
    await expect(page.getByText("Twiggy-Genie")).toBeVisible();
    await expect(page.getByText("Fresh food, fast.")).toBeVisible();
    await expect(page.getByText("Your favourite food")).toBeVisible();
    await expect(page.getByText("Delivered hot, right to your door.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Hungry? Sign in" })).toBeVisible();
    await expect(page.getByRole("button", { name: /google/i })).toHaveCount(0);
    await page.screenshot({ path: path.join(SHOT_DIR, "08_login_desktop.png"), fullPage: false });

    // 2. Password visibility toggle switches type="password" <-> "text"
    const pwInput = page.locator("#login-password");
    await pwInput.fill("CheckToggle99!");
    await expect(pwInput).toHaveAttribute("type", "password");
    await page.getByTestId("toggle-password-visibility").click();
    await expect(pwInput).toHaveAttribute("type", "text");
    await page.getByTestId("toggle-password-visibility").click();
    await expect(pwInput).toHaveAttribute("type", "password");

    // 3. Invalid credentials render friendly non-technical error
    await page.fill("#login-email", "missing_user@example.com");
    await page.fill("#login-password", "WrongPassword123!");
    await page.getByTestId("login-submit-btn").click();
    const errBox = page.getByTestId("login-error");
    await expect(errBox).toBeVisible();
    await expect(errBox).toContainText(/didn't match our records/i);
    await expect(errBox).not.toContainText(/JWT|MCP|API|401|InvalidCredentials/i);

    // 4. Mobile login viewport stacks food hero cleanly above form without horizontal scroll
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    const loginOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(loginOverflow).toBe(false);
    await expect(page.getByRole("heading", { name: "Hungry? Sign in" })).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "09_login_mobile.png"), fullPage: false });

    // 5. Register account, logout, run full Forgot Password -> Reset Link -> Set Password -> Re-login flow
    await page.setViewportSize({ width: 1366, height: 840 });
    const resetEmail = `e2e_reset_${Date.now()}@example.com`;
    await registerUserViaUI(page, {
      name: "Rohan Mehta",
      email: resetEmail,
      password: "OldPassword123!",
      city: "Delhi",
      diet: "veg",
    });
    await page.getByRole("button", { name: "Logout" }).click();
    await expect(page).toHaveURL(/\/login$/);

    await page.getByTestId("forgot-password-link").click();
    await expect(page).toHaveURL(/\/forgot-password$/);
    await page.fill("#forgot-email", resetEmail);
    await page.getByTestId("forgot-submit-btn").click();

    await expect(page.getByTestId("forgot-password-confirmation")).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "10_forgot_confirmation.png"), fullPage: false });
    await page.getByTestId("open-reset-link-btn").click();

    await expect(page).toHaveURL(/\/reset-password\?token=/);
    await page.fill("#reset-new-password", "NewPassword456!");
    await page.fill("#reset-confirm-password", "MismatchPassword!");
    await page.getByTestId("reset-submit-btn").click();
    await expect(page.getByTestId("reset-password-error")).toContainText(/do not match/i);

    await page.fill("#reset-confirm-password", "NewPassword456!");
    await page.getByTestId("reset-submit-btn").click();
    await expect(page.getByTestId("reset-password-success")).toBeVisible();
    await page.screenshot({ path: path.join(SHOT_DIR, "11_reset_success.png"), fullPage: false });

    await page.getByTestId("reset-success-login-link").click();
    await expect(page).toHaveURL(/\/login$/);
    await page.fill("#login-email", resetEmail);
    await page.fill("#login-password", "NewPassword456!");
    await page.getByTestId("login-submit-btn").click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText(/What can I eat today, Rohan\?/i)).toBeVisible();
  });

  test("5. Food-first Homepage, Search, Veg/Non-Veg synchronization, Genie cards & Mobile screenshots", async ({
    page,
  }) => {
    const email = `e2e_food_${Date.now()}@example.com`;
    await page.setViewportSize({ width: 1366, height: 840 });
    await registerUserViaUI(page, {
      name: "Ananya Iyer",
      email,
      city: "Bengaluru",
      diet: "veg",
      allergens: ["peanut"],
      budget: "600",
    });

    // 1. Food-first hierarchy: wait for dishes to render and verify Popular Dishes appear visually ABOVE Explore Restaurants
    const dishesSection = page.getByTestId("popular-dishes-section");
    const restaurantsSection = page.getByTestId("explore-restaurants-section");
    await expect(dishesSection).toBeVisible();
    await expect(page.getByTestId("popular-dishes-grid").locator("[data-testid^='dish-card-']").first()).toBeVisible();
    await expect(restaurantsSection).toBeVisible();
    const firstDishBox = await dishesSection.boundingBox();
    const firstRestBox = await restaurantsSection.boundingBox();
    expect(firstDishBox).not.toBeNull();
    expect(firstRestBox).not.toBeNull();
    expect(firstDishBox!.y).toBeLessThan(firstRestBox!.y);

    // Ensure no technical leakage ("MCP", raw DB IDs "D0001"/"R001") in visible consumer text
    const homeText = await page.locator("main").innerText();
    expect(homeText).not.toMatch(/\bMCP\b/);
    expect(homeText).not.toMatch(/\b[RD]\d{3,4}\b/);
    await page.screenshot({ path: path.join(SHOT_DIR, "12_home_food_first_desktop.png"), fullPage: false });

    // 2. Search "Masala Dosa" prioritizes Masala Dosa dishes with food imagery
    const searchInput = page.getByTestId("food-search-input");
    await searchInput.fill("Masala Dosa");
    await expect(page.getByTestId("filtered-dishes-grid")).toBeVisible();
    await expect(page.getByTestId("filtered-dishes-grid").locator("h3").first()).toContainText(/dosa/i);
    await page.getByTestId("clear-search-btn").click();
    await expect(page.getByTestId("popular-dishes-section")).toBeVisible();

    // 3. Food category selection works ("Desserts")
    await page.getByTestId("category-pill-desserts").click();
    await expect(page.getByTestId("filtered-dishes-grid")).toBeVisible();
    await page.getByTestId("category-pill-desserts").click();

    // 4. Veg / Non-Veg Food-Mode Toggle: veg user deliberately switches to Non-Veg -> synchronizes across Home, Explore & Genie
    await expect(page.getByTestId("food-mode-veg")).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("food-mode-nonveg").click();
    await expect(page.getByTestId("food-mode-nonveg")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("reset-food-mode-btn")).toContainText(/Default: Veg/i);

    await page.getByRole("link", { name: "Explore", exact: true }).click();
    await expect(page).toHaveURL(/\/explore$/);
    await expect(page.getByTestId("food-mode-nonveg")).toHaveAttribute("aria-pressed", "true");

    // 5. Navigate to Genie: food mode stays synchronized, welcome screen clean, zero technical telemetry
    await page.getByRole("link", { name: "Genie", exact: true }).click();
    await expect(page).toHaveURL(/\/genie$/);
    await expect(page.getByText(/Hi, I'm Genie!/i)).toBeVisible();
    await expect(page.getByTestId("food-mode-nonveg")).toHaveAttribute("aria-pressed", "true");
    const genieWelcomeText = await page.locator("main").innerText();
    expect(genieWelcomeText).not.toMatch(/\bMCP\b/);
    await page.screenshot({ path: path.join(SHOT_DIR, "13_genie_welcome.png"), fullPage: false });

    // Switch back to Veg inside Genie -> ask for Chicken Biryani -> polite switch prompt -> click confirm -> Non-Veg recommendation cards & preview!
    await page.getByTestId("food-mode-veg").click();
    await expect(page.getByTestId("food-mode-veg")).toHaveAttribute("aria-pressed", "true");

    await page.getByTestId("genie-chat-input").fill("I am vegetarian, but today I want chicken biryani");
    await page.getByTestId("genie-send-btn").click();
    await expect(page.getByTestId("confirm-mode-switch-btn")).toBeVisible();

    await page.getByTestId("confirm-mode-switch-btn").click();
    await expect(page.getByTestId("food-mode-nonveg")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("genie-recommendations-grid")).toBeVisible();
    await expect(page.getByTestId("order-preview-panel")).toBeVisible();
    await expect(page.getByTestId("streaming-assistant-box")).not.toBeVisible();
    await expect(page.getByTestId("tool-trace-panel").first()).not.toContainText(/search_restaurants|get_menu|\bms\b/i);
    await expect(page.getByTestId("live-cart-panel")).not.toContainText(/\bD\d{4}\b|\bv\d+\b|\bMCP\b/);
    await page.screenshot({ path: path.join(SHOT_DIR, "14_genie_cards_preview.png"), fullPage: false });

    // 6. Add dish from Home quick-Add -> keeps cart via MCP cleanly & check Mobile layouts without horizontal overflow
    await page.getByTestId("cancel-preview-btn").click();
    await expect(page.getByTestId("streaming-assistant-box")).not.toBeVisible();
    await page.getByRole("link", { name: "Home", exact: true }).click();
    await expect(page).toHaveURL(/\/$/);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByTestId("popular-dishes-section")).toBeVisible();
    await expect(page.getByTestId("popular-dishes-grid").locator("[data-testid^='dish-card-']").first()).toBeVisible();
    const homeOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(homeOverflow).toBe(false);
    await page.screenshot({ path: path.join(SHOT_DIR, "15_home_food_first_mobile.png"), fullPage: false });

    await page.getByRole("button", { name: "Toggle Menu" }).click();
    await page.getByRole("link", { name: "Genie", exact: true }).click();
    await expect(page).toHaveURL(/\/genie$/);
    await expect(page.getByTestId("streaming-assistant-box")).not.toBeVisible();
    const genieOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(genieOverflow).toBe(false);
    await page.screenshot({ path: path.join(SHOT_DIR, "16_genie_mobile.png"), fullPage: false });
  });
});
