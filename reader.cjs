'use strict';

// The same native disclosure works on a local copy with scripting disabled.
function sectionIndex(links, label) {
  if (!links) return '';
  return `<details class="toc"><summary class="toc-title">${label}<span class="toc-current"></span></summary>` +
    `<nav class="toc-list" aria-label="${label}">${links}</nav></details>`;
}

exports.toc = html => sectionIndex(html.match(/<nav\b[^>]*>([\s\S]*?)<\/nav>/)?.[1], '本章目录');

// Prefer phrase breaks over splitting a name such as “自主智能体”.
// Heading markup is already escaped. Keep the original text for copy and search.
const phraseEnd = /[：，、？]|从聊天机器人|读懂智能体里的|从“文字接龙”|一支荧光笔|给智能体装上|让不同程序|智能体协作|怎样让智能体|跑了几十轮|把每一枚|都花在|给智能体一本|查得到出处的|又怎样改正|树搜索|怎样发现|三个人投票|怎样给智能体|从成功率|强化学习|工具调用|开源 |再看 GUI 智能体|从一句需求|可靠的|断线恢复|怎样判断 Agent|亲手写一个|会补查记录的|工具检查|模型接口|快慢双回路|术语速查/g;
exports.title = text => text.replace(phraseEnd, '$&<wbr>').replace(/<wbr>$/, '');

exports.manual = contents => {
  const links = [];
  const used = new Set();
  let body = contents.replace(/<(h[23])(?: id="([^"]+)")?>(.*?)<\/\1>/g, (_, tag, anchor, heading) => {
    const title = heading.replace(/<[^>]+>/g, '');
    const base = anchor || title.toLowerCase().replace(/[^\u4e00-\u9fffa-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'section';
    let id = base;
    for (let i = 2; used.has(id); ++i) id = base + '-' + i;
    used.add(id);
    links.push(`<a class="toc-link${tag === 'h3' ? ' is-h3' : ''}" href="#${id}">${title}</a>`);
    return `<${tag} id="${id}">${heading}<a class="heading-anchor" href="#${id}" aria-label="本节链接">#</a></${tag}>`;
  });
  body = body.replace(/<h1>([^<]+)<\/h1>/, (_, title) => `<h1>${exports.title(title)}</h1>`);
  body = body.replace(/<table>([\s\S]*?)<\/table>/g, (_, inner) => {
    const columns = (inner.match(/<th\b/g) || []).length;
    const density = columns > 4 ? ' class="table-dense"' : columns === 4 ? ' class="table-wide"' : '';
    return `<div class="table-wrap" tabindex="0"><table${density}>${inner}</table></div>`;
  });
  // Link each problem directly to the implementation in the existing comparison table.
  body = body.replace(/<td>(\d{2}) ([^<>]+)<\/td>/g, (all, n, task) => {
    const id = 'task-' + Number(n);
    return used.has(id) ? `<td><a href="#${id}">${n} ${task}</a></td>` : all;
  });
  body = body.replace(/(<nav class="practice-index"[\s\S]*?<\/nav>)/, '<details class="task-index"><summary>按任务编号查找练习</summary>$1</details>');
  return sectionIndex(links.join(''), '项目目录') + `<div class="prose">${body}</div>`;
};
