'use strict';

const mark = `<svg class="brand-mark" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="36" height="36" fill="none" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <path stroke="var(--af-cobalt,#164ed6)" d="M4 33 17 8c1.7-3.2 4.7-3.2 6.4 0L36 33"/>
  <g>
    <path stroke="var(--af-jade,#008b7b)" d="M6 19C-9 36 44 26 35 12"/>
    <circle cx="35" cy="12" r="3.8" fill="var(--af-jade,#008b7b)"/>
  </g>
</svg>`;

const glyphs = {
  search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
  down: '<path d="m5 9 7 7 7-7"/>',
  close: '<path d="m5 5 14 14M5 19 19 5"/>',
  menu: '<path d="M3 5h18M3 12h18M3 19h18"/>',
  chapters: '<path d="M12 6C9 3.5 5 3.5 2 4v15c3-.5 7-.5 10 2 3-2.5 7-2.5 10-2V4c-3-.5-7-.5-10 2Zm0 0v15"/>',
  directory: '<path d="M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5"/>',
  loop: '<path d="M21 11a9 9 0 0 0-16.6-4L3 9m0-5v5h5M3 13a9 9 0 0 0 16.6 4l1.4-2m0 5v-5h-5"/><circle cx="12" cy="12" r="2"/>',
  station: '<circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><rect x="8" y="16" width="8" height="5" rx="1.5"/><path d="M6 9v3h12V9m-6 3v4"/>',
  handoff: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="m8 13 3 3 5-6M9 4V2h6v2"/>',
  manual: '<path d="M6 3h13v18H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm13 14H6a2 2 0 0 0-2 2M8 8l2 2-2 2m5 0h2"/>',
  transfer: '<path d="M4 20V8a4 4 0 0 1 4-4h12M16 1l4 3-4 3M4 12h16M16 9l4 3-4 3"/>',
  glossary: '<path d="M5 3h14v18l-7-4-7 4Z"/><path d="M9 8h6m-6 4h4"/>',
  papers: '<path d="M7 3h9l4 4v11H7zM4 6v15h13M15 3v5h5M10 11h7m-7 3h4"/>',
  source: '<path d="m7 6-5 6 5 6m10-12 5 6-5 6m-3-15-4 18"/>',
  lab: '<path d="M8 3h8m-6 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8"/>',
  github: '<path d="M9 21.6v-3.5c0-1.2.3-1.8.8-2.2-3.6-.4-5.9-1.8-5.9-5.9 0-1.3.5-2.6 1.5-3.5-.4-1.3-.4-2.6.2-3.8 1.3 0 2.9.8 4 1.6a11.5 11.5 0 0 1 4.8 0c1.1-.8 2.7-1.6 4-1.6.6 1.2.6 2.5.2 3.8 1 .9 1.5 2.2 1.5 3.5 0 4.1-2.3 5.5-5.9 5.9.5.4.8 1 .8 2.2v3.5M9 19c-4 1.3-4.1-2.4-6.1-2.4"/>',
};

function icon(name) {
  return `<svg class="af-glyph af-${name}" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${glyphs[name]}</svg>`;
}

module.exports = function navigation({assetPrefix, activeNav, title}) {
  const home = activeNav === 'home';
  const chapter = assetPrefix === '../';
  const projects = [
    ['station', 'station.html', '双站实验助手 · 贯穿工程'],
    ['handoff', 'station.html#handoff', '为报告接入 SDK 审批'],
    ['loop', 'loop.html', '工具循环 · 补查记录'],
    ['manual', 'practicum.html', '编程手册 · 分步练习'],
    ['transfer', 'loop.html#transfer', '迁移练习 · 找自习室'],
  ];
  const reference = [
    ['glossary', 'chapters/21-glossary-roadmap.html#glossary', '术语与常见误区'],
    ['papers', 'chapters/21-glossary-roadmap.html#papers', '论文与规范'],
    ['source', 'chapters/17-open-source-agent-architectures.html', '开源源码精读'],
    ['lab', 'chapters/18-sdl-quantum-optics-landscape.html', '实验室应用'],
  ];
  const current = chapter
    ? (/^17\b/.test(title) ? 'source' : /^18\b/.test(title) ? 'lab' : '')
    : activeNav;
  const inProject = ['station','loop','manual'].includes(activeNav);
  const linkList = items => items.map(([name, path, label]) =>
    `<a data-place="${name}" href="${assetPrefix}${path}"${current === name ? ' aria-current="page"' : ''}>${icon(name)}${label}</a>`
  ).join('');
  const directory = selected => `<a class="af-nav-item" data-place="directory" href="${assetPrefix}index.html#curriculum"${selected ? ' aria-current="location"' : ''}>${icon('directory')}教程目录</a>`;
  const dropdown = (label, items, active) => `<details class="af-pop" name="af-navigation">
      <summary class="af-nav-item"${active ? ' aria-current="location"' : ''}>${label}${icon('down')}</summary>
      <div class="af-sheet">${linkList(items)}</div>
    </details>`;
  const github = 'https://github.com/makerY666/agent-forge';
  return `<header class="site-header af-navigation" data-section="${activeNav}">
  <div class="header-inner">
    <a class="brand" href="${assetPrefix}index.html" aria-label="Agent Forge 首页"${home ? ' aria-current="page"' : ''}>
      ${mark}<span class="brand-name">Agent <em>Forge</em></span>
    </a>
    <nav class="header-nav" aria-label="主导航">
      ${directory(activeNav === 'chapter')}
      ${dropdown('实战项目', projects, inProject)}
      ${dropdown('参考资料', reference, activeNav === 'reference')}
    </nav>
    <div class="header-tools">
      ${chapter ? `<button type="button" class="af-action" id="menu-toggle" aria-label="打开章节目录" title="章节目录" aria-expanded="false" aria-controls="sidebar">${icon('chapters')}${icon('close')}</button>` : ''}
      <button type="button" class="af-action" id="search-open" disabled aria-label="搜索教材" aria-haspopup="dialog" aria-keyshortcuts="Control+k Meta+k /" title="搜索教材 (Ctrl+K)">${icon('search')}<span>搜索</span><kbd>/</kbd></button>
      ${home ? '' : `<details class="af-pop af-type" name="af-navigation">
        <summary class="af-action" aria-label="字号与阅读设置" title="字号与阅读设置"><span aria-hidden="true">Aa</span></summary>
        <div class="af-sheet">
          <span>正文字号</span>
          <button type="button" class="af-action" id="font-dec" aria-label="缩小字号" title="缩小字号">A−</button>
          <output id="font-size-value" aria-label="当前字号"></output>
          <button type="button" class="af-action" id="font-inc" aria-label="放大字号" title="放大字号">A+</button>
          <button type="button" class="af-action focus-toggle" id="reading-focus" aria-pressed="false" hidden>专注阅读</button>
        </div>
      </details>`}
      <button type="button" class="af-action" id="theme-toggle" aria-label="切换深色模式" title="切换深色模式"></button>
      <a class="af-action af-repo" href="${github}" aria-label="GitHub 项目源码" title="GitHub 项目源码">${icon('github')}<span>GitHub</span></a>
      <details class="af-pop af-mobile" name="af-navigation">
        <summary class="af-action" aria-label="网站导航" title="网站导航">${icon('menu')}${icon('close')}</summary>
        <nav class="af-sheet" aria-label="主导航">
          ${directory(activeNav === 'chapter' && !current)}
          <strong>实战项目</strong>${linkList(projects)}
          <strong>参考资料</strong>${linkList(reference)}
          <a href="${github}">${icon('github')}GitHub 项目源码</a>
        </nav>
      </details>
    </div>
  </div>
  <div class="read-progress" aria-hidden="true"><div class="read-progress-bar"></div></div>
</header>`.replace(/^[ \t]+$/gm, '');
};

module.exports.mark = mark;
