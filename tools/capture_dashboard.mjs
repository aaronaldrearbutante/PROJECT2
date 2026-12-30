// Screenshot a Grafana dashboard with headless Chrome or Edge (needs Node 22 or newer).
//
//   node tools/capture_dashboard.mjs wm-synthetic evidence/offline/dashboard_synthetic.png [now-15m]
//   node tools/capture_dashboard.mjs wm-real evidence/hardware/dashboard.png now-30m
//
// The Grafana password is read from secrets/ and sent only as an HTTP header to 127.0.0.1. It is
// never put on a command line, in a URL or in the image. It uses a temporary browser
// profile that is deleted afterwards; the user's own browser profile is never opened.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [uid, out, from = 'now-15m'] = process.argv.slice(2);
if (!['wm-real', 'wm-synthetic'].includes(uid) || !out) {
  console.error('usage: node tools/capture_dashboard.mjs wm-real|wm-synthetic <file.png> [now-15m]');
  process.exit(2);
}
const exe = ['C:/Program Files', 'C:/Program Files (x86)']
  .flatMap((d) => [`${d}/Google/Chrome/Application/chrome.exe`, `${d}/Microsoft/Edge/Application/msedge.exe`])
  .find((f) => existsSync(f));
if (!exe) throw new Error('Chrome or Edge was not found');
const secrets = JSON.parse(readFileSync(join(root, 'secrets', 'backend.local.json'), 'utf8'));
const auth = 'Basic ' + Buffer.from(`admin:${secrets.grafana_admin_password}`).toString('base64');
const url = `http://127.0.0.1:3000/d/${uid}?kiosk&refresh=&from=${encodeURIComponent(from)}&to=now`;
const profile = mkdtempSync(join(tmpdir(), 'wm-browser-'));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const width = 1600;

const browser = spawn(exe, ['--headless=new', '--disable-gpu', '--no-first-run', '--disable-extensions',
  '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
  `--window-size=${width},1200`, 'about:blank'], { stdio: 'ignore' });

let ws;
try {
  const portFile = join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
  const port = readFileSync(portFile, 'utf8').split('\n')[0].trim();
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = bad; });
  let id = 0;
  const waiting = new Map();
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (waiting.has(m.id)) {
      const { ok, bad } = waiting.get(m.id);
      waiting.delete(m.id);
      m.error ? bad(new Error(m.error.message)) : ok(m.result);
    }
  };
  const send = (method, params = {}) => new Promise((ok, bad) => {
    waiting.set(++id, { ok, bad });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) =>
    (await send('Runtime.evaluate', { expression, returnByValue: true })).result.value;

  await send('Network.enable');
  await send('Network.setExtraHTTPHeaders', { headers: { Authorization: auth } });
  // Tall viewport: Grafana loads a panel only when it is visible.
  await send('Emulation.setDeviceMetricsOverride', { width, height: 3000, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url });
  await sleep(15000);
  const state = JSON.parse(await evaluate(`JSON.stringify({
    title: document.title,
    panels: document.querySelectorAll('[data-viz-panel-key], .react-grid-item').length,
    login: !!document.querySelector('input[name="password"]'),
    noData: (document.body.innerText.match(/\\bno data\\b/gi) || []).length,
    errors: [...document.querySelectorAll('[data-testid="data-testid Panel status error"]')].length
  })`));
  const shot = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(out, Buffer.from(shot.data, 'base64'));
  console.log(JSON.stringify({ ...state, saved: out }));
  if (state.login || state.errors || !state.panels) process.exitCode = 1;
} finally {
  ws?.close();
  browser.kill();
  await sleep(1500);
  try { rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 }); } catch { /* still locked */ }
}
