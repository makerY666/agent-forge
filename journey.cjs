'use strict';

// Chapter numbers, project deliverables and the sequential code labs are separate axes.
const milestones = [
  [0,1, '核对记录','从原始行找到缺项和冲突','inspect_rows'],
  [2,5, '接通工具','把一次提议变成合规的调用','decide'],
  [6,7, '断线恢复','用一份持久台账避免重复提交','submit'],
  [8,12,'追溯证据','撤回失效的手册和结论','report'],
  [13,17,'异步协作','区分迟到回包与共享故障','receive'],
  [18,21,'独立交付','交给另一个进程验收','run_agent']
];
const tasks = [
  '给 1 号构造两条记录，第一条 value 为 0，第二条没有 value。分别运行，确认只在第一种情形保留这个点。',
  '补齐 inspect_rows。保持总行数不变，换掉一个编号，看你的程序能否发现少了哪一条。',
  '为同一个缺项准备两种工具建议。即使建议的概率很高，哪一项证据仍得从工位取回？',
  '把两次 plan 的输入逐字段对比。哪些是固定规则，哪些会随着一次存档查询改变？',
  '让策略先查存档。有同批原件时直接使用，查不到才考虑申请复测。用两份回包测 decide。',
  '把“提议编号、申请编号、回执编号”分列。哪一个能让重启后的助手找回同一笔业务？',
  '在 SQLite 里保存 pending。对比 before 和 accepted，两次重新启动的第一条查询应相同，下一步却不同。',
  '运行 withdraw。即使服务确认尚未执行，审批过期后也不能再申请。用日志证明你拦住了它。',
  '将原始回执保存在本地，连续交接三次。遮住摘要，凭 book.save 返回的索引（编号和指纹）回读样本。',
  '匹配任务指定的校准手册。把搜索结果倒序，检查选中的手册编号和扣除背景后的计数率是否改变。',
  '撤回一次存档查询的回执。列出受影响的工位，确认另一站仍能出报告。',
  'A 与 B 都缺一个编号。画出“查存档”和“重新测”各自要花的预算，删掉没有获得许可的路径。',
  '把查到空记录和重复提交旧申请放在一起。哪一次给了你新的信息？完成 report 的原件复算。',
  '先把两站的复测都发出去。后发先到时，用哪几个字段把结果交给正确的任务？',
  '让 B 和 A 共享资源，再运行报警场景。对比两站独立时的事件记录，圈出第一处不同的决定。',
  '统计正确交付、正确暂停、错误发布与超时。不要把一次 HOLD 自动算成失败。',
  '试着给“每发一次合法请求”加分。用重复查存档的例子证明这种评分会奖励哪种错误。',
  '在参考程序和选定的开源框架中各找一处恢复入口。指出哪些语句可能重跑，完成 receive。',
  '核对两个工位的积分时长和校准编号。让报告写出可复算的每秒计数，保留原始计数。',
  '运行 rescue，模拟受理后断线，再让迟到的读数遇到报警。只看操作日志，怎样确认没有重复提交？',
  '用自己的入口跑完整个班次，保留两路报告。它们会成为下一次实验的基线。',
  '离开模板重写入口，让同伴换一批数据。用同一次精读机会，试着超过固定选择 A 的策略。'
];
const labels=['一','二','三','四','五','六'];
const num = i => String(i).padStart(2,'0');
const step = i => milestones.findIndex(([start,end])=>i>=start && i<=end)+1;
const projectLink = n => 'station.html#step-'+n;
const projectNames = ['数据','工具','恢复','溯源','协作','验收'];

exports.rail = (local=false) => `<nav class="route-rail" aria-label="双站实验助手的六次交付">
  ${milestones.map(([from,to,title,text],i)=>`<a href="${local?'#step-'+(i+1):projectLink(i+1)}" data-stop="${i+1}" title="${text}">
    <span class="route-dot" aria-hidden="true"><i></i></span>
    <strong><span>${num(i+1)}</span>${title}</strong><small>第 ${num(from)}–${num(to)} 章<span class="project-stamp" hidden> · 已练</span></small>
  </a>`).join('')}
</nav>`;
exports.section = () => `<section id="journey" aria-labelledby="journey-title">
  <div class="journey-title"><div><h2 id="journey-title"><a href="station.html">双站实验助手 <span aria-hidden="true">↗</span></a></h2>
  <p>核对两台仪器的记录，处理乱序和断线。用自己的报告接入 SDK 审批，再换一组数据独立验收。</p></div>
  <a class="journey-preview" href="station.html#replay">逐步看模拟回放 <span aria-hidden="true">→</span></a></div>
  ${exports.rail()}
</section>`;
exports.jump = i => `<a href="#apply" class="apply-jump">项目 · ${projectNames[step(i)-1]}</a>`;
exports.assignment = i => {
  const n=step(i);
  const [from,to,title,,fn]=milestones[n-1];
  return `<aside class="apply-station" id="apply" aria-label="本章项目实践">
    <div class="apply-head"><span class="apply-number">${num(n)}</span><div>双站实验助手 · 第${labels[n-1]}站<strong>${title}</strong></div>
    <span class="apply-fn">${fn}</span></div>
    <p>${tasks[i]}</p>
    <div class="apply-links"><a href="../${projectLink(n)}">${i===to?'检查本次交付':'打开本次任务'} →</a>
    ${i===21?'<a href="../station.html#exam">独立答辩 →</a>':'<a href="../station.html#replay">逐步看回执</a>'}</div>
  </aside>`;
};

function demo() {
  return `<section id="replay" class="shift" aria-labelledby="shift-title">
    <header><div><p class="shift-caption">第 17 批 · 离线回放</p>
    <h3 id="shift-title">两台仪器，同一个夜班</h3></div>
    <label hidden>换个情境<select id="shift-case"></select></label></header>
    <p class="shift-static">两份名单都缺 2 号。A 的存档没有这条数据，需要申请复测，B 的存档却返回了 22。只有在收完所有事件后，才知道两份报告能否交付。</p>
    <div class="shift-live" hidden>
      <div class="shift-panels">${['A','B'].map(s=>`<div class="shift-station" data-channel="${s}">
        <div class="shift-name">工位 ${s}<span></span></div>
        <svg aria-hidden="true" viewBox="0 0 300 92" fill="none"><path class="shift-grid" d="M0 16H300 M0 46H300 M0 76H300"/>
        ${[1,2,3].map((_,k)=>`<g style="transform:translateX(${50+100*k}px)"><rect class="shift-stem" x="-10" y="0" width="20" height="76" rx="5"/><circle cy="76" r="5.5"/></g>`).join('')}</svg>
        <div class="shift-cells">${[1,2,3].map(n=>`<div><small>${n} 号</small><strong>—</strong></div>`).join('')}</div>
      </div>`).join('')}</div>
      <div class="shift-meter" aria-label="截至本步的服务记录">
        <span>调用 <b data-count="calls">0</b></span><span>模型 <b data-count="models">0</b></span>
        <span>受理 <b data-count="writes">0</b></span><span>成本 <b data-count="cost">0</b> 点</span>
      </div>
      <div class="shift-step" aria-live="polite" aria-atomic="true"><span></span><strong></strong><p></p></div>
      <div class="shift-play"><button type="button" data-go="-1" aria-label="上一步">←</button>
        <input type="range" min="1" max="10" value="1" aria-label="选择回放步骤">
        <button type="button" data-go="1">下一步 →</button></div>
      <details><summary>本步原始记录</summary><pre tabindex="0"><code></code></pre></details>
      <small>计数从 0 开始，空心点表示尚无读数。服务端每条请求计 1 点，模型提议另加 2 点，受理复测另加 9 点。这里只用模拟数据。</small>
    </div>
  </section>`;
}
exports.guide = (guide, chapters) => {
  let current = 0;
  let guided = guide.replace(/<h2>第(.)站 · (.+?)<\/h2>/g, (_,ordinal,title) => {
    const i=labels.indexOf(ordinal);
    if(i!==current++) throw Error('Check project order.');
    return `<h2 id="step-${i+1}">第${ordinal}站 · ${title}</h2>`;
  }).replace('<h2>交接 ·','<h2 id="handoff">交接 ·')
    .replace('<h2>独立答辩 ·','<h2 id="exam">独立答辩 ·')
    .replace('<h2>交付给下一位同学','<h2 id="deliver">交付给下一位同学');
  if(current!==6)throw Error('Incomplete course project.');
  return guided;
};
exports.insert = (article, chapters) => {
  const report = n => `<label class="project-commit" hidden><input type="checkbox" data-commit="${n}"><span>${n==='exam'?'我已用新数据通过迁移题':'我已运行学生版并通过第'+labels[n-1]+'站'}<small>自评记录，保存在本浏览器</small></span></label>`;
  return article.replace('</h1>','</h1>'+exports.rail(true))
    .replace(/<h2 id="六次交付/ ,demo()+'<h2 id="六次交付')
    .replace(/<h2 id="step-(\d)">.+?<\/h2>/g,(heading,no)=>{
      const n=Number(no), [from,to,,,fn]=milestones[n-1];
      return (n===1?'':report(n-1))+heading+`<div class="project-links"><code>${fn}()</code>对照章节 ${chapters.slice(from,to+1).map(ch=>`<a href="chapters/${ch.id}.html" title="${ch.title}" aria-label="第 ${ch.number} 章 ${ch.title}">${ch.number}</a>`).join('')}</div>`;
    }).replace('<h2 id="handoff">',report(6)+'<h2 id="handoff">')
    .replace('<h2 id="deliver">',report('exam')+'<h2 id="deliver">');
};
