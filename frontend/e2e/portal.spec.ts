import { createHmac, randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

const apiURL = process.env.E2E_API_URL!;
const adminIdentifier = process.env.E2E_ADMIN_IDENTIFIER!;
const adminPassword = process.env.E2E_ADMIN_PASSWORD!;

function totp(secret: string): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const clean = secret.toUpperCase().replace(/=+$/, "");
  let bits = "";
  for (const char of clean) {
    const value = alphabet.indexOf(char);
    if (value < 0) throw new Error("E2E_ADMIN_TOTP_SECRET must be a Base32 secret stored outside the repository.");
    bits += value.toString(2).padStart(5, "0");
  }
  const bytes = Buffer.from(bits.match(/.{8}/g)?.map((byte) => parseInt(byte, 2)) ?? []);
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const digest = createHmac("sha1", bytes).update(counter).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const value = digest.readUInt32BE(offset) & 0x7fffffff;
  return String(value % 1_000_000).padStart(6, "0");
}

async function chooseLogin(page: Page, role: "admin" | "evaluator", identifier: string, password: string) {
  await page.goto("/");
  const portalName = role === "admin" ? "Administrator" : "Evaluator";
  await page.getByRole("button", { name: new RegExp(portalName) }).click();
  await page.getByLabel(role === "admin" ? "Administrator name" : "Name or evaluator ID").fill(identifier);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Continue" }).click();
  const otpInput = page.getByLabel("Authenticator code");
  let otpNeeded = false;
  if (role === "admin") {
    try {
      await otpInput.waitFor({ state: "visible", timeout: 1_500 });
      otpNeeded = true;
    } catch {
      otpNeeded = false;
    }
  }
  if (otpNeeded) {
    const secret = process.env.E2E_ADMIN_TOTP_SECRET;
    if (!secret) throw new Error("Admin MFA is enabled; provide E2E_ADMIN_TOTP_SECRET through a private test secret store.");
    await otpInput.fill(totp(secret));
    await page.getByRole("button", { name: "Continue" }).click();
  }
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

async function createEvaluator(page: Page, eventId: string, label: string) {
  const name = `E2E ${label} ${randomUUID().slice(0, 8)}`;
  const password = `E2E-Aa1!${randomUUID()}-z`;
  await page.getByRole("button", { name: "Evaluators", exact: true }).click();
  const card = page.locator("section.card").filter({ has: page.getByRole("heading", { name: "Create an evaluator" }) });
  await card.locator("form input").nth(0).fill(name);
  await card.locator("form input").nth(1).fill(password);
  await card.getByRole("button", { name: "Create and assign" }).click();
  await expect(card.getByText(/Share this sign-in once/)).toBeVisible();
  expect(eventId).toMatch(/^[0-9a-f-]{36}$/i);
  return { name, password };
}

async function evaluateTeam(page: Page, teamName: string, score: string, privateComment: string) {
  await page.getByRole("button", { name: "Open event" }).click();
  await page.getByRole("button", { name: "Evaluate teams" }).click();
  await page.locator(".team-choice").filter({ hasText: teamName }).click();
  const scoreInputs = page.getByRole("spinbutton", { name: /score out of/ });
  await expect(scoreInputs.first()).toBeVisible();
  for (let index = 0; index < await scoreInputs.count(); index += 1) await scoreInputs.nth(index).fill(score);
  await page.getByLabel(/Innovation comment/).fill(privateComment);
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Evaluation saved" })).toBeVisible();
  await page.getByRole("button", { name: "Submit evaluation" }).click();
  await expect(page.locator(".badge").filter({ hasText: "SUBMITTED" }).first()).toBeVisible();
}

test("synthetic admin and evaluator workflows, isolation, edits, export, lock, refresh and mobile layout", async ({ browser, page }) => {
  test.skip(!adminIdentifier || !adminPassword, "Set synthetic E2E_ADMIN_IDENTIFIER and E2E_ADMIN_PASSWORD.");
  await chooseLogin(page, "admin", adminIdentifier, adminPassword);

  const eventName = `E2E Event ${randomUUID().slice(0, 8)}`;
  await page.getByRole("button", { name: "Events", exact: true }).click();
  await page.getByLabel("Event name").fill(eventName);
  await page.getByLabel("Description").fill("Synthetic end-to-end test event");
  await page.getByRole("button", { name: "Create event" }).click();
  const eventRow = page.locator(".event-row").filter({ hasText: eventName });
  await expect(eventRow).toBeVisible();
  await eventRow.getByRole("button", { name: "Publish starter rubric" }).click();
  await eventRow.getByRole("button", { name: "Activate" }).click();
  await expect(eventRow.getByText("ACTIVE")).toBeVisible();
  await eventRow.getByRole("button", { name: "Open judging" }).click();
  await expect(eventRow.getByText("OPEN")).toBeVisible();

  const eventSelector = page.getByLabel("Active event");
  await eventSelector.selectOption({ label: eventName });
  const eventId = await eventSelector.inputValue();
  await page.getByRole("button", { name: "Teams", exact: true }).click();
  const teamName = `Synthetic Team ${randomUUID().slice(0, 6)}`;
  const teamCode = `E2E-${randomUUID().slice(0, 6)}`;
  const teamCard = page.locator("section.card").filter({ has: page.getByRole("heading", { name: "Add a team" }) });
  await teamCard.locator("form input").nth(0).fill(teamCode);
  await teamCard.locator("form input").nth(1).fill(teamName);
  await teamCard.locator("form input").nth(2).fill("Synthetic project");
  await teamCard.getByRole("button", { name: "Add team" }).click();
  await expect(page.getByText(teamName)).toBeVisible();

  const evaluatorOne = await createEvaluator(page, eventId, "Evaluator One");
  const evaluatorTwo = await createEvaluator(page, eventId, "Evaluator Two");

  const evaluatorOnePage = await browser.newPage();
  await chooseLogin(evaluatorOnePage, "evaluator", evaluatorOne.name, evaluatorOne.password);
  await evaluateTeam(evaluatorOnePage, teamName, "10", "Evaluator one private note");
  await evaluatorOnePage.reload();
  await expect(evaluatorOnePage.getByRole("button", { name: "Sign out" })).toBeVisible();
  let networkInterrupted = false;
  await evaluatorOnePage.route("**/api/v1/events", async (route) => {
    networkInterrupted = true;
    await route.abort("failed");
  }, { times: 1 });
  await evaluatorOnePage.getByRole("button", { name: "Refresh data" }).click();
  await expect.poll(() => networkInterrupted).toBeTruthy();
  await evaluatorOnePage.unroute("**/api/v1/events");
  await evaluatorOnePage.getByRole("button", { name: "Refresh data" }).click();
  await expect(evaluatorOnePage.getByText(eventName)).toBeVisible();
  await evaluatorOnePage.getByRole("button", { name: "Evaluate teams" }).click();
  await evaluatorOnePage.locator(".team-choice").filter({ hasText: teamName }).click();
  await evaluatorOnePage.getByRole("spinbutton", { name: /score out of/ }).first().fill("11");
  await evaluatorOnePage.getByRole("button", { name: "Save draft" }).click();
  await expect(evaluatorOnePage.getByRole("status").filter({ hasText: "Evaluation saved" })).toBeVisible();
  await evaluatorOnePage.setViewportSize({ width: 375, height: 812 });
  const mobileWidthOk = await evaluatorOnePage.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
  expect(mobileWidthOk).toBeTruthy();

  const evaluatorTwoContext = await browser.newContext();
  const evaluatorTwoPage = await evaluatorTwoContext.newPage();
  await chooseLogin(evaluatorTwoPage, "evaluator", evaluatorTwo.name, evaluatorTwo.password);
  await evaluateTeam(evaluatorTwoPage, teamName, "12", "Evaluator two private note");

  const myHistory = await evaluatorTwoContext.request.get(`${apiURL}/api/v1/events/${eventId}/my-evaluations`);
  expect(myHistory.status()).toBe(200);
  const ownEvaluations = await myHistory.json() as { team_id: string; scores: { comment: string }[] }[];
  expect(ownEvaluations).toHaveLength(1);
  expect(JSON.stringify(ownEvaluations)).toContain("Evaluator two private note");
  expect(JSON.stringify(ownEvaluations)).not.toContain("Evaluator one private note");
  const forbiddenAdminRead = await evaluatorTwoContext.request.get(`${apiURL}/api/v1/admin/events/${eventId}/results`);
  expect(forbiddenAdminRead.status()).toBe(403);

  const csrf = await evaluatorTwoContext.request.get(`${apiURL}/api/v1/auth/csrf`);
  const csrfToken = (await csrf.json()).csrf_token as string;
  const criteriaResponse = await evaluatorTwoContext.request.get(`${apiURL}/api/v1/events/${eventId}/criteria`);
  const criteria = await criteriaResponse.json() as { id: string }[];
  const latest = ownEvaluations[0];
  const submitted = await evaluatorTwoContext.request.get(`${apiURL}/api/v1/events/${eventId}/my-evaluations`);
  const submittedItem = (await submitted.json())[0];
  const replayBody = {
    team_id: latest.team_id,
    expected_revision: submittedItem.revision,
    scores: criteria.map((criterion) => ({ criterion_id: criterion.id, score: "12", comment: "Evaluator two private note" })),
  };
  const replayKey = `e2e-${randomUUID()}`;
  const replayHeaders = { "X-CSRF-Token": csrfToken, "Idempotency-Key": replayKey };
  const firstReplay = await evaluatorTwoContext.request.post(`${apiURL}/api/v1/events/${eventId}/teams/${latest.team_id}/submit`, { headers: replayHeaders, data: replayBody });
  expect(firstReplay.status()).toBe(200);
  const duplicateReplay = await evaluatorTwoContext.request.post(`${apiURL}/api/v1/events/${eventId}/teams/${latest.team_id}/submit`, { headers: replayHeaders, data: replayBody });
  expect(duplicateReplay.status()).toBe(200);
  expect((await duplicateReplay.json()).id).toBe((await firstReplay.json()).id);

  const adminResultsPage = await browser.newPage();
  await chooseLogin(adminResultsPage, "admin", adminIdentifier, adminPassword);
  await adminResultsPage.getByLabel("Active event").selectOption({ label: eventName });
  await adminResultsPage.getByRole("button", { name: "Results", exact: true }).click();
  await expect(adminResultsPage.getByText(/55\.5/)).toBeVisible();
  const downloadPromise = adminResultsPage.waitForEvent("download");
  await adminResultsPage.getByRole("button", { name: "Excel" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/results\.xlsx$/);

  await adminResultsPage.getByRole("button", { name: "Events", exact: true }).click();
  const lockRow = adminResultsPage.locator(".event-row").filter({ hasText: eventName });
  await lockRow.getByRole("button", { name: "Lock" }).click();
  await expect(lockRow.getByText("LOCKED")).toBeVisible();
  const postLock = await evaluatorTwoContext.request.post(`${apiURL}/api/v1/events/${eventId}/teams/${latest.team_id}/submit`, {
    headers: { "X-CSRF-Token": csrfToken, "Idempotency-Key": `locked-${randomUUID()}` },
    data: replayBody,
  });
  expect(postLock.status()).toBe(409);

  await evaluatorTwoContext.clearCookies();
  await evaluatorTwoPage.reload();
  await expect(evaluatorTwoPage.getByRole("heading", { name: "Welcome to evalu8" })).toBeVisible();
  await evaluatorOnePage.close();
  await evaluatorTwoContext.close();
  await adminResultsPage.close();
});

test("invalid event input is rejected by backend schema", async ({ page }) => {
  test.skip(!adminIdentifier || !adminPassword, "Set synthetic admin credentials.");
  await chooseLogin(page, "admin", adminIdentifier, adminPassword);
  const csrfResponse = await page.context().request.get(`${apiURL}/api/v1/auth/csrf`);
  const csrf = (await csrfResponse.json()).csrf_token as string;
  const invalid = await page.context().request.post(`${apiURL}/api/v1/admin/events`, {
    headers: { "X-CSRF-Token": csrf },
    data: { name: "x", description: "invalid minimum-length event" },
  });
  expect(invalid.status()).toBe(422);
});
