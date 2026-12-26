// Draws the app icons: node scripts/make-icons.mjs (needs Edge, which draws the SVG). Writes
//  - each program's exe icon (variant C, light, its own colour), and
//  - assets/icons/<app>/<a|b|c><look>.ico for the window icons that follow the style and the variant
//    (common/src/icons.rs), listed in the app's .rc under the marker line.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync, statSync, readdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const art = readFileSync(join(root, "scripts/icons/art.js"), "utf8").replace(/^module\.exports.*$/m, "");

// [id in art.js, exe icon file, .rc file, resource id of the program's icon (0: exe icon only)]
const tool = (id, n) => [id, `plugins/wintools/icons/${id}.ico`, "plugins/wintools/app.rc", n];
const app = (id, dir, n = 1) => [id, `${dir}app.ico`, `${dir}app.rc`, n];
const APPS = [
  app("app", ""), app("explorer", "plugins/rust-explorer/"), app("settings", "plugins/rust-settings/"),
  app("topbar", "plugins/topbar/"), app("wiztree", "plugins/wiztree/"), app("photoview", "plugins/photoview/"),
  app("rtaskmgr", "plugins/rtaskmgr-win32/"), app("rust-search", "plugins/rust-search/"),
  tool("notepad", 1), tool("calc", 2), tool("regedit", 3), tool("events", 4), tool("devices", 5), tool("disks", 6),
  tool("player", 7), tool("notify", 8),
  app("reshell", "ReShell/", 0), app("debloat", "plugins/debloat/", 0),
  app("purge", "plugins/purge/", 0), app("rs-du", "plugins/rs-du/", 0), app("rs-shell", "plugins/rs-shell/", 0),
  ["oxid-settings", "plugins/oxid-settings/oxid.ico", "plugins/oxid-settings/app.rc", 0],
];

// The looks, in the order of common/src/icons.rs: the styles' palettes (common/src/style.rs). `own`: the style is
// neutral, so each app keeps its own colour; otherwise the icons take the style's accent.
const P = (light, own, bg, line, hover, active, accent, text, dim) => ({ light, own, t: { bg, line, hover, active, accent, text, dim } });
const LOOKS = [
  P(false, true, "#161618", "#2E2E32", "#242428", "#2C2C31", "#0A84FF", "#F5F5F7", "#8E8E93"), // dark
  P(true, true, "#F3F3F3", "#C9C9C9", "#EAEAEA", "#D6D6D6", "#0067C0", "#1A1A1A", "#616161"), // light
  P(false, false, "#080B09", "#1E3023", "#101C14", "#16261B", "#4ADE80", "#CCE8D4", "#62846C"), // terminal
  P(false, false, "#101114", "#26282E", "#1B1D22", "#23252B", "#F5B652", "#E0E2E7", "#787D8A"), // tiling
  P(true, false, "#F7F5F0", "#E2DCCF", "#EEE9DE", "#E8E1D2", "#B08634", "#1C1A16", "#7C7568"), // road
  P(false, false, "#1A070D", "#481624", "#2E0D18", "#3C111F", "#E83454", "#FCEEF1", "#B27E8B"), // ruby
  P(true, false, "#C0C0C0", "#808080", "#D4D0C8", "#A0A0A0", "#000080", "#000000", "#404040"), // win98
  P(false, false, "#1F3A60", "#486C9A", "#3A5C8A", "#4A70A0", "#78BEFF", "#FFFFFF", "#B0C6E2"), // win7
  P(true, false, "#F4F3F7", "#C5C6D0", "#DEDFE6", "#D4D5DD", "#485D92", "#1B1B1F", "#5A5C64"), // doodlebook light
  P(false, false, "#2D3043", "#45485C", "#23252D", "#1A1C24", "#BEC6EF", "#E6E5F1", "#B6B6BE"), // doodlebook dark
];
// the prototype's "light" theme: what the exe icons are drawn in
const PAGE_LIGHT = P(true, true, "#EEF2F7", "#C2CDD9", "#E3EAF3", "#D4E0EE", "#0F62FE", "#141D29", "#506074");
const VARIANTS = ["A", "B", "C"];
const EXE_SIZES = [16, 24, 32, 48, 64, 128, 256], WINDOW_SIZES = [16, 20, 24, 32, 48];

const jobs = [];
for (const [id, exe, , n] of APPS) {
  jobs.push({ file: exe, id, v: "C", look: PAGE_LIGHT, sizes: EXE_SIZES });
  if (n) VARIANTS.forEach(v => LOOKS.forEach((look, l) => jobs.push({ file: `assets/icons/${id}/${v.toLowerCase()}${l}.ico`, id, v, look, sizes: WINDOW_SIZES })));
}

const page = `<!doctype html><meta charset="utf-8"><pre id="out"></pre><script>
const THEMES = {};
${art}
(async () => {
  const out = [];
  for (const j of ${JSON.stringify(jobs)}) {
    THEMES.x = j.look;
    const pal = palette("x", j.id, j.look.own ? "app" : "theme");
    const svg = svgTemplate(j.v, j.id, "u", j.id === "app" ? "win" : null).replace(/\\{\\{(\\w+)\\}\\}/g, (_, k) => {
      if (pal[k] === undefined) throw new Error("no colour " + k);
      return pal[k];
    });
    const frames = [];
    for (const s of j.sizes) {
      const img = new Image();
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg.replace("<svg ", '<svg width="' + s + '" height="' + s + '" '));
      await img.decode();
      const c = document.createElement("canvas");
      c.width = c.height = s;
      c.getContext("2d").drawImage(img, 0, 0);
      frames.push(c.toDataURL("image/png").split(",")[1]);
    }
    out.push(frames.join(" "));
  }
  document.getElementById("out").textContent = "BEGIN\\n" + out.join("\\n") + "\\nEND";
})().catch(e => { document.getElementById("out").textContent = "FAIL " + e; });
<\/script>`;

const tmp = mkdtempSync(join(tmpdir(), "winrust-icons-"));
writeFileSync(join(tmp, "page.html"), page);
// Edge or Chrome draws the page: the env override first, then installed Edge / EdgeCore / Chrome. Some stripped
// installs only run with --no-sandbox and the old --headless switch, so try both before giving up.
function findBrowsers() {
  const out = [];
  const add = p => { try { if (p && statSync(p).isFile() && !out.includes(p)) out.push(p); } catch {} };
  for (const r of [process.env.WINRUST_BROWSER, process.env.EDGE_PATH, process.env["ProgramFiles(x86)"], process.env.ProgramFiles, process.env.LOCALAPPDATA].filter(Boolean)) {
    if (/\.exe$/i.test(r)) { add(r); continue; }
    add(join(r, "Microsoft/Edge/Application/msedge.exe"));
    add(join(r, "Google/Chrome/Application/chrome.exe"));
    const core = join(r, "Microsoft/EdgeCore");
    try { for (const d of readdirSync(core)) add(join(core, d, "msedge.exe")); } catch {}
  }
  for (const p of ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"]) add(p);
  return out;
}
const pageUrl = "file:///" + join(tmp, "page.html").replace(/\\/g, "/");
const errors = [];
let dom = "";
search: for (const browser of findBrowsers()) {
  for (const mode of ["--headless=new", "--headless"]) {
    try {
      const args = [mode, "--disable-gpu", "--no-sandbox", "--disable-extensions", "--no-first-run", "--disable-background-networking",
        `--user-data-dir=${join(tmp, "profile-" + Math.random().toString(36).slice(2))}`, "--virtual-time-budget=600000", "--dump-dom", pageUrl];
      dom = execFileSync(browser, args, { maxBuffer: 1 << 30, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 600000, windowsHide: true }).replace(/\r/g, "");
      if (/BEGIN\n[\s\S]*\nEND/.test(dom)) break search;
      errors.push(`${browser} ${mode}: no BEGIN/END block (${dom.length} chars)`);
    } catch (e) {
      errors.push(`${browser} ${mode}: ${String(e.message).split("\n")[0]}`);
    }
  }
}
if (!/BEGIN\n[\s\S]*\nEND/.test(dom)) throw new Error("no browser drew the icons: " + errors.join("; "));
const body = dom.match(/BEGIN\n([\s\S]*)\nEND/);
if (!body) throw new Error("Edge drew nothing: " + dom.match(/<pre id="out">[\s\S]{0,300}/)?.[0]);
const drawn = body[1].split("\n");
if (drawn.length !== jobs.length) throw new Error(`${drawn.length} of ${jobs.length} icons drawn`);

jobs.forEach((j, i) => {
  const pngs = drawn[i].split(" ").map(b => Buffer.from(b, "base64"));
  const head = Buffer.alloc(6 + 16 * pngs.length);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(pngs.length, 4);
  let off = head.length;
  pngs.forEach((png, k) => {
    const e = 6 + 16 * k, s = j.sizes[k] % 256;
    head.writeUInt8(s, e);
    head.writeUInt8(s, e + 1);
    head.writeUInt16LE(1, e + 4);
    head.writeUInt16LE(32, e + 6);
    head.writeUInt32LE(png.length, e + 8);
    head.writeUInt32LE(off, e + 12);
    off += png.length;
  });
  const path = join(root, j.file);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, Buffer.concat([head, ...pngs]));
  // Oxid's window and header logo is a picture of its own
  if (j.id === "oxid-settings") writeFileSync(join(dirname(path), "oxid.png"), pngs.at(-1));
});

const MARK = "// window icons by style and variant (scripts/make-icons.mjs): id * 100 + variant * 10 + look";
for (const rc of new Set(APPS.filter(a => a[3]).map(a => a[2]))) {
  const path = join(root, rc);
  const lines = APPS.filter(a => a[2] === rc).flatMap(([id, , , n]) => VARIANTS.flatMap((v, vi) => LOOKS.map((_, l) =>
    `${n * 100 + vi * 10 + l} ICON "${relative(dirname(path), join(root, "assets/icons", id, `${v.toLowerCase()}${l}.ico`)).replace(/\\/g, "/")}"`)));
  const keep = readFileSync(path, "utf8").split(MARK)[0].trimEnd();
  writeFileSync(path, `${keep}\n\n${MARK}\n${lines.join("\n")}\n`);
}
rmSync(tmp, { recursive: true, force: true, maxRetries: 5 });
console.log("wrote", jobs.length, "icons");
