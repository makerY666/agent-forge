'use strict';
const {chromium}=require('playwright-core');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
const fs=require('node:fs');

const base=process.env.BOOK_URL || pathToFileURL(process.cwd()+path.sep).href;
const executablePath=[process.env.CHROMIUM_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium','/usr/bin/google-chrome'].find(x=>x&&fs.existsSync(x));

async function journey(browser,mobile) {
  const ctx=await browser.newContext({viewport: mobile?{width:390,height:844}:{width:1440,height:900},
    hasTouch:mobile,isMobile:mobile,colorScheme:mobile?'dark':'light',reducedMotion:'reduce'});
  const p=await ctx.newPage();
  p.setDefaultTimeout(10000);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('response',r=>{if(r.status()>=400)errors.push(r.url())});
  const loc=s=>p.locator(s);
  const go=async s=>{await p.goto(new URL(s,base).href,{waitUntil:'load',timeout:35000})};
  const click=async s=>mobile?loc(s).tap():loc(s).click();
  const openNav=async key=>{
    if(mobile) {
      await click('.af-mobile > summary');
      await click(`.af-mobile a[data-place="${key}"]`);
    }else{
      const link=loc(`.header-nav a[data-place="${key}"]`);
      await link.locator('xpath=ancestor::details/summary').press('Enter');
      await link.press('Enter');
    }
  };
  try{
    await go('index.html');
    assert.equal(await loc('#resume-reading').getAttribute('href'),'chapters/00-engineering-launchpad.html');
    assert.equal(await loc('.trace-demo,#api-config-open,#font-inc').count(),0);
    assert.ok(await loc('.af-loop-stage.af-still').isVisible());
    await click('.af-transport');
    await loc('.af-loop-stage.af-moving').waitFor();
    await click('.af-transport');
    await click('#resume-reading');
    await loc('.chapter-mast').waitFor();
    assert.ok(await loc('.af-navigation [data-place="directory"][aria-current]').count());
    await click('.af-type > summary');
    const size=()=>loc('.prose').evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
    const old=await size();
    await click('#font-inc');
    await p.waitForTimeout(300);
    assert.ok((await size())>old,'Reading size did not change');
    await p.keyboard.press('Escape');
    if(mobile){
      await click('#menu-toggle');
      await loc('#sidebar.open').waitFor();
      await click('#menu-toggle');
      assert.equal(await loc('#menu-toggle').getAttribute('aria-expanded'),'false');
    }
    const section=loc('.prose > h2').nth(2);
    const id=await section.getAttribute('id');
    await section.evaluate(e=>e.scrollIntoView({behavior:'instant'}));
    await p.waitForFunction(id=>JSON.parse(localStorage.getItem('af_resume')||'{}').section===id,id);
    // Use the visible sticky brand. Locator auto-scroll would move the article
    // to center the header before clicking and change the section under test.
    const box=await loc('.brand').boundingBox();
    if(mobile)await p.touchscreen.tap(box.x+20,box.y+20);
    else await p.mouse.click(box.x+20,box.y+20);
    await p.waitForFunction(()=>document.querySelector('#resume-reading')?.hash);
    assert.equal(await loc('#resume-reading').evaluate(e=>decodeURIComponent(e.hash.slice(1))),id);
    await click('#resume-reading');
    await p.waitForURL(/00-engineering-launchpad\.html#/);
    await p.evaluate(()=>document.fonts.ready);
    await p.waitForFunction(id=>{
      const top=document.getElementById(id)?.getBoundingClientRect().top;
      return top>50 && top<250;
    },id);
    await p.waitForTimeout(300);
    const y=await section.evaluate(e=>e.getBoundingClientRect().top);
    assert.ok(y>=60 && y<250, 'Resume anchor covered '+y);
    await openNav('manual');
    await loc('#task-3').waitFor();
    if(mobile)await click('#search-open'); else await p.keyboard.press('Control+k');
    await loc('#search-input').fill('自习室');
    const first=loc('#search-results a').first();
    await first.waitFor();
    assert.match(await first.getAttribute('href'),/loop.html#transfer$/);
    if(mobile) await first.tap(); else await p.keyboard.press('Enter');
    await loc('#transfer').waitFor();
    await openNav('glossary');
    await p.waitForURL(/#glossary$/);
    await p.waitForFunction(()=>document.querySelector('[data-place="glossary"][aria-current]'));
    await openNav('papers');
    await p.waitForURL(/#papers$/);
    await p.waitForFunction(()=>document.querySelector('[data-place="papers"][aria-current]'));
    await go('chapters/21-glossary-roadmap.html#review-task');
    await click('[data-action="lookup"]');
    assert.match(await loc('#trace-verdict').textContent(),/42/);
    await click('[data-action="submit"]');
    assert.match(await loc('#trace-verdict').textContent(),/已提交/);
    await go('chapters/01-what-is-agent.html#stage-01');
    await click('[data-tab="run"]');
    await click('[data-act="run-offline"]');
    await p.waitForFunction(()=>document.querySelector('[data-workbench] [data-out="trace"]')?.textContent.includes('断言通过'));
    if(process.env.BOOK_PYTHON) {
      await click('[data-act="run-python"]');
      await p.waitForFunction(()=>/本机 Python.*断言通过/.test(document.querySelector('.ws-verdict')?.textContent));
    }
    await click('.wb-live summary');
    await click('#api-config-open');
    await loc('#api-config-dialog[open]').waitFor();
    await click('#api-config-close');
    assert.deepEqual(errors,[]);
    console.log('PASS', mobile?'mobile dark touch':'desktop light keyboard',base);
  } finally {await ctx.close()}
}

(async()=>{
 const b=await chromium.launch({headless:true,executablePath});
 try{await journey(b,false);await journey(b,true)}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
