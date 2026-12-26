'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');

// All data bundles must be finished before hashing their URLs in the pages.
// Query strings work both under a GitHub Pages subdirectory and in file: URLs.
const fingerprints = new Map();
function digest(file) {
  if (!fingerprints.has(file)) {
    const bytes=fs.readFileSync(file);
    const content=/\.(css|js|svg)$/i.test(file)?bytes.toString('utf8').replace(/\r\n/g,'\n'):bytes;
    fingerprints.set(file, createHash('sha256').update(content).digest('hex').slice(0,16));
  }
  return fingerprints.get(file);
}

function stamp(html, destination) {
  return html.replace(/\b(src|href)="((?:\.\.\/)?assets\/[\w./-]+\.(?:css|js|svg|png))"/g,
    (_, attr, url) => {
      const file = path.resolve(path.dirname(destination),url);
      return `${attr}="${url}?v=${digest(file)}"`;
    });
}

const lessons = {
  gradient:['从连线到切线','固定中心 θ=0，令 h 从 1 缩到 0.01。两端的平均得分之差除以 2h，结果从约 0.185 靠近 0.2。两个动作得分相等时整条曲线是水平的。'],
  'loop-sim':['交付之前还缺哪一步？','第一版遇到 (0, 0) 会除以零。第二版修正了这个问题，仍要重新跑五个用例，结果才能用来验收第二版。'],
  'temp-sampler':['温度怎样改变选择？','给三个候选打分 4、2、0。温度为 1 时，第一项约占 86.7%；降到 0.5 时，约占 98.2%。'],
  'tool-validator':['同一操作号能不能再用？','22.5° 的请求成功后，重发相同内容会取回上次的回执。改成 45° 却沿用旧编号，会产生冲突。'],
  'state-machine':['为什么又变成了“未验证”？','提交新版本时，上一版的测试结果随即失效。只有新版本和当前测试集相符的通过记录，才能用于交付。'],
  'context-budget':['给下一轮留多少空间？','把系统说明、工具清单、历史和新输入的词元数加起来，再加上希望保留的输出额度，和模型窗口比较。'],
  'rrf-lab':['把两个排名合起来','若某段文字在两张榜单上分别排第 1 和第 3，取常数 60，合并分数就是 1/61 + 1/63。'],
  'memory-decay':['一条经验还值得优先查阅吗？','稳定度为 8 天时，15 天后的保留度约为 0.153。若第 5 天复核并把稳定度提高到 12.4 天，保留度约为 0.446。'],
  'uct-tree':['再给哪条路线一次机会？','平均分相同的两条路线，试过 1 次的路线比试过 6 次的路线有更大的探索加分。新结果还会改变下一轮的选择。'],
  'async-scheduler':['等待时间花在哪里？','三件任务各需 1 秒派发，执行分别要 6、2、4 秒。顺序执行共 15 秒，全部派发后才一起执行需 9 秒，边派发边执行可降至 7 秒。'],
  'passk-lab':['五次里三次成功','不放回地选两次，共有十种组合。九种至少成功一次，只有三种两次都成功。'],
  'grpo-lab':['同一道题的相对优势','把奖励 1、0、1、0 减去均值，再除以标准差，结果为 1、−1、1、−1。若四次奖励都一样，相对优势全为零。'],
  'mzi-align-lab':['找到好结果后还要复测','只剩一轮扫描机会时，即使这次分数很高，也没有预算再次确认。记录应写“预算耗尽”，不能写成“锁定”。'],
  'attention-inspector':['同一前缀，会看到不同的词吗？','在“它太大了”和“它太小了”中，前文完全相同时，“它”位置看不到后面的形容词。差异最早出现在“大”和“小”那一格。'],
  'kv-cache-sim':['时间戳应该放在哪里？','每轮只在末尾追加 600 个词元，前面相同的部分有机会复用。若开头每轮都变，后面即使完全相同也失去了共同前缀。'],
  'async-loop-sim':['为什么不用把三段等待时间相加？','三个任务分别等 4、2、3 秒。顺序等待共 9 秒；若可以同时开始，忽略调度开销，4 秒就都结束了。'],
  'vector-cosine-lab':['向量夹角和相似度','两个单位向量同向时点积为 1，垂直时为 0。向量长度不同时，先各自除以模长再算点积。'],
  protocol:['同一种传输，两种协议入口','本例中，同一个 stdio 服务可通过 discover 使用现代协议，也能用 initialize 完成旧握手。'],
  permission:['能读数据，能否修改设备参数？','可信的读数可以用于获准的分析。修改设备参数需要另行授权。'],
  branch:['预算能换来多少不同路线？','总共 80 步，准备占 10 步，每次验证再花 10 步。共用前缀后能验证 7 次。若只有 4 条路线，至少 3 次是复测。'],
  vote:['三个判断能否互相纠错？','每人的正确率为 70%。三人独立时，多数正确的概率为 78.4%；若每题都同时对或同时错，则仍为 70%。'],
  clip:['上界对目标值有什么影响？','当优势为 1、概率比为 1.4 时，上界取 1.2 或 1.28，对应的裁剪目标分别为 1.2 和 1.28。'],
  tags:['怎样数一次符合？','若时间窗为 [−2, 2)，偏移 −2 ns 的点击算在里面，偏移 2 ns 的不算。两路都在同一次预告的窗内才记一次三重符合。'],
  dark:['速率和单次计数','每秒 20 次的暗计数率，乘以 0.1 秒，得到每帧的期望暗计数 2。'],
  phase:['为什么采到的最高点还不够高？','八个等间隔采样点恰好错开半格时，用极值估计只能得到真实可见度的约 92.4%。']
};

function fallback(name) {
  if(!lessons[name]) throw Error('Missing static explanation: '+name);
  const [title,note]=lessons[name];
  return `<div class="offline-fallback"><strong>${title}</strong><p>${note}</p><small class="fallback-note">静态示例</small></div>`;
}

const stages = require('./labs/workbench_meta.json').stages;
function labSource(id) {
  const stage=stages.find(entry=>entry.id===id);
  if(!stage)throw Error('Missing stage: '+id);
  return `<div class="offline-fallback"><strong>${stage.title}</strong><p>${stage.goal}</p>
    <p><a href="../labs/${stage.file}">打开 Python 源码</a>${stage.ecosystem?` · <a href="../labs_ecosystem/${stage.ecosystem.file}">查看 SDK 实现</a>`:''}</p>
    <pre tabindex="0"><code>python labs/${stage.file} --offline</code></pre>
    <small class="fallback-note">也可以在仓库根目录运行这条命令。</small></div>`;
}

// Install before external resources. Even if the main client fails, the text,
// native links, disclosure widgets and static examples remain available.
const rescue = `<script>
(function(){
 const missing=new Set();
 function report(event){
   const el=event.target;
   const url=el && (el.src || el.href) || event.filename || '';
   if(!url || !url.includes('/assets/'))return;
   const file=url.split('/').pop().split('?')[0];
   const labels={'app.js':'阅读工具','find.js':'搜索','search-index.js':'搜索索引','course.js':'随文练习','labs.js':'互动实验','agent-studio.js':'实验台','workbench-data.js':'实验源码','hero-optics.js':'相位扫描','cover.js':'封面动画','reader.js':'阅读设置','navigation.js':'导航'};
   const extras={'study.js':'自测与项目进度','station.js':'项目回放','station-data.js':'项目数据'};
   missing.add(labels[file] || extras[file] || (file.endsWith('.css')?'样式':file.endsWith('.svg')?'插图':'部分资源'));
   show();
 }
 function show(){
   const box=document.getElementById('resource-notice');
   if(!box||!missing.size)return;
   box.querySelector('span').textContent=Array.from(missing).join('、')+'未能载入。'+(location.protocol==='file:'?'请检查解压后的 assets 目录。':'可以先读正文，或重试加载。');
   box.hidden=false;
 }
 window.addEventListener('error',report,true);
 document.addEventListener('DOMContentLoaded',function(){
   show();
   const box=document.getElementById('resource-notice');
   box.querySelector('button').onclick=()=>{box.hidden=true};
 });
})();
</script>`;

module.exports={stamp,digest,fallback,labSource,rescue};
