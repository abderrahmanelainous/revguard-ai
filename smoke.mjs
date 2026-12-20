import { chromium } from "playwright-core";
import { strict as assert } from "node:assert";
import fs from "node:fs";
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  page.on("pageerror", (e) => console.log("UI error", e.message));
  await page.goto("http://127.0.0.1:8766");
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  for (let k of ["A", "B"])
    for (let t of ["pdf", "csv"])
      await page
        .locator('input[name="' + (t === "pdf" ? "" : "rows") + k + '"]')
        .setInputFiles("fixtures/" + k + "." + t);
  await click("Compare releases →");
  await page.locator(".row").first().waitFor();
  for (let [width, height] of [
    [1440, 900],
    [1280, 800],
    [1024, 768],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.waitForLoadState("networkidle");
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await page.screenshot({ path: "fixtures/desk" + width + ".png" });
    await page.locator(".row").filter({ hasText: "mismatch" }).click();
    await page.locator("dialog[open]").waitFor();
    await click("Close");
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await click("Overlay");
  assert.equal(await page.locator("svg image").count(), 2);
  await click("Split");
  await page.locator(".row").filter({ hasText: "width" }).first().click();
  await click("Zoom to source");
  await page.getByLabel("Reviewer").fill("Fixture reviewer");
  await page.getByLabel("Reason or correction").fill("Synthetic review test");
  await click("Correct");
  await page.locator("dialog").waitFor({ state: "hidden" });
  await click("Verify");
  await page.getByLabel("Search PDFs").fill("D02");
  await click("Search PDFs");
  await page.getByText(/A p.1/).first().waitFor();
  await click("Report");
  await page.getByText(/Synthetic review test/).waitFor();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("a").first().click(),
  ]);
  assert(
    JSON.parse(fs.readFileSync(await download.path())).label.includes("DRAFT"),
  );
  console.log(
    "Four sizes, upload, overlay, correction, search and draft passed",
  );
} finally {
  await browser.close();
}
