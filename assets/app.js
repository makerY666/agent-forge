/* ==========================================================================
   Agent Forge · Reading, progress, copying and diagrams
   ========================================================================== */
(function () {
  'use strict';

  document.documentElement.classList.add('js-anim');

  // Safe localStorage wrapper (works even when file:// blocks storage)
  var memStore = {};
  var store = {
    get: function (k, fallback) {
      try {
        var v = window.localStorage.getItem(k);
        return v === null ? fallback : v;
      } catch (e) {
        return k in memStore ? memStore[k] : fallback;
      }
    },
    set: function (k, v) {
      memStore[k] = v;
      try {
        window.localStorage.setItem(k, v);
      } catch (e) {}
    }
  };

  // One preference for chapter examples and lab source. Preserve the button's
  // viewport position while the blocks before it gain or lose wrapped lines.
  window.afSetCodeWrap = (active,trigger) => {
    const y=trigger.getBoundingClientRect().top;
    store.set('af_wrap',active?'yes':'no');
    document.dispatchEvent(new CustomEvent('af-code-wrap',{detail:active}));
    const delta=trigger.getBoundingClientRect().top-y;
    if(Math.abs(delta)>1)scrollBy({top:delta,behavior:'instant'});
  };

  function getDoneSet() {
    try {
      var arr = JSON.parse(store.get('af_done', '[]'));
      return Array.isArray(arr) ? arr : [];
    } catch (e) {
      return [];
    }
  }
  function setDoneSet(arr) {
    store.set('af_done', JSON.stringify(arr));
  }

  // ---- 1. Theme Toggle (Light / Optical Lab Dark) ----
  var themeBtn = document.getElementById('theme-toggle');
  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    store.set('af_theme', theme);
    if (themeBtn) {
      var dark = theme === 'dark';
      themeBtn.setAttribute('aria-label', dark ? '切换浅色模式' : '切换深色模式');
      themeBtn.setAttribute('title', dark ? '切换浅色模式' : '切换深色模式');
      themeBtn.innerHTML = dark
        ? '<svg class="ico" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>'
        : '<svg class="ico" viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
    }
    window.dispatchEvent(new Event('af-theme-change'));
  }

  var initialTheme = store.get('af_theme', null);
  if (!initialTheme) {
    initialTheme = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  }
  applyTheme(initialTheme);
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(next);
    });
  }

  // A saved size is a reading preference, not a global page zoom.
  const decBtn=document.getElementById('font-dec');
  const incBtn=document.getElementById('font-inc');
  const fontLabel=document.getElementById('font-size-value');
  let fontSize=Number(store.get('af_font','18'));
  function applyFont(sz) {
    fontSize=Number.isFinite(sz)?Math.max(15,Math.min(23,Math.round(sz))):18;
    document.documentElement.style.setProperty('--reading',fontSize+'px');
    if(fontLabel)fontLabel.textContent=fontSize+' px';
    if(decBtn)decBtn.disabled=fontSize<=15;
    if(incBtn)incBtn.disabled=fontSize>=23;
    store.set('af_font',String(fontSize));
  }
  if(decBtn && incBtn){
    applyFont(fontSize);
    const adjust = delta => {
      const action = ()=>applyFont(fontSize+delta);
      if(window.afReflow)window.afReflow(action);
      else action();
    };
    decBtn.onclick=()=>adjust(-1);
    incBtn.onclick=()=>adjust(1);
  }

  const filters=document.getElementById('part-filters');
  if(filters){
    const buttons=[...filters.querySelectorAll('button[data-part]')];
    const parts=[...document.querySelectorAll('.part-block')];
    for(const button of buttons)button.onclick=()=>{
      buttons.forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
      filters.nextElementSibling.toggleAttribute('data-filtered',button.dataset.part!=='all');
      for(const part of parts)part.hidden=button.dataset.part!=='all'&&part.dataset.part!==button.dataset.part;
    };
    filters.hidden=false;
  }

  // ---- 5. Chapter Completion Progress ----
  function syncProgressUI() {
    const done=[...new Set(getDoneSet().filter(id=>typeof id==='string' && /^\d\d-[\w-]+$/.test(id)))];
    const progress=document.querySelector('.index-progress');
    if(progress)progress.hidden=false;
    var total = (window.BOOK_INDEX && window.BOOK_INDEX.length) || 22;
    var pct = Math.min(100, Math.round((done.length / total) * 100));

    document.querySelectorAll('.progress-fill').forEach(function (el) {
      el.style.width = pct + '%';
    });
    document.querySelectorAll('.progress-count').forEach(function (el) {
      el.textContent = '已读 '+done.length + ' / ' + total + ' 章';
    });
    document.querySelectorAll('.sidebar-prog').forEach(function (el) {
      el.textContent = done.length + '/' + total;
    });
    document.querySelectorAll('.chapter-row[data-chapter], .sidebar-link[data-chapter]').forEach(function (el) {
      var id = el.getAttribute('data-chapter');
      const finished=done.includes(id);
      el.classList.toggle('is-done',finished);
      const dot=el.querySelector('.done-dot,.s-dot');
      if(dot) {dot.title=finished?'已读':''; dot.setAttribute('aria-label',dot.title);}
    });

    var markBtn = document.getElementById('mark-done-btn');
    if (markBtn) {
      markBtn.hidden=false;
      markBtn.closest('.finish-card').hidden=false;
      var cid = markBtn.getAttribute('data-chapter');
      var isDone = done.indexOf(cid) !== -1;
      markBtn.classList.toggle('is-done', isDone);
      markBtn.setAttribute('aria-pressed', isDone ? 'true' : 'false');
      markBtn.textContent = isDone ? '✓ 已读（点击取消）' : '标为已读';
    }
  }
  syncProgressUI();

  var markDoneBtn = document.getElementById('mark-done-btn');
  if (markDoneBtn) {
    markDoneBtn.addEventListener('click', function () {
      var cid = markDoneBtn.getAttribute('data-chapter');
      var done = getDoneSet();
      var idx = done.indexOf(cid);
      if (idx === -1) done.push(cid);
      else done.splice(idx, 1);
      setDoneSet(done);
      syncProgressUI();
    });
  }

  // Resume at a semantic section, not a pixel offset that drifts with fonts and images.
  const chapter=markDoneBtn?.dataset.chapter;
  const pathName=location.pathname.split('/').pop();
  const readingPage=chapter?'chapters/'+chapter+'.html':
    (['loop.html','practicum.html','station.html'].includes(pathName)?pathName:null);
  const resumeLink=document.getElementById('resume-reading');
  const resumeNote=document.getElementById('resume-note');
  const resumeKey='af_resume';
  function updateResume() {
    if(!resumeLink)return;
    let saved;
    try{saved=JSON.parse(store.get(resumeKey,'null'));}catch(_){return;}
    if(!saved || !/^(chapters\/\d{2}-[\w-]+|practicum|loop|station)\.html$/.test(saved.page))return;
    const entry=document.querySelector('.chapter-row[href="'+saved.page+'"]');
    if(saved.page.startsWith('chapters/')&&!entry)return;
    const title=entry?.querySelector('.row-title')?.textContent || (saved.page==='loop.html'?'工具循环':saved.page==='station.html'?'双站工程':'编程练习');
    const num=entry?.dataset.chapter.slice(0,2);
    const anchor=typeof saved.section==='string' ? saved.section:'';
    resumeLink.href=saved.page+(anchor?'#'+encodeURIComponent(anchor):'');
    resumeLink.textContent=num?'继续读第 '+num+' 章':'继续'+title;
    if(resumeNote) {
      resumeNote.hidden=false;
      resumeNote.textContent='上次读到 · '+(saved.label||title);
    }
    document.querySelectorAll('.chapter-row.is-reading').forEach(row=>row.classList.remove('is-reading'));
    entry?.classList.add('is-reading');
  }
  const toc=document.querySelector('details.toc');
  const links=[...document.querySelectorAll('.toc-link')];
  const positions=links.map(link=>({
    link,node:document.getElementById(link.hash.slice(1) && decodeURIComponent(link.hash.slice(1)))
  })).filter(item=>item.node);
  const bar=document.querySelector('.read-progress-bar');
  const topButton=document.getElementById('back-top');
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  let savedPosition='',activeLink,scheduled=false,pending;
  const experiments=[...document.querySelectorAll(
    '[data-workbench][id],[data-widget][id],[data-explore][id],#demo,#bench,#gradient,#export-demo,#review-task,#replay,#phase-comparison'
  )];
  function savePlace(){
    if(!readingPage)return;
    let section=activeLink?.node.id||'',label=activeLink?.link.textContent.trim()||'';
    const edge=(document.querySelector('.site-header')?.offsetHeight||0) + (innerWidth<=1200||document.documentElement.classList.contains('focus-reading')?44:0);
    const selected=experiments.find(el=>{
      if(el.closest('details:not([open])')||!el.getClientRects().length)return false;
      const rect=el.getBoundingClientRect();
      return rect.top<edge+140 && rect.bottom>edge+80;
    });
    if(selected){
      section=selected.id;
      label=selected.querySelector('h2,h3,.offline-fallback strong')?.textContent.trim()||label;
    }
    const place=JSON.stringify({page:readingPage,section,label});
    if(place!==savedPosition){
      store.set(resumeKey,place);
      savedPosition=place;
    }
  }
  function track() {
    scheduled=false;
    const y=window.scrollY;
    const range=document.documentElement.scrollHeight-innerHeight;
    if(bar && readingPage)bar.style.transform='scaleX('+Math.min(1,Math.max(0,y/Math.max(1,range)))+')';
    if(topButton) {
      topButton.classList.toggle('visible',y>500);
      topButton.tabIndex=y>500?0:-1;
    }
    if(!readingPage)return;
    const folded=innerWidth<=1200||document.documentElement.classList.contains('focus-reading');
    const edge=(document.querySelector('.site-header')?.offsetHeight||0) + (folded?44:0) + Math.min(150,innerHeight*.2);
    let section;
    for (const item of positions) {
      if(item.node.closest('details:not([open])')||!item.node.getClientRects().length)continue;
      if(item.node.getBoundingClientRect().top<=edge)section=item;
      else break;
    }
    if(section!==activeLink){
      activeLink?.link.classList.remove('active');
      activeLink?.link.removeAttribute('aria-current');
      activeLink=section;
      if(activeLink){
        const target=activeLink.link;
        target.classList.add('active');
        target.setAttribute('aria-current','location');
        if(toc?.open && !folded){
          const bounds=toc.getBoundingClientRect(),line=target.getBoundingClientRect();
          if(line.top<bounds.top+46||line.bottom>bounds.bottom)toc.scrollTop+=line.top-bounds.top-bounds.height*.4;
        }
      }
    }
    clearTimeout(pending);
    pending=setTimeout(savePlace,300);
  }
  function schedule(){
    if(!scheduled){scheduled=true;requestAnimationFrame(track);}
  }
  function restoreTarget(){
    if(!location.hash)return;
    let target;
    try{target=document.getElementById(decodeURIComponent(location.hash.slice(1)));}catch(_){return;}
    if(!target)return;
    const optional=target.closest('details.further,details.task-index');
    if(optional&&!optional.open) optional.open=true;
    requestAnimationFrame(()=>{target.scrollIntoView({block:'start',behavior:'instant'});schedule()});
  }
  addEventListener('hashchange',restoreTarget);
  addEventListener('load',()=>{
    if(!location.hash)return;
    const original=location.hash;
    let moved=false;
    const cancel=()=>{moved=true};
    const inputs=['wheel','pointerdown','keydown','touchstart'];
    for(const type of inputs)addEventListener(type,cancel,{passive:true});
    restoreTarget();
    // Mobile font metrics and wrapping controls may settle after native hash navigation.
    document.fonts.ready.then(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{
      for(const type of inputs)removeEventListener(type,cancel);
      if(!moved && original===location.hash)restoreTarget();
    })));
  });
  addEventListener('scroll',schedule,{passive:true});
  addEventListener('resize',schedule,{passive:true});
  document.addEventListener('toggle',schedule,true);
  addEventListener('pagehide',()=>{clearTimeout(pending);savePlace()});
  addEventListener('pageshow',()=>{syncProgressUI();updateResume();schedule()});
  addEventListener('storage',e=>{if(e.key==='af_done')syncProgressUI();if(e.key===resumeKey)updateResume()});
  document.addEventListener('click',e=>{
    if(e.defaultPrevented)return;
    const link=e.target.closest('a[href^="#"]');
    if(link?.hash && link.hash===location.hash)restoreTarget();
  });
  if(topButton)topButton.onclick=()=>window.scrollTo({top:0,behavior:reduced.matches?'instant':'smooth'});
  const current=document.querySelector('#sidebar [aria-current="page"]');
  if(current&&innerWidth>900) {
    const rail=current.closest('#sidebar');
    rail.scrollTop+=current.getBoundingClientRect().top-rail.getBoundingClientRect().top-rail.clientHeight*.4;
  }
  updateResume();
  schedule();

  // Copying can be denied in a local file or a background tab.
  window.afCopy = async function (btn, text) {
    const label = btn.dataset.copyLabel ??= btn.textContent;
    let copied = false;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (err) { /* Fall back to selection-based copying. */ }
    }
    if (!copied) {
      const box = document.createElement('textarea');
      box.value = text;
      box.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
      document.body.appendChild(box);
      box.select();
      try { copied = document.execCommand('copy'); } catch (err) {}
      box.remove();
      btn.focus({preventScroll:true});
    }
    btn.textContent = copied ? '已复制' : '请手动选择复制';
    window.clearTimeout(btn.copyTimer);
    btn.copyTimer=window.setTimeout(()=>{btn.textContent=label;},1500);
  };
  document.addEventListener('click', function (e) {
    const btn = e.target.closest('.copy-btn');
    if (!btn) return;
    const pre = btn.closest('.code-wrap').querySelector('pre');
    window.afCopy(btn, pre.textContent || '');
  });

  // ---- 10. Mobile Sidebar Drawer ----
  var menuBtn = document.getElementById('menu-toggle');
  var sidebar = document.getElementById('sidebar');
  var backdrop = document.getElementById('sidebar-backdrop');
  function setSidebar(open,restore=true) {
    if (!sidebar) return;
    sidebar.classList.toggle('open', open);
    sidebar.inert = !open && window.innerWidth <= 900;
    if(!open && restore && menuBtn)menuBtn.focus({preventScroll:true});
    if (backdrop) backdrop.classList.toggle('open', open);
    if (menuBtn) {
      menuBtn.setAttribute('aria-expanded',String(open));
      menuBtn.setAttribute('aria-label',open?'关闭章节目录':'打开章节目录');
    }
    if (open) {
      var firstLink = sidebar.querySelector('[aria-current="page"]') || sidebar.querySelector('a');
      if (firstLink) requestAnimationFrame(()=>{
        if(!sidebar.classList.contains('open'))return;
        firstLink.focus({preventScroll:true});
        const y=firstLink.getBoundingClientRect().top-sidebar.getBoundingClientRect().top;
        sidebar.scrollTop+=y-sidebar.clientHeight*.38;
      });
    }
  }
  if (menuBtn && sidebar) {
    const updateSidebar = () => {
      if(innerWidth>900 && sidebar.classList.contains('open'))setSidebar(false,false);
      sidebar.inert = window.innerWidth <= 900 && !sidebar.classList.contains('open');
    };
    updateSidebar();
    document.addEventListener('click',e=>{
      if(sidebar.classList.contains('open')&&!sidebar.contains(e.target)&&!menuBtn.contains(e.target))setSidebar(false,false);
    });
    document.addEventListener('focusin',e=>{
      if(sidebar.classList.contains('open')&&!sidebar.contains(e.target)&&!menuBtn.contains(e.target))setSidebar(false,false);
    });
    document.addEventListener('keydown', e=>{
      if(!sidebar.classList.contains('open')||e.metaKey||e.altKey||e.ctrlKey)return;
      const items=[menuBtn,...sidebar.querySelectorAll('a')];
      const index=items.indexOf(document.activeElement);
      if(index<0)return;
      if(e.key==='Tab'){
        e.preventDefault();
        items[(index+(e.shiftKey?-1:1)+items.length)%items.length].focus();
      }else if(['ArrowUp','ArrowDown','Home','End'].includes(e.key)){
        e.preventDefault();
        const n=e.key==='Home'?1:e.key==='End'?items.length-1:
          Math.max(1,Math.min(items.length-1,index+(e.key==='ArrowUp'?-1:1)));
        items[n].focus();
      }
    });
    window.addEventListener('resize',updateSidebar);
    menuBtn.addEventListener('click', function () {
      setSidebar(!sidebar.classList.contains('open'));
    });
  }
  if (backdrop) {
    backdrop.addEventListener('click', function () { setSidebar(false); });
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && sidebar && sidebar.classList.contains('open')) {
      setSidebar(false);
    }
  });

  // ---- 11. Diagram Click-to-Zoom Lightbox ----
  var imgDialog = document.getElementById('image-dialog');
  var lightboxImg = document.getElementById('lightbox-img');
  var lightboxCap = document.getElementById('lightbox-cap');
  var lightboxClose = document.getElementById('lightbox-close');
  if (imgDialog && lightboxImg) {
    const area = imgDialog.querySelector('.lightbox-stage');
    let opener, drag, size = 1;
    function zoom(mode, opening) {
      const centerX = (area.scrollLeft + area.clientWidth / 2) / (lightboxImg.offsetWidth || 1);
      const centerY = (area.scrollTop + area.clientHeight / 2) / (lightboxImg.offsetHeight || 1);
      const fit = (area.clientWidth - 24) / 900;
      const read = Math.max(1, fit);
      size = mode === 'fit' ? fit : mode === 'read' ? read :
        Math.min(4, Math.max(fit, size * (mode === 'plus' ? 1.3 : 1/1.3)));
      lightboxImg.style.width = Math.round(size * 900) + 'px';
      document.getElementById('zoom-level').textContent = Math.round(100*size) + '%';
      area.scrollLeft = opening ? 0 : centerX * lightboxImg.offsetWidth - area.clientWidth/2;
      area.scrollTop = opening ? 0 : centerY * lightboxImg.offsetHeight - area.clientHeight/2;
    }
    document.addEventListener('click', function (e) {
      var stage = e.target.closest('.diagram-stage');
      if (!stage||!imgDialog.showModal||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey) return;
      e.preventDefault();
      var img = stage.querySelector('img');
      if (!img) return;
      const trigger=stage.closest('figure')?.querySelector('button.diagram-zoom-hint');
      opener = trigger && document.activeElement===trigger?trigger:stage;
      lightboxImg.src = img.src;
      lightboxImg.alt = img.alt;
      lightboxCap.textContent = img.alt;
      imgDialog.showModal();
      zoom('read',true);
      area.focus({preventScroll:true});
    });
    imgDialog.querySelectorAll('[data-zoom]').forEach(btn => btn.onclick = () => zoom(btn.dataset.zoom));
    area.addEventListener('pointerdown',e=>{
      if(e.pointerType !== 'mouse' || e.button) return;
      drag=[e.clientX+area.scrollLeft,e.clientY+area.scrollTop];
      area.setPointerCapture(e.pointerId);
    });
    area.addEventListener('pointermove',e=>{
      if(drag && area.hasPointerCapture(e.pointerId)){
        area.scrollLeft=drag[0]-e.clientX;area.scrollTop=drag[1]-e.clientY;
      }
    });
    area.addEventListener('lostpointercapture',()=>{drag=null});
    imgDialog.addEventListener('keydown',e=>{
      if(e.ctrlKey||e.metaKey||e.altKey)return;
      if(['+','=','-','0'].includes(e.key)){
        e.preventDefault();zoom(e.key==='0'?'read':e.key==='-'?'min':'plus');
      }
    });
    lightboxClose.addEventListener('click',()=>imgDialog.close());
    imgDialog.addEventListener('click',e=>{if(e.target===imgDialog)imgDialog.close()});
    imgDialog.addEventListener('close',()=>opener && opener.focus({preventScroll:true}));
  }

})();
