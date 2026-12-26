'use strict';

const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');

const ROOT = process.cwd();
const SHOT_DIR = path.join(ROOT, 'tests', 'screenshots');
fs.mkdirSync(SHOT_DIR, { recursive: true });

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.ttf': 'font/ttf',
  '.json': 'application/json; charset=utf-8',
};

function findBrowser() {
  const candidates = [
    process.env.CHROMIUM_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/chromium',
    '/usr/bin/google-chrome',
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return undefined;
}

function startServer() {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
      if (urlPath === '/api/status') {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ ok: false, static_test: true }));
        return;
      }
      const rel = urlPath === '/' ? 'index.html' : urlPath.replace(/^\/+/, '');
      const fullPath = path.join(ROOT, rel);
      if (!fullPath.startsWith(ROOT) || !fs.existsSync(fullPath) || fs.statSync(fullPath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(fullPath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(fullPath).pipe(res);
    });
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, base: `http://127.0.0.1:${port}/` });
    });
  });
}

async function auditAllSvgs(page) {
  const diagDir = path.join(ROOT, 'assets', 'diagrams');
  const svgs = fs.readdirSync(diagDir).filter((f) => f.endsWith('.svg')).sort();
  assert.equal(svgs.length, 38, `Expected 38 SVGs, got ${svgs.length}`);

  const report = [];
  for (const file of svgs) {
    const raw = fs.readFileSync(path.join(diagDir, file), 'utf8');
    await page.setContent(`<!doctype html><html><body style="margin:0;background:#fff">${raw}</body></html>`);
    await page.waitForTimeout(30);

    const issues = await page.evaluate(() => {
      const svg = document.querySelector('svg');
      const sr = svg.getBoundingClientRect();
      const texts = Array.from(svg.querySelectorAll('text')).filter((t) => (t.textContent || '').trim().length > 0);
      const rects = Array.from(svg.querySelectorAll('rect')).map((el) => ({
        el,
        rx: parseFloat(el.getAttribute('rx') || '0'),
        r: el.getBoundingClientRect(),
        w: parseFloat(el.getAttribute('width') || '0'),
        h: parseFloat(el.getAttribute('height') || '0'),
      }));
      const lines = Array.from(svg.querySelectorAll('line')).map((el) => ({
        el,
        r: el.getBoundingClientRect(),
        strokeW: parseFloat(el.getAttribute('stroke-width') || '1'),
      }));

      const probs = [];
      const boxes = texts.map((el) => ({
        text: el.textContent.trim(),
        r: el.getBoundingClientRect(),
        fsPx: parseFloat(getComputedStyle(el).fontSize || el.getAttribute('font-size') || '12'),
      }));

      // 0. Minimum font size check (>= 14px)
      for (const b of boxes) {
        if (b.fsPx < 14) {
          probs.push({ kind: 'MIN_FONT_SIZE', text: b.text, size: b.fsPx });
        }
      }

      // 1. Root SVG edge clipping check
      for (const b of boxes) {
        if (b.r.left < sr.left + 2 || b.r.right > sr.right - 2 || b.r.top < sr.top + 2 || b.r.bottom > sr.bottom - 2) {
          probs.push({ kind: 'EDGE_CLIP', text: b.text, box: [Math.round(b.r.left), Math.round(b.r.top), Math.round(b.r.right), Math.round(b.r.bottom)], svg: [Math.round(sr.right), Math.round(sr.bottom)] });
        }
      }

      // 2. Pairwise text bounding-box overlap check
      const tol = 0.5;
      for (let i = 0; i < boxes.length; i++) {
        for (let j = i + 1; j < boxes.length; j++) {
          const a = boxes[i].r;
          const b = boxes[j].r;
          const overlapX = Math.min(a.right, b.right) - Math.max(a.left, b.left);
          const overlapY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
          if (overlapX > tol && overlapY > tol) {
            probs.push({
              kind: 'TEXT_OVERLAP',
              a: boxes[i].text,
              b: boxes[j].text,
              ox: Math.round(overlapX * 10) / 10,
              oy: Math.round(overlapY * 10) / 10,
            });
          }
        }
      }

      // 3. Text overflowing its immediate enclosing card/pill rect (X and Y)
      for (const b of boxes) {
        const cx = (b.r.left + b.r.right) / 2;
        const cy = (b.r.top + b.r.bottom) / 2;
        let best = null;
        for (const rc of rects) {
          if (rc.w >= sr.width - 5 && rc.h >= sr.height - 5) continue;
          if (cx >= rc.r.left && cx <= rc.r.right && cy >= rc.r.top && cy <= rc.r.bottom) {
            const area = rc.r.width * rc.r.height;
            if (!best || area < best.area) best = { area, rc };
          }
        }
        if (best) {
          const rr = best.rc.r;
          if (best.rc.h >= b.r.height * 0.9 && best.rc.w >= 40) {
            if (b.r.left < rr.left - 1.5 || b.r.right > rr.right + 1.5) {
              probs.push({
                kind: 'BOX_OVERFLOW_X',
                text: b.text,
                textW: Math.round(b.r.width),
                boxW: Math.round(rr.width),
                leftDiff: Math.round(b.r.left - rr.left),
                rightDiff: Math.round(rr.right - b.r.right),
              });
            }
            if (b.r.top < rr.top + 0.5 || b.r.bottom > rr.bottom - 0.5) {
              probs.push({
                kind: 'BOX_OVERFLOW_Y',
                text: b.text,
                topDiff: Math.round((b.r.top - rr.top) * 10) / 10,
                botDiff: Math.round((rr.bottom - b.r.bottom) * 10) / 10,
              });
            }
          }
        }

        // 4. Text collision with horizontal accent bars
        for (const ln of lines) {
          if (ln.strokeW >= 2.5 && ln.r.height <= 6 && ln.r.width >= 30) {
            const ox = Math.min(b.r.right, ln.r.right) - Math.max(b.r.left, ln.r.left);
            const oy = Math.min(b.r.bottom, ln.r.bottom) - Math.max(b.r.top, ln.r.top);
            if (ox > 0 && oy > -2.0) {
              probs.push({
                kind: 'ACCENT_LINE_COLLISION',
                text: b.text,
                oy: Math.round(oy * 10) / 10,
              });
            }
          }
        }
      }
      return probs;
    });

    if (issues.length) report.push({ file, issues });
    const shotSvgs = new Set([
      '00b-sse-utf8-jitter.svg',
      '02-llm-context-budget.svg',
      '05b-mcp-a2a-sequence.svg',
      '07c-sandbox-isolation-spectrum.svg',
      '08b-hysteresis-compaction.svg',
      '09b-retrieval-encoders-arch.svg',
      '12-exploration-branching.svg',
      '15-eval-passk-observability.svg',
      '16b-ppo-grpo-dapo-clipping.svg',
      '17b-langgraph-pregel-interrupt.svg',
      '20b-bo-gp-ucb-acquisition.svg',
    ]);
    if (shotSvgs.has(file)) {
      const shortName = 'svg-' + file.split('-')[0] + '.png';
      await page.locator('svg').screenshot({ path: path.join(SHOT_DIR, shortName) });
    }
  }
  return { total: svgs.length, svgs, report };
}

(async () => {
  const { server, base } = await startServer();
  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      executablePath: findBrowser(),
      args: ['--no-sandbox'],
    });

    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push('PAGEERROR: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push('CONSOLE: ' + m.text()); });
    page.on('response', (r) => {
      if (r.status() >= 400 && r.url().startsWith(base)) errors.push(`HTTP ${r.status()} ${r.url()}`);
    });

    // 1. SVG Zero-Overlap, Zero-Clipping, Zero-Overflow, Min-Font >= 14px Audit across ALL 38 diagrams
    const svgAudit = await auditAllSvgs(page);
    if (svgAudit.report.length > 0) {
      console.log('SVG_ISSUES_JSON=' + JSON.stringify(svgAudit.report, null, 2));
      throw new Error(`SVG audit issues detected in ${svgAudit.report.length}/${svgAudit.total} diagrams!`);
    }
    console.log(`PASS SVG AUDIT: ${svgAudit.total}/${svgAudit.total} diagrams have 0 overlaps, 0 edge clips, 0 box overflows (X/Y), 0 accent collisions, 0 sub-14px fonts.`);

    // 2. Homepage Light/Dark, Hero Pause, Part Filters & Search
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base, { waitUntil: 'load' });
    // Force light mode explicitly first
    const curTheme = await page.locator('html').getAttribute('data-theme');
    if (curTheme === 'dark') await page.locator('#theme-toggle').click();
    await page.waitForTimeout(450);
    assert.equal(await page.locator('.chapter-row').count(), 22);
    await page.screenshot({ path: path.join(SHOT_DIR, 'home-light.png') });

    // Part filter
    await page.locator('#part-filters button[data-part="p6"]').click();
    assert.equal(await page.locator('.part-block:not([hidden])').count(), 1);
    await page.locator('#part-filters button[data-part="all"]').click();
    assert.equal(await page.locator('.part-block:not([hidden])').count(), 6);

    assert.equal(await page.locator('.trace-demo').count(),0);
    await page.locator('.af-transport').click();
    assert.equal(await page.locator('.af-loop-stage.af-still').count(),1);
    await page.locator('.af-transport').click();
    assert.equal(await page.locator('.af-loop-stage.af-still').count(),0);
    await page.goto(base+'chapters/21-glossary-roadmap.html#review-task',{waitUntil:'load'});
    // A decision must reflect both the original records and the archive response.
    const choose = action=>page.locator(`[data-action="${action}"]`).click();
    const outcome = async re=>assert.match(await page.locator('#trace-verdict').textContent(),re);
    const another = ()=>page.locator('#case-next').click();
    await choose('submit');
    await outcome(/还缺 2 号/);
    await choose('lookup');
    await outcome(/读数是 42/);
    await choose('submit');
    await outcome(/已提交/);
    await another();
    await choose('submit');
    await outcome(/已提交/);
    await another();
    await choose('submit');
    await outcome(/报警/);
    await choose('hold');
    await outcome(/已暂停/);
    await another();
    await choose('lookup');
    await outcome(/也没有/);
    await choose('hold');
    await outcome(/已暂停/);
    await another();
    await choose('hold');
    await outcome(/60 还是 62/);
    await page.locator('#case-reset').click();
    assert.equal(await page.locator('[data-action="hold"]').isDisabled(),false);
    await page.goto(base,{waitUntil:'load'});
    await page.locator('#practice a[href="practicum.html"]').click();
    assert.equal(await page.locator('.practice-index a').count(),12);
    await page.locator('details.task-index summary').click();
    await page.locator('.practice-index a[href="#task-10"]').click();
    assert.match(await page.locator('#task-10').textContent(),/复测/);
    assert.match(await page.locator('main').textContent(),/--agent --student/);
    await page.goto(base,{waitUntil:'load'});
    await page.locator('#practice a[href="loop.html"]').click();
    await page.locator('.prose > a[href="#transfer"]').click();
    assert.match(await page.locator('#transfer').textContent(),/自习室/);
    await page.goto(base, {waitUntil:'load'});
    // Search modal
    await page.locator('#search-open').click();
    await page.locator('#search-input').fill('GRPO');
    assert.ok((await page.locator('#search-results a').count()) >= 1);
    await page.locator('#search-input').fill('zzznosuchterm999');
    assert.match(await page.locator('#search-results').textContent(), /没有找到/);
    await page.keyboard.press('Escape');

    // Dark mode homepage screenshot
    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(350);
    assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
    await page.screenshot({ path: path.join(SHOT_DIR, 'home-dark.png') });
    // Switch back to light for chapter checks
    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(200);

    // 3. Crawl all 22 chapters on Desktop & verify local diagram references + zero orphan SVGs
    const chapterFiles = fs.readdirSync(path.join(ROOT, 'chapters')).filter((f) => /^\d{2}-.*\.html$/.test(f)).sort();
    assert.equal(chapterFiles.length, 22);
    let explorations = 0, totalMath = 0, totalWidgets = 0, totalWorkbenches = 0, totalDiagrams = 0, totalExercises = 0;
    const referencedSvgs = new Set();

    for (const f of chapterFiles) {
      await page.goto(base + 'chapters/' + f, { waitUntil: 'load' });
      assert.equal(await page.locator('h1').count(), 1, `h1 count in ${f}`);
      assert.equal(await page.locator('.katex-error').count(), 0, `katex error in ${f}`);
      const cleanText = await page.evaluate(() => {
        const c = document.body.cloneNode(true);
        c.querySelectorAll('pre, code, script, style, textarea, .katex-mathml, .wb-code-table').forEach((n) => n.remove());
        return c.textContent || '';
      });
      assert.ok(!/^\s*:::/m.test(cleanText), `unrendered ::: in ${f}`);
      assert.ok(!/\[\[widget:/.test(cleanText), `unrendered widget in ${f}`);
      assert.ok(!/\[\[workbench:/.test(cleanText), `unrendered workbench in ${f}`);
      assert.ok(!/AF[A-Z]+\d+(?:ENDTOKEN|END)/.test(cleanText), `unresolved token in ${f}`);
      assert.ok(!/\*\*/.test(cleanText), `raw ** markdown found in ${f}`);
      assert.ok(!/`/.test(cleanText), `raw backtick found in ${f}`);

      // Verify all internal relative links resolve on disk
      const hrefs = await page.locator('a[href]').evaluateAll((els) => els.map((e) => e.getAttribute('href') || ''));
      for (const h of hrefs) {
        if (/^(https?:|mailto:|#|javascript:)/.test(h)) continue;
        const relPath = h.split(/[?#]/)[0];
        if (!relPath) continue;
        const targetFile = path.resolve(ROOT, 'chapters', relPath);
        assert.ok(fs.existsSync(targetFile), `Broken internal link in ${f}: ${h}`);
      }

      // Scoped strictly to .diagram-stage img[src] / local assets/diagrams/ paths (NOT external https:// URLs)
      const diagSrcs = await page.locator('.diagram-stage img').evaluateAll((imgs) =>
        imgs.map((img) => ({
          src: img.getAttribute('src') || '',
          ok: img.complete && img.naturalWidth > 0,
        }))
      );
      for (const d of diagSrcs) {
        assert.ok(d.ok, `broken diagram image in ${f}: ${d.src}`);
        if (!/^https?:\/\//i.test(d.src) && d.src.includes('assets/diagrams/')) {
          const resolved = path.resolve(ROOT, 'chapters', d.src.split('#')[0].split('?')[0]);
          assert.ok(fs.existsSync(resolved), `Missing local diagram on disk in ${f}: ${d.src}`);
          referencedSvgs.add(path.basename(resolved));
        }
      }

      // Layout geometry regression check: exercises & callouts must NOT split inline nodes into skinny flex columns
      const layoutIssues = await page.evaluate(() => {
        const probs = [];
        document.querySelectorAll('details.exercise summary').forEach((sum, idx) => {
          const q = sum.querySelector('.exercise-q');
          if (!q) {
            probs.push(`summary[${idx}] missing .exercise-q wrapper`);
            return;
          }
          const sr = sum.getBoundingClientRect();
          const qr = q.getBoundingClientRect();
          if (sr.width > 300 && qr.width < sr.width * 0.55) {
            probs.push(`summary[${idx}] .exercise-q squished (${Math.round(qr.width)}/${Math.round(sr.width)})`);
          }
        });
        document.querySelectorAll('.callout-title').forEach((ct, idx) => {
          const txt = ct.querySelector('.callout-text');
          if (!txt) {
            probs.push(`callout-title[${idx}] missing .callout-text wrapper`);
            return;
          }
          const cr = ct.getBoundingClientRect();
          const tr = txt.getBoundingClientRect();
          if (cr.width > 240 && tr.width < cr.width * 0.6) {
            probs.push(`callout-title[${idx}] .callout-text squished (${Math.round(tr.width)}/${Math.round(cr.width)})`);
          }
        });
        return probs;
      });
      assert.deepEqual(layoutIssues, [], `Layout geometry regression in ${f}: ${layoutIssues.join('; ')}`);

      // Grade once per round and verify a retry with a different distractor, then both correct.
      const expected = [
        [/第一帧差值 5/, /第二帧 HALT/], [/保留 v1 成绩/, /单独申请提交/],
        [/会增大选错/, /88.1%/], [/^20$/, /^896$/], [/^重放、冲突$/, /结果未知/],
        [/改通道另发请求/, /共同的现代版本/], [/已执行，待验收/, /当前套件复测/],
        [/保留延迟/, /实际外发/], [/原因待查/, /^200$/], [/100% 和 75%/, /80% 和 100%/],
        [/保留 B，暂停 C/, /暂停 B、C、D、E/], [/从 A 变为 B/, /0.50，选 A/],
        [/新操作能补证据/, /剩 1 次，已有 1 份/], [/^A、B、C$/, /^B、A、C$/],
        [/^80%$/, /^83 题$/], [/^6\/7 和 2\/7$/, /87\.75% 和 42\.25%/],
        [/乙得分高，只有甲达标/, /√3 和 −1/], [/两条，审批前/, /服务端按原操作号/],
        [/3 和 4/, /保留冲突/], [/暂停 A，B 可/, /X 已进入对账/],
        [/只改第二次观测/, /后者可以开始寻优/], [/另取未见任务/, /70% 和 87.5%/]
      ][Number(f.slice(0,2))];
      const quiz = page.locator('.checkpoint');
      assert.equal(await quiz.locator('input[type=radio]').count(),6);
      assert.ok(await quiz.locator('[data-round="1"]').isHidden());
      const diagnostics = [new Set(),new Set()];
      const wrong = [[],[]];
      for (let turn=0;turn<3;turn++) {
        for (let round=0;round<2;round++){
          const box=quiz.locator('[data-round="'+round+'"]');
          const options=box.locator('.answer-item span');
          const labels=await options.allTextContents();
          assert.equal(labels.filter(v=>expected[round].test(v)).length,1,'answer key '+f+' #'+round);
          if(!turn)wrong[round]=labels.filter(v=>!expected[round].test(v));
          const index=labels.findIndex(v=>turn===2?expected[round].test(v):wrong[round][turn]===v);
          await box.locator('input').nth(index).check();
          await box.locator('button[type=submit]').click();
          const reply=box.locator('[data-reason]');
          assert.equal(await reply.getAttribute('data-good'),String(turn===2),f);
          assert.ok(await reply.isVisible());
          if(turn<2)diagnostics[round].add(await reply.locator('.diagnosis').innerText());
          assert.ok(await box.locator('input').first().isDisabled());
        }
        assert.ok(await quiz.locator('.reflect').isVisible());
        if(turn!==2)await quiz.locator('.check-retry').click();
      }
      assert.ok(diagnostics.every(d=>d.size===2));
      assert.match(await quiz.locator('.check-finish').textContent(),/2 \/ 2/);
      await page.locator('details.further').evaluateAll(els=>els.forEach(el=>el.open=true));
      for (const panel of await page.locator('[data-explore]').all()) {
        explorations++;
        const orig=await panel.locator('.ex-result').innerText();
        assert.ok(orig.length > 10);
        const first=panel.locator('input,select').first();
        await first.evaluate(el => {el.value=el.tagName==='SELECT'?'1':el.max; el.dispatchEvent(new Event('input',{bubbles:true}))});
        assert.notEqual(await panel.locator('.ex-result').innerText(),orig,f);
      }
      totalMath += await page.locator('.katex').count();
      totalWidgets += await page.locator('[data-widget]').count();
      totalWorkbenches += await page.locator('[data-workbench]').count();
      totalDiagrams += await page.locator('.diagram-card').count();
      totalExercises += await page.locator('details.exercise').count();
    }
    assert.equal(explorations, 9);
    assert.equal(totalWidgets, 16);
    assert.equal(totalWorkbenches, 12);
    assert.equal(totalDiagrams, 38);
    assert.ok(totalExercises >= 66);
    const orphanSvgs = svgAudit.svgs.filter((s) => !referencedSvgs.has(s));
    assert.deepEqual(orphanSvgs, [], `Orphan SVG diagrams not referenced in any chapter: ${orphanSvgs.join(', ')}`);
    console.log(`PASS 22 CHAPTERS: ${totalMath} KaTeX nodes, ${totalDiagrams} diagrams (0 orphans), ${totalWidgets} labs, ${totalWorkbenches} workbenches, ${totalExercises} exercises.`);

    // Exercise multiline selections on the same S02 source as the reported problem.
    await page.goto(base+'chapters/00-engineering-launchpad.html#stage-02');
    const wb2=page.locator('[data-workbench="stage-02"]');
    await wb2.locator('[data-walk="1"]').click();
    await wb2.locator('[data-act="toggle-full"]').click();
    const source=wb2.locator('[data-pane="code"] .wb-code-scroll');
    const verifySelection=async locator=>{
      await locator.scrollIntoViewIfNeeded();
      await locator.evaluate(el=>{
        const range=document.createRange();
        range.selectNodeContents(el);
        const selection=getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      });
      const checks=await locator.evaluate(el=>{
        if(!getSelection().toString().trim()) throw Error('selection empty');
        return [el,...el.querySelectorAll('.wb-lc,.tok-com,.tok-kw,.tok-str,.tok-num')].map(node=>{
          const paint=getComputedStyle(node,'::selection');
          let alpha=1;
          for(let a=node;a;a=a.parentElement)alpha*=Number(getComputedStyle(a).opacity);
          return [paint.color,paint.backgroundColor,alpha];
        });
      });
      for(const style of checks)assert.deepEqual(style,['rgb(8, 27, 53)','rgb(168, 222, 255)',1]);
    };
    for(const theme of ['light','dark']){
      if ((await page.locator('html').getAttribute('data-theme'))!==theme) await page.locator('#theme-toggle').click();
      await wb2.locator('[data-tab="code"]').click();
      await source.evaluate(el=>el.scrollTop=0);
      await verifySelection(source);
      await source.screenshot({path:path.join(SHOT_DIR,'selected-'+theme+'.png')});
      await verifySelection(page.locator('.code-wrap pre').first());
      await wb2.locator('[data-tab="eco"]').click();
      await verifySelection(wb2.locator('[data-pane="eco"] .wb-code-scroll'));
    }
    await page.locator('#theme-toggle').click();
    console.log('PASS code selections across light and dark, prose and both workbench panes.');

    // 4a. Test API config dialog & embedded 12-stage workbench interactions
    await page.goto(base + 'chapters/01-what-is-agent.html', { waitUntil: 'load' });
    await page.locator('[data-tab="run"]').click();
    if(!await page.locator('.wb-live').evaluate(e=>e.open))await page.locator('.wb-live > summary').click();
    await page.locator('#api-config-open').click();
    assert.ok(await page.locator('#api-config-dialog').evaluate((d) => d.open));
    await page.locator('#api-config-close').click();
    await page.locator('[data-tab="code"]').click();
    const wb1 = page.locator('.workbench-card[data-workbench="stage-01"]');
    assert.ok((await wb1.locator('.wb-code-line.is-hl').count()) > 0, 'Expected highlighted code lines in stage-01');
    assert.ok((await wb1.locator('.wb-py-list li').count()) >= 2, 'Expected Python beginner guide items in stage-01');
    await wb1.locator('[data-walk="2"]').click();
    await wb1.locator('[data-act="toggle-full"]').click();
    assert.ok((await wb1.locator('.wb-code-line').count()) > 100, 'Expected full-file view after toggle');
    assert.ok(await wb1.locator('.wb-code-line.is-hl').first().evaluate(el=>{
      const a=el.getBoundingClientRect(), b=el.closest('.wb-code-scroll').getBoundingClientRect();
      return a.top >= b.top && a.bottom <= b.bottom;
    }), 'expanded code should keep the first highlighted line in view');
    await wb1.locator('[data-act="toggle-full"]').click();
    await wb1.locator('[data-tab="eco"]').click();
    assert.match(await wb1.locator('[data-pane="eco"]').textContent(), /labs_ecosystem\/01_openai_responses_agent\.py/);
    await wb1.locator('[data-tab="run"]').click();
    await wb1.locator('[data-act="run-offline"]').click();
    assert.match(await wb1.locator('[data-out="trace"]').textContent(), /断言通过/);
    await wb1.locator('[data-tab="arch"]').click();
    assert.equal(await wb1.locator('.wb-arch-node').count(), 12);
    await wb1.locator('[data-tab="code"]').click();
    await wb1.scrollIntoViewIfNeeded();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch01-workbench.png') });

    // Delayed responses must not restore a cleared key. No request leaves localhost.
    await page.route('**/api/status', route=>route.fulfill({json:{ok:true,python:'test',env_key_configured:false}}));
    await page.reload({waitUntil:'load'});
    await page.locator('#api-server-hint.is-ok').waitFor({state:'attached'});
    await page.locator('[data-tab="run"]').click();
    if(!await page.locator('.wb-live').evaluate(e=>e.open))await page.locator('.wb-live > summary').click();
    await page.locator('#api-config-open').click();
    await page.locator('#api-key').fill('test-only');
    await page.locator('#api-save-btn').click();
    let releaseProbe;
    const pendingProbe = new Promise(resolve=>{releaseProbe=resolve});
    await page.route('**/api/llm/chat',async route=>{
      await pendingProbe;
      await route.fulfill({json:{ok:true,response:{text:'OK'}}});
    });
    await page.evaluate(()=>{window.confirm=()=>true;});
    const called = page.waitForRequest('**/api/llm/chat');
    await page.locator('#api-test-btn').click();
    await called;
    await page.locator('#api-clear-btn').click();
    const answered = page.waitForResponse('**/api/llm/chat');
    releaseProbe();
    await answered;
    await page.locator('#api-config-close').click();
    await page.locator('[data-tab="run"]').click();
    if(!await page.locator('.wb-live').evaluate(e=>e.open))await page.locator('.wb-live > summary').click();
    await page.locator('#api-config-open').click();
    assert.equal(await page.locator('#api-key').inputValue(),'');
    await page.locator('#api-config-close').click();
    await page.unroute('**/api/llm/chat');
    await page.unroute('**/api/status');

    // 4. Exercise key interactive widgets & capture visual screenshots
    await page.goto(base + 'chapters/00-engineering-launchpad.html', { waitUntil: 'load' });
    await page.locator('[data-al-m="block"]').click();
    assert.match(await page.locator('#al-msg').textContent(), /事件循环/);

    await page.goto(base + 'chapters/01-what-is-agent.html', { waitUntil: 'load' });
    await page.locator('[data-mode="closed"]').click();
    await page.locator('[data-act="run"]').click();
    await page.waitForTimeout(2200);
    assert.match(await page.locator('[data-out="summary"]').textContent(), /5\/5/);

    await page.goto(base + 'chapters/02-llm-sampling-reasoning.html', { waitUntil: 'load' });
    await page.locator('#ts-draw').click();
    assert.match(await page.locator('#ts-result').textContent(), /抽样结果/);
    await page.locator('details.exercise').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch02-exercises.png') });

    await page.goto(base + 'chapters/03-transformer-kv-context.html', { waitUntil: 'load' });
    await page.locator('[data-att-sc="small"]').click();
    assert.match(await page.locator('#att-msg').textContent(), /防尘箱/);
    await page.locator('[data-att-i="6"]').click();
    const prefix = await page.locator('#att-bars').textContent();
    await page.locator('[data-att-sc="heavy"]').click();
    assert.deepEqual((await page.locator('#att-bars').textContent()).match(/\d+%/g),prefix.match(/\d+%/g));
    await page.locator('[data-kv-mode="bad"]').click();
    assert.match(await page.locator('#kv-rate').textContent(), /0\.0%/);
    await page.locator('[data-kv-mode="good"]').click();
    await page.locator('[data-widget="attention-inspector"]').scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch02-attention-lab.png') });

    await page.goto(base + 'chapters/04-tool-calling-aci.html', { waitUntil: 'load' });
    await page.locator('[data-preset="ok"]').click();
    await page.locator('[data-preset="replay"]').click();
    assert.match(await page.locator('#tv-msg').textContent(), /幂等命中/);
    await page.locator('.diagram-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch04-diagram.png') });

    await page.locator('[data-preset="conflict"]').click();
    assert.match(await page.locator('#tv-msg').textContent(), /冲突/);
    // Lightbox open & close check (Light + Dark modes)
    await page.locator('.diagram-stage').first().click();
    assert.ok(await page.locator('#image-dialog').evaluate((d) => d.open));
    await page.locator('#lightbox-close').click();

    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(200);
    assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
    await page.locator('.diagram-stage').first().click();
    assert.ok(await page.locator('#image-dialog').evaluate((d) => d.open));
    const darkLightboxBg = await page.locator('.lightbox-stage').evaluate((el) => getComputedStyle(el).backgroundColor);
    assert.equal(darkLightboxBg, 'rgb(19, 30, 51)', `Expected dark .lightbox-stage background rgb(19, 30, 51), got ${darkLightboxBg}`);
    await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch04-lightbox-dark.png') });
    await page.locator('#lightbox-close').click();
    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(150);

    await page.goto(base + 'chapters/06-state-machine-harness.html', { waitUntil: 'load' });
    for (let i = 0; i < 5; i++) await page.locator('#sm-next').click();
    assert.match(await page.locator('#sm-json').textContent(), /DELIVERED/);

    await page.goto(base + 'chapters/08-context-engineering.html', { waitUntil: 'load' });
    await page.locator('#cb-opt').click();
    assert.match(await page.locator('#cb-msg').textContent(), /健康状态/);
    await page.locator('.diagram-card').nth(1).scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch08-light.png') });
    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch08-dark.png') });
    await page.locator('#theme-toggle').click();
    await page.waitForTimeout(150);

    await page.goto(base + 'chapters/09-hybrid-rag.html', { waitUntil: 'load' });
    assert.match(await page.locator('#rrf-out').textContent(), /文档 A/);
    await page.locator('[data-vq="1"]').click();
    assert.match(await page.locator('#vq-msg').textContent(), /BM25/);

    await page.goto(base + 'chapters/10-long-horizon-memory.html', { waitUntil: 'load' });
    assert.match(await page.locator('#md-msg').textContent(), /保留度/);

    await page.goto(base + 'chapters/11-reasoning-planning.html', { waitUntil: 'load' });
    await page.locator('#uct-step').click();
    assert.match(await page.locator('#uct-list').textContent(), /N=13/);

    await page.goto(base + 'chapters/13-async-execution.html', { waitUntil: 'load' });
    await page.locator('#as-stale').check();
    assert.match(await page.locator('#as-msg').textContent(), /迟到报告拦截/);
    await page.locator('.diagram-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch13-diagram.png') });

    await page.goto(base + 'chapters/15-evaluation-observability.html', { waitUntil: 'load' });
    assert.match(await page.locator('#pk-pow').textContent(), /32\.8%/);
    await page.locator('.diagram-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch15-diagram.png') });
    await page.locator('#pk-k').fill('10');
    await page.locator('#pk-p').fill('0.98');
    assert.equal(await page.locator('#pk-at').textContent(),'>99.9%');
    await page.locator('#pk-p').fill('1');
    assert.equal(await page.locator('#pk-at').textContent(),'100.0%');
    await page.locator('#pk-sample').click();
    assert.equal(await page.locator('#pk-at').textContent(),'90.0%');
    assert.equal(await page.locator('#pk-pow').textContent(),'30.0%');

    await page.goto(base + 'chapters/16-agentic-rl-posttraining.html', { waitUntil: 'load' });
    await page.locator('#gp-all1').click();
    assert.match(await page.locator('#gp-msg').textContent(), /零方差陷阱/);
    await page.locator('#gp-all0').click();
    await page.locator('#gp-1').fill('0.1');
    assert.match(await page.locator('#gp-msg').textContent(), /0\.025\) \/ 0\.04330 ≈ 1\.73/);

    await page.goto(base+'chapters/17-open-source-agent-architectures.html#export-demo');
    for (const [batch,source,answer] of [['B','normal',/B 批/],['A','old',/B 批/],['A','partial',/只有第一行/],['A','normal',/核对通过/]]) {
      await page.locator('#csv-batch').selectOption(batch);
      await page.locator('#csv-source').selectOption(source);
      await page.locator('#csv-export').click();
      await page.locator('#csv-check').click();
      assert.match(await page.locator('#csv-result').textContent(),answer);
    }

    // Capstone MZI alignment lab test + screenshot
    await page.goto(base + 'chapters/20-closed-loop-quantum-agent.html', { waitUntil: 'load' });
    assert.ok(await page.locator('details.further').count());
    assert.equal(await page.locator('details.further[open]').count(),0);
    assert.ok(await page.locator('#mz-auto').isVisible());
    await page.locator('details.further').evaluateAll(els=>els.forEach(el=>el.open=true));
    await page.locator('.diagram-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch19-diagram.png') });
    await page.locator('#hero-motion-toggle').click();
    assert.equal(await page.locator('#hero-motion-toggle').getAttribute('aria-pressed'), 'true');
    await page.locator('#hero-motion-toggle').click();
    assert.equal(await page.locator('#hero-motion-toggle').getAttribute('aria-pressed'), 'false');

    await page.locator('#balance').click();
    assert.equal(await page.locator('#beam1').textContent(), '0.50');
    assert.equal(await page.locator('#beam2').textContent(), '0.50');
    for (const [angle, values] of [[90,['60','60']], [0,['100','20']], [180,['20','100']]]) {
      await page.locator(`[data-angle="${angle}"]`).click();
      assert.deepEqual(await page.locator('[data-sample="0"] span').allTextContents(), values);
      assert.deepEqual(await page.locator('[data-sample="1"] span').allTextContents(), ['60','60']);
    }
    await page.locator('#mz-spike').click();
    assert.match(await page.locator('#mz-log').textContent(), /REJECT/);
    await page.locator('#mz-auto').click();
    await page.waitForFunction(() => document.getElementById('mz-safe').textContent.includes('LOCKED'), null, { timeout: 9000 });
    const vLocked = parseFloat(await page.locator('#mz-v').textContent());
    assert.ok(vLocked > 0.97, `Expected V > 0.97, got ${vLocked}`);
    await page.locator('.lab-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch19-mzi-lab.png') });

    await page.locator('#mz-trip').click();
    assert.match(await page.locator('#mz-safe').textContent(),/TRIPPED/);
    assert.equal(await page.locator('#mz-auto').isDisabled(), true);
    await page.locator('#mz-reset').click();
    await page.locator('#mz-budget').fill('1');
    await page.locator('#mz-auto').click();
    await page.waitForFunction(()=>document.querySelector('#mz-safe').textContent.includes('预算耗尽'),null,{timeout:4500});
    await page.setViewportSize({width:390,height:844});
    const focus=page.locator('.diagram-stage').first();
    await focus.focus();
    await page.keyboard.press('Enter');
    await page.locator('#lightbox-img').waitFor();
    const natural=(await page.locator('#lightbox-img').boundingBox()).width;
    assert.ok(natural>=900);
    await page.locator('[data-zoom="plus"]').click();
    assert.ok((await page.locator('#lightbox-img').boundingBox()).width>natural);
    await page.locator('[data-zoom="fit"]').click();
    assert.ok((await page.locator('#lightbox-img').boundingBox()).width<390);
    await page.keyboard.press('Escape');
    assert.ok(await focus.evaluate(el=>el===document.activeElement));
    await page.setViewportSize({width:1440,height:900});

    // Diagram 19 screenshot check
    await page.goto(base + 'chapters/19-hardware-control-safety.html', { waitUntil: 'load' });
    await page.locator('.diagram-card').first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOT_DIR, 'ch18-diagram.png') });

    // Bookmark persistence check
    await page.locator('#mark-done-btn').click();
    await page.reload({ waitUntil: 'load' });
    assert.equal(await page.locator('#mark-done-btn').getAttribute('aria-pressed'), 'true');
    console.log('PASS ALL 16 INTERACTIVE WIDGETS, ECOSYSTEM TAB, LIGHTBOX & PERSISTENCE.');

    // 5. Responsive Overflow Check across 4 viewports on ALL 26 pages
    const allPaths = ['index.html','practicum.html','loop.html','station.html'].concat(chapterFiles.map((f) => 'chapters/' + f));
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 768, height: 900 },
      { width: 390, height: 844 },
      { width: 320, height: 850 },
    ]) {
      await page.setViewportSize(vp);
      for (const rel of allPaths) {
        await page.goto(base + rel, { waitUntil: 'load' });
        await page.locator('details.further').evaluateAll(els=>els.forEach(el=>el.open=true));
        const overflow = await page.evaluate(() => ({
          sw: document.documentElement.scrollWidth,
          iw: window.innerWidth,
        }));
        assert.ok(
          overflow.sw <= overflow.iw + 1,
          `Horizontal overflow at ${vp.width}px in ${rel}: scrollWidth=${overflow.sw} > innerWidth=${overflow.iw}`
        );
      }
      if (vp.width === 390) {
        await page.goto(base, { waitUntil: 'load' });
        await page.waitForTimeout(350);
        await page.screenshot({ path: path.join(SHOT_DIR, 'mobile-390.png') });
      }
    }
    console.log('PASS RESPONSIVE ZERO-OVERFLOW across 1440 / 768 / 390 / 320 on all 26 pages.');

    // 6. axe-core WCAG 2.0/2.1 A/AA audit in BOTH Light and Dark modes (expanded across all 6 parts)
    await page.setViewportSize({ width: 1440, height: 900 });
    const auditPages = allPaths;
    await page.emulateMedia({reducedMotion:'reduce'});
    for (const theme of ['light', 'dark']) {
      await page.goto(base, { waitUntil: 'load' });
      const nowDark = (await page.locator('html').getAttribute('data-theme')) === 'dark';
      if ((theme === 'dark') !== nowDark) await page.locator('#theme-toggle').click();
      await page.waitForTimeout(200);
      for (const rel of auditPages) {
        await page.goto(base + rel, { waitUntil: 'load' });
        await page.locator('details.further').evaluateAll(els=>els.forEach(el=>el.open=true));
        await page.evaluate(()=>document.fonts.ready);
        await page.locator('#search-open:enabled').waitFor({state:'attached'});
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
        const res = await page.evaluate(() =>
          axe.run({ runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } })
        );
        if (res.violations.length > 0) {
          console.log('AXE_VIOLATIONS', theme, rel, JSON.stringify(res.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.slice(0, 3).map((n) => [n.target,n.failureSummary]) })), null, 2));
        }
        assert.equal(res.violations.length, 0, `WCAG violation in ${rel} (${theme})`);
      }
    }
    console.log('PASS WCAG 2.0/2.1 AA AUDIT in both Light and Dark modes (0 violations).');

    assert.deepEqual(errors, [], 'Unexpected console/page/HTTP errors');
    console.log('\nALL AGENT FORGE CHECKS PASSED WITH ZERO ISSUES!');
  } finally {
    await browser?.close();
    server.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
