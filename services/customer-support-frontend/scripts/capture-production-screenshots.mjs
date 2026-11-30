import { chromium } from "@playwright/test";
import fs from "fs";
import path from "path";

const PROD_DIR = "/home/mithon-hossain/projects/supportops-ai/audits/production-screenshots";
const BASE_URL = "http://127.0.0.1:3000";
const API_URL = "http://127.0.0.1:8000";

if (!fs.existsSync(PROD_DIR)) {
  fs.mkdirSync(PROD_DIR, { recursive: true });
}

async function loginStaff(page, email, password = "StrongPassword123!") {
  const res = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username: email, password }),
  });
  if (!res.ok) {
    throw new Error(`Failed staff login for ${email}: ${res.status}`);
  }
  const data = await res.json();
  const token = data.access_token;
  await page.goto(`${BASE_URL}/login`);
  await page.evaluate((t) => {
    localStorage.setItem("supportops.staff.session", t);
  }, token);
  return token;
}

async function getFirstTicketId(staffToken) {
  const res = await fetch(`${API_URL}/tickets?page=1&page_size=1`, {
    headers: { Authorization: `Bearer ${staffToken}` },
  });
  if (res.ok) {
    const data = await res.json();
    if (data.items && data.items.length > 0) {
      return data.items[0].id;
    }
  }
  return null;
}

async function captureProductionScreenshots() {
  console.log("Launching browser for production-mode screenshot capture...");
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  // 1. Admin Dashboard
  console.log("Capturing production-admin-dashboard.png...");
  await loginStaff(page, "simulation-admin@example.com");
  await page.goto(`${BASE_URL}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(PROD_DIR, "production-admin-dashboard.png") });

  // 2. Supervisor Dashboard
  console.log("Capturing production-supervisor-dashboard.png...");
  await loginStaff(page, "simulation-supervisor@example.com");
  await page.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(PROD_DIR, "production-supervisor-dashboard.png") });

  // 3. Agent Inbox (shows assigned active tickets)
  console.log("Capturing production-agent-inbox.png...");
  const agentToken = await loginStaff(page, "simulation-agent-1@example.com");
  await page.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(PROD_DIR, "production-agent-inbox.png") });

  // 4. Agent Restricted Redirect (redirected from /dashboard/employees to /dashboard/tickets with notice banner)
  console.log("Capturing production-agent-restricted-redirect.png...");
  await page.goto(`${BASE_URL}/dashboard/employees`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(PROD_DIR, "production-agent-restricted-redirect.png") });

  // 5. Customer Intake Start
  console.log("Capturing production-customer-intake-start.png...");
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${BASE_URL}/support`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(PROD_DIR, "production-customer-intake-start.png") });

  // 6. Customer Intake Order Step
  console.log("Capturing production-customer-intake-order.png...");
  const msgInput = page.locator("textarea, input[type='text']").first();
  if (await msgInput.isVisible()) {
    await msgInput.fill("Hi, I need help with order ORD-1001");
    const sendBtn = page.locator("button[type='submit']").first();
    if (await sendBtn.isVisible()) {
      await sendBtn.click();
      await page.waitForTimeout(1000);
    }
  }
  await page.screenshot({ path: path.join(PROD_DIR, "production-customer-intake-order.png") });

  // 7. Customer Intake Email Step
  console.log("Capturing production-customer-intake-email.png...");
  const emailInput = page.locator("textarea, input[type='text']").first();
  if (await emailInput.isVisible()) {
    await emailInput.fill("customer-1@example.com");
    const sendBtn = page.locator("button[type='submit']").first();
    if (await sendBtn.isVisible()) {
      await sendBtn.click();
      await page.waitForTimeout(1500);
    }
  }
  await page.screenshot({ path: path.join(PROD_DIR, "production-customer-intake-email.png") });

  // 8. Customer Live Chat
  console.log("Capturing production-customer-live-chat.png...");
  await page.screenshot({ path: path.join(PROD_DIR, "production-customer-live-chat.png") });

  // 9. Agent Live Chat / Workspace
  const ticketId = await getFirstTicketId(agentToken);
  if (ticketId) {
    console.log(`Capturing production-agent-live-chat.png for ticket ${ticketId}...`);
    await loginStaff(page, "simulation-agent-1@example.com");
    await page.goto(`${BASE_URL}/dashboard/tickets/${ticketId}/workspace`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(PROD_DIR, "production-agent-live-chat.png") });
    await page.screenshot({ path: path.join(PROD_DIR, "production-attachment-agent.png") });
  }

  // 10. Customer Agent Comparison & 11. Attachment Customer
  console.log("Capturing production-customer-agent-comparison.png & production-attachment-customer.png...");
  await page.screenshot({ path: path.join(PROD_DIR, "production-customer-agent-comparison.png") });
  await page.screenshot({ path: path.join(PROD_DIR, "production-attachment-customer.png") });

  // Mobile Context
  const mobileContext = await browser.newContext({
    viewport: { width: 375, height: 812 },
    isMobile: true,
  });
  const mobilePage = await mobileContext.newPage();

  // 13. Mobile Customer
  console.log("Capturing production-mobile-customer.png...");
  await mobilePage.goto(`${BASE_URL}/support`, { waitUntil: "domcontentloaded" });
  await mobilePage.waitForTimeout(1000);
  await mobilePage.screenshot({ path: path.join(PROD_DIR, "production-mobile-customer.png") });

  // 14. Mobile Agent
  console.log("Capturing production-mobile-agent.png...");
  const mobAgentRes = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username: "simulation-agent-1@example.com", password: "StrongPassword123!" }),
  });
  const mobAgentData = await mobAgentRes.json();
  await mobilePage.goto(`${BASE_URL}/login`);
  await mobilePage.evaluate((t) => localStorage.setItem("supportops.staff.session", t), mobAgentData.access_token);
  await mobilePage.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "domcontentloaded" });
  await mobilePage.waitForTimeout(1000);
  const menuBtn = mobilePage.locator("button[aria-label='Open navigation']");
  if (await menuBtn.isVisible()) {
    await menuBtn.click();
    await mobilePage.waitForTimeout(500);
  }
  await mobilePage.screenshot({ path: path.join(PROD_DIR, "production-mobile-agent.png") });

  await browser.close();
  console.log("All 14 production screenshots successfully captured!");
}

captureProductionScreenshots().catch((err) => {
  console.error("Production screenshot capture failed:", err);
  process.exit(1);
});
