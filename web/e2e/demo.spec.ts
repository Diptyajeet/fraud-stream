import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// What the real server answered, saved by `python -m demo.snapshot`.
const expected = JSON.parse(readFileSync("../demo/saved/expected.json", "utf8"));
const snapshot = JSON.parse(readFileSync("../demo/saved/snapshot.json", "utf8"));
const LOADING = { timeout: 80_000 };

async function visit(page: Page, path = "") {
  await page.addInitScript(() => localStorage.setItem("tour-seen", "yes"));
  await page.goto(`./#/${path}`);
}

for (const path of ["", "alerts", "monitoring", "learn"]) {
  test(`page "${path}" works without a server or the model`, async ({ page }) => {
    const errors: string[] = [], requests: string[] = [];
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (r) => requests.push(r.url()));
    await visit(page, path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Public demo: a saved week, not a live stream.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(extra).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
    expect(requests.filter((url) => /\/api\/|jsdelivr/.test(url))).toEqual([]);
  });
}

test("reviews are kept in this browser and can be undone", async ({ page }) => {
  const total = snapshot.alerts.length;
  await visit(page, "alerts");
  await page.locator("main li a").first().click();
  await page.getByRole("article").getByRole("button", { name: "Fraud", exact: true }).click();
  await expect(page.getByText("Marked as fraud", { exact: true }).first()).toBeVisible();
  await page.goto("./#/");
  await page.reload();
  await expect(page.locator("dl")).toContainText(`Waiting for review${total - 1}`);
  await expect(page.locator("dl")).toContainText("Marked as fraud1");
  await page.goto("./#/alerts");
  await page.getByRole("button", { name: "Reviewed 1" }).click();
  await page.locator("main li a").first().click();
  await page.getByRole("article").getByRole("button", { name: "Not fraud" }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("article")).toContainText("Undone");
});

test("examples and a file get the same scores as on the server", async ({ page }) => {
  await visit(page, "try");
  await expect(page.getByText("The real model runs in your browser.")).toBeVisible();
  const score = page.locator("p.text-5xl");
  await expect(score).toBeVisible(LOADING);
  for (const [i, example] of snapshot.examples.entries()) {
    await page.getByRole("button", { name: example.title }).click();
    const want = expected.try[i];
    const shown = want.score > 0.999 ? "over 99.9%" : want.score < 0.001 ? "under 0.1%" : `${(want.score * 100).toFixed(1)}%`;
    await expect(score, example.title).toHaveText(shown);
    await expect(page.getByText(want.effects[0].text, { exact: false }).first()).toBeVisible();
  }

  await page.goto("./#/file");
  await page.getByRole("button", { name: "Use the sample" }).click();
  await expect(page.getByRole("heading", { name: "3 of 60 transactions flagged" })).toBeVisible();
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "JSON", exact: true }).last().click();
  const rows = JSON.parse(readFileSync(await (await waiting).path(), "utf8"));
  expect(rows.length).toBe(expected.check.rows.length);
  rows.forEach((row: { score: number; flagged: boolean; reasons: string[] }, i: number) => {
    const want = expected.check.rows[i];
    expect(Math.abs(row.score - want.score)).toBeLessThan(1e-6);
    expect(row.flagged).toBe(want.flagged);
    expect(row.reasons).toEqual(want.reasons);
  });
});

test("Excel files and bad files work, and nothing is sent anywhere", async ({ page }) => {
  await visit(page, "file");
  const sent: string[] = [];
  page.on("request", (r) => { if (r.method() !== "GET") sent.push(r.url()); });
  await page.getByText("What should the file contain?").click();
  const waiting = page.waitForEvent("download", LOADING);
  await page.getByRole("button", { name: "Excel" }).click();
  const sample = readFileSync(await (await waiting).path());
  const picker = page.getByLabel("File to check");
  await picker.setInputFiles({ name: "mine.xlsx", mimeType: "", buffer: sample });
  await expect(page.getByRole("heading", { name: "3 of 60 transactions flagged" })).toBeVisible();
  await picker.setInputFiles({ name: "bad.csv", mimeType: "", buffer: Buffer.from("time,card,category,amount\n2013-07-01,4999000011112222,pets,20") });
  await expect(page.getByText("Row 2: category is not one the model knows")).toBeVisible();
  await picker.setInputFiles({ name: "broken.xlsx", mimeType: "", buffer: Buffer.from("no") });
  await expect(page.getByRole("alert")).toContainText("does not look like a valid XLSX file");
  expect(sent).toEqual([]);
});

test("a failed download is explained and can be retried", async ({ page }) => {
  await page.route("**/cdn.jsdelivr.net/**", (route) => route.abort());
  await visit(page, "try");
  await expect(page.getByRole("alert")).toContainText("could not be loaded", LOADING);
  await page.unroute("**/cdn.jsdelivr.net/**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("p.text-5xl")).toBeVisible(LOADING);
});

test("a download that stops moving is started again", async ({ page, context }) => {
  let requests = 0;
  await context.route("**/pandas*", async (route) => {
    if (++requests === 1) return; // never answered, like a stalled connection
    await route.continue();
  });
  await visit(page, "try");
  await expect(page.locator("p.text-5xl")).toBeVisible(LOADING);
  expect(requests).toBeGreaterThan(1);
});
