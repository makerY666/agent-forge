'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const MarkdownIt = require('markdown-it');
const katex = require('katex');

const ROOT = __dirname;
const coursePython = require('./course-python.cjs');
const course = require('./course.cjs');
const cover = require('./cover.cjs');
const navigation = require('./navigation.cjs');
const reader = require('./reader.cjs');
const journey = require('./journey.cjs');
const edition = require('./publication.cjs');
const pages = new Map();
const CHAPTERS_DIR = path.join(ROOT, 'chapters');
const ASSETS_DIR = path.join(ROOT, 'assets');
const LABS_DIR = path.join(ROOT, 'labs');
const ECO_DIR = path.join(ROOT, 'labs_ecosystem');

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));

// Write complete pages before replacing the prior version. On Windows, readers
// may hold a short-lived lock while a local lesson is open.
function publishFile(dest, contents, encoding='utf8') {
  if (dest.endsWith('.html')) {
    pages.set(dest,contents);
    return;
  }
  writeFile(dest,contents,encoding);
}

function writeFile(dest, contents, encoding='utf8') {
  if (fs.existsSync(dest) && fs.readFileSync(dest, encoding) === contents) return;
  const tmp = dest + '.' + process.pid + '.tmp';
  fs.writeFileSync(tmp, contents, encoding);
  try {
    for (let attempt = 0; ; attempt++) {
      try { fs.renameSync(tmp, dest); return; }
      catch (error) {
        if (attempt >= 5 || !['EPERM','EBUSY','EACCES','UNKNOWN'].includes(error.code)) throw error;
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,40 * (2 ** attempt));
      }
    }
  } finally {
    if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
  }
}

const LANG_LABELS = {
  py: 'Python', python: 'Python',
  json: 'JSON', json5: 'JSON',
  bash: 'Bash', sh: 'Shell', shell: 'Shell',
  js: 'JavaScript', javascript: 'JavaScript',
  yaml: 'YAML', yml: 'YAML',
  text: 'Text', txt: 'Text',
};

function highlightCode(code, langRaw) {
  const lang = (langRaw || '').toLowerCase().trim();
  const supported = ['python', 'py', 'json', 'json5', 'bash', 'sh', 'shell', 'js', 'javascript', 'yaml', 'yml'];
  if (!lang || !supported.includes(lang)) return esc(code);

  let pattern;
  if (lang === 'python' || lang === 'py') {
    pattern = /(#[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(@[A-Za-z_]\w*)|\b(def|class|return|for|in|if|elif|else|while|import|from|as|with|try|except|finally|raise|pass|break|continue|and|or|not|is|None|True|False|lambda|yield|assert|async|await)\b|\b(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b/g;
  } else if (lang === 'json' || lang === 'json5') {
    pattern = /(\/\/[^\n]*)|("(?:\\.|[^"\\\n])*"\s*(?=:))|("(?:\\.|[^"\\\n])*")|\b(true|false|null)\b|(-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)/g;
  } else if (lang === 'bash' || lang === 'sh' || lang === 'shell') {
    pattern = /(#[^\n]*)|("(?:\\.|[^"\\\n])*"|'[^'\n]*')|\b(python|python3|pip|git|npm|npx|node|cd|ls|cat|curl|export|set|py)\b|(--?[A-Za-z0-9_-]+)/g;
  } else if (lang === 'yaml' || lang === 'yml') {
    pattern = /(#[^\n]*)|([A-Za-z_][\w-]*(?=\s*:))|("(?:\\.|[^"\\\n])*"|'[^'\n]*')|\b(true|false|null)\b|\b(\d+(?:\.\d+)?)\b/g;
  } else {
    pattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[\s\S]*?`)|\b(const|let|var|function|return|if|else|for|while|async|await|new|class|import|from|export|true|false|null|undefined)\b|\b(\d+(?:\.\d+)?)\b/g;
  }

  let out = '';
  let last = 0;
  let m;
  while ((m = pattern.exec(code)) !== null) {
    if (m.index > last) out += esc(code.slice(last, m.index));
    const full = m[0];
    if (lang === 'json' || lang === 'json5') {
      if (m[1]) out += `<span class="tok-com">${esc(full)}</span>`;
      else if (m[2]) out += `<span class="tok-key">${esc(full)}</span>`;
      else if (m[3]) out += `<span class="tok-str">${esc(full)}</span>`;
      else if (m[4]) out += `<span class="tok-kw">${esc(full)}</span>`;
      else if (m[5]) out += `<span class="tok-num">${esc(full)}</span>`;
      else out += esc(full);
    } else if (lang === 'bash' || lang === 'sh' || lang === 'shell') {
      if (m[1]) out += `<span class="tok-com">${esc(full)}</span>`;
      else if (m[2]) out += `<span class="tok-str">${esc(full)}</span>`;
      else if (m[3]) out += `<span class="tok-kw">${esc(full)}</span>`;
      else if (m[4]) out += `<span class="tok-key">${esc(full)}</span>`;
      else out += esc(full);
    } else if (lang === 'yaml' || lang === 'yml') {
      if (m[1]) out += `<span class="tok-com">${esc(full)}</span>`;
      else if (m[2]) out += `<span class="tok-key">${esc(full)}</span>`;
      else if (m[3]) out += `<span class="tok-str">${esc(full)}</span>`;
      else if (m[4]) out += `<span class="tok-kw">${esc(full)}</span>`;
      else if (m[5]) out += `<span class="tok-num">${esc(full)}</span>`;
      else out += esc(full);
    } else if (lang === 'python' || lang === 'py') {
      if (m[1]) out += `<span class="tok-com">${esc(full)}</span>`;
      else if (m[2]) out += `<span class="tok-str">${esc(full)}</span>`;
      else if (m[3]) out += `<span class="tok-dec">${esc(full)}</span>`;
      else if (m[4]) out += `<span class="tok-kw">${esc(full)}</span>`;
      else if (m[5]) out += `<span class="tok-num">${esc(full)}</span>`;
      else out += esc(full);
    } else {
      if (m[1]) out += `<span class="tok-com">${esc(full)}</span>`;
      else if (m[2]) out += `<span class="tok-str">${esc(full)}</span>`;
      else if (m[3]) out += `<span class="tok-kw">${esc(full)}</span>`;
      else if (m[4]) out += `<span class="tok-num">${esc(full)}</span>`;
      else out += esc(full);
    }
    last = m.index + full.length;
  }
  if (last < code.length) out += esc(code.slice(last));
  return out;
}

const CALLOUT_LABELS = {
  intuition: '💡 直觉模型',
  example: '🧮 定量推演',
  tip: '🛠 工程实践',
  warning: '⚠️ 风险与边界',
  summary: '📌 本章核心回顾',
};

const md = new MarkdownIt({ html: true, linkify: false, typographer: false });

/**
 * Fix CommonMark CJK punctuation edge case where **“引用”** or **词（注）**
 * fails to parse as <strong> because flanking rules dislike CJK punctuation.
 * Expects code blocks, inline code, and math expressions to be stashed first.
 */
function fixCjkEmphasis(src) {
  return src
    .split('\n')
    .map((line) => {
      // Never rewrite HTML tags' attributes or placeholder tokens
      let out = line.replace(/\*\*([^\n*](?:[^\n*]*?[^\n*])?)\*\*/g, (full, inner) => {
        if (!inner.trim()) return full;
        return `<strong>${inner}</strong>`;
      });
      // Handle single-asterisk italics cautiously (skip unordered list bullets at start of line)
      out = out.replace(/(^|[^*\w])\*([^\s*](?:[^*\n]*?[^\s*])?)\*(?![*\w])/g, (full, pre, inner) => {
        if (/^\s*$/.test(inner)) return full;
        // Skip cases like "a * b * c"
        if (inner.startsWith(' ') || inner.endsWith(' ')) return full;
        return `${pre}<em>${inner}</em>`;
      });
      return out;
    })
    .join('\n');
}

function renderInlineRich(text) {
  if (!text) return '';
  const store = new Map();
  let seq = 0;
  const stash = (prefix, html) => {
    const key = `AFINL${prefix}${seq++}END`;
    store.set(key, html);
    return key;
  };
  let s = String(text);
  s = s.replace(/`([^`\n]+)`/g, (_, code) => stash('C', `<code>${esc(code)}</code>`));
  s = s.replace(/\\\((.+?)\\\)/g, (_, expr) =>
    stash('M', katex.renderToString(expr.trim(), { displayMode: false, throwOnError: true, strict: 'ignore' }))
  );
  s = s.replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g, (full, prefix, expr) => {
    if (/^\d[\d.,]*$/.test(expr.trim())) return full;
    return prefix + stash('M', katex.renderToString(expr.trim(), { displayMode: false, throwOnError: true, strict: 'ignore' }));
  });
  s = esc(s);
  s = fixCjkEmphasis(s);
  // Allow simple markdown links [text](url) inside summaries/frontmatter
  s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>');
  for (let pass = 0; pass < 3; pass++) {
    let changed = false;
    s = s.replace(/AFINL[A-Z]+\d+END/g, (k) => {
      if (store.has(k)) {
        changed = true;
        return store.get(k);
      }
      return k;
    });
    if (!changed) break;
  }
  return s;
}

function stripInlineSyntax(text) {
  return String(text || '')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/\$([^$]+)\$/g, '$1')
    .replace(/\\\((.+?)\\\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .trim();
}

function renderCodeCard(infoRaw, content) {
  const [info, ...notes] = (infoRaw || '').trim().split(/\s+/);
  const label = LANG_LABELS[info.toLowerCase()] || (info ? info.toUpperCase() : 'CODE');
  const highlighted = highlightCode(content.replace(/\n$/, ''), info)
    .replace(/<span class="(tok-[^"]+)">([^<]*\n[^<]*)<\/span>/g,
      (_,cls,text)=>text.split('\n').map(s=>`<span class="${cls}">${s}</span>`).join('\n'));
  const lines = highlighted.split('\n');
  const listing = lines.map((line,i)=>`<span class="source-line" data-line="${i+1}">${line}${i===lines.length-1?'':'\n'}</span>`).join('');
  return (
    `<div class="code-wrap" data-reveal>` +
    `<div class="code-head">` +
    `<div class="code-head-left"><span class="code-lang">${esc(label)}</span>` +
    (notes.length ? `<span class="code-use">${esc(notes.join(' '))}</span>` : '') + '</div>' +
    `<button type="button" class="copy-btn">复制</button>` +
    `</div>` +
    `<pre tabindex="0"><code class="${lines.length>=4?'line-numbers':'short-block'}">${listing}</code></pre>` +
    `</div>`
  );
}

function parseFrontmatter(raw) {
  const m = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/);
  if (!m) return { meta: {}, body: raw };
  const meta = {};
  for (const line of m[1].split(/\r?\n/)) {
    const idx = line.indexOf(':');
    if (idx === -1) continue;
    const key = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim();
    meta[key] = val;
  }
  return { meta, body: m[2] };
}

function assertCleanHtml(html, label) {
  const stripped = html
    .replace(/<script[\s\S]*?<\/script>/g, '')
    .replace(/<style[\s\S]*?<\/style>/g, '')
    .replace(/<pre[\s\S]*?<\/pre>/g, '')
    .replace(/<code[\s\S]*?<\/code>/g, '')
    .replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, '')
    .replace(/<svg[\s\S]*?<\/svg>/g, '')
    .replace(/<[^>]+>/g, ' ');
  if (/AF[A-Z]+\d+(?:ENDTOKEN|END)/.test(stripped)) throw new Error(`${label}: Unresolved placeholder token`);
  if (/^\s*:::/m.test(stripped)) throw new Error(`${label}: Unrendered ::: callout block`);
  if (/\[\[widget:/.test(stripped)) throw new Error(`${label}: Unrendered [[widget:...]] tag`);
  if (/\[\[workbench:/.test(stripped)) throw new Error(`${label}: Unrendered [[workbench:...]] tag`);
  if (/\*\*/.test(stripped)) throw new Error(`${label}: Raw ** bold marker found in rendered text`);
  if (/`/.test(stripped)) throw new Error(`${label}: Raw backtick found in rendered text`);
  if (/(^|[^\\$])\$(?!\s)([^$\n]{1,60}?)(?<!\s)\$(?!\d)/.test(stripped.replace(/\$\d[\d.,]*/g, ''))) {
    throw new Error(`${label}: Unrendered $...$ math marker found in rendered text`);
  }
  if (/\b(TODO|FIXME)\b/.test(stripped)) throw new Error(`${label}: Found TODO/FIXME placeholder`);
}

function compileMarkdown(rawBody, stats, fileLabel) {
  const store = new Map();
  let seq = 0;
  const stash = (prefix, html) => {
    const key = `AF${prefix}${seq++}ENDTOKEN`;
    store.set(key, html);
    return key;
  };

  let src = rawBody.replace(/\r\n/g, '\n');

  // 1. Protect fenced code blocks FIRST
  src = src.replace(/```([^\n]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    return `\n\n${stash('CODEBLK', renderCodeCard(lang, code))}\n\n`;
  });

  // 2. Protect inline code spans
  src = src.replace(/`([^`\n]+)`/g, (_, code) => {
    return stash('INLCODE', `<code>${esc(code)}</code>`);
  });

  // 3. Compile display math $$...$$
  src = src.replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) => {
    // Independent equations can wrap as units, keeping each fraction intact.
    const html = expr.trim().split(/(?<=,)\s*\\q(?:quad|uad)\s+/).map(part=>katex.renderToString(part, {
      displayMode: true,
      throwOnError: true,
      strict: 'ignore',
    })).join('');
    stats.math++;
    return `\n\n${stash('MATHBLK', `<div class="math-block" tabindex="0">${html}</div>`)}\n\n`;
  });

  // 4. Compile inline math \(...\) and safe $...$
  src = src.replace(/\\\((.+?)\\\)/g, (_, expr) => {
    const html = katex.renderToString(expr.trim(), {
      displayMode: false,
      throwOnError: true,
      strict: 'ignore',
    });
    stats.math++;
    return stash('MATHINL', html);
  });

  src = src.replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g, (full, prefix, expr) => {
    if (/^\d[\d.,]*$/.test(expr.trim())) return full;
    const html = katex.renderToString(expr.trim(), {
      displayMode: false,
      throwOnError: true,
      strict: 'ignore',
    });
    stats.math++;
    return `${prefix}${stash('MATHINL', html)}`;
  });

  // 5. Widget blocks [[widget:name]]
  src = src.replace(/^\[\[widget:([a-z0-9-]+)\]\]\s*$/gm, (_, name) => {
    stats.widgets++;
    return `\n\n${stash('WIDGET', `<div class="lab-card" data-widget="${esc(name)}" data-reveal>${edition.fallback(name)}</div>`)}\n\n`;
  });

  // 6. Workbench blocks [[workbench:stage-XX]]
  src = src.replace(/^\[\[workbench:([a-z0-9-]+)\]\]\s*$/gm, (_, name) => {
    stats.workbenches++;
    return `\n\n${stash('WORKBENCH', `<section id="${esc(name)}" class="workbench-card" data-workbench="${esc(name)}" data-reveal>${edition.labSource(name)}</section>`)}\n\n`;
  });

  // 7. Callout blocks :::type Title ... :::
  src = src.replace(/^:::(intuition|example|tip|warning|summary)[ \t]*(.*)\n([\s\S]*?)^:::\s*$/gm, (_, type, title, inner) => {
    stats.callouts++;
    const rendered = md.render(fixCjkEmphasis(inner.trim()));
    const defaultLabel = CALLOUT_LABELS[type];
    const spaceIdx = defaultLabel.indexOf(' ');
    const ico = spaceIdx > 0 ? defaultLabel.slice(0, spaceIdx) : '';
    const fallbackText = spaceIdx > 0 ? defaultLabel.slice(spaceIdx + 1) : defaultLabel;
    const textHtml = title.trim() ? renderInlineRich(title.trim()) : esc(fallbackText);
    return `\n\n${stash('CALLOUT', `<aside class="callout callout-${type}" data-reveal><div class="callout-title"><span class="callout-ico" aria-hidden="true">${ico}</span><span class="callout-text">${textHtml}</span></div>${rendered}</aside>`)}\n\n`;
  });

  // 8. Collapsible exercises <details><summary>...</summary>...</details>
  src = src.replace(/<details(?:\s+class="[^"]*")?>\s*<summary>([\s\S]*?)<\/summary>([\s\S]*?)<\/details>/g, (_, sum, body) => {
    stats.exercises++;
    const sumHtml = md.renderInline(fixCjkEmphasis(sum.trim()));
    const bodyHtml = md.render(fixCjkEmphasis(body.trim()));
    return `\n\n${stash('DETAIL', `<details class="exercise" data-reveal><summary><span class="exercise-q">${sumHtml}</span></summary><div class="exercise-body">${bodyHtml}</div></details>`)}\n\n`;
  });

  // Derivations use separate boundaries so they can contain ordinary callouts,
  // code, figures and subsection headings. No nested optional sections.
  let optionalCount = 0;
  src = src.replace(/^:::optional[ \t]+(.+)\n([\s\S]*?)^:::endoptional[ \t]*$/gm, (_,title,body)=>{
    if (/^:::optional|^## |AF(?:WIDGET|WORKBENCH)\d+ENDTOKEN/m.test(body)) {
      throw Error(fileLabel + ': optional section contains a main section or required lab');
    }
    const id='reading-'+(++optionalCount);
    const contents=md.render(fixCjkEmphasis(body.trim()));
    const label=title.trim().replace(/^选读[：: ·]+/,'');
    const badge=/^(?:第二遍 · 安装 SDK|学到 0\.4 再动手)/.test(label)?'回读':'选读';
    const block=`<details class="further" id="${id}"><summary><span>${badge}</span>${md.renderInline(fixCjkEmphasis(label))}</summary><div class="further-body">${contents}</div></details>`;
    return `\n\n${stash('FURTHER',block)}\n\n`;
  });
  if (/^:::(?:optional|endoptional)/m.test(src)) throw Error(fileLabel+': unmatched optional block');

  // 9. Fix CJK emphasis in remaining outer markdown before rendering
  src = fixCjkEmphasis(src);

  // 10. Render outer markdown
  let html = md.render(src);

  // 11. Restore placeholders (multi-pass for nested callouts/details containing math/code)
  for (let pass = 0; pass < 5; pass++) {
    let changed = false;
    html = html.replace(/<p>\s*(AF(?:CODEBLK|MATHBLK|WIDGET|WORKBENCH|CALLOUT|DETAIL|FURTHER)\d+ENDTOKEN)\s*<\/p>/g, (_, k) => {
      changed = true;
      return store.get(k);
    });
    html = html.replace(/AF[A-Z]+\d+ENDTOKEN/g, (k) => {
      if (store.has(k)) {
        changed = true;
        return store.get(k);
      }
      return k;
    });
    if (!changed) break;
  }

  html = html.replaceAll('href="../practicum/README.md"', 'href="../practicum.html"');
  html = html.replace('<p>[[export-demo]]</p>', course.exportDemo);
  html = html.replace('<p>[[gradient-demo]]</p>',
    '<section id="gradient" class="explorer" data-explore="gradient">'+edition.fallback("gradient")+'</section>');
  html = html.replace(/<p>\[\[phase-demo\]\]<\/p>/g,course.phaseDemo);
  if(html.includes('[[phase-demo]]'))throw Error(fileLabel+': phase-demo must be on a separate line');

  // 12. Wrap tables for responsive horizontal scrolling (with density classes for 4+ cols)
  html = reader.tables(html);

  // 13. Wrap diagram images into publication cards with zoom lightbox
  html = html.replace(/<p><img src="([^"]+)" alt="([^"]*)"[^>]*><\/p>/g, (_, srcUrl, altText) => {
    const svg = fs.readFileSync(path.resolve(CHAPTERS_DIR,srcUrl),'utf8');
    const [,width,height] = svg.match(/viewBox="0 0 (\d+) (\d+)"/);
    stats.diagrams++;
    return (
      `<figure class="diagram-card" data-reveal>` +
      `<a href="${srcUrl}" class="diagram-stage" aria-haspopup="dialog" aria-label="放大图解，${altText}">` +
      `<img src="${srcUrl}" width="${width}" height="${height}" alt="${altText}">` +
      `</a>` +
      `<figcaption><span>${altText}</span><span class="diagram-zoom-hint">放大图解 ↗</span></figcaption>` +
      course.figureNote(path.basename(srcUrl).split('-')[0]) +
      `</figure>`
    );
  });

  // 14. Inject IDs & anchor links for h2/h3 and extract TOC
  const toc = [];
  const usedIds = new Set();
  const slugify = (s) => {
    const clean = s.replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, '').replace(/<[^>]+>/g, '').trim();
    let id = clean.toLowerCase().replace(/[^\u4e00-\u9fffa-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
    if (!id) id = `sec-${toc.length + 1}`;
    let unique = id;
    let n = 2;
    while (usedIds.has(unique)) unique = `${id}-${n++}`;
    usedIds.add(unique);
    return unique;
  };

  html = html.replace(/<(h[23])>([\s\S]*?)<\/\1>/g, (_, tag, inner) => {
    const id = fileLabel.startsWith('00-') && inner.startsWith('全书共用一个 Python') ? 'environment'
      : fileLabel.startsWith('00-') && inner.startsWith('在原环境里增加 SDK') ? 'sdk'
      : fileLabel.startsWith('00-') && inner.startsWith('0.3 ') ? 'model-io'
      : fileLabel.startsWith('00-') && inner.startsWith('0.4 ') ? 'schema'
      : fileLabel.startsWith('00-') && inner.startsWith('0.5 ') ? 'transport'
      : fileLabel.startsWith('01-') && inner.startsWith('三次反馈实验') ? 'feedback'
      : fileLabel.startsWith('21-') && /^21\.[23]\s/.test(inner)
      ? (inner.startsWith('21.2') ? 'glossary' : 'papers') : slugify(inner);
    const plain = inner.replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, '').replace(/<[^>]+>/g, '').trim();
    toc.push({ level: tag, id, text: plain });
    const alias = ['glossary','papers','model-io','schema','transport','feedback'].includes(id) ? `<span id="${slugify(inner)}" aria-hidden="true"></span>` : '';
    return `<${tag} id="${id}">${alias}${inner}<a class="heading-anchor" href="#${id}" aria-label="本节链接">#</a></${tag}>`;
  });

  assertCleanHtml(html, fileLabel);
  return { html, toc };
}

function stripForSearch(html) {
  // KaTeX provides MathML, a TeX annotation and a visual expression. Keep one
  // version for readers. Searchable command names are separate metadata.
  return md.utils.unescapeAll(html
    .replace(/<span class="cell-key"[^>]*>[^<]*<\/span>/g,'')
    .replace(/<span class="callout-ico"[^>]*>[^<]*<\/span>/g,'')
    .replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, ' ')
    .replace(/<a class="heading-anchor"[^>]*>.*?<\/a>/g,'')
    .replace(/<div class="code-head">[\s\S]*?<\/button><\/div>/g,'')
    .replace(/<svg[\s\S]*?<\/svg>/g, ' ')
    .replace(/<style[\s\S]*?<\/style>/g, ' ')
    .replace(/<\/?span\b[^>]*>/g,'')
    .replace(/<[^>]+>/g, ' '))
    .replace(/\s+/g, ' ')
    .trim();
}

function buildWorkbenchBundle() {
  const metaPath = path.join(LABS_DIR, 'workbench_meta.json');
  const meta = JSON.parse(fs.readFileSync(metaPath, 'utf8'));

  // Capture real offline replay outputs once so static file:// readers can inspect complete step traces
  let offlineSamples = {};
  try {
    const pyScript = [
      'import importlib.util, json, pathlib, sys',
      'here = pathlib.Path("labs")',
      'sys.path.insert(0, str(here))',
      'out = {}',
      'for st in json.loads((here / "workbench_meta.json").read_text("utf-8"))["stages"]:',
      '    fp = here / st["file"]',
      '    spec = importlib.util.spec_from_file_location(st["id"].replace("-", "_"), str(fp))',
      '    mod = importlib.util.module_from_spec(spec)',
      '    sys.modules[spec.name] = mod',
      '    spec.loader.exec_module(mod)',
      '    out[st["id"]] = mod.run_demo(live=False).to_dict()',
      'print("AF_JSON_START" + json.dumps(out, ensure_ascii=False))',
    ].join('\n');
    const raw = execFileSync(coursePython, ['-X','utf8','-c', pyScript], { cwd: ROOT, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
    const marker = raw.indexOf('AF_JSON_START');
    if (marker !== -1) offlineSamples = JSON.parse(raw.slice(marker + 'AF_JSON_START'.length).trim());
  } catch (err) {
    throw new Error('Cannot build offline lab traces: ' + err.message);
  }

  const enrichedStages = meta.stages.map((st) => {
    if (!offlineSamples[st.id]?.passed) throw new Error(`Offline acceptance failed: ${st.id}`);
    const srcPath = path.join(LABS_DIR, st.file);
    const code = fs.readFileSync(srcPath, 'utf8');
    const sourceLines = code.split(/\r?\n/);
    const lineCount = sourceLines.length;
    for (const step of st.walkthrough || []) {
      const [start, end] = step.lines || [0, 0];
      if (start < 1 || end < start || end > lineCount) {
        throw new Error(`Invalid walkthrough range [${start}, ${end}] in ${st.id} (${st.file} has ${lineCount} lines)`);
      }
      if (!step.anchor || !sourceLines[start-1].trim().startsWith(step.anchor) ||
          !step.last || !sourceLines[end-1].trim().startsWith(step.last)) {
        throw new Error(`${st.file}:${start} 导读范围已变，请复核「${step.title}」的行号、anchor 和 last。`);
      }
    }
    let ecosystem = null;
    if (st.ecosystem && st.ecosystem.file) {
      const ecoPath = path.join(ECO_DIR, st.ecosystem.file);
      if (!fs.existsSync(ecoPath)) {
        throw new Error(`Missing labs_ecosystem file for ${st.id}: ${st.ecosystem.file}`);
      }
      ecosystem = Object.assign({}, st.ecosystem, {
        code: fs.readFileSync(ecoPath, 'utf8'),
      });
    }
    return Object.assign({}, st, {
      code,
      ecosystem,
      offline_sample: offlineSamples[st.id] || null,
    });
  });

  const payload = { stages: enrichedStages };
  publishFile(
    path.join(ASSETS_DIR, 'workbench-data.js'),
    `window.WORKBENCH_DATA=${JSON.stringify(payload)};\n`,
    'utf8'
  );
  return enrichedStages.length;
}

const ICON_SEARCH = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>`;
const ICON_MENU = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>`;
const ICON_UP = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>`;
const ICON_CLOSE = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`;
const ICON_ARROW = `<svg class="ico row-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>`;

function pageShell({ title, description, assetPrefix, activeNav, bodyHtml, extraScripts = '' }) {
  const home = activeNav==='home';
  const isLab = bodyHtml.includes('data-workbench=');
  const styles = ['katex/katex.min','style','widgets','course','book','navigation','find',
    ...(home ? ['cover'] : ['reader']), ...(isLab ? ['studio'] : []),
    'journey', ...(assetPrefix ? ['study'] : [])];
  const scripts = ['search-index', ...(home ? [] : ['reader']), 'app','navigation','find',
    ...(home ? ['cover'] : ['course']), 'study', ...(isLab?['workbench-data','agent-studio']:[]),
    ...(activeNav==='station'?['station-data','station']:[])];
  return `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="description" content="${esc(description)}">
<title>${esc(title)} · Agent Forge</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,${encodeURIComponent(navigation.mark)}">
${edition.rescue}
${styles.map(name=>`<link rel="stylesheet" href="${assetPrefix}assets/${name}.css">`).join('\n')}
<script>try {
  const root=document.documentElement;
  root.dataset.theme=localStorage.getItem('af_theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
  const size=Math.round(Number(localStorage.getItem('af_font')));
  if(size>=15 && size<=23)root.style.setProperty('--reading',size+'px');
} catch (_) {}</script>
</head>
<body data-page="${activeNav}">
<a class="skip-link" href="#main-content">跳至正文</a>

${navigation({assetPrefix,activeNav,title})}
<div id="resource-notice" hidden role="status"><span></span><a href="">重新加载</a><button type="button" aria-label="关闭加载提示">×</button></div>
<noscript><p class="offline-strip">当前为静态阅读，互动实验显示为示例。<a href="${assetPrefix}index.html#curriculum">浏览全部章节</a></p></noscript>

<main id="main-content" tabindex="-1">
${bodyHtml}
</main>

<footer class="site-footer">
  <div class="footer-inner">
    <a class="footer-word" href="${assetPrefix}index.html">Agent <em>Forge</em></a>
    <div class="footer-links">
      <a href="${assetPrefix}index.html#curriculum">教程目录</a>
      <a href="${assetPrefix}station.html">双站实验助手</a>
      <a href="${assetPrefix}loop.html">工具循环</a>
      <a href="${assetPrefix}practicum.html">编程练习</a>
      <a href="${assetPrefix}chapters/21-glossary-roadmap.html#papers">论文与规范</a>
      <a href="https://github.com/makerY666/agent-forge">GitHub ↗</a>
    </div>
  </div>
</footer>
<button type="button" class="glass-btn back-top" id="back-top" aria-label="返回顶部" title="返回顶部">${ICON_UP}</button>

${isLab ? `<dialog class="glass-dialog" id="api-config-dialog" aria-labelledby="api-cfg-title">
  <div class="lightbox-bar">
    <span id="api-cfg-title">模型与 API 设置</span>
    <button type="button" class="icon-btn" id="api-config-close" aria-label="关闭 API 配置">${ICON_CLOSE}</button>
  </div>
  <div class="api-dialog-body">
    <p class="api-status-note" id="api-server-hint">密钥保存在当前标签页。测试连接和调用模型可能计费，请先核对服务地址。</p>
    <div class="api-form-grid">
      <label class="api-field"><span>服务商预设</span>
        <select id="api-preset">
          <option value="deepseek">DeepSeek</option>
          <option value="openai">OpenAI</option>
          <option value="openrouter">OpenRouter</option>
          <option value="ollama">Ollama（本地端点）</option>
          <option value="custom">自定义 OpenAI-Compatible</option>
        </select>
      </label>
      <label class="api-field"><span>模型名称（Model）</span><input id="api-model" type="text" placeholder="deepseek-flash"></label>
    </div>
    <label class="api-field"><span>接口地址（Base URL）</span><input id="api-base-url" type="url" placeholder="https://api.deepseek.com/v1"></label>
    <label class="api-field"><span>API Key</span><input id="api-key" type="password" autocomplete="off" placeholder="sk-..."></label>
    <label class="api-env-row" id="api-env-row" hidden><input id="api-use-env" type="checkbox"> 使用本地环境变量中的 API Key</label>
    <div class="api-dialog-actions">
      <button type="button" class="lab-btn-sm is-primary" id="api-save-btn">保存配置</button>
      <button type="button" class="lab-btn-sm" id="api-test-btn">测试连接</button>
      <button type="button" class="lab-btn-sm" id="api-clear-btn">清除会话与旧版密钥</button>
    </div>
    <div class="api-status-note" id="api-test-msg" role="status" aria-live="polite"></div>
  </div>
</dialog>` : ''}

<dialog class="glass-dialog" id="search-dialog" aria-labelledby="search-title">
  <div class="search-bar">
    ${ICON_SEARCH}
    <h2 id="search-title" class="sr-only">搜索全书内容</h2>
    <input id="search-input" type="search" placeholder="搜索章节、概念、公式或工具（如 MCP、DAPO、MAST、状态机）…" autocomplete="off">
    <button type="button" class="icon-btn" id="search-close" aria-label="关闭搜索">${ICON_CLOSE}</button>
  </div>
  <div id="search-results" role="region" aria-live="polite"></div>
</dialog>

<dialog class="glass-dialog" id="image-dialog" aria-label="图解放大预览">
  <div class="lightbox-bar">
    <span id="lightbox-cap">矢量图解预览</span>
    <button type="button" class="icon-btn" id="lightbox-close" aria-label="关闭预览">${ICON_CLOSE}</button>
  </div>
  <div class="zoom-tools" role="group" aria-label="缩放图解">
    <button type="button" data-zoom="min" aria-label="缩小图解">−</button>
    <output id="zoom-level">100%</output>
    <button type="button" data-zoom="plus" aria-label="放大图解">+</button>
    <button type="button" data-zoom="fit">适应宽度</button>
    <button type="button" data-zoom="read">阅读尺寸</button>
  </div>
  <div class="lightbox-stage" tabindex="0" role="region" aria-label="图解，可用方向键或拖动平移">
    <img id="lightbox-img" alt="" draggable="false">
  </div>
</dialog>

${scripts.map(name=>`<script defer src="${assetPrefix}assets/${name}.js"></script>`).join('\n')}
${extraScripts}
</body>
</html>`;
}

function build() {
  // 1. Sync KaTeX static resources for 100% offline use
  const katexDist = path.dirname(require.resolve('katex'));
  const katexOut = path.join(ASSETS_DIR, 'katex');
  fs.mkdirSync(katexOut, { recursive: true });

  fs.copyFileSync(path.join(katexDist, '..', 'LICENSE'), path.join(katexOut, 'LICENSE'));
  fs.cpSync(path.join(katexDist, 'fonts'), path.join(katexOut, 'fonts'), { recursive: true });

  const fontCSS=fs.readFileSync(path.join(katexDist,'katex.min.css'),'utf8')
    .replace(/url\((fonts\/[^)]+)\)/g,(_,url)=>`url(${url}?v=${edition.digest(path.join(katexOut,url))})`);
  publishFile(path.join(katexOut,'katex.min.css'),fontCSS);

  // 2. Build synced Python workbench data bundle
  const workbenchCount = buildWorkbenchBundle();

  // 3. Read & compile all chapters/*.md
  const mdFiles = fs.readdirSync(CHAPTERS_DIR).filter((f) => /^\d{2}-.*\.md$/.test(f)).sort();
  if (!mdFiles.length) throw new Error('No chapter markdown files found.');

  const stats = { math: 0, widgets: 0, workbenches: 0, callouts: 0, exercises: 0, diagrams: 0 };
  const chapters = mdFiles.map((file) => {
    const id = file.replace(/\.md$/, '');
    const number = id.slice(0, 2);
    const raw = fs.readFileSync(path.join(CHAPTERS_DIR, file), 'utf8');
    const { meta, body } = parseFrontmatter(raw);
    const hasWidgetTag = /^\[\[widget:[a-z0-9-]+\]\]\s*$/m.test(body);
    const hasWorkbenchTag = /^\[\[workbench:[a-z0-9-]+\]\]\s*$/m.test(body);
    if (meta.lab !== 'true' && meta.lab !== 'false') {
      throw new Error(`${file}: frontmatter must declare explicit lab: true|false`);
    }
    if (meta.workbench !== 'true' && meta.workbench !== 'false') {
      throw new Error(`${file}: frontmatter must declare explicit workbench: true|false`);
    }
    if ((meta.lab === 'true') !== hasWidgetTag) {
      throw new Error(`${file}: frontmatter lab=${meta.lab} does not match [[widget:...]] presence (${hasWidgetTag})`);
    }
    if ((meta.workbench === 'true') !== hasWorkbenchTag) {
      throw new Error(`${file}: frontmatter workbench=${meta.workbench} does not match [[workbench:...]] presence (${hasWorkbenchTag})`);
    }
    const { html, toc } = compileMarkdown(body, stats, file);
    const core = html.replace(/<details class="(?:further|exercise)"[\s\S]*?<\/details>/g, '')
      .replace(/<div class="offline-fallback">[\s\S]*?<\/div>/g,'');
    const minutes = parseInt(meta.minutes || '0', 10) || Math.max(1,Math.round(stripForSearch(core).length / 400));
    return {
      id,
      number,
      title: meta.title || id,
      subtitle: meta.subtitle || '',
      part: meta.part || '附录',
      introRaw: meta.intro || '',
      introPlain: stripInlineSyntax(meta.intro || ''),
      introHtml: renderInlineRich(meta.intro || ''),
      tldrPainHtml: renderInlineRich(meta.tldr_pain || ''),
      tldrIdeaHtml: renderInlineRich(meta.tldr_idea || ''),
      tldrGainHtml: renderInlineRich(meta.tldr_gain || ''),
      hasLab: meta.lab === 'true',
      hasWorkbench: meta.workbench === 'true' || /\[\[workbench:/.test(body),
      minutes,
      html,
      toc,
    };
  });

  const partOrder = [];
  const partMap = new Map();
  for (const ch of chapters) {
    if (!partMap.has(ch.part)) {
      partOrder.push(ch.part);
      partMap.set(ch.part, []);
    }
    partMap.get(ch.part).push(ch);
  }
  const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI'];

  const renderSidebar = (activeId) => {
    const groups = partOrder.map((part) => {
      const items = partMap.get(part).map((ch) => {
        const cur = ch.id === activeId ? ' aria-current="page"' : '';
        return `<a class="sidebar-link" data-chapter="${ch.id}" href="${ch.id}.html"${cur}>` +
          `<span class="s-no">${ch.number}</span>` +
          `<span>${esc(ch.title)}</span>` +
          `<span class="s-dot" aria-hidden="true"></span>` +
          `</a>`;
      }).join('');
      return `<div class="sidebar-group"><div class="sidebar-group-title">${esc(part)}</div>${items}</div>`;
    }).join('');

    return `<div class="sidebar-backdrop" id="sidebar-backdrop"></div>` +
      `<aside class="sidebar" id="sidebar" aria-label="章节目录">` +
      `<div class="sidebar-head"><strong>教程目录</strong><span class="sidebar-prog">0/${chapters.length}</span></div>` +
      `${groups}</aside>`;
  };

  // 4. Emit each chapter HTML page
  chapters.forEach((ch, idx) => {
    const prev = idx > 0 ? chapters[idx - 1] : null;
    const next = idx < chapters.length - 1 ? chapters[idx + 1] : null;

    const tldrHtml = (ch.tldrPainHtml || ch.tldrIdeaHtml || ch.tldrGainHtml)
      ? `<details class="tldr-card">` +
        `<summary class="tldr-head">学习目标与关键词</summary>` +
        `<div class="tldr-rows">` +
        (ch.tldrPainHtml ? `<div class="tldr-row"><span class="tldr-label">核心问题</span><span>${ch.tldrPainHtml}</span></div>` : '') +
        (ch.tldrIdeaHtml ? `<div class="tldr-row"><span class="tldr-label">设计思想</span><span>${ch.tldrIdeaHtml}</span></div>` : '') +
        (ch.tldrGainHtml ? `<div class="tldr-row"><span class="tldr-label">掌握目标</span><span>${ch.tldrGainHtml}</span></div>` : '') +
        (ch.subtitle ? `<div class="tldr-row"><span class="tldr-label">关键词</span><span lang="en">${esc(ch.subtitle)}</span></div>`:'') +
        `</div></details>`
      : '';

    const tocHtml = ch.toc.length
      ? `<aside class="toc" aria-label="本章小节">` +
        `<div class="toc-title">本章目录</div>` +
        `<nav class="toc-list">` +
        ch.toc.map((t) => `<a class="toc-link${t.level === 'h3' ? ' is-h3' : ''}" href="#${t.id}">${esc(t.text)}</a>`).join('') +
        '<a class="toc-link" href="#apply">双站工程</a><a class="toc-link" href="#check">章末自测</a>' +
        `</nav></aside>`
      : `<aside class="toc"></aside>`;

    // Reading order briefly revisits the communications lab after model basics.
    const bridge = idx===3 ? [0, '#model-io', '先接上模型接口', '回到 0.3 读懂请求与回复，完成通信实验后再进入第 04 章。']
      : idx===0 ? [4, '', '从第 03 章回到这里？', '通信实验做完了，接着进入第 04 章的工具调用。'] : null;
    const continuation = bridge ? `<a class="reading-bridge" href="${chapters[bridge[0]].id}.html${bridge[1]}">
      <strong>${bridge[2]} <span aria-hidden="true">→</span></strong><span>${bridge[3]}</span></a>` : '';
    const adjHtml = `<nav class="adj-nav" aria-label="上下章导航">` +
      (prev ? `<a class="adj-link" href="${prev.id}.html"><small>← 上一章 · ${prev.number}</small><strong>${esc(prev.title)}</strong></a>` : `<a class="adj-link" href="../index.html"><small>← 返回</small><strong>教材首页</strong></a>`) +
      (next ? `<a class="adj-link is-next" href="${next.id}.html"><small>下一章 · ${next.number} →</small><strong>${esc(next.title)}</strong></a>` : `<a class="adj-link is-next" href="../index.html#curriculum"><small>教程目录</small><strong>回到课程总览 →</strong></a>`) +
      `</nav>`;

    ch.enriched=course.enrich(idx,ch.html);
    const bodyHtml = `<div class="reader-layout">` +
      renderSidebar(ch.id) + reader.toc(tocHtml) +
      `<article class="article-col">` +
      `<header class="chapter-mast">` +
      `<div class="chapter-crumb"><a href="../index.html#curriculum">← ${esc(ch.part.split('：')[0])}</a><span class="chapter-num-tag">第 ${ch.number} 章</span></div>` +
      `<h1>${reader.title(esc(ch.title))}</h1>` +
      `<p class="chapter-lead">${ch.introHtml}</p>` +
      (idx===0 ? `<div class="first-route"><strong>第一次动手</strong><a href="#${ch.toc[0].id}">① 跑通实验 01</a><a href="#${ch.toc.find(t=>t.text.startsWith('0.2 ')).id}">② 写 reading.py</a><a href="${next.id}.html">③ 读第 01 章 →</a></div>`:'') +
      `<div class="chapter-meta-row"><span>正文约 ${ch.minutes} 分钟（不含练习与折叠内容）</span></div>` +
      `</header>` +
      course.chapterStart(idx, chapters) +
      tldrHtml +
      `<div class="prose">${ch.enriched}</div>` +
      journey.assignment(idx) +
      course.checkpoint(idx, ch) +
      `<div class="finish-card" hidden>` +
      `<strong>阅读进度</strong>` +
      `<button type="button" class="glass-btn done-btn" hidden id="mark-done-btn" data-chapter="${ch.id}" aria-pressed="false">标为已读</button>` +
      `</div>` +
      continuation + adjHtml +
      `</article>` +
      `</div>`;

    const chNo = Number(ch.number);
    const activeNav = chNo===21?'reference':'chapter';
    const pageHtml = pageShell({
      title: `${ch.number} ${ch.title}`,
      description: ch.introPlain,
      assetPrefix: '../',
      activeNav,
      bodyHtml,
      extraScripts: (ch.hasLab ? '<script defer src="../assets/labs.js"></script>':'') + (chNo===20 ? '<script defer src="../assets/hero-optics.js"></script>' : ''),
    });

    assertCleanHtml(pageHtml, `${ch.id}.html`);
    publishFile(path.join(CHAPTERS_DIR, `${ch.id}.html`), pageHtml, 'utf8');
  });

  function indexSections(html) {
    html=html.replace(/<details class="(?:toc|task-index)"[\s\S]*?<\/details>/g,'');
    return html.split(/(?=<(?:h[23]|details class="further") id=")/).map(block => {
      const anchor=(block.match(/^<[^>]+ id="([^"]+)"/)||[])[1] || '';
      const heading=(block.match(/^(?:<h[23][^>]*>|<details[^>]*><summary>)([\s\S]*?)<\/(?:h[23]|summary)>/)||[])[1];
      const title=heading ? stripForSearch(heading).replace(/\s*#$/,'') : '';
      const tokens = [...block.matchAll(/<annotation encoding="application\/x-tex">([\s\S]*?)<\/annotation>/g)]
        .flatMap(m=>m[1].match(/\\[a-zA-Z]+/g)||[]);
      const alias = [...new Set(tokens.map(token=>token.slice(1).toLowerCase()))].join(' ');
      return {anchor,title,text:stripForSearch(block),alias};
    });
  }
  // These components replace their static explanations on load. Collect their
  // visible text from the same local declarations used by the runtime.
  const activityCatalog = new Map();
  const componentFile = name => fs.readFileSync(path.join(ASSETS_DIR, name + '.js'),'utf8');
  function activity(name, title, description, code) {
    const labels = [...code.matchAll(/(?:button|slider|kpi|range|options)\('[^']+',\s*'([^']+)'/g),
                    ...code.matchAll(/<(?:label|button|small)\b[^>]*>([^<>$'\n]+)/g)]
      .map(m=>m[1].trim()).filter(t=>t && !t.includes('=') && t.length<55);
    activityCatalog.set(name,{title,text:[description,...new Set(labels)].join(' '),alias:name});
  }
  for(const [,name,code] of componentFile('labs').matchAll(/LABS\['([\w-]+)'\]\s*=\s*function \(root\)\s*\{([\s\S]*?)(?=\n  LABS\[|\n  function syncRanges)/g)){
    const heading=code.match(/labShell\(\s*'[^']+',\s*'([^']+)',\s*'([^']+)'/);
    if(!heading)throw Error('缺少模拟器标题 '+name);
    activity(name,heading[1],heading[2],code);
  }
  for(const [,name,title,desc,controls] of componentFile('course').matchAll(/^    (\w+):\['([^']+)',\s*'([^']+)',([\s\S]*?)(?=\n\s*\(\{)/gm)){
    activity(name,title,desc,controls);
  }
  const checks=require('./checks.json');
  function interactiveSections(ch){
    const rows=[];
    for(const [tag,kind,key] of ch.enriched.matchAll(/<(?:section|div) [^>]*?data-(explore|widget)="([\w-]+)"[^>]*>/g)){
      const anchor=tag.match(/\bid="([^"]+)"/)?.[1];
      const row=activityCatalog.get(key);
      if(!anchor || !row)throw Error('无法索引 '+ch.id+' '+key);
      rows.push({...row,anchor,alias:row.alias+' '+(kind==='explore'?'随文推演 动手推演':'交互演示 模拟器')});
    }
    for (const key of ['review-task','export-demo','phase-comparison']){
      const pos=ch.enriched.indexOf('id="'+key+'"');
      if(pos<0)continue;
      const section=ch.enriched.slice(pos,ch.enriched.indexOf('</section>',pos));
      const title=stripForSearch(section.match(/<h[23][^>]*>([\s\S]*?)<\/h[23]>/)[1]).replace(/\s*#$/,'');
      rows.push({anchor:key,title,text:stripForSearch(section.slice(section.indexOf('>')+1)),alias:'动手练习'});
    }
    const quiz=checks[Number(ch.number)];
    rows.push({anchor:'check',title:quiz.title,text:'章末自测 '+quiz.rounds.map(q=>q.stem).join(' '),
      alias:'自测 章末自测 第'+ch.number+'章自测 '+ch.number+'自测'});
    return rows;
  }
  const stages = require('./labs/workbench_meta.json').stages;
  const searchData = chapters.map(ch=>({
    id:ch.id, number:ch.number, title:ch.title, part:ch.part,
    intro:ch.introPlain, sections:interactiveSections(ch).concat(indexSections(ch.html),stages.filter(s=>s.chapter===ch.number)
      .map(s=>({anchor:s.id,title:'实验 '+s.id.slice(-2)+' · '+s.title,text:s.goal+s.added_capability})))
  }));
  const guides=[];

  // 6. Emit index.html
  const categories=['基础','工具与执行','上下文与记忆','规划与协作','评测与源码','实验室应用'];
  if (partOrder.length!==categories.length) throw Error('Expected six sections.');
  const partFilterButtons=['全部章节', ...categories].map((label,i)=>
    `<button type="button" class="part-pick" data-part="${i?'p'+i:'all'}" aria-pressed="${i===0}">${label}</button>`).join('');
  const curriculumSections = partOrder.map((part,i) => {
    const items=partMap.get(part);
    const rows=items.map(ch=>{
      const meta=[ch.hasLab || course.hasExplorer(Number(ch.number))?'推演':'',ch.hasWorkbench?'实验台':''].filter(Boolean).join(' · ');
      return `<li><a class="chapter-row" data-chapter="${ch.id}" href="chapters/${ch.id}.html">
        <span class="row-num">${ch.number}</span>
        <span class="row-title">${esc(ch.title)}</span>
        <span class="quiz-indicator" hidden>已自测</span><span class="row-meta">${meta}</span>
        <span class="done-dot" aria-hidden="true"></span>${ICON_ARROW}
      </a></li>`;
    }).join('');
    return `<section class="part-block" data-part="p${i+1}">
      <h3><span>${ROMAN[i]}</span>${esc(part.replace(/^第.篇\s*·\s*/,''))}</h3>
      <ul class="chapter-list">${rows}</ul></section>`;
  }).join('');

  const svgCount = fs.existsSync(path.join(ASSETS_DIR, 'diagrams'))
    ? fs.readdirSync(path.join(ASSETS_DIR, 'diagrams')).filter((f) => f.endsWith('.svg')).length
    : stats.diagrams;

  const homeBody = `${cover()}
  <div class="library">
    ${journey.section()}
    <section id="curriculum" aria-labelledby="contents-title">
      <div class="index-head">
        <h2 id="contents-title">教程目录</h2>
        <div class="index-progress" hidden>
          <div class="progress-track" aria-hidden="true"><div class="progress-fill"></div></div>
          <span class="progress-count"></span><span data-tracker="quiz"></span><span data-tracker="project"></span>
        </div>
      </div>
      <div id="part-filters" hidden role="group" aria-label="按篇筛选">${partFilterButtons}</div>
      <div class="index-body">${curriculumSections}</div>
    </section>
    ${course.practice()}
    <details class="install">
      <summary>怎样在自己的电脑上运行教程？</summary>
      <p>从<a href="https://github.com/makerY666/agent-forge">课程仓库</a>下载并解压代码，双击 <code>index.html</code> 即可阅读。想运行代码，在能看到 <code>server.py</code> 的目录打开终端。</p>
      <p>全书使用 Python 3.11 及以上。先按<a href="chapters/00-engineering-launchpad.html#environment">环境说明</a>激活项目的 <code>.venv</code>，再试下面的命令。标准库实验无需安装第三方包，SDK 练习在同一个环境内补装依赖。</p>
      ${renderCodeCard('bash','python labs/01_minimal_agent_loop.py --offline')}
      <p>运行本地工作台，保留这个终端窗口，在浏览器打开 <a href="http://127.0.0.1:3000/">127.0.0.1:3000</a>。其他命令请在新终端运行。</p>
      ${renderCodeCard('bash','python server.py')}
      <a href="chapters/00-engineering-launchpad.html">查看安装和排错示例 →</a>
    </details>
  </div>`;

  function renderManual(folder) {
    const manual = new MarkdownIt({html:false,linkify:false,typographer:false});
    manual.renderer.rules.fence=(tokens,idx)=>renderCodeCard(tokens[idx].info,tokens[idx].content);
    const content=fs.readFileSync(path.join(ROOT,folder,'README.md'),'utf8');
    return manual.render(content).replace(/href="(?!https?:|#)([^"]+)"/g,(_,ref)=>
      `href="${path.posix.normalize(path.posix.join(folder,ref))}"`);
  }
  // Capture a few complete offline shifts using the same CLI runner students use.
  const shiftCode = [
    'from station.runner import BASE,trial',
    'import json',
    'out=[]',
    'for key,label in [("night","补查与复测"),("accepted","受理后断线"),("before","受理前断线"),("old","迟到的旧记录"),("alarm","单站报警"),("shared","共享资源报警"),("recall","撤回原件"),("rescue","重启后报警"),("busy","授权到期与积压"),("foreign","操作号不符")]:',
    '    run=trial(BASE / "reference.py",key,17)',
    '    if run["errors"]: raise ValueError(run["errors"])',
    '    out.append(dict(label=label,trace=run["trace"],task=run["task"],answer=run["answer"]))',
    'print(json.dumps(out,ensure_ascii=False))'
  ].join('\n');
  const samples=execFileSync(coursePython,['-X','utf8','-c',shiftCode],{cwd:ROOT, encoding:'utf8'});
  publishFile(path.join(ASSETS_DIR,'station-data.js'),'window.STATION_RUNS='+JSON.stringify(JSON.parse(samples))+';\n');
  const stationContent=journey.insert(reader.manual(journey.guide(renderManual('station'))),chapters);
  if(!stationContent.includes('id="replay"') || !stationContent.includes('id="step-6"'))throw Error('Missing station sections');
  guides.push({href:'station.html',number:'工程',title:'双站实验助手',sections:indexSections(stationContent)});
  publishFile(path.join(ROOT,'station.html'),pageShell({
    title:'双站实验助手 · 六次交付与独立答辩',description:'用一套 Python 工程练习工具调用、断线恢复、多工位协作与独立验收。',
    assetPrefix:'', activeNav:'station',
    bodyHtml:`<article class="manual station-guide"><a href="index.html#journey">← 教材首页</a>${stationContent}<a href="chapters/21-glossary-roadmap.html">回到综合答辩 →</a></article>`
  }));
  const handbook = path.join(ROOT, 'practicum/README.md');
  if (fs.existsSync(handbook)) {
    const practiceLinks = [];
    const guide = renderManual('practicum')
      .replace(/<h3>(选做)?任务 (\d+) · ([^<]+)<\/h3>/g, (_,optional,n,title)=>{
        const id='task-'+Number(n);
        practiceLinks.push(`<a href="#${id}"><span>${n}</span>${esc(title.split('（')[0])}${optional?'（选做）':''}</a>`);
        return `<h3 id="${id}">${optional?'选做 · ':''}${n} · ${title}</h3>`;
      });
    if(practiceLinks.length!==12) throw Error('Incomplete practice index');
    const contents=guide.replace('<h2>第一次运行</h2>', `<nav class="practice-index" aria-label="按问题选择练习">${practiceLinks.join('')}</nav><h2>第一次运行</h2>`);
    const manualContent=reader.manual(contents);
    guides.push({href:'practicum.html',number:'练习',title:'给现成的实验 API 写一个 Agent',sections:indexSections(manualContent)});
    publishFile(path.join(ROOT, 'practicum.html'), pageShell({
      title:'给现成的实验 API 写一个 Agent', description:'用 Python 从一次读数写到实验助手的自主决策',
      assetPrefix:'', activeNav:'manual',
      bodyHtml: `<article class="manual"><a href="index.html">← 教材首页</a>${manualContent}<a href="index.html#curriculum">回到章节目录 →</a></article>`
    }));
  }
  const loop = renderManual('practicum/loop');
  const transfer = renderManual('practicum/transfer')
    .replace(/<(\/?)h2>/g,'<$1h3>').replace('<h1>', '<h2 id="transfer">').replace('</h1>','</h2>');
  const loopContent=reader.manual(loop.replace('</h1>','</h1><a href="#transfer">已经写完循环？换一道陌生任务试试 ↓</a>')+transfer);
  guides.push({href:'loop.html',number:'项目',title:'亲手写一个会补查记录的 Agent',sections:indexSections(loopContent)});
  publishFile(path.join(ASSETS_DIR,'search-index.js'),`window.BOOK_INDEX=${JSON.stringify(searchData)};\nwindow.GUIDE_INDEX=${JSON.stringify(guides)};\n`);
  publishFile(path.join(ROOT,'loop.html'),pageShell({
    title:'亲手写一个会补查记录的 Agent',description:'把模型提议、工具执行、结果回传和任务验收写进一个循环。',
    assetPrefix:'',activeNav:'loop',
    bodyHtml: `<article class="manual"><a href="index.html">← 教材首页</a>
      ${loopContent}
      <a href="practicum.html">按问题练习各个函数 →</a></article>`
  }));

  const indexHtml = pageShell({
    title: '自主智能体工程 · 从工具调用到独立完成任务',
    description: `自主智能体工程与量子光学模拟实验教程，含 ${chapters.length} 章精讲、${svgCount} 张矢量图解、${stats.widgets} 个概念模拟器、${stats.workbenches} 阶代码实验、六大开源源码精读与 ${stats.exercises} 道思考练习。`,
    assetPrefix: '',
    activeNav: 'home',
    bodyHtml: homeBody,

  });
  assertCleanHtml(indexHtml, 'index.html');
  publishFile(path.join(ROOT, 'index.html'), indexHtml, 'utf8');

  for (const [dest,html] of pages) writeFile(dest,edition.stamp(html,dest));

  console.log(
    `Built ${chapters.length} chapters | ${stats.math} KaTeX formulas | ${stats.diagrams} diagrams | ${stats.widgets} widgets | ${stats.workbenches}/${workbenchCount} workbenches | ${stats.callouts} callouts | ${stats.exercises} exercises`
  );
}

build();
