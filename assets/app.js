/* ==========================================================================
   Agent Forge · Global Interactions, Liquid Glass Physics, Search & Progress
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

  // ---- 2. Reading Font Size (A- / A+) ----
  var fontSize = parseFloat(store.get('af_font', '17.5'));
  if (isNaN(fontSize) || fontSize < 15 || fontSize > 21) fontSize = 17.5;
  function applyFont(sz) {
    fontSize = Math.max(15, Math.min(21, sz));
    document.documentElement.style.setProperty('--reading', fontSize + 'px');
    store.set('af_font', String(fontSize));
  }
  applyFont(fontSize);
  var decBtn = document.getElementById('font-dec');
  var incBtn = document.getElementById('font-inc');
  if (decBtn) decBtn.addEventListener('click', function () { applyFont(fontSize - 1); });
  if (incBtn) incBtn.addEventListener('click', function () { applyFont(fontSize + 1); });

  // ---- 3. Liquid Glass Spotlight & Spring Segmented Sliders ----
  document.addEventListener('pointermove', function (e) {
    var el = e.target.closest ? e.target.closest('.glass-primary, .glass-btn, .lab-btn-sm') : null;
    if (!el) return;
    var r = el.getBoundingClientRect();
    var x = ((e.clientX - r.left) / Math.max(1, r.width)) * 100;
    var y = ((e.clientY - r.top) / Math.max(1, r.height)) * 100;
    el.style.setProperty('--mx', x.toFixed(1) + '%');
    el.style.setProperty('--my', y.toFixed(1) + '%');
  }, { passive: true });

  function positionSlider(group, animate) {
    var slider = group.querySelector('.seg-slider');
    if (!slider) return;
    var active = group.querySelector('.seg-btn[aria-pressed="true"], .seg-btn[aria-current="page"]');
    if (!active) {
      slider.classList.remove('ready');
      return;
    }
    if (!animate) slider.classList.add('no-anim');
    slider.style.setProperty('--tx', active.offsetLeft + 'px');
    slider.style.setProperty('--tw', active.offsetWidth + 'px');
    slider.classList.add('ready');
    if (!animate) {
      void slider.offsetWidth;
      slider.classList.remove('no-anim');
    }
  }

  var segGroups = Array.prototype.slice.call(document.querySelectorAll('.seg-control'));
  segGroups.forEach(function (g) {
    if (!g.querySelector('.seg-slider')) {
      var sl = document.createElement('span');
      sl.className = 'seg-slider';
      sl.setAttribute('aria-hidden', 'true');
      g.insertBefore(sl, g.firstChild);
    }
    positionSlider(g, false);
  });
  window.addEventListener('resize', function () {
    segGroups.forEach(function (g) { positionSlider(g, false); });
  });
  window.afPositionSlider = positionSlider;

  // ---- 4. Homepage Curriculum Part Filters ----
  var partFilterBar = document.getElementById('part-filters');
  if (partFilterBar) {
    var filterBtns = Array.prototype.slice.call(partFilterBar.querySelectorAll('.seg-btn'));
    var partBlocks = Array.prototype.slice.call(document.querySelectorAll('.part-block'));
    filterBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var target = btn.getAttribute('data-part') || 'all';
        filterBtns.forEach(function (b) { b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'); });
        positionSlider(partFilterBar, true);
        partBlocks.forEach(function (block) {
          var show = target === 'all' || block.getAttribute('data-part') === target;
          block.hidden = !show;
        });
      });
    });
  }

  // ---- 5. Chapter Completion Progress ----
  function syncProgressUI() {
    var done = getDoneSet();
    var total = (window.BOOK_INDEX && window.BOOK_INDEX.length) || 22;
    var pct = Math.min(100, Math.round((done.length / total) * 100));

    document.querySelectorAll('.progress-fill').forEach(function (el) {
      el.style.width = pct + '%';
    });
    document.querySelectorAll('.progress-count').forEach(function (el) {
      el.textContent = done.length + ' / ' + total + ' 章 (' + pct + '%)';
    });
    document.querySelectorAll('.sidebar-prog').forEach(function (el) {
      el.textContent = done.length + '/' + total;
    });
    document.querySelectorAll('.chapter-row[data-chapter], .sidebar-link[data-chapter]').forEach(function (el) {
      var id = el.getAttribute('data-chapter');
      el.classList.toggle('is-done', done.indexOf(id) !== -1);
    });

    var markBtn = document.getElementById('mark-done-btn');
    if (markBtn) {
      var cid = markBtn.getAttribute('data-chapter');
      var isDone = done.indexOf(cid) !== -1;
      markBtn.classList.toggle('is-done', isDone);
      markBtn.setAttribute('aria-pressed', isDone ? 'true' : 'false');
      markBtn.textContent = isDone ? '✓ 已标记完成（点击取消）' : '标记本章已完成';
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

  // ---- 6. Scroll Progress Bar & Back-to-Top ----
  var progBar = document.querySelector('.read-progress-bar');
  var backTop = document.getElementById('back-top');
  function onScroll() {
    var scrollTop = window.scrollY || document.documentElement.scrollTop;
    var docH = document.documentElement.scrollHeight - window.innerHeight;
    if (progBar && docH > 0) {
      var ratio = Math.max(0, Math.min(1, scrollTop / docH));
      progBar.style.transform = 'scaleX(' + ratio.toFixed(4) + ')';
    }
    if (backTop) {
      backTop.classList.toggle('visible', scrollTop > 420);
    }
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  if (backTop) {
    backTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  // ---- 7. Right TOC Active Section Highlight ----
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll('.toc-link'));
  if (tocLinks.length && 'IntersectionObserver' in window) {
    var headingMap = {};
    var targets = [];
    tocLinks.forEach(function (link) {
      var id = decodeURIComponent((link.getAttribute('href') || '').slice(1));
      var el = document.getElementById(id);
      if (el) {
        headingMap[id] = link;
        targets.push(el);
      }
    });
    var activeId = null;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) activeId = entry.target.id;
      });
      if (activeId && headingMap[activeId]) {
        tocLinks.forEach(function (l) { l.classList.remove('active'); });
        headingMap[activeId].classList.add('active');
      }
    }, { rootMargin: '-80px 0px -65% 0px', threshold: 0 });
    targets.forEach(function (t) { io.observe(t); });
  }

  // ---- 8. Scroll Reveal Animation ----
  var reveals = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduceMotion || !('IntersectionObserver' in window)) {
    reveals.forEach(function (el) { el.classList.add('revealed'); });
  } else {
    var revIO = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          revIO.unobserve(entry.target);
        }
      });
    }, { threshold: 0, rootMargin: '0px 0px 40px 0px' });
    reveals.forEach(function (el) { revIO.observe(el); });
  }

  // Copying can be denied in a local file or a background tab.
  window.afCopy = async function (btn, text) {
    const label = btn.textContent;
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
    setTimeout(()=>{btn.textContent=label;},1500);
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
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle('open', open);
    sidebar.inert = !open && window.innerWidth <= 900;
    if(!open && menuBtn)menuBtn.focus({preventScroll:true});
    if (backdrop) backdrop.classList.toggle('open', open);
    if (menuBtn) menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      var firstLink = sidebar.querySelector('a');
      if (firstLink) firstLink.focus();
    }
  }
  if (menuBtn && sidebar) {
    const updateSidebar = () => { sidebar.inert = window.innerWidth <= 900 && !sidebar.classList.contains('open'); };
    updateSidebar();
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
      if (!stage) return;
      var img = stage.querySelector('img');
      if (!img) return;
      opener = stage;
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

  // ---- 12. Instant Offline Search Modal (Ctrl+K or /) ----
  var searchBtn = document.getElementById('search-open');
  var searchDialog = document.getElementById('search-dialog');
  var searchInput = document.getElementById('search-input');
  var searchResults = document.getElementById('search-results');
  var searchClose = document.getElementById('search-close');
  var lastFocus = null;
  var selectedIdx = -1;

  function escHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function highlight(text, q) {
    var safe = escHtml(text);
    if (!q) return safe;
    var safeQ = q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    try {
      return safe.replace(new RegExp('(' + safeQ + ')', 'ig'), '<mark>$1</mark>');
    } catch (e) {
      return safe;
    }
  }

  function renderSearch(query) {
    if (!searchResults) return;
    var index = window.BOOK_INDEX || [];
    var isChapter = location.pathname.indexOf('/chapters/') !== -1 || location.pathname.indexOf('\\chapters\\') !== -1;
    var prefix = isChapter ? '' : 'chapters/';
    var q = (query || '').trim();
    var ql = q.toLowerCase();
    var matches = [];

    for (var i = 0; i < index.length; i++) {
      var item = index[i];
      if (!q) {
        matches.push({ item: item, snippet: item.intro, score: 1 });
        continue;
      }
      var titleHit = item.title.toLowerCase().indexOf(ql) !== -1;
      var introHit = item.intro.toLowerCase().indexOf(ql) !== -1;
      var section = item.sections.find(s => s.text.toLowerCase().includes(ql));
      if (titleHit || introHit || section) {
        var snippet = item.intro;
        if (section) {
          var bodyIdx = section.text.toLowerCase().indexOf(ql);
          var start = Math.max(0, bodyIdx - 28);
          var end = Math.min(section.text.length, bodyIdx + q.length + 52);
          snippet = (start > 0 ? '…' : '') + section.text.slice(start, end) + (end < section.text.length ? '…' : '');
        }
        matches.push({
          item, snippet, anchor: section && section.anchor,
          score: (titleHit ? 10 : 0) + (introHit ? 4 : 0) + (section ? 1 : 0)
        });
      }
    }

    matches.sort(function (a, b) { return b.score - a.score; });
    selectedIdx = -1;

    if (!matches.length) {
      searchResults.innerHTML = '<div class="search-empty">没有找到与 “' + escHtml(q) + '” 匹配的内容。试试搜索 <code>MCP</code>、<code>GRPO</code>、<code>状态机</code> 或 <code>量子光学</code>。</div>';
      return;
    }

    searchResults.innerHTML = matches.slice(0, 14).map(function (m) {
      return '<a class="search-item" href="' + prefix + m.item.id + '.html' + (m.anchor ? '#' + m.anchor : '') + '">' +
        '<span class="s-idx">' + escHtml(m.item.number) + '</span>' +
        '<span><strong>' + highlight(m.item.title, q) + '</strong>' +
        '<small>' + highlight(m.snippet, q) + '</small></span>' +
        '</a>';
    }).join('');
  }

  // A search or chapter link may point into a folded derivation.
  function revealSection() {
    if (!location.hash) return;
    let target;
    try { target = document.getElementById(decodeURIComponent(location.hash.slice(1))); }
    catch (_) { return; }
    const parent = target && target.closest('details.further');
    if (parent && !parent.open) {
      parent.open = true;
      requestAnimationFrame(()=>target.scrollIntoView({block:'start'}));
    }
  }
  window.addEventListener('hashchange', revealSection);
  window.addEventListener('load', revealSection);
  if(searchResults) searchResults.addEventListener('click',event=>{
    const link = event.target.closest('a');
    if (!link) return;
    searchDialog.close();
    if (link.href === location.href) revealSection();
  });

  function openSearch() {
    if (!searchDialog) return;
    lastFocus = document.activeElement;
    if (searchDialog.showModal) searchDialog.showModal();
    renderSearch(searchInput ? searchInput.value : '');
    if (searchInput) searchInput.focus();
  }

  if (searchBtn) searchBtn.addEventListener('click', openSearch);
  if (searchClose && searchDialog) searchClose.addEventListener('click', function () { searchDialog.close(); });
  if (searchDialog) {
    searchDialog.addEventListener('close', function () {
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    });
    searchDialog.addEventListener('click', function (e) {
      if (e.target === searchDialog) searchDialog.close();
    });
  }
  if (searchInput) {
    searchInput.addEventListener('input', function () { renderSearch(searchInput.value); });
    searchInput.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        e.preventDefault();
        searchDialog.close();
        return;
      }
      var items = Array.prototype.slice.call(searchResults.querySelectorAll('.search-item'));
      if (!items.length) return;
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        selectedIdx = (selectedIdx + 1) % items.length;
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        selectedIdx = (selectedIdx - 1 + items.length) % items.length;
      } else if (e.key === 'Enter' && selectedIdx >= 0) {
        e.preventDefault();
        items[selectedIdx].click();
        return;
      } else {
        return;
      }
      items.forEach(function (el, idx) { el.classList.toggle('is-selected', idx === selectedIdx); });
      items[selectedIdx].scrollIntoView({ block: 'nearest' });
    });
  }

  document.addEventListener('keydown', function (e) {
    var isInput = /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement && document.activeElement.tagName) || '');
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openSearch();
    } else if (e.key === '/' && !isInput && !(searchDialog && searchDialog.open)) {
      e.preventDefault();
      openSearch();
    }
  });
})();
