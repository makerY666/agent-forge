'use strict';

// node tests/upgrade.cjs [--file | --history]   (run after building the site)
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

const root = path.resolve(__dirname, '..');
const first = 'chapters/01-what-is-agent.html';
const last = 'chapters/21-glossary-roadmap.html';
const mount = '/agent-forge/';
const types = { html:'text/html', css:'text/css', js:'text/javascript', svg:'image/svg+xml',
  png:'image/png', woff:'font/woff', woff2:'font/woff2', ttf:'font/ttf' };
const read = file => fs.readFileSync(path.join(root, file));
const executablePath = [
  process.env.CHROMIUM_PATH,
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  '/usr/bin/chromium', '/usr/bin/google-chrome'
].find(file => file && fs.existsSync(file));

function legacySite() {
  function show(revision, file) {
    return execFileSync('git', ['show', revision + ':' + file], {
      cwd: root, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 4 * 1024 ** 2
    });
  }
  try {
    const html = show('ea2adab', 'index.html');
    const files = new Map([['index.html', html]]);
    for (const [,file] of html.toString().matchAll(/(?:src|href)="(assets\/[\w./-]+\.(?:js|css))"/g)) {
      files.set(file, show(file === 'assets/course.js' ? '50c7cb0' : 'ea2adab', file));
    }
    return { files, historical: true };
  } catch {
    console.log('SKIP historic reproduction (Git snapshots unavailable). Using cache fixtures.');
    return { historical: false, files: new Map([
      ['index.html', '<!doctype html><link rel="stylesheet" href="assets/style.css"><script src="assets/course.js"></script>'],
      ['assets/course.js', 'window.staleCourse = true;'],
      ['assets/style.css', 'html{--stale-style:yes}']
    ]) };
  }
}

// Playwright request routing disables the HTTP cache. Change editions and
// inject missing resources at the server only, without touching the browser.
async function serve() {
  const { historical, files } = legacySite();
  const state = { historical, files, requests: [], fail: () => false };
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    const file = url.pathname.slice(mount.length);
    if (!url.pathname.startsWith(mount) || !/^(?:[\w-]+\.html|(?:chapters|assets)\/[\w./-]+)$/.test(file) || file.includes('..')) {
      return res.writeHead(404).end();
    }
    state.requests.push(file + url.search);
    if (state.fail(file)) return res.writeHead(503, { 'Cache-Control':'no-store' }).end();
    const ext = file.split('.').pop();
    const body = files.get(file) ?? (fs.existsSync(path.join(root, file)) && types[ext] ? read(file) : null);
    if (!body) return res.writeHead(404).end();
    res.writeHead(200, {
      'Content-Type': types[ext] + (['html','js','css'].includes(ext) ? '; charset=utf-8' : ''),
      'Cache-Control': ext === 'html' ? 'no-store' : 'public, max-age=600'
    });
    res.end(body);
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  state.base = 'http://127.0.0.1:' + server.address().port + mount;
  state.close = () => server.close();
  return state;
}

function auditVersions() {
  const chapters = fs.readdirSync(path.join(root, 'chapters')).filter(x => x.endsWith('.html'));
  assert.equal(chapters.length, 22);
  const digests = new Map();
  const stale = new Map();
  const pages = ['index.html', 'practicum.html', 'loop.html', 'station.html', ...chapters.map(x => 'chapters/' + x)];
  for (const page of pages) {
    const html = read(page).toString();
    const seen = new Set();
    for (const [,url] of html.matchAll(/\b(?:src|href)=["']([^"']*?\.(?:css|js|svg)(?:[?#][^"']*)?)["']/gi)) {
      if (/^(?:https?:|data:)/.test(url)) continue;
      const file = path.posix.join(path.posix.dirname(page), url.split(/[?#]/)[0]);
      assert.ok(file.startsWith('assets/'), page + ': invalid asset path ' + url);
      if (!digests.has(file)) {
        // Git may check out CRLF on Windows while GitHub Pages serves LF.
        const content = read(file).toString('utf8').replace(/\r\n/g, '\n');
        digests.set(file, createHash('sha256').update(content).digest('hex').slice(0, 16));
      }
      const version = '?v=' + digests.get(file);
      if (url.slice(url.indexOf('?')) !== version && !stale.has(file)) {
        stale.set(file, page + ': ' + url + ' (expected ' + version + ')');
      }
      seen.add(path.extname(file));
    }
    assert.ok(seen.has('.css') && seen.has('.js'), page + ': no CSS or JS');
  }
  assert.equal(stale.size, 0, 'Stale or missing resource versions:\n' + [...stale.values()].join('\n'));
  assert.ok([...digests.keys()].some(x => x.endsWith('.svg')), 'No SVGs tested');
  console.log('PASS asset versions match', digests.size, 'LF-normalized files across', pages.length, 'pages');
}

async function visit(browser, options, test) {
  const context = await browser.newContext({ reducedMotion:'reduce', ...options });
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await test(page, errors);
    assert.deepEqual(errors, [], 'Unexpected page errors on ' + page.url());
  } finally {
    await context.close();
  }
}

async function readable(page, selector) {
  const item = page.locator(selector);
  await item.waitFor({ state:'visible' });
  assert.ok((await item.innerText()).trim(), page.url() + ': blank ' + selector);
  return item;
}

async function cover(page) {
  await readable(page, 'main .book-cover h1');
  await readable(page, 'main #curriculum');
  assert.equal(await page.locator('.trace-demo').count(), 0);
  const links = page.locator('main #curriculum a[href^="chapters/"]');
  assert.equal(new Set(await links.evaluateAll(nodes => nodes.map(a => a.href))).size, 22);
}

async function trace(page, active) {
  const rows = page.locator('.trace-demo #case-data li');
  assert.equal(await rows.count(), 3);
  for (const [i, value] of [60, 60, 71].entries()) {
    assert.ok(await rows.nth(i).isVisible());
    assert.ok((await rows.nth(i).innerText()).includes(String(value)));
  }
  const verdict = await readable(page, '.trace-demo #trace-verdict');
  const lookup = page.locator('.trace-demo [data-action="lookup"]');
  if (!active) {
    assert.ok(await lookup.isHidden() || await lookup.isDisabled(), 'Inert lookup looks clickable');
    return;
  }
  const previous = await verdict.innerText();
  await lookup.click();
  assert.notEqual(await verdict.innerText(), previous);
  assert.match(await rows.nth(1).innerText(), /42/);
}

async function upgrade(browser, site) {
  await visit(browser, {}, async (page, errors) => {
    const home = site.base + 'index.html';
    await page.goto(home);
    if (site.historical) {
      assert.match(errors.join('\n'), /dataset/);
      assert.equal((await page.locator('#case-data').innerText()).trim(), '');
      await page.locator('[data-action="lookup"]').click();
      assert.equal((await page.locator('#trace-verdict').innerText()).trim(), '');
      console.log('REPRO ea2adab HTML + 50c7cb0 course.js: empty records and no lookup response:', errors[0]);
    }
    // An ordinary new navigation must hit the old cache before switching HTML.
    async function revisit() {
      await page.goto('about:blank');
      await page.goto(home);
    }
    await revisit();
    for (const file of ['assets/course.js', 'assets/style.css']) {
      assert.equal(site.requests.filter(x => x === file).length, 1, 'Expected a cache hit for ' + file);
    }
    assert.equal(site.requests.filter(x => x === 'index.html').length, 2);
    assert.equal(await page.evaluate(() => performance.getEntriesByType('resource').filter(r =>
      /\/assets\/(course\.js|style\.css)$/.test(r.name) && r.transferSize === 0 && r.decodedBodySize > 0).length), 2);
    console.log('PASS unversioned JS and CSS served from Chromium cache');
    errors.length = 0;
    if (process.argv.includes('--history')) return;
    site.files.clear();
    site.requests.length = 0;
    await revisit();
    await cover(page);
    await page.goto(site.base + last);
    await trace(page, true);
    assert.ok(await page.locator('#resource-notice').isHidden());
    await page.goto(site.base + first);
    const image = page.locator('main img[src*=".svg"]').first();
    await image.scrollIntoViewIfNeeded();
    await image.evaluate(node => node.decode());
    for (const pattern of [/^assets\/course\.js\?v=[a-f0-9]{16}$/, /^assets\/style\.css\?v=[a-f0-9]{16}$/, /\.svg\?v=[a-f0-9]{16}$/]) {
      assert.ok(site.requests.some(x => pattern.test(x)), 'Missing network request ' + pattern);
    }
    assert.deepEqual(site.requests.filter(x => /\.(?:js|css|svg)$/.test(x)), []);
    console.log('PASS same-origin upgrade and live chapter 21 lookup without a hard reload');
  });
}

async function fallback(page) {
  await readable(page, 'main .prose');
  await readable(page, '[data-widget="loop-sim"] .offline-fallback p');
  const source = await readable(page, '[data-workbench="stage-01"] .offline-fallback a[href$=".py"]:first-child');
  assert.match(await source.getAttribute('href'), /^\.\.\/labs\//);
  assert.match(await page.locator('[data-workbench="stage-01"] .offline-fallback code').innerText(), /--offline/);
  for(const box of await page.locator('.checkpoint .fallback-answer').all()){
    await box.locator('summary').click();
    assert.ok((await box.locator('p').innerText()).length>10);
  }
}

async function search(page) {
  await page.locator('#search-open').click();
  await page.locator('#search-input').fill('GRPO');
  await page.locator('#search-results a[href*="16-"]').first().waitFor({ state:'visible' });
  await page.keyboard.press('Escape');
}

async function failures(browser, site) {
  async function missing(file, pattern, expected, check) {
    site.fail = name => pattern.test(name);
    await visit(browser, {}, async page => {
      await page.goto(site.base + file);
      const notice = await readable(page, '#resource-notice');
      assert.match(await notice.innerText(), expected);
      await notice.locator('button').click();
      assert.ok(await notice.isHidden());
      await check(page);
    });
    console.log('PASS fallback on', file, 'without', String(pattern));
  }
  await missing('index.html', /\.js$/, /导航/, cover);
  await missing(first, /\.js$/, /互动实验/, fallback);
  await missing(last, /\/course\.js$/, /随文练习/, async page => {
    await trace(page, false);
    await search(page);
  });
  await missing(last, /\/search-index\.js$/, /搜索索引/, async page => {
    await page.locator('#search-open').click();
    await readable(page, '#search-results [role="alert"]');
    await readable(page, '#search-results a[href$="#curriculum"]');
    await page.keyboard.press('Escape');
    await trace(page, true);
  });
  await missing(first, /\/workbench-data\.js$/, /实验源码/, async page => {
    await readable(page, '[data-workbench] .offline-fallback code');
    const widget = page.locator('[data-widget="loop-sim"]');
    await widget.locator('[data-act="trace-step"]').click();
    assert.equal(await widget.locator('.lab-trace li').count(), 2);
  });
  await missing(last, /\.css$/, /样式/, async page => {
    await readable(page, 'main .prose');
    await trace(page, true);
  });
  // One bad selector must not break later components in the very same script.
  site.fail = () => false;
  site.files.set(last, read(last).toString().replace('id="case-reset"', 'id="obsolete-reset"'));
  await visit(browser, {}, async page => {
    await page.goto(site.base + last);
    await readable(page, '#resource-notice');
    await trace(page, false);
    await page.locator('.checkpoint [data-answer="true"]').first().check();
    await page.locator('.checkpoint button[type=submit]').first().click();
    await readable(page, '.checkpoint [data-reason][data-good="true"]');
  });
  console.log('PASS independent quiz after a broken decision exercise selector');
}

async function offline(browser) {
  const base = pathToFileURL(root + path.sep).href;
  for (const javaScriptEnabled of [false, true]) {
    await visit(browser, { offline:true, javaScriptEnabled }, async page => {
      const remote = [];
      page.on('request', req => { if (/^https?:/.test(req.url())) remote.push(req.url()); });
      await page.goto(base + 'index.html');
      await cover(page);
      if (javaScriptEnabled) await search(page);
      else await readable(page, '.offline-strip');
      await page.locator('main #curriculum a[href="' + first + '"]').click();
      await page.waitForURL(base + first);
      if (!javaScriptEnabled) await fallback(page);
      else await readable(page, '[data-workbench][data-studio-ready="true"]');
      await page.goto(base + last);
      await trace(page, javaScriptEnabled);
      assert.ok(await page.locator('#resource-notice').isHidden());
      assert.deepEqual(remote, [], 'Offline reading attempted network access');
    });
    console.log('PASS offline file: reading with JavaScript', javaScriptEnabled ? 'on' : 'off');
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath, headless:true, args:['--no-sandbox'] });
  try {
    if (!process.argv.includes('--file')) {
      const site = await serve();
      try {
        await upgrade(browser, site);
        if (process.argv.includes('--history')) return;
        await failures(browser, site);
      } finally {
        site.close();
      }
    }
    await offline(browser);
    auditVersions();
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
