(() => {
  'use strict';
  const page = document.querySelector('.reader-layout, article.manual');
  if (!page) return;
  const prose = page.querySelector('.prose');
  if (!prose) return;

  const toc = page.querySelector('details.toc');
  if (toc) {
    const compact = matchMedia('(max-width: 1200px)');
    const summary = toc.querySelector('summary');
    const current = summary.querySelector('.toc-current');
    for (const heading of prose.querySelectorAll('.further h3[id]')) {
      const link = toc.querySelector('a[href="#' + CSS.escape(heading.id) + '"]');
      if (!link) continue;
      const label = document.createElement('span');
      label.className = 'toc-optional';
      label.textContent = '选读 · ';
      link.prepend(label);
    }
    const fit = () => {
      toc.open = !compact.matches;
      toc.classList.add('ready');
    };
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
      if (compact.matches) toc.open = false;
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && toc.open && compact.matches) {
        toc.open = false;
        summary.focus({preventScroll:true});
      }
    });
    const closeOutside = event => {
      if (toc.open && compact.matches && !toc.contains(event.target)) toc.open = false;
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
    zoom.addEventListener('click', () => stage.click());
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
    toggle.addEventListener('click', () => {
      const active = wrap.classList.toggle('reflow');
      toggle.setAttribute('aria-pressed', String(active));
      pre.tabIndex = active ? -1 : 0;
    });
    controls.set(pre, () => {
      if (wrap.classList.contains('reflow')) return;
      toggle.hidden = pre.scrollWidth <= pre.clientWidth + 1;
      pre.tabIndex = toggle.hidden ? -1 : 0;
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
        box.scrollBy({left:(button === left ? -1 : 1) * box.clientWidth * .75,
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
