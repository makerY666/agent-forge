'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const MarkdownIt = require('markdown-it');
const katex = require('katex');

const ROOT = __dirname;
const course = require('./course.cjs');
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
  const info = (infoRaw || '').trim().split(/\s+/)[0] || '';
  const label = LANG_LABELS[info.toLowerCase()] || (info ? info.toUpperCase() : 'CODE');
  const highlighted = highlightCode(content.replace(/\n$/, ''), info);
  return (
    `<div class="code-wrap" data-reveal>` +
    `<div class="code-head">` +
    `<div class="code-head-left"><span class="code-dots" aria-hidden="true"><i></i><i></i><i></i></span><span class="code-lang">${esc(label)}</span></div>` +
    `<button type="button" class="copy-btn">复制</button>` +
    `</div>` +
    `<pre tabindex="0"><code>${highlighted}</code></pre>` +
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
    const html = katex.renderToString(expr.trim(), {
      displayMode: true,
      throwOnError: true,
      strict: 'ignore',
    });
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
    return `\n\n${stash('WIDGET', `<div class="lab-card" data-widget="${esc(name)}" data-reveal></div>`)}\n\n`;
  });

  // 6. Workbench blocks [[workbench:stage-XX]]
  src = src.replace(/^\[\[workbench:([a-z0-9-]+)\]\]\s*$/gm, (_, name) => {
    stats.workbenches++;
    return `\n\n${stash('WORKBENCH', `<section id="${esc(name)}" class="workbench-card" data-workbench="${esc(name)}" data-reveal></section>`)}\n\n`;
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
    const block=`<details class="further" id="${id}"><summary><span>选读</span>${md.renderInline(fixCjkEmphasis(label))}</summary><div class="further-body">${contents}</div></details>`;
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
  html = html.replace(/<p>\[\[phase-demo\]\]<\/p>/g,course.phaseDemo);
  if(html.includes('[[phase-demo]]'))throw Error(fileLabel+': phase-demo must be on a separate line');

  // 12. Wrap tables for responsive horizontal scrolling (with density classes for 4+ cols)
  html = html.replace(/<table>([\s\S]*?)<\/table>/g, (_, inner) => {
    const headMatch = inner.match(/<thead>([\s\S]*?)<\/thead>/);
    const colCount = headMatch ? (headMatch[1].match(/<th\b/g) || []).length : 0;
    const cls = colCount >= 5 ? ' class="table-dense"' : (colCount === 4 ? ' class="table-wide"' : '');
    return `<div class="table-wrap" tabindex="0"><table${cls}>${inner}</table></div>`;
  });

  // 13. Wrap diagram images into publication cards with zoom lightbox
  html = html.replace(/<p><img src="([^"]+)" alt="([^"]*)"[^>]*><\/p>/g, (_, srcUrl, altText) => {
    stats.diagrams++;
    return (
      `<figure class="diagram-card" data-reveal>` +
      `<button type="button" class="diagram-stage" aria-haspopup="dialog" aria-label="放大图解，${altText}">` +
      `<img src="${srcUrl}" alt="${altText}">` +
      `</button>` +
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
    const id = slugify(inner);
    const plain = inner.replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, '').replace(/<[^>]+>/g, '').trim();
    toc.push({ level: tag, id, text: plain });
    return `<${tag} id="${id}">${inner}<a class="heading-anchor" href="#${id}" aria-label="本节链接">#</a></${tag}>`;
  });

  assertCleanHtml(html, fileLabel);
  return { html, toc };
}

function stripForSearch(html) {
  return html
    .replace(/<svg[\s\S]*?<\/svg>/g, ' ')
    .replace(/<style[\s\S]*?<\/style>/g, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&[a-z#0-9]+;/g, ' ')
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
    const raw = execFileSync(process.env.PYTHON || 'python', ['-X','utf8','-c', pyScript], { cwd: ROOT, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
    const marker = raw.indexOf('AF_JSON_START');
    if (marker !== -1) offlineSamples = JSON.parse(raw.slice(marker + 'AF_JSON_START'.length).trim());
  } catch (err) {
    throw new Error('Cannot build offline lab traces: ' + err.message);
  }

  const enrichedStages = meta.stages.map((st) => {
    if (!offlineSamples[st.id]?.passed) throw new Error(`Offline acceptance failed: ${st.id}`);
    const srcPath = path.join(LABS_DIR, st.file);
    const code = fs.readFileSync(srcPath, 'utf8');
    const lineCount = code.split(/\r?\n/).length;
    for (const step of st.walkthrough || []) {
      const [start, end] = step.lines || [0, 0];
      if (start < 1 || end < start || end > lineCount) {
        throw new Error(`Invalid walkthrough range [${start}, ${end}] in ${st.id} (${st.file} has ${lineCount} lines)`);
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

const BRAND_SVG = `<svg class="brand-mark" viewBox="0 0 40 40" fill="none" aria-hidden="true">
  <rect x="3" y="3" width="34" height="34" rx="10" fill="currentColor" fill-opacity="0.1"/>
  <path d="M9 28L20 9L31 28H9Z" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/>
  <path d="M6 22H16M24 18L34 15M24 22L34 25" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>
  <circle cx="20" cy="20.5" r="2.6" fill="currentColor"/>
</svg>`;

const ICON_SEARCH = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>`;
const ICON_MENU = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>`;
const ICON_UP = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>`;
const ICON_CLOSE = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`;
const ICON_ARROW = `<svg class="ico row-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>`;

function pageShell({ title, description, assetPrefix, activeNav, bodyHtml, extraScripts = '' }) {
  const isHome = !assetPrefix;
  return `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="description" content="${esc(description)}">
<title>${esc(title)} · Agent Forge</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40' fill='none'%3E%3Crect width='40' height='40' rx='10' fill='%231b53cd'/%3E%3Cpath d='M9 28L20 9L31 28H9Z' stroke='white' stroke-width='2.4' stroke-linejoin='round'/%3E%3Ccircle cx='20' cy='21' r='2.8' fill='white'/%3E%3C/svg%3E">
<link rel="stylesheet" href="${assetPrefix}assets/katex/katex.min.css">
<link rel="stylesheet" href="${assetPrefix}assets/style.css">
<link rel="stylesheet" href="${assetPrefix}assets/widgets.css">
<link rel="stylesheet" href="${assetPrefix}assets/course.css">
<script>try { document.documentElement.dataset.theme = localStorage.getItem('af_theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'); } catch (_) {}</script>
</head>
<body>
<a class="skip-link" href="#main-content">跳至正文</a>

<header class="site-header">
  <div class="header-inner">
    <a class="brand" href="${assetPrefix}index.html">
      ${BRAND_SVG}
      <span>
        <span class="brand-name">Agent <em>Forge</em></span>
        <span class="brand-sub">自主智能体工程教材与实战台</span>
      </span>
    </a>

    <nav class="seg-control header-nav" aria-label="主导航">
      <a class="seg-btn" href="${assetPrefix}index.html"${activeNav==='home' ? ' aria-current="page"' : ''}>首页导读</a>
      <a class="seg-btn" href="${assetPrefix}index.html#curriculum">课程目录</a>
      <a class="seg-btn" href="${assetPrefix}practicum.html"${activeNav==='manual' ? ' aria-current="page"' : ''}>动手写代码</a>
      <a class="seg-btn" href="${assetPrefix}chapters/18-sdl-quantum-optics-landscape.html"${activeNav === 'optics' ? ' aria-current="page"' : ''}>实验室应用</a>
      <a class="seg-btn" href="${assetPrefix}chapters/21-glossary-roadmap.html"${activeNav === 'glossary' ? ' aria-current="page"' : ''}>术语与论文</a>
    </nav>

    <div class="glass-tray header-tools">
      <button type="button" class="api-pill-btn" id="api-config-open" aria-label="配置 OpenAI-Compatible API" title="配置 OpenAI-Compatible API Key（支持 DeepSeek）"><span class="api-dot" aria-hidden="true"></span>API</button>
      <span class="tool-sep" aria-hidden="true"></span>
      <button type="button" class="icon-btn" id="search-open" aria-label="搜索教材 (Ctrl+K)" title="搜索教材 (Ctrl+K)">${ICON_SEARCH}</button>
      <span class="tool-sep" aria-hidden="true"></span>
      <div class="font-group" aria-label="字号调节">
        <button type="button" class="icon-btn font-btn" id="font-dec" aria-label="A- 缩小字号" title="缩小字号">A-</button>
        <button type="button" class="icon-btn font-btn" id="font-inc" aria-label="A+ 放大字号" title="放大字号">A+</button>
      </div>
      <span class="tool-sep font-group" aria-hidden="true"></span>
      <button type="button" class="icon-btn" id="theme-toggle" aria-label="切换深色模式" title="切换深色模式"></button>
${isHome ? '' : `      <button type="button" class="icon-btn" id="menu-toggle" aria-label="打开章节目录" aria-expanded="false" aria-controls="sidebar">${ICON_MENU}</button>`}
    </div>
  </div>
  <div class="read-progress" aria-hidden="true"><div class="read-progress-bar"></div></div>
</header>

<main id="main-content" tabindex="-1">
${bodyHtml}
</main>

<footer class="site-footer">
  <div class="footer-inner">
    <span><strong>Agent Forge</strong> · 自主智能体工程与量子光学实验 · 2026 年 12 月版</span>
    <div class="footer-links">
      <a href="${assetPrefix}index.html#curriculum">全部 22 章</a>
      <a href="${assetPrefix}chapters/17-open-source-agent-architectures.html">开源源码精读</a>
      <a href="${assetPrefix}chapters/20-closed-loop-quantum-agent.html">MZI 闭环实战</a>
      <a href="${assetPrefix}chapters/21-glossary-roadmap.html">术语与论文索引</a>
    </div>
  </div>
</footer>

<button type="button" class="glass-btn back-top" id="back-top" aria-label="返回顶部" title="返回顶部">${ICON_UP}</button>

<dialog class="glass-dialog" id="api-config-dialog" aria-labelledby="api-cfg-title">
  <div class="lightbox-bar">
    <span id="api-cfg-title">OpenAI-Compatible API 配置（支持 DeepSeek）</span>
    <button type="button" class="icon-btn" id="api-config-close" aria-label="关闭 API 配置">${ICON_CLOSE}</button>
  </div>
  <div class="api-dialog-body">
    <p class="api-status-note" id="api-server-hint">密钥保存在当前标签页。测试连接和调用模型可能计费，请先核对服务地址。</p>
    <div class="api-form-grid">
      <label class="api-field"><span>服务商预设</span>
        <select id="api-preset">
          <option value="deepseek">DeepSeek（推荐预设）</option>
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
      <button type="button" class="lab-btn-sm" id="api-test-btn">检测连通性</button>
      <button type="button" class="lab-btn-sm" id="api-clear-btn">清除会话与旧版密钥</button>
    </div>
    <div class="api-status-note" id="api-test-msg" role="status" aria-live="polite"></div>
  </div>
</dialog>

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

<script src="${assetPrefix}assets/search-index.js"></script>
<script src="${assetPrefix}assets/app.js"></script>
${bodyHtml.includes('data-workbench=') ? `<script src="${assetPrefix}assets/workbench-data.js"></script>` : ''}
<script src="${assetPrefix}assets/course.js"></script>
<script src="${assetPrefix}assets/agent-studio.js"></script>
${extraScripts}
</body>
</html>`;
}

function build() {
  // 1. Sync KaTeX static resources for 100% offline use
  const katexDist = path.join(ROOT, 'node_modules', 'katex', 'dist');
  const katexOut = path.join(ASSETS_DIR, 'katex');
  fs.mkdirSync(katexOut, { recursive: true });
  fs.copyFileSync(path.join(katexDist, 'katex.min.css'), path.join(katexOut, 'katex.min.css'));
  fs.copyFileSync(path.join(ROOT, 'node_modules', 'katex', 'LICENSE'), path.join(katexOut, 'LICENSE'));
  fs.cpSync(path.join(katexDist, 'fonts'), path.join(katexOut, 'fonts'), { recursive: true });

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
    const core = html.replace(/<details class="further"[\s\S]*?<\/details>/g, '');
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
      `<a class="practice-back" href="../practicum.html">模拟实验助手 · 编程练习</a><div class="sidebar-head"><strong>课程目录</strong><span class="sidebar-prog">0/${chapters.length}</span></div>` +
      `${groups}</aside>`;
  };

  // 4. Emit each chapter HTML page
  chapters.forEach((ch, idx) => {
    const prev = idx > 0 ? chapters[idx - 1] : null;
    const next = idx < chapters.length - 1 ? chapters[idx + 1] : null;

    const tldrHtml = (ch.tldrPainHtml || ch.tldrIdeaHtml || ch.tldrGainHtml)
      ? `<section class="tldr-card" aria-label="本章核心速览">` +
        `<div class="tldr-head">本章要解决的问题</div>` +
        `<div class="tldr-rows">` +
        (ch.tldrPainHtml ? `<div class="tldr-row"><span class="tldr-label">核心问题</span><span>${ch.tldrPainHtml}</span></div>` : '') +
        (ch.tldrIdeaHtml ? `<div class="tldr-row"><span class="tldr-label">设计思想</span><span>${ch.tldrIdeaHtml}</span></div>` : '') +
        (ch.tldrGainHtml ? `<div class="tldr-row"><span class="tldr-label">掌握目标</span><span>${ch.tldrGainHtml}</span></div>` : '') +
        `</div></section>`
      : '';

    const tocHtml = ch.toc.length
      ? `<aside class="toc" aria-label="本章小节">` +
        `<div class="toc-title">本章目录</div>` +
        `<nav class="toc-list">` +
        ch.toc.map((t) => `<a class="toc-link${t.level === 'h3' ? ' is-h3' : ''}" href="#${t.id}">${esc(t.text)}</a>`).join('') +
        `</nav></aside>`
      : `<aside class="toc"></aside>`;

    const adjHtml = `<nav class="adj-nav" aria-label="上下章导航">` +
      (prev ? `<a class="adj-link" href="${prev.id}.html"><small>← 上一章 · ${prev.number}</small><strong>${esc(prev.title)}</strong></a>` : `<a class="adj-link" href="../index.html"><small>← 返回</small><strong>教材首页</strong></a>`) +
      (next ? `<a class="adj-link is-next" href="${next.id}.html"><small>下一章 · ${next.number} →</small><strong>${esc(next.title)}</strong></a>` : `<a class="adj-link is-next" href="../index.html#curriculum"><small>已读完全书</small><strong>回到课程总览 →</strong></a>`) +
      `</nav>`;

    const badges = [
      (ch.hasLab || course.hasExplorer(idx)) ? '<span class="row-badge badge-lab">含交互模拟器</span>' : '',
      ch.hasWorkbench ? '<span class="row-badge badge-wb">含代码实验</span>' : '',
    ].filter(Boolean).join('');

    const bodyHtml = `<div class="reader-layout">` +
      renderSidebar(ch.id) +
      `<article class="article-col">` +
      `<header class="chapter-mast">` +
      `<div class="chapter-crumb"><a href="../index.html#curriculum">← 课程目录 · ${esc(ch.part)}</a><span class="chapter-num-tag">CHAPTER ${ch.number} / ${chapters.length}</span></div>` +
      `<h1>${esc(ch.title)}</h1>` +
      (ch.subtitle ? `<p class="chapter-subtitle">${esc(ch.subtitle)}</p>` : '') +
      `<p class="chapter-lead">${ch.introHtml}</p>` +
      `<div class="chapter-meta-row"><span>正文约 ${ch.minutes} 分钟（不含练习与选读）</span>${badges}</div>` +
      `</header>` +
      course.chapterStart(idx, chapters) +
      tldrHtml +
      `<div class="prose">${course.enrich(idx, ch.html)}</div>` +
      course.checkpoint(idx) +
      `<div class="finish-card">` +
      `<strong>阅读进度</strong>` +
      `<button type="button" class="glass-btn done-btn" id="mark-done-btn" data-chapter="${ch.id}" aria-pressed="false">标为已读</button>` +
      `</div>` +
      adjHtml +
      `</article>` +
      tocHtml +
      `</div>`;

    const chNo = Number(ch.number);
    const activeNav = chNo === 17 ? 'oss' : (chNo >= 18 && chNo <= 20 ? 'optics' : (chNo === 21 ? 'glossary' : ''));
    const pageHtml = pageShell({
      title: `${ch.number} ${ch.title}`,
      description: ch.introPlain,
      assetPrefix: '../',
      activeNav,
      bodyHtml,
      extraScripts: `<script src="../assets/labs.js"></script>` + (chNo===20 ? '<script src="../assets/hero-optics.js"></script>' : ''),
    });

    assertCleanHtml(pageHtml, `${ch.id}.html`);
    publishFile(path.join(CHAPTERS_DIR, `${ch.id}.html`), pageHtml, 'utf8');
  });

  // 5. Emit offline search index
  const searchData = chapters.map((ch) => ({
    id: ch.id,
    number: ch.number,
    title: ch.title,
    part: ch.part,
    intro: ch.introPlain,
    sections: ch.html.split(/(?=<(?:h[23]|details class="further") id=")/).map(block => ({
      anchor: (block.match(/^<[^>]+ id="([^"]+)"/)||[])[1] || '',
      text: stripForSearch(block)
    })),
  }));
  publishFile(
    path.join(ASSETS_DIR, 'search-index.js'),
    `window.BOOK_INDEX=${JSON.stringify(searchData)};\n`,
    'utf8'
  );

  // 6. Emit index.html
  const partFilterButtons = [`<button type="button" class="seg-btn" data-part="all" aria-pressed="true">全部<sup>${chapters.length}</sup></button>`]
    .concat(partOrder.map((part, i) => {
      const short = part.replace(/^第[一二三四五六]篇\s*·\s*/, '').split('：')[0];
      return `<button type="button" class="seg-btn" data-part="p${i + 1}" aria-pressed="false">${esc(short)}<sup>${partMap.get(part).length}</sup></button>`;
    }))
    .join('');

  const curriculumSections = partOrder.map((part, i) => {
    const items = partMap.get(part);
    const rows = items.map((ch) =>
      `<li><a class="chapter-row" data-chapter="${ch.id}" href="chapters/${ch.id}.html">` +
      `<span class="row-num">${ch.number}</span>` +
      `<div class="row-body">` +
      `<div class="row-title-line"><span class="row-title">${esc(ch.title)}</span>${ch.hasWorkbench ? '<span class="row-badge badge-wb">代码实验</span>' : ''}${ch.hasLab || course.hasExplorer(Number(ch.number)) ? '<span class="row-badge badge-lab">交互模拟器</span>' : ''}<span class="row-badge">图解</span></div>` +
      `<p class="row-intro">${ch.introHtml}</p>` +
      `</div>` +
      `<span class="row-end"><span class="done-dot" title="完成状态"></span><span>${ch.minutes} 分钟</span>${ICON_ARROW}</span>` +
      `</a></li>`
    ).join('');

    return `<section class="part-block" data-part="p${i + 1}" data-reveal>` +
      `<div class="part-header"><div class="part-header-left"><span class="part-roman">${ROMAN[i] || i + 1}</span><h3>${esc(part)}</h3></div><span class="part-meta">${items.length} 章</span></div>` +
      `<ul class="chapter-list">${rows}</ul>` +
      `</section>`;
  }).join('');

  const svgCount = fs.existsSync(path.join(ASSETS_DIR, 'diagrams'))
    ? fs.readdirSync(path.join(ASSETS_DIR, 'diagrams')).filter((f) => f.endsWith('.svg')).length
    : stats.diagrams;

  const homeBody = `
<section class="hero-section" aria-labelledby="hero-title">
  ${course.cover}
</section>

<div class="home-wrap">
  ${course.practice(chapters)}
  <div class="progress-banner" data-reveal>
    <div class="progress-info">
      <span class="progress-label">已读章节</span>
      <div class="progress-track" aria-hidden="true"><div class="progress-fill"></div></div>
      <span class="progress-count">0 / ${chapters.length} 章 (0%)</span>
    </div>
    <a class="glass-btn" href="chapters/17-open-source-agent-architectures.html">读开源 Agent 源码 →</a>
  </div>

  <section class="home-section" id="curriculum">
    <div class="curriculum-head" data-reveal>
      <div class="section-heading-left">
        <h2 style="margin:0;font-size:clamp(26px,2.4vw,36px);letter-spacing:-0.028em">完整课程目录</h2>
        <span class="italic-tag" style="font-family:var(--font-serif);font-style:italic;font-size:22px;color:var(--blue)">Curriculum</span>
      </div>
      <div class="seg-control" id="part-filters" role="group" aria-label="按篇目筛选">${partFilterButtons}</div>
    </div>
    ${curriculumSections}
  </section>

  <section class="labs-banner" data-reveal>
    <div>
      <div class="eyebrow">本地实验环境</div>
      <h3>在自己的电脑上跑一次</h3>
      <p>从<a href="https://github.com/makerY666/agent-forge">课程仓库</a>下载并解压代码，在能看到 <code>server.py</code> 的目录打开终端。先跑第一个例子，看看程序为什么要测两次。</p>
      <p>想在浏览器里运行本地代码？执行 <code>python server.py</code>，保留这个终端窗口，再打开 <a href="http://127.0.0.1:3000/">本地实验台</a>。其他命令在新终端运行。</p>
      <a class="glass-primary" href="chapters/00-engineering-launchpad.html">查看安装和排错示例 →</a>
    </div>
    <div class="labs-cmd" aria-label="在仓库根目录运行">
      <span class="c-dim"># 一个函数，两轮测试</span><br>
      <span class="c-hi">python labs/01_minimal_agent_loop.py --offline</span><br><br>
      <span class="c-dim"># 运行全部标准库示例</span><br>
      <span class="c-hi">python labs/run_all.py --offline</span>
    </div>
  </section>
</div>`;

  function renderManual(folder) {
    const manual = new MarkdownIt({html:false,linkify:false,typographer:false});
    manual.renderer.rules.fence=(tokens,idx)=>renderCodeCard(tokens[idx].info,tokens[idx].content);
    const content=fs.readFileSync(path.join(ROOT,folder,'README.md'),'utf8');
    return manual.render(content).replace(/href="(?!https?:|#)([^"]+)"/g,(_,ref)=>
      `href="${path.posix.normalize(path.posix.join(folder,ref))}"`);
  }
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
    publishFile(path.join(ROOT, 'practicum.html'), pageShell({
      title:'给现成的实验 API 写一个 Agent', description:'用 Python 从一次读数写到实验助手的自主决策',
      assetPrefix:'', activeNav:'manual',
      bodyHtml: `<article class="manual"><a href="index.html">← 教材首页</a><div class="prose">${contents}</div><a href="index.html#curriculum">回到章节目录 →</a></article>`
    }));
  }
  const loop = renderManual('practicum/loop');
  const transfer = renderManual('practicum/transfer')
    .replace(/<(\/?)h2>/g,'<$1h3>').replace('<h1>', '<h2 id="transfer">').replace('</h1>','</h2>');
  publishFile(path.join(ROOT,'loop.html'),pageShell({
    title:'亲手写一个会补查记录的 Agent',description:'把模型提议、工具执行、结果回传和任务验收写进一个循环。',
    assetPrefix:'',activeNav:'manual',
    bodyHtml: `<article class="manual"><a href="index.html">← 教材首页</a>
      <div class="prose">${loop.replace('</h1>','</h1><a href="#transfer">已经写完循环？换一道陌生任务试试 ↓</a>')}${transfer}</div>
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

  console.log(
    `Built ${chapters.length} chapters | ${stats.math} KaTeX formulas | ${stats.diagrams} diagrams | ${stats.widgets} widgets | ${stats.workbenches}/${workbenchCount} workbenches | ${stats.callouts} callouts | ${stats.exercises} exercises`
  );
}

build();
