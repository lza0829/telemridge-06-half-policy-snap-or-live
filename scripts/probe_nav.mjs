// 导航探针：区分「基础应用渲染问题」与「编码路由守卫/Policy 页问题」。
// 用法：LD_LIBRARY_PATH=... CHROME_EXECUTABLE=... node probe_nav.mjs
import { chromium } from "/tmp/pwtest/node_modules/playwright/index.mjs";

const exe = process.env.CHROME_EXECUTABLE;
const WATCHDOG = setTimeout(() => {
  console.log("!! watchdog hard exit");
  process.exit(3);
}, 60000);
WATCHDOG.unref?.();

const browser = await chromium.launch({
  headless: true,
  executablePath: exe,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});

async function probe(label, url) {
  const page = await browser.newPage({ viewport: { width: 1480, height: 940 } });
  let navs = 0;
  let consoleMsgs = 0;
  page.on("framenavigated", (f) => {
    if (f === page.mainFrame()) {
      navs++;
      console.log(`[${label}] framenavigated #${navs} -> ${f.url().slice(0, 120)}`);
    }
  });
  page.on("console", (m) => {
    consoleMsgs++;
    const t = m.text().slice(0, 200);
    if (m.type() === "error" || m.type() === "warning")
      console.log(`[${label}][console.${m.type()}] ${t}`);
  });
  page.on("pageerror", (e) => console.log(`[${label}][pageerror] ${String(e).slice(0, 300)}`));
  page.on("requestfailed", (r) =>
    console.log(`[${label}][reqfail] ${r.method()} ${r.url().slice(0, 120)} ${r.failure()?.errorText}`)
  );

  try {
    const resp = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 20000 });
    console.log(`[${label}] goto status=${resp?.status()} consoleMsgs=${consoleMsgs}`);
  } catch (e) {
    console.log(`[${label}] goto ERROR: ${String(e).split("\n")[0]}`);
  }

  // 观察 8 秒，统计导航抖动
  await new Promise((r) => setTimeout(r, 8000));
  console.log(`[${label}] after 8s: navs=${navs} url=${page.url().slice(0, 120)}`);

  // 带超时的读取，避免渲染线程忙时永久挂起
  const read = (expr) =>
    Promise.race([
      page.evaluate(expr),
      new Promise((_, rej) => setTimeout(() => rej(new Error("evaluate-timeout")), 6000)),
    ]).catch((e) => `<<${e.message}>>`);

  const appLen = await read(() => document.getElementById("app")?.innerHTML?.length ?? -1);
  const listenCount = await read(() => document.querySelectorAll("#half-listen").length);
  const bodyHead = await read(() => document.body.innerText.replace(/\s+/g, " ").slice(0, 300));
  console.log(`[${label}] #app len=${appLen} #half-listen=${listenCount}`);
  console.log(`[${label}] body: ${bodyHead}`);
  await page.screenshot({ path: `/workspace/scripts/shots/probe-${label}.png`, fullPage: false }).catch((e) =>
    console.log(`[${label}] screenshot failed: ${e.message.split("\n")[0]}`)
  );
  await page.close().catch(() => {});
  return { navs, appLen, listenCount };
}

console.log("=== Test A: root / ===");
await probe("root", "http://127.0.0.1:8100/");
console.log("=== Test B: encoded /策略页 ===");
await probe("policy-enc", "http://127.0.0.1:8100/%E7%AD%96%E7%95%A5%E9%A1%B5");
console.log("=== Test C: raw chinese /半缓途 via goto raw ===");
await probe("half-raw", "http://127.0.0.1:8100/半缓途");

await browser.close();
clearTimeout(WATCHDOG);
console.log("PROBE DONE");
process.exit(0);
