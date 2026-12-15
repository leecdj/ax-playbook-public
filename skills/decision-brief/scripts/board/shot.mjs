// 결정판 그림 찍기: 가짜 자료 화면이나 시안 HTML 을 머리 없는 크롬으로 찍는다. 외부 꾸러미 없음(Node 22+ 의 WebSocket).
//
//   node shot.mjs <주소|HTML 파일> <나갈.png|.jpg|.webp> [고르개 …]
//   node shot.mjs <HTML 폴더> <나갈 폴더> [고르개 …]        폴더 안 *.html 을 같은 이름 .png 로 모두(크롬 한 번)
//
// 고르개:
//   --w 1280 --h 900 --scale 2 --wait 1200   창 크기 · 배율 · 읽은 뒤 기다림(ms)
//   --sel ".mock" [--pad 0]                  그 요소만 잘라 찍는다(없으면 페이지 전체)
//   --clip x,y,w,h                           그 자리만
//   --mark ".칸@1" (여러 번)                 그 요소에 빨간 테두리와 번호 ①. 번호를 빼면 테두리만
//   --ls key=value (여러 번)                 읽기 전에 localStorage 에 넣는다(가짜 계정 고르기 등)
//   --pre 파일|글                             읽기 전에 넣을 스크립트(가짜 window.claude 등)
//   --eval "자바스크립트" [--dump 파일]       읽은 뒤 돌릴 식. 값은 --dump 파일에(없으면 한 줄로 찍음)
//   --max-kb 150                             넘으면 배율을 줄여 다시 찍는다(결정판 그림 한 장 150KB 안팎)
//   --mobile                                 휴대폰 흉내
//   --deny-ports 8901,8902                   이 포트는 찍지 않는다(고객 자료 화면). SHOT_DENY_PORTS 와 설정도 함께
//
// 고객 자료 화면은 찍지 않는다(D73): 가짜 자료 서버와 file:// 시안만. 막는 것은
//   ① --deny-ports · SHOT_DENY_PORTS · <고객 폴더>/.claude/decision-board.json 의 shot_deny_ports
//   ② <고객 폴더>/.claude/protected-paths.txt 아래의 파일
// 크롬: CHROME 환경 변수, 없으면 흔한 자리. 끝 코드: 0 찍음, 1 실패, 2 찍지 않는 자리.
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path"; import { pathToFileURL, fileURLToPath } from "node:url";

const REPEAT = new Set(["mark", "ls"]), BOOL = new Set(["mobile"]);
export function parseArgs(argv) {
  const pos = [], opt = { w: 1280, h: 900, scale: 2, wait: 1200, pad: 0, mark: [], ls: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) { pos.push(a); continue; }
    const k = a.slice(2);
    if (BOOL.has(k)) { opt[k] = true; continue; }
    const v = argv[++i];
    if (v === undefined) throw new Error(a + " 다음에 값이 없습니다");
    if (REPEAT.has(k)) opt[k].push(v); else opt[k] = v;
  }
  for (const k of ["w", "h", "scale", "wait", "pad"]) opt[k] = Number(opt[k]);
  if (opt["max-kb"]) opt.maxKb = Number(opt["max-kb"]);
  return { pos, opt };
}

export function findRoot(start) {
  let d = path.resolve(start);
  for (;;) {
    if (fs.existsSync(path.join(d, ".claude", "decision-board.json")) || fs.existsSync(path.join(d, ".git"))) return d;
    const up = path.dirname(d); if (up === d) return null; d = up;
  }
}

function readLines(p) {
  try { return fs.readFileSync(p, "utf8").split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#") && !/<[^<>]*>/.test(l)); }
  catch { return []; }
}

// 찍지 않는 자리면 까닭, 아니면 null
export function refuse(url, opt, root, env = process.env) {
  const ports = new Set();
  const add = (s) => String(s || "").split(",").map((x) => x.trim()).filter(Boolean).forEach((x) => ports.add(String(Number(x))));
  add(opt["deny-ports"]); add(env.SHOT_DENY_PORTS);
  if (root) { try { (JSON.parse(fs.readFileSync(path.join(root, ".claude", "decision-board.json"), "utf8")).shot_deny_ports || []).forEach((p) => add(p)); } catch {} }
  let u; try { u = new URL(url); } catch { return "주소 꼴이 아닙니다: " + url; }
  if (/^https?:$/.test(u.protocol) && u.port && ports.has(u.port)) return "이 포트는 찍지 않습니다(고객 자료 화면): " + u.port;
  if (u.protocol === "file:" && root) {
    const f = path.resolve(fileURLToPath(u)).normalize("NFC");
    for (const r of readLines(path.join(root, ".claude", "protected-paths.txt"))) {
      const rr = path.resolve(r.replace(/^~(?=\/|$)/, os.homedir())).normalize("NFC").replace(/\/+$/, "");
      if (f === rr || f.startsWith(rr + "/")) return "고객 원본 자리의 파일은 찍지 않습니다";
    }
  }
  return null;
}

export function toURL(x) { return /^(https?|file):/.test(x) ? x : pathToFileURL(path.resolve(x)).href; }

function findChrome() {
  const c = [process.env.CHROME, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"];
  for (const p of c) if (p && fs.existsSync(p)) return p;
  for (const n of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]) {
    const r = spawnSync("which", [n], { encoding: "utf8" }); if (r.status === 0 && r.stdout.trim()) return r.stdout.trim();
  }
  return null;
}

// 빨간 테두리와 번호(시안 · 결정판 그림과 같은 꼴). 페이지 안에서 돈다.
const MARK_JS = (marks) => `(()=>{const M=${JSON.stringify(marks)};const miss=[];
for(const m of M){const at=m.lastIndexOf("@");const sel=at>0?m.slice(0,at):m;const n=at>0?m.slice(at+1):"";
const e=document.querySelector(sel);if(!e){miss.push(sel);continue}const b=e.getBoundingClientRect();
const box=document.createElement("div");box.setAttribute("data-shot-mark","");
Object.assign(box.style,{position:"absolute",left:(b.left+scrollX-4)+"px",top:(b.top+scrollY-4)+"px",width:(b.width+8)+"px",height:(b.height+8)+"px",border:"3px solid #C8321F",borderRadius:"8px",zIndex:2147483000,pointerEvents:"none",boxSizing:"border-box"});
document.body.appendChild(box);
if(n){const c=document.createElement("div");c.textContent=n;Object.assign(c.style,{position:"absolute",left:(b.right+scrollX-14)+"px",top:(b.top+scrollY-16)+"px",width:"28px",height:"28px",borderRadius:"50%",background:"#C8321F",color:"#fff",font:"700 16px/28px -apple-system,sans-serif",textAlign:"center",boxShadow:"0 0 0 3px #fff",zIndex:2147483001});document.body.appendChild(c)}}
return miss})()`;

async function main() {
  const { pos, opt } = parseArgs(process.argv.slice(2));
  if (pos.length < 2) { console.error("사용: node shot.mjs <주소|파일|폴더> <나갈 파일|폴더> [고르개]"); process.exit(1); }
  const root = findRoot(process.cwd());
  let jobs;
  if (fs.existsSync(pos[0]) && fs.statSync(pos[0]).isDirectory()) {
    fs.mkdirSync(pos[1], { recursive: true });
    jobs = fs.readdirSync(pos[0]).filter((f) => f.toLowerCase().endsWith(".html")).sort()
      .map((f) => ({ url: toURL(path.join(pos[0], f)), out: path.join(pos[1], f.replace(/\.html$/i, ".png")) }));
    if (!jobs.length) { console.error("폴더에 HTML 이 없습니다: " + pos[0]); process.exit(1); }
  } else jobs = [{ url: toURL(pos[0]), out: pos[1] }];
  for (const j of jobs) { const why = refuse(j.url, opt, root); if (why) { console.error(why); process.exit(2); } }

  const CHROME = findChrome();
  if (!CHROME) { console.error("크롬을 찾지 못했습니다(CHROME 환경 변수로 주세요)"); process.exit(1); }
  if (typeof WebSocket === "undefined") { console.error("Node 22 이상이 필요합니다(WebSocket)"); process.exit(1); }
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), "shot-"));
  const ch = spawn(CHROME, ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
    "--remote-debugging-port=0", "--user-data-dir=" + prof, "about:blank"], { stdio: "ignore" });
  const clean = () => { try { ch.kill(); } catch {} try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} };
  process.on("exit", clean);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let port = null, wsPath = null;
  for (let i = 0; i < 150 && !port; i++) { await sleep(100); try { const [p, w] = fs.readFileSync(path.join(prof, "DevToolsActivePort"), "utf8").split("\n"); port = p; wsPath = w; } catch {} }
  if (!port) throw new Error("크롬이 뜨지 않았습니다");
  const ws = new WebSocket(`ws://127.0.0.1:${port}${wsPath}`);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let seq = 0; const wait = new Map(); const evs = [];
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)) { const { r, j } = wait.get(d.id); wait.delete(d.id); d.error ? j(new Error(JSON.stringify(d.error))) : r(d.result); } else if (d.method) evs.push(d); };
  const send = (method, params = {}, sessionId) => new Promise((r, j) => { const id = ++seq; wait.set(id, { r, j }); ws.send(JSON.stringify({ id, method, params, sessionId })); });
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const S = (m, p) => send(m, p, sessionId);
  await S("Page.enable"); await S("Runtime.enable");
  await S("Page.addScriptToEvaluateOnNewDocument", { source: "window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message)));addEventListener('unhandledrejection',e=>__errs.push('rej '+String(e.reason)));" });
  if (opt.pre) await S("Page.addScriptToEvaluateOnNewDocument", { source: fs.existsSync(opt.pre) ? fs.readFileSync(opt.pre, "utf8") : opt.pre });
  await S("Emulation.setDeviceMetricsOverride", { width: opt.w, height: opt.h, deviceScaleFactor: opt.scale, mobile: !!opt.mobile });
  const go = async (u) => { evs.length = 0; await S("Page.navigate", { url: u }); for (let i = 0; i < 150; i++) { if (evs.some((e) => e.method === "Page.loadEventFired")) break; await sleep(100); } };
  const ev = async (expr) => { const r = await S("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400)); return r.result.value; };
  const lsDone = new Set();
  for (const j of jobs) {
    if (opt.ls.length && /^https?:/.test(j.url) && !lsDone.has(new URL(j.url).origin)) {
      const o = new URL(j.url).origin; lsDone.add(o); await go(o + "/");
      const pairs = opt.ls.map((s) => { const k = s.indexOf("="); return [s.slice(0, k), s.slice(k + 1)]; });
      await ev(`(${JSON.stringify(pairs)}).forEach(([k,v])=>localStorage.setItem(k,v)); 1`);
    }
    await go(j.url); await sleep(opt.wait);
    if (opt.eval) { const v = await ev(opt.eval); if (opt.dump) fs.writeFileSync(opt.dump, typeof v === "string" ? v : JSON.stringify(v)); else if (v !== undefined && v !== 1) console.log("eval:", JSON.stringify(v).slice(0, 2000)); await sleep(opt.wait); }
    if (opt.mark.length) { const miss = await ev(MARK_JS(opt.mark)); if (miss.length) throw new Error("표시할 요소를 못 찾음: " + miss.join(", ")); }
    let clip;
    if (opt.sel) {
      clip = await ev(`(()=>{const e=document.querySelector(${JSON.stringify(opt.sel)}); if(!e) return null; const b=e.getBoundingClientRect(); return {x:b.left+scrollX,y:b.top+scrollY,width:b.width,height:b.height};})()`);
      if (!clip) throw new Error("못 찾음: " + opt.sel);
    } else if (opt.clip) { const [x, y, w, h] = String(opt.clip).split(",").map(Number); clip = { x, y, width: w, height: h }; }
    else clip = { x: 0, y: 0, width: opt.w, height: await ev("document.documentElement.scrollHeight") };
    const p = opt.pad; clip = { x: Math.max(0, clip.x - p), y: Math.max(0, clip.y - p), width: clip.width + 2 * p, height: clip.height + 2 * p, scale: 1 };
    const ext = path.extname(j.out).toLowerCase(), format = ext === ".jpg" || ext === ".jpeg" ? "jpeg" : ext === ".webp" ? "webp" : "png";
    let buf, k = 1;
    for (;;) {
      const shot = await S("Page.captureScreenshot", { format, quality: format === "png" ? undefined : 82, clip: { ...clip, scale: k }, captureBeyondViewport: true });
      buf = Buffer.from(shot.data, "base64");
      if (!opt.maxKb || buf.length <= opt.maxKb * 1024 || k * opt.scale < 0.6) break;
      k *= 0.85;
    }
    fs.mkdirSync(path.dirname(path.resolve(j.out)), { recursive: true });
    fs.writeFileSync(j.out, buf);
    const errs = await ev("window.__errs || []"); if (errs.length) console.log("페이지 오류:", JSON.stringify(errs).slice(0, 600));
    const kb = Math.round(buf.length / 1024);
    console.log(`${j.out}  ${Math.round(clip.width * k * opt.scale)}x${Math.round(clip.height * k * opt.scale)}  ${kb}KB` + (opt.maxKb && kb > opt.maxKb ? `  (${opt.maxKb}KB 를 넘음: 자를 자리를 줄이세요)` : ""));
  }
  ws.close(); clean();
  process.exit(0);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((e) => { console.error(String(e && e.message || e).slice(0, 600)); process.exit(1); });
}
