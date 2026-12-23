import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const PAGES = ["", "alerts", "try", "file", "monitoring", "learn"];
const phone = () => test.info().project.name === "phone";

/** Open a page as a returning visitor, who does not see the tour. */
async function visit(page: Page, path = "") {
  await page.addInitScript(() => localStorage.setItem("tour-seen", "yes"));
  await page.goto(`/#/${path}`);
}

test("the tour greets a first visitor once", async ({ page }) => {
  await page.goto("/");
  const tour = page.getByRole("dialog");
  await expect(tour).toContainText("Welcome");
  for (let i = 0; i < 3; i++) await tour.getByRole("button", { name: "Next" }).click();
  await tour.getByRole("button", { name: "Start" }).click();
  await expect(tour).toBeHidden();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(tour).toBeHidden();
});

test("Escape closes the tour", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

for (const path of PAGES) {
  test(`page "${path}" fits, says the data is simulated, and logs no errors`, async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(e.message));
    await visit(page, path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Simulated data. No real people or payments.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(extra).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
  });
}

test("numbers on the overview come from the database", async ({ page }) => {
  await visit(page);
  const totals = page.locator("dl");
  await expect(totals).toContainText("Transactions scored45");
  await expect(totals).toContainText("Flagged30");
});

test("review an alert and undo it", async ({ page }) => {
  await visit(page, "alerts");
  await page.getByRole("button", { name: "To review 30" }).waitFor();
  await page.locator("main li a").first().click();
  const detail = page.getByRole("article");
  await expect(detail).toContainText("What moved the score");
  await detail.getByRole("button", { name: "Not fraud" }).click();
  await expect(page.getByText("Marked as not fraud")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(detail).toContainText("Undone");
  await page.getByRole("button", { name: "← All alerts" }).click();
  await expect(page.getByRole("button", { name: "To review 30" })).toBeVisible();
});

test("work through alerts with the keyboard", async ({ page }) => {
  test.skip(phone(), "a phone has no keyboard");
  await visit(page, "alerts");
  const rows = page.locator("main li a");
  await rows.first().waitFor();
  const second = await rows.nth(1).getAttribute("href");
  await page.keyboard.press("j");
  await expect(page.getByRole("article")).toBeVisible();
  await page.keyboard.press("f");
  await expect(page.getByRole("button", { name: "To review 29" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`${second!.replace("#", "")}$`)); // moved on
  await page.keyboard.press("u");
  await expect(page.getByRole("button", { name: "To review 30" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("article")).toBeHidden();
  await page.keyboard.press("/");
  await page.keyboard.type("fn"); // typing in the search box must not review anything
  await expect(page.getByText("No alerts match")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reviewed 0" })).toBeVisible();
});

test("filters, pages and the Back button", async ({ page }) => {
  await visit(page, "alerts");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await page.getByLabel("Purchase type").selectOption("shopping_net");
  await expect(page.getByText("Page 1 of 1")).toBeVisible();
  await expect(page.locator("main li a").first()).toContainText("Shopping (online)");
  await page.getByLabel("Minimum amount").fill("99999");
  await expect(page.getByText("No alerts match")).toBeVisible();
  await page.getByLabel("Minimum amount").fill("");
  await page.locator("main li a").first().click();
  await expect(page.getByRole("article")).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("article")).toBeHidden();
});

test("reviewing the last alert on the last page goes back a page", async ({ page }) => {
  await visit(page, "alerts");
  await page.getByLabel("Minimum amount").fill("240"); // 21 alerts: one on page 2
  await expect(page.getByRole("button", { name: "To review 21" })).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.locator("main li a")).toHaveCount(1);
  await page.locator("main li a").click();
  await page.getByRole("article").getByRole("button", { name: "Not fraud" }).click();
  await expect(page.getByText("Page 1 of 1")).toBeVisible();
  await expect(page.locator("main li a")).toHaveCount(20);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("article")).toContainText("Undone");
});

test("examples and changes give a new score", async ({ page }) => {
  await visit(page, "try");
  const score = page.locator("p.text-5xl");
  await expect(score).toBeVisible();
  const before = await score.textContent();
  const example = page.getByRole("button", { name: /Sudden burst/ });
  await example.click();
  await expect(example).toHaveAttribute("aria-pressed", "true");
  await expect(score).not.toHaveText(before!);
  await page.getByLabel("Amount", { exact: true }).fill("-5");
  await expect(page.getByText("Amounts must be between")).toBeVisible();
  await page.getByLabel("Amount", { exact: true }).fill("12.5");
  await expect(score).toBeVisible();
  await expect(example).toHaveAttribute("aria-pressed", "false");
});

for (const format of ["csv", "json", "xlsx"]) {
  test(`check a ${format} file and download the results`, async ({ page, request }) => {
    const sample = await (await request.get(`/api/sample?format=${format}`)).body();
    await visit(page, "file");
    await page.getByLabel("File to check").setInputFiles({ name: `mine.${format}`, mimeType: "", buffer: sample });
    await expect(page.getByRole("heading", { name: /of 60 transactions flagged/ })).toBeVisible();
    const waiting = page.waitForEvent("download");
    const names = { csv: "CSV", json: "JSON", xlsx: "Excel" };
    await page.getByRole("button", { name: names[format as "csv"], exact: true }).click();
    const file = await waiting;
    expect(file.suggestedFilename()).toBe(`scored.${format}`);
    expect(readFileSync(await file.path()).length).toBeGreaterThan(500);
  });
}

test("problems in a file are explained, and its text is never run", async ({ page }) => {
  await visit(page, "file");
  const picker = page.getByLabel("File to check");
  const good = "2013-07-01,a,home,20";
  const bad = "2013-07-01,<img src=x onerror=window.hacked=1>,<script>window.hacked=1</script>,20";
  await picker.setInputFiles({
    name: "<img src=x onerror=window.hacked=1>.csv", mimeType: "",
    buffer: Buffer.from(["time,card,category,amount", good, bad].join("\n")),
  });
  await expect(page.getByText("Row 3: category is not one the model knows")).toBeVisible();
  await expect(page.getByRole("heading", { name: /of 1 transactions/ })).toBeVisible();
  expect(await page.evaluate(() => "hacked" in window)).toBe(false);

  await picker.setInputFiles({ name: "photo.png", mimeType: "", buffer: Buffer.from("x") });
  await expect(page.getByRole("alert")).toContainText("CSV, JSON or Excel");
  await picker.setInputFiles({ name: "big.csv", mimeType: "", buffer: Buffer.alloc(6 * 2 ** 20, "a") });
  await expect(page.getByRole("alert")).toContainText("larger than 5 MB");
});

test("a server problem is explained and can be retried", async ({ page }) => {
  await page.route("**/api/overview", (route) => route.abort());
  await visit(page);
  await expect(page.getByRole("alert")).toContainText("The server is not answering");
  await page.unroute("**/api/overview");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("dl")).toContainText("Transactions scored45");
});

test("light and dark follow the computer until the user chooses", async ({ page }) => {
  const dark = test.info().project.name.includes("dark");
  await visit(page);
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", dark ? "dark" : "light");
  await page.getByRole("button", { name: dark ? /^Light/ : /^Dark/ }).filter({ visible: true }).click();
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", dark ? "light" : "dark");
});

test("drift is shown in words", async ({ page }) => {
  await visit(page, "monitoring");
  await expect(page.getByRole("heading", { name: "The data has changed" })).toBeVisible();
  await expect(page.locator("main li").first()).toContainText("Hour of day▲ Changed");
});
