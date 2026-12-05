// 探针2：对比「根路径 + 应用内点击导航」与「编码深链 + 守卫归一」两条进入策略页的路径。
// 带看门狗与超时截图，避免渲染线程异常时永久挂起。
import { chromium } from "/tmp/pwtest/node_modules/playwright/index.mjs";

const exe = process.env.CHROME_EXECUTABLE;
const BASE = "http://127.0.0.1:8100";
const WATCHDOG = setTimeout(() => {
  console.log("!! watchdog hard exit");
  process.exit(3);
}, 90000);
WATCHDOG.unref?.();

const browser = await chromium.launch({
  headless: true,
  executablePath: exe,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});

function attach(page, label) {
  let t0 = Date.now();
  page.on("console", (m) => {
    const tag = m.type() === "error" || m.type() === "warning" ? `[${m.type()}]` : "";
    console.log(`  +${Date.now() - t0}ms ${label} console${tag}: ${m.text().slice(0, 220)}`);
  });
  page.on("pageerror", (e) => console.log(`  +${Date.now() - t0}ms ${label} [pageerror] ${String(e).slice(0, 300)}`));
  page.on("requestfailed", (r) =>
    console.log(`  +${Date.now() - t0}ms ${label} [reqfail] ${r.method()} ${r.url().slice(0, 110)} ${r.failure()?.errorText}`)
  );
}

async function evalWithTimeout(page, fn, ms = 6000) {
  return Promise.race([
    page.evaluate(fn),
    new Promise((_, rej) => setTimeout(() => rej(new Error("eval-timeout")), ms)),
  ]).catch((e) => `<<${e.message}>>`);
}

async function shot(page, name) {
  await Promise.race([
    page.screenshot({ path: `/workspace/scripts/shots/${name}.png`, fullPage: true }),
    new Promise((_, rej) => setTimeout(() => rej(new Error("shot-timeout")), 12000)),
  ]).then(() => console.log(`  screenshot ${name}.png ok`)).catch((e) => console.log(`  screenshot ${name} FAILED: ${e.message}`));
}

// ---------- Test 1: 根路径 -> 点击侧栏「策略页」 ----------
{
  const label = "click-nav";
  const page = await browser.newPage({ viewport: { width: 1480, height: 1000 } });
  attach(page, label);
  console.log("=== T1: root then click 策略页 ===");
  await page.goto(BASE + "/", { waitUntil: "domcontentloaded", timeout: 20000 });
  await page.waitForSelector("nav a", { timeout: 15000 });
  console.log("  nav links:", await page.locator("nav a").count());
  const link = page.getByRole("link", { name: "策略页", exact: true });
  console.log("  exact link count:", await link.count());
  await link.click();
  try {
    await page.waitForSelector("#half-listen", { timeout: 15000 });
    console.log("  #half-listen APPEARED after click");
  } catch (e) {
    console.log("  waitForSelector #half-listen FAILED:", e.message.split("\n")[0]);
  }
  await new Promise((r) => setTimeout(r, 2500));
  console.log("  url:", page.url());
  console.log("  listen value:", await evalWithTimeout(page, () => document.querySelector("#half-listen")?.value ?? null));
  console.log("  options:", await evalWithTimeout(page, () => [...document.querySelectorAll("#half-listen option")].map((o) => o.value)));
  console.log("  hard value:", await evalWithTimeout(page, () => document.querySelector('[data-testid=hard-water]')?.value ?? null));
  console.log("  body textContent head:", await evalWithTimeout(page, () => (document.body.textContent || "").replace(/\s+/g, " ").slice(0, 400)));
  console.log("  perf now:", await evalWithTimeout(page, () => Math.round(performance.now())));
  await shot(page, "probe2-click-policy");
  await page.close().catch(() => {});
}

// ---------- Test 2: 编码深链直接打开 ----------
{
  const label = "deep-enc";
  const page = await browser.newPage({ viewport: { width: 1480, height: 1000 } });
  attach(page, label);
  console.log("=== T2: encoded deep link /%E7%AD%96%E7%95%A5%E9%A1%B5 ===");
  try {
    await page.goto(BASE + "/%E7%AD%96%E7%95%A5%E9%A1%B5", { waitUntil: "domcontentloaded", timeout: 20000 });
    console.log("  goto returned");
  } catch (e) {
    console.log("  goto ERROR:", String(e).split("\n")[0]);
  }
  try {
    await page.waitForSelector("#half-listen", { timeout: 12000 });
    console.log("  #half-listen APPEARED on deep link");
  } catch (e) {
    console.log("  waitForSelector #half-listen FAILED:", e.message.split("\n")[0]);
  }
  await new Promise((r) => setTimeout(r, 2000));
  console.log("  url:", page.url());
  console.log("  app len:", await evalWithTimeout(page, () => document.getElementById("app")?.innerHTML?.length ?? -1));
  console.log("  listen count:", await evalWithTimeout(page, () => document.querySelectorAll("#half-listen").length));
  await shot(page, "probe2-deep-policy");
  await page.close().catch(() => {});
}

await browser.close().catch(() => {});
clearTimeout(WATCHDOG);
console.log("PROBE2 DONE");
process.exit(0);
