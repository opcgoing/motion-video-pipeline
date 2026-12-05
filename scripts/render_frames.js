#!/usr/bin/env node
/**
 * 按 build/storyboard.json 把 build/scene.html 逐帧截成 PNG。
 *
 * 时间轴、分辨率、帧率默认全部来自分镜 meta，不写死某一支片子：
 *   meta.width / meta.height / meta.fps / meta.durationSec
 * 页面必须实现 window.renderAt(timeSec)。第 i 帧的时间是 i / fps。
 *
 * 用法：
 *   node scripts/render_frames.js
 *   node scripts/render_frames.js --storyboard build/storyboard.json --scene build/scene.html
 *   node scripts/render_frames.js --start-frame 0 --end-frame 24
 *
 * 环境变量：
 *   CHROME_PATH 或 PUPPETEER_EXECUTABLE_PATH   浏览器可执行文件
 *   RENDER_WORKERS                              并行页数，默认 3，最大 4
 *   RENDER_RESUME=1                             已存在且大于 1KB 的帧跳过
 *
 * 只负责截帧。混音与封装运行 scripts/compose_mp4.py。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const http = require('http');
const puppeteer = require('puppeteer-core');

const ROOT_DEFAULT = path.resolve(__dirname, '..');

function parseArgs(argv) {
  const out = {
    root: ROOT_DEFAULT,
    storyboard: null,
    scene: null,
    workers: null,
    startFrame: null,
    endFrame: null,
    width: null,
    height: null,
    fps: null,
    duration: null,
    help: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => {
      if (i + 1 >= argv.length) throw new Error(`缺少参数值：${a}`);
      return argv[++i];
    };
    switch (a) {
      case '--root': out.root = path.resolve(next()); break;
      case '--storyboard': out.storyboard = next(); break;
      case '--scene': out.scene = next(); break;
      case '--workers': out.workers = Number(next()); break;
      case '--start-frame': out.startFrame = Number(next()); break;
      case '--end-frame': out.endFrame = Number(next()); break;
      case '--width': out.width = Number(next()); break;
      case '--height': out.height = Number(next()); break;
      case '--fps': out.fps = Number(next()); break;
      case '--duration': out.duration = Number(next()); break;
      case '--help':
      case '-h':
        out.help = true;
        break;
      default:
        throw new Error(`未知参数：${a}（可用 --help）`);
    }
  }
  return out;
}

function usage() {
  console.log(`用法: node scripts/render_frames.js [选项]

选项:
  --root <dir>            项目根目录（默认：脚本上一级）
  --storyboard <file>     分镜 JSON（默认：<root>/build/storyboard.json）
  --scene <file>          动效页面（默认：<root>/build/scene.html）
  --workers <n>           并行浏览器页数（默认 3，最大 4）
  --start-frame <n>       起始帧（含），调试用
  --end-frame <n>         结束帧（不含），调试用
  --width / --height / --fps / --duration
                          覆盖 storyboard.meta，调试用

环境变量:
  CHROME_PATH, PUPPETEER_EXECUTABLE_PATH, RENDER_WORKERS, RENDER_RESUME=1
`);
}

function readStoryboard(file) {
  if (!fs.existsSync(file)) {
    throw new Error(`找不到分镜：${file}\n请先完成阶段一，写出 build/storyboard.json。`);
  }
  let text = fs.readFileSync(file, 'utf8');
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new Error(`分镜不是合法 JSON：${file}\n${err.message}`);
  }
  if (!data || typeof data !== 'object' || !data.meta || typeof data.meta !== 'object') {
    throw new Error(`分镜缺少 meta：${file}`);
  }
  return data;
}

function positiveNumber(value, name) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) {
    throw new Error(`${name} 必须是正数，当前为 ${value}`);
  }
  return n;
}

function findChrome() {
  const env = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH;
  if (env) {
    if (fs.existsSync(env)) return env;
    throw new Error(`CHROME_PATH 指向的文件不存在：${env}`);
  }
  const candidates = [
    '/usr/local/bin/google-chrome',
    '/usr/local/bin/google-chrome-stable',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ];
  if (process.platform === 'win32') {
    const pf = process.env.PROGRAMFILES || 'C:\\Program Files';
    const pf86 = process.env['PROGRAMFILES(X86)'] || 'C:\\Program Files (x86)';
    const local = process.env.LOCALAPPDATA || '';
    candidates.push(
      path.join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
    );
  }
  for (const candidate of candidates) {
    if (candidate && fs.existsSync(candidate)) return candidate;
  }
  const names = ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge'];
  for (const dir of (process.env.PATH || '').split(path.delimiter)) {
    if (!dir) continue;
    for (const name of names) {
      const full = path.join(dir, name);
      if (fs.existsSync(full)) return full;
      const exe = `${full}.exe`;
      if (fs.existsSync(exe)) return exe;
    }
  }
  return null;
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.htm': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.avif': 'image/avif',
  '.ico': 'image/x-icon',
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
  '.m4a': 'audio/mp4',
  '.aac': 'audio/aac',
  '.ogg': 'audio/ogg',
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.txt': 'text/plain; charset=utf-8',
};

function startServer(root) {
  const rootResolved = path.resolve(root);
  const server = http.createServer((req, res) => {
    try {
      let urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
      if (urlPath === '/favicon.ico') {
        res.writeHead(204);
        res.end();
        return;
      }
      if (urlPath === '/') urlPath = '/build/scene.html';
      if (urlPath.includes('\0')) {
        res.writeHead(400);
        res.end('bad path');
        return;
      }
      const rel = urlPath.replace(/^[/\\]+/, '');
      const file = path.resolve(rootResolved, rel);
      if (file !== rootResolved && !file.startsWith(rootResolved + path.sep)) {
        res.writeHead(403);
        res.end('forbidden');
        return;
      }
      if (!fs.existsSync(file) || !fs.statSync(file).isFile()) {
        console.warn(`静态文件不存在：${urlPath}`);
        res.writeHead(404);
        res.end('not found');
        return;
      }
      const ext = path.extname(file).toLowerCase();
      res.writeHead(200, {
        'Content-Type': MIME[ext] || 'application/octet-stream',
        'Cache-Control': 'no-store',
      });
      fs.createReadStream(file).pipe(res);
    } catch (err) {
      res.writeHead(500);
      res.end(String(err && err.message ? err.message : err));
    }
  });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      resolve({ server, port: address.port });
    });
  });
}

async function launchBrowser(chrome, width, height) {
  const args = [
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--hide-scrollbars',
    `--window-size=${width},${height}`,
    '--force-device-scale-factor=1',
    '--font-render-hinting=none',
    '--disable-extensions',
    '--mute-audio',
  ];
  const base = { executablePath: chrome, args };
  try {
    return await puppeteer.launch({ ...base, headless: 'shell' });
  } catch (err) {
    console.warn(`headless=shell 启动失败（${err.message}），改用 headless=true`);
    return puppeteer.launch({ ...base, headless: true });
  }
}

async function preparePage(browser, port, sceneUrlPath, width, height) {
  const page = await browser.newPage();
  page.setDefaultTimeout(120000);
  page.on('pageerror', (err) => {
    console.error(`pageerror: ${err && err.message ? err.message : err}`);
  });
  page.on('console', (msg) => {
    if (msg.type() === 'error') console.error(`page console: ${msg.text()}`);
  });
  await page.setViewport({ width, height, deviceScaleFactor: 1 });
  const url = `http://127.0.0.1:${port}${sceneUrlPath}`;
  try {
    await page.goto(url, { waitUntil: 'networkidle0', timeout: 120000 });
  } catch (err) {
    console.warn(`networkidle0 未完成（${err.message}），改为等待 DOMContentLoaded`);
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
  }
  const ready = await page.evaluate(async () => {
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    const images = Array.from(document.images);
    await Promise.all(images.map((img) => (
      img.complete
        ? null
        : new Promise((resolve) => {
          img.onload = img.onerror = resolve;
        })
    )));
    return typeof window.renderAt === 'function';
  });
  if (!ready) {
    throw new Error('页面没有 window.renderAt(timeSec)。阶段二必须实现该函数，且同一时间点的画面是确定的。');
  }
  return page;
}

function framePath(outDir, index) {
  return path.join(outDir, `frame_${String(index).padStart(5, '0')}.png`);
}

async function renderRange(opts) {
  const {
    port, sceneUrlPath, width, height, fps, start, end, workerId, outDir, chrome, resume,
  } = opts;
  const browser = await launchBrowser(chrome, width, height);
  try {
    const page = await preparePage(browser, port, sceneUrlPath, width, height);
    const t0 = Date.now();
    let written = 0;
    for (let f = start; f < end; f++) {
      const file = framePath(outDir, f);
      if (resume && fs.existsSync(file) && fs.statSync(file).size > 1000) continue;
      const t = f / fps;
      await page.evaluate(async (tt) => {
        const ret = window.renderAt(tt);
        if (ret && typeof ret.then === 'function') await ret;
      }, t);
      await page.screenshot({
        path: file,
        type: 'png',
        clip: { x: 0, y: 0, width, height },
      });
      written += 1;
      if ((f - start) % 60 === 0) {
        const elapsed = Math.floor((Date.now() - t0) / 1000);
        console.log(`w${workerId} ${f - start}/${end - start} frame ${f} t=${t.toFixed(3)} ${elapsed}s`);
      }
    }
    console.log(`w${workerId} 完成 ${start}-${end}（新写 ${written} 帧）`);
  } finally {
    await browser.close();
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    usage();
    return;
  }

  const root = path.resolve(args.root);
  const storyboardPath = path.resolve(root, args.storyboard || path.join('build', 'storyboard.json'));
  const scenePath = path.resolve(root, args.scene || path.join('build', 'scene.html'));
  if (!fs.existsSync(scenePath)) {
    throw new Error(`找不到动效页面：${scenePath}\n请先写出 build/scene.html，并实现 window.renderAt(timeSec)。`);
  }

  const storyboard = readStoryboard(storyboardPath);
  const meta = storyboard.meta;
  const width = Math.round(positiveNumber(args.width || meta.width, 'meta.width'));
  const height = Math.round(positiveNumber(args.height || meta.height, 'meta.height'));
  const fps = positiveNumber(args.fps || meta.fps, 'meta.fps');
  const duration = positiveNumber(args.duration || meta.durationSec, 'meta.durationSec');
  if (width > 4096 || height > 4096) {
    throw new Error(`分辨率过大：${width}x${height}`);
  }
  if (width % 2 !== 0 || height % 2 !== 0) {
    console.warn(`宽或高不是偶数（${width}x${height}）。yuv420p 封装时会被裁成偶数。`);
  }

  const total = Math.round(duration * fps);
  if (total < 1) throw new Error('时长与帧率相乘后不足 1 帧');
  if (total > 99999) {
    throw new Error(`总帧数 ${total} 超过 99999（文件名 frame_%05d）。请缩短时长或降低帧率。`);
  }

  const startFrame = args.startFrame == null ? 0 : Math.floor(args.startFrame);
  const endFrame = args.endFrame == null ? total : Math.floor(args.endFrame);
  if (
    !Number.isFinite(startFrame)
    || !Number.isFinite(endFrame)
    || startFrame < 0
    || endFrame > total
    || startFrame >= endFrame
  ) {
    throw new Error(`帧区间无效：${startFrame}..${endFrame}，总帧数 ${total}`);
  }

  let workers = args.workers;
  if (workers == null || Number.isNaN(workers)) {
    workers = Number(process.env.RENDER_WORKERS || 3);
  }
  if (!Number.isFinite(workers) || workers < 1) workers = 1;
  workers = Math.max(1, Math.min(4, Math.floor(workers)));

  const chrome = findChrome();
  if (!chrome) {
    throw new Error('找不到 Chrome / Chromium。请安装浏览器，或设置环境变量 CHROME_PATH。');
  }

  const outDir = path.join(root, 'build', 'frames');
  fs.mkdirSync(outDir, { recursive: true });
  const resume = process.env.RENDER_RESUME === '1';

  const relativeScene = path.relative(root, scenePath);
  if (relativeScene.startsWith('..') || path.isAbsolute(relativeScene)) {
    throw new Error(`动效页面必须位于项目根目录内：${scenePath}`);
  }
  const sceneUrlPath = `/${relativeScene.split(path.sep).join('/')}`;

  const { server, port } = await startServer(root);
  console.log(`server ${port} frames ${startFrame}-${endFrame}/${total} ${width}x${height} @ ${fps}fps workers ${workers}`);
  console.log(`chrome ${chrome}`);
  try {
    await renderRange({
      port,
      sceneUrlPath,
      width,
      height,
      fps,
      start: startFrame,
      end: startFrame + 1,
      workerId: 'smoke',
      outDir,
      chrome,
      resume: false,
    });
    const smoke = framePath(outDir, startFrame);
    if (!fs.existsSync(smoke) || fs.statSync(smoke).size < 1000) {
      throw new Error('冒烟帧失败：截图过小或不存在');
    }
    console.log(`冒烟帧通过 ${smoke} ${fs.statSync(smoke).size} bytes`);

    const span = endFrame - startFrame;
    const per = Math.ceil(span / workers);
    const jobs = [];
    for (let w = 0; w < workers; w++) {
      const a = startFrame + w * per;
      const b = Math.min(endFrame, a + per);
      if (a >= b) continue;
      jobs.push(renderRange({
        port,
        sceneUrlPath,
        width,
        height,
        fps,
        start: a,
        end: b,
        workerId: String(w),
        outDir,
        chrome,
        resume,
      }));
    }
    const results = await Promise.allSettled(jobs);
    const rejected = results.find((item) => item.status === 'rejected');
    if (rejected && rejected.status === 'rejected') throw rejected.reason;
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }

  let missing = 0;
  for (let f = startFrame; f < endFrame; f++) {
    const file = framePath(outDir, f);
    if (!fs.existsSync(file) || fs.statSync(file).size < 1000) missing += 1;
  }
  const expected = endFrame - startFrame;
  console.log(`TOTAL_FRAMES_WRITTEN_RANGE ${expected - missing}/${expected}`);
  if (missing > 0) {
    console.error(`缺帧 ${missing}，中止。`);
    process.exitCode = 2;
  }
}

main().catch((err) => {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
});
