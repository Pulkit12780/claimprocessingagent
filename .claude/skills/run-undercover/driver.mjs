// Headless driver for the UnderCover dashboard.
//
// Usage (from the repo root, with `npm run dev` already serving):
//   node .claude/skills/run-undercover/driver.mjs <<'EOF'
//   nav /
//   wait-for text=Backend: up
//   screenshot home
//   text main
//   errors
//   EOF
//
// Reads one command per line from stdin. Screenshots go to $SHOTS
// (default: .claude/skills/run-undercover/shots/). Exits non-zero if a
// command fails, so a script of commands doubles as a smoke test.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const SHOTS = process.env.SHOTS ?? join(dirname(fileURLToPath(import.meta.url)), "shots");
mkdirSync(SHOTS, { recursive: true });

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const consoleErrors = [];
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
page.on("pageerror", (e) => consoleErrors.push(String(e)));
page.on("requestfailed", (r) => consoleErrors.push(`request failed: ${r.url()}`));

const locate = (sel) =>
  sel.startsWith("text=") ? page.getByText(sel.slice(5)) : page.locator(sel);

const commands = {
  nav: async (path = "/") => page.goto(new URL(path, BASE).href),
  "wait-for": async (sel) => locate(sel).first().waitFor({ timeout: 15000 }),
  click: async (sel) => locate(sel).first().click(),
  fill: async (rest) => {
    const [sel, ...value] = rest.split(" ");
    await locate(sel).first().fill(value.join(" "));
  },
  press: async (key) => page.keyboard.press(key),
  text: async (sel = "body") => console.log(await locate(sel).first().innerText()),
  eval: async (js) => console.log(JSON.stringify(await page.evaluate(js))),
  screenshot: async (name = `shot-${Date.now()}`) => {
    const file = join(SHOTS, `${name}.png`);
    await page.screenshot({ path: file, fullPage: true });
    console.log(file);
  },
  errors: async () => {
    console.log(consoleErrors.length ? consoleErrors.join("\n") : "no console errors");
    if (consoleErrors.length) process.exitCode = 1;
  },
};

let failed = false;
for await (const raw of createInterface({ input: process.stdin })) {
  const line = raw.trim();
  if (!line || line.startsWith("#")) continue;
  const [cmd, ...rest] = line.split(" ");
  const fn = commands[cmd];
  if (!fn) {
    console.error(`unknown command: ${cmd} (try: ${Object.keys(commands).join(", ")})`);
    failed = true;
    break;
  }
  try {
    console.log(`> ${line}`);
    await fn(rest.join(" ") || undefined);
  } catch (e) {
    console.error(`FAILED: ${line}\n${e.message.split("\n")[0]}`);
    failed = true;
    break;
  }
}
await browser.close();
if (failed) process.exit(1);
