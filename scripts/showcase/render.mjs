// node render.mjs URLBASE META OUTDIR W H FRAMES : writes OUTDIR/f000.png ...
const { chromium } = await import(process.env.PLAYWRIGHT_CORE || "playwright-core");
import fs from "node:fs";
const [base, meta, out, W, H, N] = process.argv.slice(2);
const exe = process.env.CHROME;
const b = await chromium.launch({ executablePath: exe, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const p = await b.newPage({ viewport: { width: +W, height: +H } });
p.on("pageerror", (e) => console.error("pageerror", e.message));
await p.goto(`${base}/render.html?meta=${encodeURIComponent(meta)}&w=${W}&h=${H}`);
await p.waitForFunction(() => window.READY === true, null, { timeout: 120000 });
const dur = await p.evaluate(() => window.SHOW.duration);
fs.mkdirSync(out, { recursive: true });
for (let i = 0; i < +N; i++) {
  const t = +N > 1 ? dur * i / (+N - 1) : 0;
  const url = await p.evaluate((t) => window.SHOW.setTime(t), t);
  fs.writeFileSync(`${out}/f${String(i).padStart(3, "0")}.png`, Buffer.from(url.split(",")[1], "base64"));
}
console.log(JSON.stringify({ duration: dur, frames: +N }));
await b.close();
