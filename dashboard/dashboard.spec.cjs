const { test, expect } = require("@playwright/test");
test.use({
  channel: "chrome",
  baseURL: "http://127.0.0.1:5173",
  viewport: { width: 1366, height: 900 },
});
test.setTimeout(180000);
test("trace a new delay through all six views and preserve the starting run", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.setDefaultTimeout(45000);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  const nav = (name) => page.locator('nav a[href="#' + name + '"]').click();
  await page.goto("/");
  await page.locator(".metrics,.two").first().waitFor();
  const original = await page.evaluate(() => localStorage.forgeRun);
  if (original) await click("Run simulation");
  await page.getByLabel("Demand seed").fill("17");
  await page.getByLabel("Supplier delay").fill("2");
  await click("Create simulation");
  await page.locator(".metrics").waitFor();
  await page.getByRole("status").waitFor({ state: "hidden" });
  const id = await page.evaluate(() => localStorage.forgeRun);
  console.log("Test run", id);
  expect(id).not.toBe(original);
  await click("View incidents");
  await page.getByText("2-day supplier delay").waitFor();
  await click("Trace dependencies");
  await page.locator(".map").waitFor();
  await page.screenshot({ path: "test-results/ontology.png" });
  await page.getByRole("button", { name: /replenishes/ }).click();
  await click("Order forecast");
  await page.getByLabel("Order filter").selectOption("Newly late");
  await page.getByText("Order forecast (39)").waitFor();
  await click("Compare recovery plans");
  await page.locator(".highlight").waitFor();
  await page.getByLabel("Budget ($)").fill("0");
  await click("Evaluate plans");
  await page.getByText("7 excluded strategies").waitFor();
  await page.getByText(/Order schedule/).click();
  await nav("lab");
  await page.getByLabel("Days to advance").fill("3");
  await click("Advance run");
  await page.getByText("Production log").waitFor();
  await nav("incidents");
  await click("Investigate email");
  await page
    .getByLabel("Supplier email")
    .fill(
      "From: Other <wrong@example.com>\nSubject: Missing PO\n\nCheck delivery.",
    );
  await click("Investigate message");
  await page.getByText("review", { exact: true }).waitFor();
  await nav("overview");
  if (original) {
    await page.getByLabel("Choose simulation run").selectOption(original);
    await page.getByRole("status").waitFor({ state: "hidden" });
    await page.locator(".metrics").waitFor();
    expect(await page.evaluate(() => localStorage.forgeRun)).toBe(original);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const view of [
    "overview",
    "incidents",
    "ontology",
    "impact",
    "recovery",
    "lab",
  ]) {
    await click("Toggle navigation");
    await nav(view);
    if (view === "recovery")
      await page.locator(".highlight,.empty").first().waitFor();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
    await page.screenshot({ path: "test-results/mobile-" + view + ".png" });
  }
  expect(errors).toEqual([]);
});
