// 半缓收口听法 —— 真实浏览器（Playwright + Chromium）全 UI 走查（修正版）。
// 依赖装在 /tmp/pwtest（独立工具目录），用绝对路径导入。
// 运行需带：LD_LIBRARY_PATH（chrome 解包库）、FONTCONFIG_FILE（中文字体）、
//          CHROME_EXECUTABLE（自带 Chromium）。
import { chromium } from "/tmp/pwtest/node_modules/playwright/index.mjs";
import { mkdirSync } from "node:fs";

const BASE = process.env.UI_BASE || "http://127.0.0.1:8100";
const SHOT_DIR = "/workspace/scripts/shots";
mkdirSync(SHOT_DIR, { recursive: true });

const checks = [];
function check(name, cond, detail = "") {
  checks.push({ name, ok: !!cond, detail: String(detail) });
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${detail ? `  | ${detail}` : ""}`);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const SHOT = async (p, name) => {
  await p.screenshot({ path: `${SHOT_DIR}/${name}.png`, fullPage: true }).catch(() => {});
};

const launchOpts = { headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] };
if (process.env.CHROME_EXECUTABLE) launchOpts.executablePath = process.env.CHROME_EXECUTABLE;
const browser = await chromium.launch(launchOpts);
let context = await browser.newContext({ viewport: { width: 1480, height: 940 }, locale: "zh-CN" });
let page = await context.newPage();
const pageErrors = [];
const consoleErrors = [];
const expectedConsoleErrors = [];
// beat7 会用 page.route 刻意制造一次策略接口 500 来验证前端退回；
// 该 500 会被 Chromium 记成一条控制台资源错误，属于测试注入而非应用缺陷。
let injectingPolicyFail = false;
function wirePage(p) {
  p.on("pageerror", (e) => pageErrors.push(String(e)));
  p.on("console", (m) => {
    if (m.type() === "error") {
      const rec = { text: m.text(), url: m.location()?.url || "" };
      if (injectingPolicyFail && POLICY_API_RE.test(rec.url) && /500/.test(rec.text)) {
        expectedConsoleErrors.push(rec);
      } else {
        consoleErrors.push(rec);
      }
    }
  });
}
wirePage(page);

async function freshPage() {
  await context.close().catch(() => {});
  context = await browser.newContext({ viewport: { width: 1480, height: 940 }, locale: "zh-CN" });
  page = await context.newPage();
  wirePage(page);
  return page;
}
// 所有中文路由一律百分号编码后直达；router.js 的守卫会把未匹配的编码路径归一化回中文路由。
async function goto(path) {
  const encoded = path.split("/").map((seg) => encodeURIComponent(seg)).join("/");
  await page.goto(`${BASE}${encoded}`, { waitUntil: "domcontentloaded", timeout: 30000 });
}
// 等待含指定文案的 .msg 出现并可见（旧写法 waitForSelector('.msg',{hasText}) 不生效）。
async function waitMsg(text, timeout = 12000) {
  await page.locator(".msg").filter({ hasText: text }).first().waitFor({ state: "visible", timeout });
}
async function apiJson(path) {
  return page.evaluate(async (p) => (await fetch(`/api${p}`)).json(), path);
}
async function rowByPayload(payload) {
  const rows = page.locator("tr[data-half-id]");
  const n = await rows.count();
  for (let i = 0; i < n; i++) {
    const r = rows.nth(i);
    const text = await r.innerText();
    if (text.includes(payload)) return r;
  }
  return null;
}
const cell = async (row, idx) => (await row.locator("td").nth(idx).innerText()).trim();
// 发起后 Half 页会先置提示再 await load() 重渲染，轮询等目标行出现，避免单次扫描抢跑。
async function waitRow(payload, timeout = 12000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const r = await rowByPayload(payload);
    if (r) return r;
    await sleep(150);
  }
  return null;
}

// beat7 用的策略接口拦截规则：正则与 handler 全程同一引用，保证 unroute 能精确摘除。
const POLICY_API_RE = /\/api\/(?:%E7%AD%96%E7%95%A5%E9%A1%B5|策略页)/i;
const policyFailHandler = async (route) => {
  if (route.request().method() === "POST") {
    await route.fulfill({
      status: 500,
      contentType: "application/json",
      body: JSON.stringify({ detail: "模拟保存中断" }),
    });
  } else {
    await route.continue();
  }
};

try {
  // ---------- 1. 策略页：新控件存在且独立于硬水位框 ----------
  console.log("\n[1] 策略页新控件");
  await goto("/策略页");
  await page.waitForSelector("#half-listen", { timeout: 20000 });
  const title = await page.locator("label.listen-control .listen-title").innerText();
  check("页面存在『半缓收口听法』控件标签", title.includes("半缓收口听法"), title);
  const tag = await page.locator("#half-listen").evaluate((el) => el.tagName);
  check("新控件是独立 select（不是硬水位数字框）", tag === "SELECT", tag);
  const opts = await page.locator("#half-listen option").allInnerTexts();
  check("两档恰为 跟起抄 / 跟现钉", JSON.stringify(opts) === JSON.stringify(["跟起抄", "跟现钉"]), opts);
  const hardTag = await page.locator("[data-testid=hard-water]").evaluate((el) => el.tagName);
  check("硬水位仍是单独的 number 输入框", hardTag === "INPUT", hardTag);
  check("默认档=跟起抄", await page.locator("#half-listen").inputValue() === "跟起抄");
  check("硬水位初始=种子 30", await page.locator("[data-testid=hard-water]").inputValue() === "30");
  await SHOT(page, "01-policy-control");

  // ---------- 2. 夹具起手数字：硬 30->10（depth=5<10） ----------
  console.log("\n[2] 策略页把起手硬水位设为 10");
  await page.locator("[data-testid=hard-water]").fill("10");
  await page.getByRole("button", { name: "保存策略" }).click();
  await waitMsg("策略已保存");
  check("保存后硬水位框保持 10", await page.locator("[data-testid=hard-water]").inputValue() === "10");
  let wm = await apiJson("/水位读");
  check("水位读起手：depth=5 hard=10 未触硬", wm.depth === 5 && wm.hard_water === 10 && wm.over_hard === false, JSON.stringify(wm));

  // ---------- 3. 半缓途真实发起三笔 ----------
  console.log("\n[3] 半缓途真实发起 半策己 / 乙半缓 / 半策半6");
  await goto("/半缓途");
  // 全新库首访时半缓表为空（三笔在本拍才发起），不能等 tr[data-half-id]。
  await page.waitForSelector('input[placeholder="如 半策己"]', { timeout: 15000 });
  const devInput = page.locator(".panel").first().locator('input[type="number"]');
  const payloadInput = page.getByPlaceholder("如 半策己");

  await payloadInput.fill("半策己");
  await page.getByRole("button", { name: "开始半缓" }).click();
  await waitMsg("已真实发起");
  let r1 = await waitRow("半策己");
  check("半策己行出现且态=进行中", !!r1 && (await cell(r1, 3)) === "进行中", r1 ? await r1.innerText() : "无行");
  check("半策己起手两格同屏：起手深度=5、起手硬=10",
    (await cell(r1, 4)) === "5" && (await cell(r1, 5)) === "10",
    `${await cell(r1, 4)} / ${await cell(r1, 5)}`);

  await devInput.fill("2");
  await payloadInput.fill("脊端乙另半缓");
  await page.getByRole("button", { name: "开始半缓" }).click();
  await waitMsg("已真实发起");
  const rB = await waitRow("脊端乙另半缓");
  check("脊端乙半缓发起且端名=脊端乙", !!rB && (await cell(rB, 1)) === "脊端乙" && (await cell(rB, 3)) === "进行中");

  await devInput.fill("1");
  await payloadInput.fill("半策半6");
  await page.getByRole("button", { name: "开始半缓" }).click();
  await waitMsg("已真实发起");
  const r6 = await waitRow("半策半6");
  check("半策半6发起且进行中（半截夹具）", !!r6 && (await cell(r6, 3)) === "进行中");
  await SHOT(page, "02-half-started");

  // ---------- 4. 拨跟起抄 + 硬调低到 5 => 触硬 ----------
  console.log("\n[4] 拨跟起抄，硬 10->5");
  await goto("/策略页");
  await page.waitForSelector("#half-listen");
  await page.selectOption("#half-listen", "跟起抄");
  await waitMsg("半缓收口听法已拨到");
  check("听法即时保存提示出现且档=跟起抄", await page.locator("#half-listen").inputValue() === "跟起抄");
  await page.locator("[data-testid=hard-water]").fill("5");
  await page.getByRole("button", { name: "保存策略" }).click();
  await waitMsg("策略已保存");
  await goto("/水位读");
  await page.waitForSelector("[data-testid=watermark-hard-state]");
  const hardState = await page.locator("[data-testid=watermark-hard-state]").innerText();
  const listenTag = await page.locator("[data-testid=watermark-listen]").innerText();
  const depthStat = await page.locator(".stat b").first().innerText();
  const hardStat = await page.locator(".stat").nth(2).locator("b").innerText();
  check("水位读：depth=5 / 硬=5 / 徽标=已触硬 / 听法=跟起抄",
    depthStat === "5" && hardStat === "5" && hardState.includes("触硬") && listenTag === "跟起抄",
    JSON.stringify({ depthStat, hardStat, hardState, listenTag }));
  await SHOT(page, "03-watermark-touch");

  // ---------- 5. 真实点击收口半策己 => 跟起抄成功 ----------
  console.log("\n[5] UI 收口半策己（跟起抄，现况触硬）");
  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  r1 = await rowByPayload("半策己");
  const id1 = await cell(r1, 0);
  await r1.getByTestId(`half-finish-${id1}`).click();
  await page.waitForFunction(
    () => {
      const rows = [...document.querySelectorAll("tr[data-half-id]")];
      const r = rows.find((x) => x.innerText.includes("半策己"));
      return r && r.innerText.includes("已收口");
    },
    { timeout: 10000 }
  );
  r1 = await rowByPayload("半策己");
  check("半策己最终态=已收口", (await cell(r1, 3)) === "已收口", await cell(r1, 3));
  check("收口格分记：收口硬=5、听法=跟起抄",
    (await cell(r1, 6)) === "5" && (await cell(r1, 7)) === "跟起抄",
    `${await cell(r1, 6)} / ${await cell(r1, 7)}`);
  const finishMsg = await page.locator(".msg").filter({ hasText: "收口完成" }).first().innerText().catch(() => "");
  check("收口提示按跟起抄放行且含数字", finishMsg.includes("跟起抄") && finishMsg.includes("5"), finishMsg);
  await SHOT(page, "04-half-closed-startcopy");

  // ---------- 6. 入缓条有新行 ----------
  console.log("\n[6] 入缓条核对新行");
  await goto("/入缓条");
  await page.waitForSelector("table tbody tr");
  const inRows = page.locator("table tbody tr");
  let directRow = null;
  const nIn = await inRows.count();
  for (let i = 0; i < nIn; i++) {
    const r = inRows.nth(i);
    if ((await r.innerText()).includes("半策己")) { directRow = r; break; }
  }
  check("入缓条存在半策己行：序6 / 脊端甲 / 在缓",
    !!directRow && (await directRow.locator("td").nth(0).innerText()) === "6"
    && (await directRow.locator("td").nth(1).innerText()) === "脊端甲"
    && (await directRow.locator("td").nth(3).innerText()) === "在缓",
    directRow ? await directRow.innerText() : "无");

  // ---------- 7. 硬水位保存失败（500 未确认）=> 前端快照退回 ----------
  console.log("\n[7] 保存失败退回");
  await goto("/策略页");
  await page.waitForSelector("#half-listen");
  await page.route(POLICY_API_RE, policyFailHandler);
  await page.locator("[data-testid=hard-water]").fill("99");
  injectingPolicyFail = true;
  await page.getByRole("button", { name: "保存策略" }).click();
  await page.waitForSelector(".msg.err", { timeout: 10000 });
  const rollbackMsg = await page.locator(".msg.err").first().innerText();
  check("失败提示声明数字已退回", rollbackMsg.includes("退回"), rollbackMsg);
  await sleep(300);
  check("硬水位输入框已快照退回 5", await page.locator("[data-testid=hard-water]").inputValue() === "5",
    await page.locator("[data-testid=hard-water]").inputValue());
  await page.unroute(POLICY_API_RE, policyFailHandler);
  injectingPolicyFail = false;
  const polTruth = await apiJson("/策略页");
  check("失败请求未生效：服务端硬水位仍=5、听法仍=跟起抄",
    polTruth.hard_water === 5 && polTruth.half_listen === "跟起抄", JSON.stringify(polTruth));
  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  const r6b = await rowByPayload("半策半6");
  check("半策半6随失败这一下停在进行中", !!r6b && (await cell(r6b, 3)) === "进行中");
  const rB2 = await rowByPayload("脊端乙另半缓");
  check("乙半缓仍进行中", !!rB2 && (await cell(rB2, 3)) === "进行中");

  // ---------- 8. 拨到对面跟现钉，整页关掉再进（新 context） ----------
  console.log("\n[8] 拨跟现钉 + 整页重进持久化");
  await goto("/策略页");
  await page.waitForSelector("#half-listen");
  await page.selectOption("#half-listen", "跟现钉");
  await waitMsg("已拨到「跟现钉」");
  check("控件拨到跟现钉", await page.locator("#half-listen").inputValue() === "跟现钉");
  await SHOT(page, "05-policy-nowpin");

  page = await freshPage(); // 整个页面/上下文关掉再进
  await goto("/策略页");
  await page.waitForSelector("#half-listen", { timeout: 20000 });
  check("整页重进后听法仍停在原档=跟现钉", await page.locator("#half-listen").inputValue() === "跟现钉",
    await page.locator("#half-listen").inputValue());
  check("重进后硬水位仍=5", await page.locator("[data-testid=hard-water]").inputValue() === "5");
  await goto("/水位读");
  await page.waitForSelector("[data-testid=watermark-listen]");
  check("重进后水位读听法徽标=跟现钉", (await page.locator("[data-testid=watermark-listen]").innerText()) === "跟现钉");

  // ---------- 9. 甲乙往返 ----------
  console.log("\n[9] 端名册甲乙往返");
  await goto("/端名册");
  await page.waitForSelector("table tbody tr");
  const devRows = page.locator("table tbody tr");
  const dn = await devRows.count();
  let rowYi = null, rowJia = null;
  for (let i = 0; i < dn; i++) {
    const t = await devRows.nth(i).innerText();
    if (t.includes("脊端乙")) rowYi = devRows.nth(i);
    if (t.includes("脊端甲")) rowJia = devRows.nth(i);
  }
  check("名册同时有脊端甲/乙", !!rowJia && !!rowYi);
  await rowYi.getByRole("button", { name: "标在线" }).click();
  await waitMsg("共 2 台");
  await rowJia.getByRole("button", { name: "标在线" }).click();
  await waitMsg("共 2 台");
  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  const r1b = await rowByPayload("半策己");
  check("甲乙往返后半策己结论还在：已收口/挂脊端甲/跟起抄",
    (await cell(r1b, 3)) === "已收口" && (await cell(r1b, 1)) === "脊端甲" && (await cell(r1b, 7)) === "跟起抄",
    await r1b.innerText());
  const rBb = await rowByPayload("脊端乙另半缓");
  check("名册往返后乙上半缓未被甲收口改态（仍进行中）", (await cell(rBb, 3)) === "进行中");
  await SHOT(page, "06-roster-roundtrip");

  // ---------- 10. 第二笔同构半缓（跟现钉），中途调硬，成败反转 ----------
  console.log("\n[10] 第二笔半缓：跟现钉反转");
  await goto("/策略页");
  await page.waitForSelector("#half-listen");
  check("第二笔前控件仍是跟现钉（未自己换档）", await page.locator("#half-listen").inputValue() === "跟现钉");
  await page.locator("[data-testid=hard-water]").fill("10");
  await page.getByRole("button", { name: "保存策略" }).click();
  await waitMsg("策略已保存");

  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  await page.locator(".panel").first().locator('input[type="number"]').fill("1");
  await page.getByPlaceholder("如 半策己").fill("第二笔半缓");
  await page.getByRole("button", { name: "开始半缓" }).click();
  await waitMsg("已真实发起");
  const r2 = await waitRow("第二笔半缓");
  check("第二笔发起格=起手深度6 / 起手硬10",
    (await cell(r2, 4)) === "6" && (await cell(r2, 5)) === "10" && (await cell(r2, 3)) === "进行中",
    `${await cell(r2, 4)} / ${await cell(r2, 5)}`);

  await goto("/策略页");
  await page.waitForSelector("#half-listen");
  const softInput = page.locator("label").filter({ hasText: "软水位" }).locator("input");
  await softInput.fill("1");
  await page.getByRole("button", { name: "保存策略" }).click();
  await waitMsg("策略已保存");
  check("只动软水位后：硬仍10、听法仍跟现钉",
    await page.locator("[data-testid=hard-water]").inputValue() === "10"
    && await page.locator("#half-listen").inputValue() === "跟现钉");

  for (const target of ["8", "6"]) {
    await page.locator("[data-testid=hard-water]").fill(target);
    await page.getByRole("button", { name: "保存策略" }).click();
    await waitMsg("策略已保存");
    check(`中途调硬到 ${target} 后听法不自换（仍跟现钉）`,
      await page.locator("#half-listen").inputValue() === "跟现钉"
      && await page.locator("[data-testid=hard-water]").inputValue() === target);
  }
  wm = await apiJson("/水位读");
  check("笔2收口前水位读 depth=6/hard=6 触硬", wm.depth === 6 && wm.hard_water === 6 && wm.over_hard === true, JSON.stringify(wm));
  await SHOT(page, "07-policy-mid2");

  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  let r2f = await rowByPayload("第二笔半缓");
  const id2 = await cell(r2f, 0);
  await r2f.getByTestId(`half-finish-${id2}`).click();
  await page.waitForFunction(
    () => {
      const rows = [...document.querySelectorAll("tr[data-half-id]")];
      const r = rows.find((x) => x.innerText.includes("第二笔半缓"));
      return r && r.innerText.includes("收口失败");
    },
    { timeout: 10000 }
  );
  r2f = await rowByPayload("第二笔半缓");
  check("笔2跟现钉收口=>终态收口失败（无进行中空壳）", (await cell(r2f, 3)) === "收口失败", await cell(r2f, 3));
  check("笔2格子：收口硬=6 / 听法=跟现钉",
    (await cell(r2f, 6)) === "6" && (await cell(r2f, 7)) === "跟现钉",
    `${await cell(r2f, 6)} / ${await cell(r2f, 7)}`);
  check("笔2失败行不再有收口按钮（终态）", (await r2f.getByRole("button", { name: "收口提交" }).count()) === 0);
  const failMsg = await page.locator(".msg.err").filter({ hasText: "收口未通过" }).first().innerText().catch(() => "");
  check("页面红色裁决提示含跟现钉触硬", failMsg.includes("跟现钉") && failMsg.includes("触硬"), failMsg);
  await SHOT(page, "08-half-second-failed");

  await goto("/入缓条");
  await page.waitForSelector("table tbody tr");
  const hasSecond = await page.evaluate(() => document.body.innerText.includes("第二笔半缓"));
  check("入缓条页正文不含『第二笔半缓』（未写入）", !hasSecond);

  // ---------- 11. 直入6甲 UI 对照（当前跟现钉+触硬，走当下硬） ----------
  console.log("\n[11] UI 对照直入");
  await goto("/入缓条");
  await page.waitForSelector("input[placeholder='如 温22.1']");
  await page.getByPlaceholder("如 温22.1").fill("直入6甲");
  await page.getByRole("button", { name: "写入入缓" }).click();
  await waitMsg("硬水位丢弃");
  const directMsg = await page.locator(".msg").first().innerText();
  check("直入6甲按当下硬水位被丢弃（另袋，不经半缓控件）", directMsg.includes("硬水位丢弃"), directMsg.slice(0, 160));
  await SHOT(page, "09-ingest-direct");

  // ---------- 12. 最终整页重进总对账 ----------
  console.log("\n[12] 最终重进对账");
  page = await freshPage();
  await goto("/策略页");
  await page.waitForSelector("#half-listen", { timeout: 20000 });
  check("终态重进：听法仍=跟现钉、硬=6",
    await page.locator("#half-listen").inputValue() === "跟现钉"
    && await page.locator("[data-testid=hard-water]").inputValue() === "6");
  await goto("/半缓途");
  await page.waitForSelector("tr[data-half-id]");
  const rf1 = await rowByPayload("半策己");
  const rf2 = await rowByPayload("第二笔半缓");
  const rf6 = await rowByPayload("半策半6");
  const rfB = await rowByPayload("脊端乙另半缓");
  check("重进对账 半策己=已收口/跟起抄/起10收5",
    (await cell(rf1, 3)) === "已收口" && (await cell(rf1, 7)) === "跟起抄"
    && (await cell(rf1, 5)) === "10" && (await cell(rf1, 6)) === "5");
  check("重进对账 第二笔=收口失败/跟现钉/起10收6",
    (await cell(rf2, 3)) === "收口失败" && (await cell(rf2, 7)) === "跟现钉"
    && (await cell(rf2, 5)) === "10" && (await cell(rf2, 6)) === "6");
  check("重进对账 半策半6=进行中；乙半缓=进行中",
    (await cell(rf6, 3)) === "进行中" && (await cell(rfB, 3)) === "进行中");
  await SHOT(page, "10-final-half-reopen");

  // ---------- 浏览器错误对账（资源噪声过滤） ----------
  const appConsoleErrors = consoleErrors.filter((e) => {
    const blob = `${e.text} ${e.url}`;
    if (/favicon|fonts\.(googleapis|gstatic)/i.test(blob)) return false;
    if (/Failed to load resource/i.test(e.text) && !/\/(api|src)\//.test(e.url)) return false;
    return true;
  });
  if (consoleErrors.length) {
    console.log("  [collected console errors]");
    for (const e of consoleErrors.slice(0, 12)) console.log("   -", e.text.slice(0, 150), "@", e.url.slice(0, 150));
  }
  if (expectedConsoleErrors.length) {
    console.log("  [expected injected console errors (beat7 500)]");
    for (const e of expectedConsoleErrors.slice(0, 4)) console.log("   *", e.text.slice(0, 150), "@", e.url.slice(0, 150));
  }
  check("浏览器无未捕获 JS 异常", pageErrors.length === 0, pageErrors.slice(0, 3).join(" || "));
  check("控制台无应用级错误（favicon/外部字体/beat7 注入500 已归因）",
    appConsoleErrors.length === 0, appConsoleErrors.slice(0, 3).map((e) => `${e.text} @ ${e.url}`).join(" || "));
} catch (e) {
  check("浏览器走查脚本异常", false, e.stack || String(e));
  await SHOT(page, "99-error").catch(() => {});
} finally {
  await browser.close().catch(() => {});
}

const failed = checks.filter((c) => !c.ok);
console.log(`\n== 浏览器走查结果：${checks.length - failed.length} 通过 / ${failed.length} 失败 ==`);
if (failed.length) {
  for (const f of failed) console.log("  FAIL -", f.name, "|", f.detail);
  process.exit(1);
}
console.log("浏览器全 UI 走查全部通过 ✅  截图目录:", SHOT_DIR);
process.exit(0);
