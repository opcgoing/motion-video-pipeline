#!/usr/bin/env node
/**
 * 按 build/storyboard.json 把 build/scene.html 逐帧截成 PNG。
 *
 * 时长优先读 meta.totalDurationSec，也接受旧字段 meta.durationSec。
 * 页面必须实现 window.renderAt(timeSec)。
 *
 * 用法：
 *   node scripts/render_frames.js
 *   node scripts/render_frames.js --project-dir . --concurrency 2
 *
 * 页面通过 127.0.0.1 静态服务打开。file:// 下 fetch() 无法加载相对资源。
 * 只负责截帧。混音与封装运行 scripts/compose_mp4.py。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const http = require('http');
const { chromium } = require('playwright');

const ROOT_DEFAULT = path.resolve(__dirname, '..');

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
  '.flac': 'audio/flac',
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.txt': 'text/plain; charset=utf-8',
};

function parseArgs(argv) {
  const args = {
    projectDir: null,
    concurrency: 1,
  };
  for (let i = 2; i < argv.length; i++) {
    const arg = argv[i];
    if ((arg === '--project-dir' || arg === '--root') && argv[i + 1]) {
      args.projectDir = path.resolve(argv[++i]);
    } else if ((arg === '--concurrency' || arg === '--workers') && argv[i + 1]) {
      args.concurrency = Math.max(1, parseInt(argv[++i], 10) || 1);
    }
  }
  if (!args.projectDir) {
    const cwd = process.cwd();
    const cwdBoard = path.join(cwd, 'build', 'storyboard.json');
    args.projectDir = fs.existsSync(cwdBoard) ? cwd : ROOT_DEFAULT;
  }
  return args;
}

function readDurationSec(meta) {
  const candidates = [meta.totalDurationSec, meta.durationSec];
  for (const value of candidates) {
    const n = Number(value);
    if (Number.isFinite(n) && n > 0) return n;
  }
  return NaN;
}

function findSystemChrome() {
  const env = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH || process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  if (env) {
    if (fs.existsSync(env)) return env;
    throw new Error(`浏览器路径不存在：${env}`);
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
  return null;
}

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

async function waitForPageReady(page) {
  await page.evaluate(async () => {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready;
    }
    const imgs = Array.from(document.images || []);
    await Promise.all(
      imgs.map((img) => {
        if (img.complete) return Promise.resolve();
        return new Promise((resolve) => {
          img.addEventListener('load', resolve, { once: true });
          img.addEventListener('error', resolve, { once: true });
        });
      })
    );
  });
}

async function launchBrowser() {
  const args = [
    '--no-sandbox',
    '--disable-setuid-sandbox',
    '--disable-dev-shm-usage',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
  ];
  try {
    return await chromium.launch({ headless: true, args });
  } catch (err) {
    const chrome = findSystemChrome();
    if (!chrome) {
      throw new Error(
        `Playwright Chromium 启动失败（${err.message}）。请运行 npx playwright install chromium，或设置 CHROME_PATH。`
      );
    }
    console.warn(`[render_frames] Playwright Chromium 不可用（${err.message}），改用 ${chrome}`);
    return chromium.launch({ headless: true, executablePath: chrome, args });
  }
}

async function main() {
  const { projectDir, concurrency } = parseArgs(process.argv);
  const storyboardPath = path.join(projectDir, 'build', 'storyboard.json');
  const sceneHtmlPath = path.join(projectDir, 'build', 'scene.html');
  const framesDir = path.join(projectDir, 'build', 'frames');

  if (!fs.existsSync(storyboardPath)) {
    console.error(`[render_frames] 未找到 storyboard.json: ${storyboardPath}`);
    process.exit(1);
  }
  if (!fs.existsSync(sceneHtmlPath)) {
    console.error(`[render_frames] 未找到 scene.html: ${sceneHtmlPath}`);
    process.exit(1);
  }

  const storyboard = JSON.parse(fs.readFileSync(storyboardPath, 'utf-8'));
  const meta = storyboard.meta || {};
  const width = Number(meta.width) || 1080;
  const height = Number(meta.height) || 1920;
  const fps = Number(meta.fps) || 60;
  const totalDurationSec = readDurationSec(meta);

  if (!Number.isFinite(totalDurationSec) || totalDurationSec <= 0) {
    console.error(`[render_frames] 无效的时长: totalDurationSec/durationSec=${meta.totalDurationSec ?? meta.durationSec}`);
    process.exit(1);
  }
  if (!Number.isFinite(fps) || fps <= 0) {
    console.error(`[render_frames] 无效的 fps: ${fps}`);
    process.exit(1);
  }

  const relativeScene = path.relative(projectDir, sceneHtmlPath);
  if (relativeScene.startsWith('..') || path.isAbsolute(relativeScene)) {
    console.error(`[render_frames] 动效页面必须位于项目根目录内：${sceneHtmlPath}`);
    process.exit(1);
  }
  const sceneUrlPath = `/${relativeScene.split(path.sep).join('/')}`;

  fs.mkdirSync(framesDir, { recursive: true });
  for (const existing of fs.readdirSync(framesDir)) {
    if (/^frame_\d+\.png$/i.test(existing)) {
      fs.unlinkSync(path.join(framesDir, existing));
    }
  }

  const totalFrames = Math.max(1, Math.ceil(totalDurationSec * fps));
  const padLen = Math.max(6, String(totalFrames).length);

  console.log(
    `[render_frames] 分辨率=${width}x${height}, fps=${fps}, 时长=${totalDurationSec}s, 总帧数=${totalFrames}`
  );

  const { server, port } = await startServer(projectDir);
  const pageUrl = `http://127.0.0.1:${port}${sceneUrlPath}`;
  console.log(`[render_frames] 静态服务 ${pageUrl}`);

  const browser = await launchBrowser();

  try {
    const context = await browser.newContext({
      viewport: { width, height },
      deviceScaleFactor: 1,
    });

    const pages = [];
    for (let w = 0; w < concurrency; w++) {
      const p = await context.newPage();
      p.setDefaultTimeout(60000);
      await p.goto(pageUrl, { waitUntil: 'load' });
      await waitForPageReady(p);
      const hasRenderAt = await p.evaluate(() => typeof window.renderAt === 'function');
      if (!hasRenderAt) {
        throw new Error('scene.html 未暴露 window.renderAt(timeSec) 函数');
      }
      pages.push(p);
    }

    let nextFrameIndex = 0;
    let completedCount = 0;
    const startTime = Date.now();

    async function worker(page) {
      while (true) {
        const idx = nextFrameIndex++;
        if (idx >= totalFrames) break;

        const timeSec = Number(Math.min(totalDurationSec, idx / fps).toFixed(6));
        await page.evaluate(async (t) => {
          const ret = window.renderAt(t);
          if (ret && typeof ret.then === 'function') {
            await ret;
          }
          await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
        }, timeSec);

        const outFile = path.join(framesDir, `frame_${String(idx + 1).padStart(padLen, '0')}.png`);
        await page.screenshot({
          path: outFile,
          type: 'png',
          omitBackground: false,
          animations: 'disabled',
        });

        completedCount++;
        if (completedCount % Math.max(1, Math.floor(totalFrames / 10)) === 0 || completedCount === totalFrames) {
          const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
          console.log(`[render_frames] 进度: ${completedCount}/${totalFrames} 帧 (${elapsed}s)`);
        }
      }
    }

    await Promise.all(pages.map((p) => worker(p)));
    await context.close();
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }

  console.log(`[render_frames] 渲染完成，帧序列已保存至: ${framesDir}`);
}

main().catch((err) => {
  console.error('[render_frames] 失败:', err);
  process.exit(1);
});
