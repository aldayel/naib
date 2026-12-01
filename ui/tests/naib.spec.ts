// End-to-end tests of the built UI against the real backend with the scripted "fake"
// model (see playwright.config.ts). They also save the screenshots kept in docs/ui/.
import { expect, test, type Page } from "@playwright/test";

const SHOTS = "../docs/ui";
const QUESTION = "ما التزامات المشتري عند التأخر في سداد ثمن البضاعة؟";
const FACTS = "ورّدت المدعية بضاعة للمدعى عليها بموجب عقد توريد، وتأخرت المدعى عليها في سداد باقي الثمن.";

async function shot(page: Page, name: string) {
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

/** Pick a use case, type the input and press the run button. */
async function start(page: Page, useCase: string, text: string) {
  await page.getByRole("radio", { name: useCase }).check();
  await page.locator("#main-input").fill(text);
  await page.getByRole("button", { name: "تشغيل" }).click();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/#/workspace");
});

test("(e) the mode toggle is visible in evaluation mode", async ({ page }) => {
  await expect(page.getByRole("radio", { name: "الوكيل" })).toBeChecked();
  await expect(page.getByRole("radio", { name: "سير العمل الثابت" })).toBeVisible();
  // A memo needs a completed brief first: the page explains that instead of a text box.
  await page.getByRole("radio", { name: "مسودة مذكرة" }).check();
  await expect(page.getByTestId("needs-brief")).toBeVisible();
});

// The test backend runs without access codes, so this test fakes the two answers the page
// asks for (/config and /api/session). It checks the page only; the backend rules are
// checked in tests/integration/test_auth.py.
test("(f) the access-code screen: wrong code, student view, logout", async ({ page }) => {
  await page.route("**/config", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), auth_required: true } });
  });
  await page.route("**/api/session", (route) =>
    route.request().headers()["authorization"] === "Bearer student-code"
      ? route.fulfill({ json: { role: "student" } })
      : route.fulfill({ status: 401, json: { detail: "wrong code" } }),
  );
  await page.reload(); // same URL as beforeEach: only a reload makes the page ask /config again

  const code = page.getByLabel("رمز الدخول");
  await expect(code).toBeVisible();
  await expect(page.locator("#main-input")).toHaveCount(0);

  await code.fill("not-the-code");
  await page.getByRole("button", { name: "دخول" }).click();
  await expect(page.getByRole("alert")).toHaveText("رمز الدخول غير صحيح.");

  await code.fill("student-code");
  await page.getByRole("button", { name: "دخول" }).click();
  await expect(page.getByTestId("role")).toContainText("طالب");
  await expect(page.getByRole("radio", { name: "سؤال بحثي" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "مسودة مذكرة" })).toHaveCount(0);

  await page.reload(); // the code is kept for this tab
  await expect(page.getByTestId("role")).toContainText("طالب");

  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page.getByLabel("رمز الدخول")).toBeVisible();
});

test("(a) UC-1 shows tool-call cards, the gate report and cited claims", async ({ page }) => {
  await page.locator("#main-input").fill(QUESTION);
  await shot(page, "01-input");
  await page.getByRole("button", { name: "تشغيل" }).click();

  await expect(page.getByTestId("tool-card").first()).toBeVisible();
  await shot(page, "02-live-trace");
  await expect(page.getByTestId("gate-report")).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("اكتملت المهمة");
  expect(await page.getByTestId("tool-card").count()).toBeGreaterThanOrEqual(2);
  await expect(page.getByTestId("claim").first()).toBeVisible();
  await expect(page.getByTestId("citation-chip").first()).toBeVisible();
  await expect(page.getByTestId("disclaimer")).toContainText("يتطلب مراجعة المحامي");
  await shot(page, "03-answer-chips");
});

test("(b) a citation chip opens the source with the quote highlighted", async ({ page }) => {
  await start(page, "سؤال بحثي", "ما مدة تقادم الدعوى التجارية؟");
  const chip = page.getByTestId("citation-chip").first();
  await chip.click();

  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const highlight = page.getByTestId("source-highlight");
  await expect(highlight).toBeInViewport();
  expect((await highlight.innerText()).trim().length).toBeGreaterThan(5);
  await shot(page, "04-source-highlight");

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(chip).toBeFocused(); // focus returns to the chip that opened the viewer
});

test("(c) UC-2 with [اسأل] pauses with a question; answering resumes to completion", async ({ page }) => {
  await start(page, "ملخص قضية", `${FACTS} [اسأل]`);
  const card = page.getByTestId("question-card");
  await expect(card).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("متوقفة بانتظار إجابة المحامي");
  await shot(page, "05-ask-lawyer");

  await card.getByRole("button", { name: "نعم" }).click();
  await expect(page.getByRole("status")).toHaveText("اكتملت المهمة");
  await expect(card).toBeHidden();
  await expect(page.getByTestId("gate-report")).toBeVisible();
  await expect(page.getByTestId("claim").first()).toBeVisible();
});

test("(d) UC-3 memo: export is disabled until all four sections are approved", async ({ page }) => {
  await start(page, "ملخص قضية", FACTS);
  await page.getByRole("button", { name: "صياغة مذكرة من هذا الملخص" }).click();
  await expect(page.locator("#main-input")).toBeFocused();
  await page.locator("#main-input").fill("نطلب إلزام المدعى عليها بسداد باقي الثمن.");
  await page.getByRole("button", { name: "تشغيل" }).click();

  const exportButton = page.getByRole("button", { name: "تصدير DOCX" });
  await expect(page.getByTestId("memo-card")).toBeVisible();
  await expect(exportButton).toBeDisabled();
  await expect(page.getByTestId("disclaimer").last()).toContainText("يتطلب مراجعة المحامي");
  await shot(page, "06-memo-approval");

  for (let approved = 1; approved <= 4; approved++) {
    await page.getByRole("button", { name: "اعتماد", exact: true }).click();
    await expect(page.locator(".steps li.approved")).toHaveCount(approved);
  }
  await expect(exportButton).toBeEnabled();
  await shot(page, "07-export-enabled");

  const download = page.waitForEvent("download");
  await exportButton.click();
  expect((await download).suggestedFilename()).toMatch(/\.docx$/);
});

test("(g) the other pages: home, history, library and evaluation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /بحث قانوني موثَّق/ })).toBeVisible();
  await expect(page.locator(".stat strong").first()).not.toHaveText("—");
  await shot(page, "08-home");

  // An example on the home page fills the workspace.
  await page.getByRole("button", { name: "جرّب هذا المثال" }).first().click();
  await expect(page.locator("#main-input")).toHaveValue(/المحكمة التجارية/);
  await page.getByRole("button", { name: "تشغيل" }).click();
  await expect(page.getByText("اكتملت المهمة")).toBeVisible();

  // The run just made is first in the history and reopens in the workspace.
  await page.getByRole("link", { name: "السجل", exact: true }).click();
  const first = page.locator(".history li > a:first-child").first();
  await expect(first).toContainText("المحكمة التجارية");
  await shot(page, "09-history");
  await first.click();
  await expect(page.locator(".run-id")).toBeVisible();
  await expect(page.locator(".claims li").first()).toBeVisible();

  await page.getByRole("link", { name: "الأنظمة", exact: true }).click();
  await page.locator(".law-list button").first().click();
  await expect(page.locator(".articles li").first()).toBeVisible();
  await shot(page, "10-library");

  await page.getByRole("navigation", { name: "الصفحات" }).getByRole("link", { name: "التقييم" }).click();
  await expect(page.getByRole("heading", { name: "الخلاصة" })).toBeVisible();
  await expect(page.locator(".items tbody tr")).toHaveCount(44);
  await shot(page, "11-eval");
});

test("(h) audit, judgments, dashboard and about", async ({ page }) => {
  await page.goto("/#/workspace");
  await start(page, "سؤال بحثي", QUESTION);
  await expect(page.getByText("اكتملت المهمة")).toBeVisible();

  // The audit of the run just made: one timeline step per tool call, full result on demand.
  await page.getByRole("link", { name: "سجل التدقيق" }).click();
  await expect(page.locator(".timeline > li")).toHaveCount(2);
  await page.locator(".step-head").first().click();
  await expect(page.locator(".step-detail pre").first()).toContainText("query");
  await expect(page.getByRole("heading", { name: "بوابة الاستشهادات" })).toBeVisible();
  await shot(page, "12-audit");

  await page.getByRole("link", { name: "الأحكام", exact: true }).click();
  const results = page.locator(".judgment-results li button");
  if ((await results.count()) > 0) {
    await results.first().click();
    await expect(page.locator(".judgment-section").first()).toBeVisible();
  }
  await shot(page, "13-judgments");

  await page.getByRole("link", { name: "الإحصاءات" }).click();
  await expect(page.locator(".stat strong").first()).not.toHaveText("0");
  await expect(page.locator(".hbar").first()).toBeVisible();
  await shot(page, "14-dashboard");

  await page.getByRole("link", { name: "عن المشروع" }).click();
  await expect(page.locator(".adr")).toHaveCount(10);
  await shot(page, "15-about");
});
