// The same static index serves the published book and the downloaded file:// edition.
(() => {
  'use strict';
  const button = document.getElementById('search-open');
  const dialog = document.getElementById('search-dialog');
  const close = document.getElementById('search-close');
  const input = document.getElementById('search-input');
  const results = document.getElementById('search-results');
  if (!button || !dialog?.showModal || !input || !results || !close) return;

  const root = /\/chapters\/[^/]+\.html$/.test(location.pathname) ? '../' : '';
  const pageSize = 18;
  let opener, entries, hits, words, cursor;

  function element(tag, className, label = '') {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = label;
    return node;
  }

  function sectionAlias(anchor, title) {
    const lab=anchor.match(/^stage-(\d+)$/);
    if(lab)return [anchor,'s'+lab[1],'s'+Number(lab[1]),'stage-'+Number(lab[1]),'实验'+lab[1],'实验'+Number(lab[1]),'阶段'+lab[1],'阶段'+Number(lab[1])].join(' ');
    if(anchor==='environment')return '环境准备 安装环境 配置环境 安装 Python 安装Python 虚拟环境 激活 .venv pip';
    if(anchor==='sdk')return '安装SDK 安装依赖 SDK配置 补装依赖 uv sync';
    if (anchor === 'glossary' || title.startsWith('21.2 ')) return '术语表 术语速查 术语与常见误区 glossary';
    if (anchor === 'papers' || title.startsWith('21.3 ')) return '论文索引 论文与规范 参考资料 papers';
    const task = anchor.match(/^task-(\d+)$/);
    if (!task) return '';
    const n = task[1], padded = n.padStart(2, '0');
    return [anchor, '任务' + n, '任务' + padded, '练习' + n, '练习' + padded].join(' ');
  }

  function collect(pages, guides) {
    const rows = [];
    for (const page of Array.isArray(pages) ? pages : []) {
      if (typeof page?.title !== 'string' || !Array.isArray(page.sections)) continue;
      if (guides ? !['practicum.html', 'loop.html','station.html'].includes(page.href) : !/^[\w-]+$/.test(page.id || '')) continue;
      const href = root + (guides ? page.href : 'chapters/' + page.id + '.html');
      const number = String(page.number);
      const label = guides ? number : '第 ' + number + ' 章';
      const intro = page.sections.find(s => s && !s.anchor)?.text || '';
      const body = intro.includes(page.intro) ? intro : [page.intro, intro].join(' ').trim();
      const alias = guides
        ? (page.href === 'loop.html' ? '工具循环 补查记录 loop' : page.href==='station.html'?'完整项目 实战项目 贯穿工程 双站 实验助手 station':'编程手册 编程练习 分步练习 practicum')
        : '第' + number + '章 第' + Number(number) + '章';
      rows.push({ href, number, label, title: page.title, body, alias });
      for (const section of page.sections) {
        if (!section?.anchor) continue;
        const text = section.text || '';
        const title = section.title || text.match(/^(.+?) #(?: |$)/)?.[1] || page.title;
        const body = text.startsWith(title) ? text.slice(title.length).replace(/^\s*#?\s*/, '') : text;
        rows.push({
          href: href + '#' + encodeURIComponent(section.anchor),
          number, label, title, body, anchor: section.anchor, parent: page.title,
          alias: (sectionAlias(section.anchor, title)+' '+(section.alias||'')).trim()
        });
      }
    }
    return rows;
  }

  function prepare() {
    const chapters = collect(window.BOOK_INDEX, false);
    const guides = collect(window.GUIDE_INDEX, true);
    entries = chapters.concat(guides);
    for (const row of entries) {
      row.alias = (row.alias || '').toLowerCase();
      row.heading = row.title.toLowerCase();
      row.content = row.body.toLowerCase();
    }
    const missing = [];
    if (!chapters.length) missing.push('教程');
    if (!guides.length) missing.push('练习和项目');
    warning.hidden = !missing.length;
    if (missing.length) warning.textContent = missing.join('、') + '的搜索索引未载入。' +
      (location.protocol === 'file:' ? '请确认 assets 文件夹完整。' : '请检查网络后重新加载页面。');
  }

  function shortcuts() {
    const chapter = n => entries.find(row => row.number === n && !row.anchor);
    const reference = n => entries.find(row => row.number === '21' && row.title.startsWith(n));
    return [chapter('01') || entries.find(row => !row.anchor && !isNaN(row.number)),
      chapter('工程'),chapter('练习'), chapter('项目'), reference('21.2'), reference('21.3')].filter(Boolean);
  }

  // Prefer titles and exact phrases. Separate words must all occur in the same section.
  function rank(query) {
    const found = [];
    for (const row of entries) {
      let score = 0;
      for (const word of words) {
        if (row.heading.includes(word)) score += 12;
        else if (row.alias?.includes(word)) score += 8;
        else if (row.content.includes(word)) score += 1;
        else { score = 0; break; }
      }
      if (!score) continue;
      if (row.anchor?.startsWith('stage-') && row.alias.split(' ').includes(query.replace(/\s+/g,''))) score+=60;
      if (row.heading === query || (!row.anchor && row.number === query)) score += 40;
      else if (row.alias.split(' ').includes(query.replace(/\s+/g,''))) score += 24;
      else if (row.heading.startsWith(query)) score += 10;
      else if (row.heading.includes(query)) score += row.anchor ? 7 : 6;
      else if (row.content.includes(query)) score += 2;
      found.push({ row, score });
    }
    return found.sort((a, b) => b.score - a.score).map(hit => hit.row);
  }

  function excerpt(row) {
    const index = words.map(word => row.content.indexOf(word)).find(i => i >= 0) || 0;
    const start = Math.max(0, index - 22);
    const end = start + 78;
    return (start ? '…' : '') + row.body.slice(start, end) + (end < row.body.length ? '…' : '');
  }

  // Neither the query nor indexed book/code excerpts are interpreted as markup.
  function highlight(node, text) {
    const lower = text.toLowerCase();
    let from = 0;
    while (from < text.length) {
      let next = text.length, length = 0;
      for (const word of words) {
        const pos = lower.indexOf(word, from);
        if (pos >= 0 && pos < next) { next = pos; length = word.length; }
      }
      node.append(text.slice(from, next));
      if (length) node.append(element('mark', '', text.slice(next, next + length)));
      from = next + length;
    }
    return node;
  }

  function item(row) {
    const link = element('a', 'search-item');
    link.href = row.href;
    const copy = element('span', 'find-copy');
    copy.append(highlight(element('strong', ''), row.title));
    if (words.length) {
      const snippet = row.body ? excerpt(row) : row.parent;
      if (snippet) copy.append(highlight(element('small', ''), snippet));
    }
    const arrow = element('span', 'find-arrow', '→');
    arrow.setAttribute('aria-hidden', 'true');
    link.append(element('span', 's-idx', row.label), copy, arrow);
    return link;
  }

  const summary = element('div', 'find-summary');
  const status = element('span', 'find-count');
  status.setAttribute('role', 'status');
  const keys = element('span', 'find-keys', '↑ ↓ 选择　Enter 打开　Esc 关闭');
  keys.setAttribute('aria-hidden', 'true');
  summary.append(status, keys);
  results.before(summary);
  results.removeAttribute('aria-live');
  results.setAttribute('aria-label', '搜索结果');
  const warning = element('p', 'find-warning');
  warning.setAttribute('role', 'alert');
  const more = element('button', 'find-more');
  more.type = 'button';
  const clear = element('button', 'find-clear', '清空');
  clear.type = 'button';
  close.before(clear);
  input.placeholder = '搜索章节、概念或代码';
  input.setAttribute('aria-label', '搜索教程、练习和项目');
  input.setAttribute('aria-controls', results.id);
  input.enterKeyHint = 'go';
  input.spellcheck = false;
  clear.addEventListener('click', () => {
    input.value = '';
    render();
    input.focus();
  });

  function showMore() {
    const batch = hits.slice(cursor, cursor + pageSize).map(item);
    const expanded = cursor > 0;
    cursor += batch.length;
    results.append(...batch);
    more.remove();
    if (cursor < hits.length) {
      more.textContent = '查看更多（还剩 ' + (hits.length - cursor) + ' 条）';
      results.append(more);
    }
    if (expanded) batch[0].focus();
  }
  more.addEventListener('click', showMore);

  function render() {
    const query = input.value.trim().toLowerCase().replace(/\s+/g, ' ');
    clear.hidden = !input.value;
    words = query ? [...new Set(query.split(' '))] : [];
    hits = query ? rank(query) : shortcuts();
    cursor = 0;
    results.replaceChildren();
    if (!warning.hidden) results.append(warning);
    if (hits.length) {
      status.textContent = query ? '找到 ' + hits.length + ' 条结果' : '常用入口';
      showMore();
    } else {
      status.textContent = entries.length ? '搜索教程、练习和项目' : '搜索暂不可用';
      const empty = element('div', 'search-empty');
      empty.setAttribute('role', 'status');
      if (entries.length) empty.append('没有找到匹配的内容。试试更短的关键词，或');
      const catalog = element('a', '', '浏览教程目录');
      catalog.href = root + 'index.html#curriculum';
      empty.append(catalog);
      results.append(empty);
    }
    results.scrollTop = 0;
  }

  // Mobile keyboards can reduce the visual viewport without changing 100dvh.
  function fitKeyboard() {
    const view = window.visualViewport;
    if (view && view.scale === 1) dialog.style.setProperty('--find-height', view.height + 'px');
    else dialog.style.removeProperty('--find-height');
  }
  function open() {
    if (!dialog.open) {
      const active = document.activeElement;
      opener = active.closest('.af-pop')?.querySelector('summary') || active;
      prepare();
      render();
      fitKeyboard();
      window.visualViewport?.addEventListener('resize', fitKeyboard);
      dialog.showModal();
    }
    input.focus();
    input.select();
  }

  button.addEventListener('click', open);
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    window.visualViewport?.removeEventListener('resize', fitKeyboard);
    opener?.focus({ preventScroll: true });
  });
  results.addEventListener('click', event => {
    const link = event.target.closest('a');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    opener = null;
    dialog.close();
    if (link.pathname !== location.pathname || link.search !== location.search) return;
    // Handle re-opening the current hash too, where hashchange won't fire.
    const target = link.hash ? document.getElementById(decodeURIComponent(link.hash.slice(1)))
                             : document.getElementById('main-content');
    if (!target) return;
    const fold = target.closest('details');
    if (fold) fold.open = true;
    if (!target.hasAttribute('tabindex')) {
      target.tabIndex = -1;
      target.addEventListener('blur', () => target.removeAttribute('tabindex'), { once: true });
    }
    target.focus({ preventScroll: true });
  });
  input.addEventListener('input', render);
  dialog.addEventListener('keydown', event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      dialog.close();
      return;
    }
    if (event.key === 'Enter' && event.target === input) {
      event.preventDefault();
      results.querySelector('a.search-item')?.click();
      return;
    }
    if (!['ArrowUp', 'ArrowDown'].includes(event.key)) return;
    const items = [input, ...results.querySelectorAll('a, button')];
    const index = items.indexOf(event.target);
    if (index < 0 || items.length === 1) return;
    event.preventDefault();
    const delta = event.key === 'ArrowDown' ? 1 : -1;
    items[(index + delta + items.length) % items.length].focus();
  });
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return;
    const command = event.ctrlKey || event.metaKey;
    if (command ? event.key.toLowerCase() !== 'k' : event.key !== '/') return;
    if (document.querySelector('dialog[open]:not(#search-dialog)')) return;
    if (!command && (dialog.open || event.target.isContentEditable || event.target.matches?.('input, textarea, select'))) return;
    event.preventDefault();
    open();
  });
  button.disabled = false;
  button.dataset.ready = 'true';
})();
