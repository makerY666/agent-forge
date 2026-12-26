'use strict';

// Check project paths and local static links independently of the build's index.
const {chromium}=require('playwright-core');
const {pathToFileURL,fileURLToPath}=require('node:url');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const base=pathToFileURL(process.cwd()+path.sep).href;
const files=['index.html','practicum.html','loop.html','station.html', ...fs.readdirSync('chapters')
  .filter(f=>f.endsWith('.html')).sort().map(f=>'chapters/'+f)];
const chrome=[process.env.CHROMIUM_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/google-chrome',
 '/usr/bin/chromium'].find(f=>f&&fs.existsSync(f));

async function inventory(p) {
  const pages=new Map(), titles=[];
  let count=0, tables=0, guides=0, code=0, math=0;
  await p.setViewportSize({width:390,height:844});
  for(const file of files){
    await p.goto(base+file);
    const data=await p.evaluate(async()=>{
      await document.fonts.ready;
      const list=s=>[...document.querySelectorAll(s)];
      const visible=s=>list(s).filter(el=>el.offsetWidth&& !el.closest('details:not([open])'));
      const stats=s=>{
        const els=visible(s);
        return [els.length,els.filter(x=>x.scrollWidth>x.clientWidth+2).length];
      };
      const result={ids:list('[id]').map(x=>x.id),links:list('a[href]').map(x=>x.href).filter(x=>x.startsWith('file:')),
        code:stats('.prose .code-wrap pre'),tables:stats('.prose .table-wrap'),math:stats('.prose .math-block')};
      list('details.further,details.exercise,details.tldr-card').forEach(el=>el.open=true);
      document.documentElement.style.setProperty('--reading','23px');
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
      result.outside=document.documentElement.scrollWidth-innerWidth;
      result.hiddenCode=stats('.prose .code-wrap pre')[1];
      return result;
    });
    assert.equal(new Set(data.ids).size,data.ids.length,'duplicate id in '+file);
    assert.ok(data.outside<=1,'23px font overflow: '+file);
    assert.equal(data.hiddenCode,0,'code soft wrapping: '+file);
    assert.equal(data.code[1],0,'unwrapped code at 390px: '+file);
    tables+=data.tables[0];guides+=data.tables[1];
    code+=data.code[0];math+=data.math[0];
    const visibleText=await p.locator('main').textContent();
    assert.doesNotMatch(visibleText,/Python\s*3\.(8|9|10)(?!\d)|uv run python|uv run pytest/,file);
    if(file.startsWith('chapters/')){
      assert.equal(await p.locator('main #apply a[href*="station.html#step-"]').count(),1,file);
      assert.equal(await p.locator('.checkpoint .check-round').count(),2,file);
      assert.equal(await p.locator('details.exercise').count(),3,file);
      const source=fs.readFileSync(file.replace('.html','.md'),'utf8').replace(/\r\n/g,'\n');
      const samples=[...source.matchAll(/^`{3}[^\n]*\n([\s\S]*?)^`{3}/gm)].map(x=>x[1].replace(/\n$/,''));
      const activities=await p.locator('.lab-card,.explorer,.trace-demo,.checkpoint,.phase-comparison,.export-demo')
        .evaluateAll(nodes=>nodes.map(el=>({id:el.id, title:el.querySelector('h2,h3,.lab-title')?.textContent.replace(/#$/,'').trim()})));
      for(const {id,title} of activities){
        assert.ok(id && title, 'Missing activity destination '+file);
        titles.push([title,file+'#'+id]);
      }
      const shown=await p.locator('.prose .code-wrap pre').allTextContents();
      assert.deepEqual(shown,samples,'source changed in rendered code: '+file);
    }
    pages.set(base+file,data);
  }
  for(const [file,page] of pages) for(const href of page.links){
    const dest=new URL(href),hash=decodeURIComponent(dest.hash.slice(1));
    dest.hash='';
    assert.ok(fs.existsSync(fileURLToPath(dest)),file+' missing '+href);
    if(hash)assert.ok(pages.get(dest.href)?.ids.includes(hash),file+' missing fragment '+href);
    count++;
  }
  assert.equal(titles.length,50);
  await p.goto(base+'index.html');
  await p.keyboard.press('/');
  for(const [query,url] of titles){
    await p.locator('#search-input').fill(query);
    const result=await p.locator('#search-results a').evaluateAll(els=>els.map(el=>el.getAttribute('href')));
    assert.ok(result.includes(url),'找不到 '+query+' → '+url);
  }
  await p.keyboard.press('Escape');
  console.log('PASS activity title search and anchors:',titles.length);
  console.log('PASS local links:',count,'pages:',pages.size,'visible code:',code,'math:',math,'tables needing pan:',guides+'/'+tables);
}
async function route(p) {
  const get=s=>p.locator(s);
  await p.goto(base+'index.html');
  assert.match(await get('.start-note').innerText(),/Python 3\.11/);
  await get('.af-cover-actions a[href="#journey"]').click();
  await get('#journey .journey-preview').click();
  await get('.shift-live').waitFor();
  assert.equal(await get('#shift-case option').count(),10);
  for(let i=0;i<10;i++){
    await get('#shift-case').selectOption(String(i));
    const stages=Number(await get('.shift input').getAttribute('max'));
    await get('.shift input').press('End');
    assert.match(await get('.shift-step').innerText(),/本班次收件结束/);
    if(i<=1){
      assert.equal(await get('[data-count="cost"]').innerText(),i===0?'25':'26');
      assert.equal(await get('[data-count="writes"]').innerText(),'1');
      assert.equal(await get('[data-channel=B] .shift-cells strong').last().innerText(),'0');
    }
    assert.match(await get('.shift pre').textContent(),/"answer"/);
    if(i===7||i===8)assert.equal(await get('.shift-station.blocked').count(),1);
    if(i===8)assert.match(await get('.shift-step').innerText(),/授权失效/);
    if(i===9){
      await get('.shift input').fill(String(stages-2));
      assert.match(await get('.shift-step').innerText(),/操作号不符/);
      assert.equal(await get('[data-channel="A"] .shift-cells strong').nth(1).innerText(),'—');
      await get('.shift input').press('End');
    }
    if(i===4||i===5)assert.equal(await get('.shift-station.blocked').count(),i===4?1:2);
    await get('.shift [data-go="1"]').click();
    assert.equal(await get('.shift input').inputValue(),'1');
    assert.ok(stages>=8);
  }
  await get('#shift-case').selectOption('1');
  await get('.shift input').fill('6');
  assert.equal(await get('[data-count="writes"]').innerText(),'1');
  assert.match(await get('.shift-step').innerText(),/没送达/);
  await get('.shift [data-go="1"]').click();
  assert.match(await get('.shift-step').innerText(),/对账/);
  await get('.shift [data-go="-1"]').click();
  assert.match(await get('.shift-step').innerText(),/没送达/);
  await get('[data-commit="1"]').check();
  await p.reload();assert.ok(await get('[data-commit="1"]').isChecked());
  await get('.route-rail a[href="#step-6"]').click();
  await p.waitForFunction(()=>JSON.parse(localStorage.getItem('af_resume')||'{}').section==='step-6');
  // Use the stationary header, avoiding Playwright's centering scroll.
  const brand=await get('.brand').boundingBox();
  await p.mouse.click(brand.x+18,brand.y+18);
  await p.waitForFunction(()=>document.querySelector('#resume-reading').hash==='#step-6');
  assert.match(await get('[data-tracker="project"]').innerText(),/1 \/ 6/);
  await get('#resume-reading').click();
  await p.waitForURL(/station.html#step-6$/);
  await p.goto(base+'chapters/00-engineering-launchpad.html#sdk');
  await p.waitForFunction(()=>document.getElementById('sdk').closest('details').open);
  assert.match(await get('#sdk').innerText(),/原环境/);
  await get('.prose p a[href="#schema"]').first().click();
  await p.waitForURL(/#schema$/);
  await get('.prose a[href*="01-what-is-agent.html#feedback"]').first().click();
  await p.waitForURL(/#feedback$/);
  await p.waitForFunction(()=>document.getElementById('feedback')?.closest('details')?.open);
  await get('.prose a[href*="#transport"]').first().click();
  await p.waitForURL(/#transport$/);
  await p.goto(base+'chapters/16-agentic-rl-posttraining.html#gradient');
  await get('#ex-delta').fill('0.01');
  assert.match(await get('#gradient .ex-result').innerText(),/斜率约 0\.20000/);
  await get('#ex-direct').fill('1');
  assert.match(await get('#gradient .ex-result').innerText(),/导数约 0\.00000/);
  assert.equal(await get('#gradient svg g').first().getAttribute('fill'),'none');
  for(const [term,target] of [['S01','stage-01'],['实验 12','stage-12'],['stage-12','stage-12'],
    ['任务 03','task-3'],['双站实验助手','station.html'],['kappa','15-'],
    ['S1','stage-01'],['阶段1','stage-01'],['环境准备','environment'],['符合窗半宽','18-sdl-quantum-optics-landscape.html#demo'],['章末自测','#check'],['安装SDK','sdk'],['安装 sdk','sdk'],['SDK配置','sdk'],['安装Python','environment']]){
    await get('#search-open').click();await get('#search-input').fill(term);
    const first=get('#search-results a').first();
    assert.ok((await first.getAttribute('href')).includes(target),term+' returned '+await first.getAttribute('href'));
    if(term==='kappa'){
      assert.ok((await first.textContent()).includes('κ'));
      assert.ok(!(await first.textContent()).includes('\\kappa'));
    }
    await p.keyboard.press('Escape');
  }
  await p.goto(base+'chapters/15-evaluation-observability.html#check');
  const quiz=get('#check'), q=quiz.locator('[data-round="0"]');
  await q.locator('button[type="submit"]').click();
  assert.match(await q.locator('.need-choice').textContent(),/选/);
  await q.locator('textarea').fill('a private thought');
  await q.locator('input').first().check();
  await q.locator('button').click();
  await q.locator('.review-link').press('Enter');
  await p.waitForFunction(()=>document.activeElement.classList.contains('return-to-test'));
  await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.activeElement.id==='prompt-1');
  assert.ok((await get('#prompt-1').boundingBox()).y>=75);
  assert.ok((await get('[data-round="1"] .check-stage').boundingBox()).y>=105);
  await quiz.locator('[data-round="1"] input').first().check();
  await quiz.locator('[data-round="1"] button').click();
  assert.ok(await quiz.locator('.reflect').isVisible());
  assert.ok(!await p.evaluate(()=>JSON.stringify(localStorage).includes('a private thought')));
  await p.goto(base+'index.html');
  assert.match(await get('[data-tracker="quiz"]').innerText(),/1 \/ 22/);
  assert.match(await get('.progress-count').innerText(),/0 \/ 22/);
  const indicator=get('.chapter-row.checked-once .quiz-indicator').first();
  assert.ok(await indicator.isVisible() && (await indicator.boundingBox()).width>25);
  await p.goto(base+'chapters/21-glossary-roadmap.html#papers');
  await p.evaluate(()=>document.fonts.ready);
  await p.waitForFunction(()=>{
    const top=document.getElementById('papers').getBoundingClientRect().y;
    return top>105 && top<175;
  });
  const y=async()=> (await get('#papers').boundingBox()).y;
  await get('.af-type summary').focus();
  await p.keyboard.press('ArrowUp');
  assert.ok(await get('#font-inc').evaluate(el=>el===document.activeElement));
  await p.keyboard.press('ArrowDown');
  assert.ok(await get('#font-dec').evaluate(el=>el===document.activeElement));
  await p.keyboard.press('Escape');
  const old=await y();
  // Fixed controls should not be auto-scrolled to the middle of the viewport.
  for(const s of ['.af-type > summary','#font-inc']){
    const box=await get(s).boundingBox();
    await p.mouse.click(box.x+box.width/2,box.y+box.height/2);
  }
  assert.match(await get('#font-size-value').innerText(),/19/);
  await p.keyboard.press('Escape');
  await p.waitForTimeout(250);
  assert.ok(Math.abs(await y()-old)<65,'Font change moved the reading anchor '+old+' -> '+await y());
  await get('#menu-toggle').focus();
  await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.activeElement.closest('#sidebar'));
  await p.keyboard.press('Tab');
  assert.ok(await get('#sidebar.open').isVisible());
  await p.keyboard.press('Escape');
  await p.setViewportSize({width:320,height:700});
  await p.goto(base+'chapters/01-what-is-agent.html#stage-01');
  const wrap=get('[data-pane=code] [data-act=wrap]');
  assert.equal(await wrap.getAttribute('aria-pressed'),'true');
  await wrap.click();
  assert.ok(await get('.code-reflow').evaluateAll(controls=>controls.every(b=>b.getAttribute('aria-pressed')==='false')));
  await wrap.click();
  assert.ok(await get('.code-reflow').evaluateAll(controls=>controls.every(b=>b.getAttribute('aria-pressed')==='true')));
  await get('[data-tab=run]').click();
  await get('.ws-continue').click();
  await p.waitForTimeout(180);
  const tabs=await get('.ws-tabs').boundingBox();
  assert.ok(tabs.y>=99 && tabs.y<185,'SDK transition hides a tab row '+tabs.y);
  await get('[data-pane=eco] .ws-note a').click();
  await p.waitForURL(/#sdk$/);
  await p.goBack();
  assert.equal(await get('[data-tab][aria-selected=true]').getAttribute('data-tab'),'eco');
  await p.setViewportSize({width:1366,height:860});
  await p.goto(base+'chapters/16-agentic-rl-posttraining.html#gradient');
  await get('.af-type > summary').click();
  await get('#reading-focus').click();
  assert.ok(await get('#sidebar').isHidden());
  assert.ok(await get('.toc > summary').isVisible());
  await get('.toc > summary').click();
  await get('.toc-link[href="#apply"]').click();
  await p.waitForFunction(()=>document.querySelector('.toc [aria-current]')?.hash==='#apply');
  await get('.apply-links a').first().click();
  await get('#step-5').waitFor();
  assert.ok(await get('html.focus-reading').count());
  await get('.af-type > summary').click();
  await get('#reading-focus').click();
  assert.ok(!await get('html.focus-reading').count());
  await p.goto(base+'chapters/04-tool-calling-aci.html');
  await get('.diagram-stage').first().click();
  await get('#lightbox-img').waitFor();
  const before=await p.evaluate(()=>scrollY);
  await p.mouse.move(20,25);
  await p.mouse.wheel(0,620);
  await p.waitForTimeout(250);
  await p.keyboard.press('Escape');
  assert.ok(Math.abs(await p.evaluate(()=>scrollY)-before)<10,'background scrolled during preview');
  assert.ok(await get('.diagram-stage').first().evaluate(e=>e===document.activeElement));
  await p.setViewportSize({width:320,height:720});
  await p.goto(base+'chapters/19-hardware-control-safety.html');
  await get('.chapter-project a[href="#demo"]').click();
  await get('#ex-ms').fill('1000');
  const value=get('.ex-bar strong').filter({hasText:'3620.0'});
  assert.ok(await value.evaluate(el=>el.getBoundingClientRect().height<parseFloat(getComputedStyle(el).lineHeight)*1.2));
  for(const [file,word] of [['11-reasoning-planning','父节点访问次数'],['02-llm-sampling-reasoning','T = 0.5']]){
    await p.goto(base+'chapters/'+file+'.html');
    const table=get('.matrix').filter({hasText:word}).first();
    await table.evaluate(el=>{const panel=el.closest('details');if(panel)panel.open=true});
    assert.ok(await table.evaluate(el=>{
      const box=el.parentElement, tools=box.parentElement.querySelector('.reader-pan');
      const forward=tools.querySelector('button:last-child');
      const free=box.clientWidth-el.querySelector('tr th:first-child').getBoundingClientRect().width;
      let limit=30;
      while(box.scrollLeft<box.scrollWidth-box.clientWidth-1 && limit--){
        const old=box.scrollLeft;
        forward.click();
        if(box.scrollLeft===old || box.scrollLeft-old>free+2)return false;
      }
      return limit>0;
    }),'点击翻页不能跳过任何一列');
  }
  console.log('PASS station replay, self-reported progress, resume, formula and experiment search, two-stage self-check');
}

(async()=>{
  const b=await chromium.launch({executablePath:chrome,headless:true});
  try {
    const p=await b.newPage({offline:true,reducedMotion:'reduce'});
    p.setDefaultTimeout(12000);
    const errors=[];p.on('pageerror',e=>errors.push(e.message));
    if (!process.argv.includes('--route')) await inventory(p);
    else await p.setViewportSize({width:390,height:844});
    await route(p);
    const plain=await b.newPage({viewport:{width:390,height:844},javaScriptEnabled:false,offline:true});
    await plain.goto(base+'index.html');
    await plain.locator('.af-mobile summary').click();
    await plain.locator('.af-mobile a[data-place=directory]').click();
    await plain.waitForURL(/#curriculum$/);
    const menu=await plain.locator('.af-mobile .af-sheet').boundingBox();
    assert.ok(menu===null || menu.y+menu.height<=0,'Static menu covers curriculum');
    await plain.close();
    assert.deepEqual(errors,[]);
  } finally {await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
