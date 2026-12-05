import { chromium } from "/tmp/pwtest/node_modules/playwright/index.mjs";

const exe = process.env.CHROME_EXECUTABLE;
const b = await chromium.launch({
  headless: true,
  executablePath: exe,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const p = await b.newPage({ viewport: { width: 1480, height: 940 } });
p.on("console", (m) => console.log("[console]", m.type(), m.text().slice(0, 300)));
p.on("pageerror", (e) => console.log("[pageerror]", String(e).slice(0, 500)));
p.on("requestfailed", (r) => console.log("[reqfail]", r.method(), r.url().slice(0, 160), r.failure()?.errorText));
try {
  const resp = await p.goto("http://127.0.0.1:8100/%E7%AD%96%E7%95%A5%E9%A1%B5", {
    waitUntil: "domcontentloaded",
    timeout: 30000,
  });
  console.log("goto status:", resp?.status());
  await p.waitForTimeout(6000);
  console.log("url now:", p.url());
  console.log("title:", await p.title());
  const appHtml = await p.evaluate(() => document.getElementById("app")?.innerHTML?.length ?? -1);
  console.log("#app html length:", appHtml);
  const bodyText = await p.evaluate(() => document.body.innerText.slice(0, 800));
  console.log("body text:\n", bodyText);
  console.log("#half-listen count:", await p.locator("#half-listen").count());
  await p.screenshot({ path: "/workspace/scripts/shots/diag-policy.png", fullPage: true });
} catch (e) {
  console.log("DIAG ERROR:", e.message.split("\n").slice(0, 8).join("\n"));
  await p.screenshot({ path: "/workspace/scripts/shots/diag-error.png", fullPage: true }).catch(() => {});
}
await b.close();
