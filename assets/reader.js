(() => {
  'use strict';
  const page = document.querySelector('.reader-layout, article.manual');
  if (!page) return;
  const prose = page.querySelector('.prose');
  if (!prose) return;

  // Anchor the first visible line to the lower edge of the sticky controls.
  // Reflowing a chapter can move a table thousands of pixels vertically.
  window.afReflow = change => {
    const inset = () => {
      const header=document.querySelector('.site-header').offsetHeight;
      const toolbar=page.querySelector('.toc.ready');
      return header+(toolbar && getComputedStyle(toolbar.querySelector('summary')).display!=='none'
        && (innerWidth<=1200 || document.documentElement.classList.contains('focus-reading'))
        ?toolbar.querySelector('summary').offsetHeight:0);
    };
    const before=inset();
    const candidates=[...page.querySelectorAll(
      '.chapter-mast, .prose :is(h1,h2,h3,h4,p,tr,li,.source-line,figure,summary,.math-block), .apply-station, .checkpoint :is(p,h2,.answer-item)'
    )].filter(x=>x.getClientRects().length);
    const inView=candidates.filter(x=>{
      const box=x.getBoundingClientRect();
      return box.bottom>before+6 && box.top<before+200;
    });
    const marker=inView.find(x=>x.getBoundingClientRect().top>=before-1) || inView[0];
    const offset=marker?.getBoundingClientRect().top-before;
    const preserve=scrollY>0;
    change();
    const correct=()=>{
      if(!marker||!preserve)return;
      const delta=marker.getBoundingClientRect().top-inset()-offset;
      if(Math.abs(delta)>.9)scrollBy({top:delta,behavior:'instant'});
    };
    correct();
    requestAnimationFrame(correct);
  };

  const toc = page.querySelector('details.toc');
  if (toc) {
    const compact = matchMedia('(max-width: 1200px)');
    const wide = matchMedia('(min-width: 901px)');
    const root = document.documentElement;
    const focus = document.getElementById('reading-focus');
    const folded = () => compact.matches || root.classList.contains('focus-reading');
    const summary = toc.querySelector('summary');
    const current = summary.querySelector('.toc-current');
    for (const heading of prose.querySelectorAll('.further h3[id]')) {
      const link = toc.querySelector('a[href="#' + CSS.escape(heading.id) + '"]');
      if (!link) continue;
      const label = document.createElement('span');
      label.className = 'toc-optional';
      label.textContent = (heading.closest('.further').querySelector('summary span')?.textContent||'选读')+' · ';
      link.prepend(label);
    }
    const fit = () => {
      toc.open = !folded();
      toc.classList.add('ready');
    };
    if(focus){
      let enabled;
      try {enabled=localStorage.getItem('af_focus')==='true'} catch {}
      function syncMode(){
        focus.hidden=!wide.matches;
        focus.setAttribute('aria-pressed',String(!!enabled));
        focus.textContent=enabled?'退出专注阅读':'专注阅读';
        root.classList.toggle('focus-reading',!!enabled&&wide.matches);
        fit();
      }
      focus.onclick=()=>{
        // Keep the current paragraph in place while changing the reading width.
        enabled=!enabled;
        try {localStorage.setItem('af_focus',String(enabled))} catch {}
        window.afReflow(syncMode);
        const panel=focus.closest('details');
        panel.open=false;
        panel.querySelector('summary').focus({preventScroll:true});
        dispatchEvent(new Event('resize'));
      };
      wide.addEventListener('change',syncMode);
      syncMode();
    }
    fit();
    compact.addEventListener('change', fit);
    // app.js identifies the current heading. Keep a short, single-line cue
    // in view when the same navigation is folded away.
    new MutationObserver(() => {
      const link = toc.querySelector('.active, [aria-current="location"]');
      current.textContent = link?.textContent || '';
    }).observe(toc.querySelector('nav'), {subtree:true, attributes:true, attributeFilter:['class','aria-current']});
    toc.addEventListener('toggle', () => {
      if (!toc.open) return;
      const active = toc.querySelector('.active, [aria-current="location"]');
      if (!active) { toc.scrollTop = 0; return; }
      const bounds = toc.getBoundingClientRect();
      const line = active.getBoundingClientRect();
      if (line.top < bounds.top + 44 || line.bottom > bounds.bottom) {
        toc.scrollTop += line.top - bounds.top - bounds.height * .4;
      }
    });
    toc.addEventListener('click', event => {
      const link = event.target.closest('a');
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (folded()) toc.open = false;
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && toc.open && folded()) {
        toc.open = false;
        summary.focus({preventScroll:true});
      }
    });
    const closeOutside = event => {
      if (toc.open && folded() && !toc.contains(event.target)) toc.open = false;
    };
    document.addEventListener('pointerdown', closeOutside);
    document.addEventListener('focusin', closeOutside);
  }

  // Separate the printed section number without touching anchor text or URLs.
  for (const title of prose.querySelectorAll(':scope > h2')) {
    const lead = title.firstChild;
    const match = lead?.nodeType === 3 && lead.data.match(/^\d+\.\d+\s+/);
    if (!match) continue;
    const number = document.createElement('span');
    number.className = 'section-number';
    number.textContent = match[0];
    lead.replaceData(0, match[0].length, '');
    title.prepend(number);
  }

  for (const hint of prose.querySelectorAll('.diagram-zoom-hint')) {
    const stage = hint.closest('figure')?.querySelector('.diagram-stage');
    if (!stage) continue;
    const zoom = document.createElement('button');
    zoom.type = 'button';
    zoom.className = hint.className;
    zoom.textContent = hint.textContent;
    zoom.setAttribute('aria-haspopup', 'dialog');
    zoom.addEventListener('click', () => {
      zoom.focus({preventScroll:true});
      stage.click();
    });
    hint.replaceWith(zoom);
  }

  const controls = new Map();
  function prepareCode(pre) {
    const wrap = pre.closest('.code-wrap');
    const copy = wrap.querySelector('.copy-btn');
    if (!copy) return;
    copy.setAttribute('aria-live','polite');
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.textContent = '自动换行';
    toggle.className = 'code-reflow';
    toggle.setAttribute('aria-pressed', 'false');
    toggle.hidden = true;
    copy.before(toggle);
    let preference;
    try {preference=localStorage.getItem('af_wrap')} catch {}
    function apply(active) {
      wrap.classList.toggle('reflow',active);
      wrap.classList.add('wrap-ready');
      toggle.setAttribute('aria-pressed', String(active));
      toggle.title=active?'关闭全书代码自动换行':'开启全书代码自动换行';
      toggle.hidden=false;
      pre.tabIndex=active||pre.scrollWidth<=pre.clientWidth+1 ? -1 : 0;
    }
    apply(preference!=='no');
    document.addEventListener('af-code-wrap',e=>apply(e.detail));
    toggle.addEventListener('click', () => {
      const active = !wrap.classList.contains('reflow');
      if(window.afSetCodeWrap)window.afSetCodeWrap(active,toggle);
      else apply(active);
    });
    controls.set(pre, () => {
      pre.tabIndex = wrap.classList.contains('reflow') || pre.scrollWidth<=pre.clientWidth+1 ? -1 : 0;
    });
  }
  function prepareScroller(box) {
    const table = box.classList.contains('table-wrap');
    const kind = table ? '表格' : '公式';
    const tools = document.createElement('div');
    tools.className = 'reader-pan';
    tools.hidden = true;
    tools.innerHTML = '<button type="button" aria-label="向左查看' + kind + '">←</button><span>左右滑动查看' + kind +
      '</span><button type="button" aria-label="向右查看' + kind + '">→</button>';
    if (table) {
      // A glossary can be many screens long. Keep the controls alongside the
      // rows and let the browser release them at the bottom of this table.
      const group = document.createElement('div');
      group.className = 'reader-table';
      box.before(group);
      group.append(tools, box);
    } else {
      box.after(tools);
    }
    const [left, right] = tools.querySelectorAll('button');
    for (const button of [left,right]) {
      button.addEventListener('click', () => {
        const cells=[...box.querySelectorAll('table.matrix thead tr:first-child th')];
        const pos=box.scrollLeft, direction=button===right?1:-1;
        const pinned=cells[0] && getComputedStyle(cells[0]).position==='sticky';
        const fixedWidth=pinned?cells[0].getBoundingClientRect().width:0;
        const width=Math.max(1,box.clientWidth-fixedWidth);
        let delta=direction*width*.78;
        if(cells.length){
          // 以第一列右边缘为起点。普通列整列翻动，较宽列分段且保留重叠。
          const edge=box.getBoundingClientRect().left+fixedWidth;
          const offsets=cells.slice(pinned?1:0).map(el=>el.getBoundingClientRect().left-edge);
          const near=direction>0?offsets.find(x=>x>2):offsets.reverse().find(x=>x< -2);
          if(near!==undefined && Math.abs(near)<=width+1)delta=near;
        }
        box.scrollTo({left:Math.round(pos+delta),
          behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
      });
    }
    const edges = () => {
      left.setAttribute('aria-disabled', String(box.scrollLeft <= 1));
      right.setAttribute('aria-disabled', String(box.scrollWidth - box.clientWidth - box.scrollLeft <= 1));
    };
    box.addEventListener('scroll', edges, {passive:true});
    controls.set(box, () => {
      tools.hidden = box.scrollWidth <= box.clientWidth + 1;
      box.tabIndex = tools.hidden ? -1 : 0;
      if (!tools.hidden) edges();
    });
  }
  for (const box of prose.querySelectorAll('.code-wrap > pre, .table-wrap, .math-block')) {
    if (box.closest('.workbench-card, .lab-card, .explorer, .export-demo')) continue;
    if (box.tagName === 'PRE') prepareCode(box);
    else prepareScroller(box);
  }
  const refresh = () => controls.forEach(check => check());
  if ('ResizeObserver' in window) {
    const observer = new ResizeObserver(entries => entries.forEach(({target}) => controls.get(target)()));
    controls.forEach((_, box) => observer.observe(box));
  } else {
    addEventListener('resize', refresh);
    prose.addEventListener('toggle', refresh, true);
  }
  // Also catch a font-size change that leaves a fixed-height one-line formula
  // at the same dimensions but changes the width of its content.
  new MutationObserver(refresh).observe(document.documentElement,{attributeFilter:['style']});
  refresh();
  document.fonts?.ready.then(refresh);
})();
