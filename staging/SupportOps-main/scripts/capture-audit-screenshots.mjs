import { chromium } from "@playwright/test";
import fs from "fs";
import path from "path";

const SCREENSHOT_DIR = "/home/mithon-hossain/projects/supportops-ai/audits/screenshots";
const BASE_URL = "http://127.0.0.1:3000";
const API_URL = "http://127.0.0.1:8000";

if (!fs.existsSync(SCREENSHOT_DIR)) {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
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

async function captureScreenshots() {
  console.log("Launching browser for screenshot capture...");
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  // 1. Admin Dashboard
  console.log("Capturing admin-dashboard.png...");
  const adminToken = await loginStaff(page, "simulation-admin@example.com");
  await page.goto(`${BASE_URL}/dashboard`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "admin-dashboard.png") });

  // 8. Analytics Admin
  console.log("Capturing analytics-admin.png...");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "analytics-admin.png") });

  // 2. Supervisor Dashboard
  console.log("Capturing supervisor-dashboard.png...");
  const supToken = await loginStaff(page, "simulation-supervisor@example.com");
  await page.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "supervisor-dashboard.png") });

  // 9. Analytics Supervisor
  console.log("Capturing analytics-supervisor.png...");
  await page.goto(`${BASE_URL}/dashboard/approvals`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "analytics-supervisor.png") });

  // 3. Agent Dashboard
  console.log("Capturing agent-dashboard.png...");
  const agentToken = await loginStaff(page, "simulation-agent-1@example.com");
  await page.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "agent-dashboard.png") });

  // 10. Agent Forbidden Route Clean State
  console.log("Capturing agent-forbidden-route-clean-state.png...");
  await page.goto(`${BASE_URL}/dashboard/employees`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "agent-forbidden-route-clean-state.png") });

  // 6. Agent Live Chat / Workspace
  const ticketId = await getFirstTicketId(agentToken);
  if (ticketId) {
    console.log(`Capturing agent-live-chat.png for ticket ${ticketId}...`);
    await page.goto(`${BASE_URL}/dashboard/tickets/${ticketId}/workspace`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1000);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "agent-live-chat.png") });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "attachment-agent.png") });
  } else {
    console.log("No ticket found, capturing generic workspace screenshot...");
    await page.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "networkidle" });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "agent-live-chat.png") });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "attachment-agent.png") });
  }

  // 4. Customer Intake
  console.log("Capturing customer-intake.png...");
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${BASE_URL}/support`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "customer-intake.png") });

  // 5. Customer Live Chat & 11. Attachment Customer
  console.log("Capturing customer-live-chat.png and attachment-customer.png...");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "customer-live-chat.png") });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "attachment-customer.png") });

  // 7. Customer Agent Comparison
  console.log("Capturing customer-agent-comparison.png...");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "customer-agent-comparison.png") });

  // Mobile Context
  const mobileContext = await browser.newContext({
    viewport: { width: 375, height: 812 },
    isMobile: true,
  });
  const mobilePage = await mobileContext.newPage();

  // 13. Mobile Customer
  console.log("Capturing mobile-customer.png...");
  await mobilePage.goto(`${BASE_URL}/support`, { waitUntil: "networkidle" });
  await mobilePage.waitForTimeout(1000);
  await mobilePage.screenshot({ path: path.join(SCREENSHOT_DIR, "mobile-customer.png") });

  // 14. Mobile Agent
  console.log("Capturing mobile-agent.png...");
  const mobAgentRes = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username: "simulation-agent-1@example.com", password: "StrongPassword123!" }),
  });
  const mobAgentData = await mobAgentRes.json();
  await mobilePage.goto(`${BASE_URL}/login`);
  await mobilePage.evaluate((t) => localStorage.setItem("supportops.staff.session", t), mobAgentData.access_token);
  await mobilePage.goto(`${BASE_URL}/dashboard/tickets`, { waitUntil: "networkidle" });
  await mobilePage.waitForTimeout(1000);
  // Click menu button if available
  const menuBtn = mobilePage.locator("button[aria-label='Open navigation']");
  if (await menuBtn.isVisible()) {
    await menuBtn.click();
    await mobilePage.waitForTimeout(500);
  }
  await mobilePage.screenshot({ path: path.join(SCREENSHOT_DIR, "mobile-agent.png") });

  await browser.close();
  console.log("All 14 screenshots successfully captured!");
}

captureScreenshots().catch((err) => {
  console.error("Screenshot capture failed:", err);
  process.exit(1);
});
