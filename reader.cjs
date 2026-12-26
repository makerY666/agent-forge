'use strict';

// The same native disclosure works on a local copy with scripting disabled.
function sectionIndex(links, label) {
  if (!links) return '';
  return `<details class="toc"><summary class="toc-title">${label}<span class="toc-current"></span></summary>` +
    `<nav class="toc-list" aria-label="${label}">${links}</nav></details>`;
}

exports.toc = html => sectionIndex(html.match(/<nav\b[^>]*>([\s\S]*?)<\/nav>/)?.[1], '本章目录');

// Keep the short, meaningful parts of a Chinese title together. Chunks wrap
// independently when a large reading font or a narrow column needs another line.
const chunks = [
  '从第一条读数|到模型接口|与异步通信',
  '一个 Agent |怎样根据反馈|做决定？',
  '大模型引擎（上）：|从“文字接龙”|到推理|与工具调用',
  '大模型引擎（下）：|从一支荧光笔|看懂 Transformer |与 KV Cache',
  '工具调用与 ACI，|怎样让请求|只生效一次？',
  'MCP、A2A |与 Agent Skills：|让不同程序|和智能体|协作起来',
  '显式状态机|与 Harness：|怎样让智能体|跑了几十轮|还能接着做？',
  '智能体的安全防线：|提示词、权限|与沙箱隔离',
  '上下文工程，|怎样压缩历史|又保住证据？',
  '混合 RAG |与 Agentic RAG：|给智能体一本|查得到出处的|开卷手册',
  '长程记忆：|智能体怎样|记住经验，|又怎样改正|记错的事？',
  '推理与规划：|从 ReAct |到 Reflexion，|再到树搜索 LATS',
  '长程自主探索：|该从哪里分叉，|怎样发现自己|在原地打转？',
  '异步并发调度：|多工位并行、|快慢双回路|与乱序防护',
  '多智能体协作：|什么时候|值得分工，|三个人投票|就一定更准吗？',
  '怎样给智能体|出一张好试卷？|从成功率|到实验记录',
  '智能体强化学习|与后训练：|从一道二选一的题，|推到 PPO 和 GRPO',
  '跟踪六个|开源 Agent 的|工具调用与交付',
  '接入实验团队|的工具：|从一句需求|到一份可靠的|接口约定',
  '智能体的执行边界：|授权、断线恢复|与报警后的停止',
  '自主实验智能体实战：|何时复核、|何时调整、|何时停止',
  '怎样验收|一个完整的|实验智能体？'
].map(x=>x.split('|'));
exports.title = text => {
  const words=chunks.find(parts=>parts.join('')===text);
  if (!words) return text;
  return words.map(word=>`<span class="title-unit">${word.trimEnd()}</span>`+(word.endsWith(' ')?' ':'')).join('<wbr>');
};

exports.tables = contents => contents.replace(/<table>([\s\S]*?)<\/table>/g, (_, inner) => {
  const header = inner.split('</thead>')[0];
  const labels=Array.from(header.matchAll(/<th\b[^>]*>([\s\S]*?)<\/th>/g),m=>
    m[1].replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g,'').replace(/<[^>]+>/g, '').trim());
  const numeric=/^(标签|轮次|当前轮次|时刻|父节点访问次数|报告人数|甲乙丙|训练步数|候选位置|设置相位|条件|H 的时刻|人类专家|第几次请求|记录$|k 值|动作$|店员如何安排|派发方式|怎么计算|刚读到的文档)/.test(labels[0]) ||
    labels.some(s=>s.includes('MRR')||s.includes('T = 0.5'));
  const classes=[numeric?'matrix':'reading-list',labels.length>=5?'table-dense':labels.length===4?'table-wide':''].join(' ').trim();
  const rows=inner.replace(/<th(?=[ >])/g,'<th scope="col"').replace(/<tr>([\s\S]*?)<\/tr>/g,(_,row)=>{
    let col=0;
    return '<tr>'+row.replace(/<td([^>]*)>([\s\S]*?)<\/td>/g,(_,attr,body)=>{
      const label=labels[col++] || '';
      const key=!numeric && col>1 && body?`<span class="cell-key" aria-hidden="true">${label}</span>`:'';
      return `<td${attr}>${key}${body}</td>`;
    })+'</tr>';
  });
  return `<div class="table-wrap" tabindex="0"><table class="${classes}">${rows}</table></div>`;
});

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
  body = exports.tables(body);
  // Link each problem directly to the implementation in the existing comparison table.
  body = body.replace(/<td>(\d{2}) ([^<>]+)<\/td>/g, (all, n, task) => {
    const id = 'task-' + Number(n);
    return used.has(id) ? `<td><a href="#${id}">${n} ${task}</a></td>` : all;
  });
  body = body.replace(/(<nav class="practice-index"[\s\S]*?<\/nav>)/, '<details class="task-index"><summary>按任务编号查找练习</summary>$1</details>');
  return sectionIndex(links.join(''), '项目目录') + `<div class="prose">${body}</div>`;
};
