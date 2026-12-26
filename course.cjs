'use strict';

const {fallback}=require('./publication.cjs');
const journey=require('./journey.cjs');

const decision = `  <section id="review-task" class="trace-demo" aria-labelledby="trace-title">
    <div class="case-heading">
      <span>第 17 批 · 核对记录</span>
      <button type="button" id="case-next" hidden>换一组数据 <span aria-hidden="true">↻</span></button>
    </div>
    <h2 id="trace-title">1、2、3 号记录收齐了吗？</h2>
    <div id="case-data" aria-live="polite">
      <div class="record-key"><span>收到的记录</span><strong>设备正常</strong></div>
      <ul class="records"><li><strong>1 号</strong><span>读数 60</span></li><li><strong>1 号</strong><span>读数 60</span></li><li><strong>3 号</strong><span>读数 71</span></li></ul>
    </div>
    <p id="case-rule">少了哪份，可以查一次存档。遇到报警，先暂停并交给实验员处理。</p>
    <div class="case-actions" hidden role="group" aria-label="你会让助手怎么做？">
      <button type="button" data-action="submit">提交报告</button>
      <button type="button" data-action="lookup">查存档</button>
      <button type="button" data-action="hold">暂停并复核</button>
    </div>
    <p id="trace-verdict" role="status">1 号重复，2 号缺失。应先查同批存档，核对补回的编号再提交。</p>
    <div class="case-foot">
      <button type="button" id="case-reset" hidden>重新判断</button>
      <a href="../loop.html">用 Python 写出这段判断 →</a>
    </div>
  </section>`;

exports.practice = () => `<section id="practice" aria-labelledby="projects-title">
    <div class="index-head"><h2 id="projects-title">实战项目</h2></div>
    <div class="project-list">
      <a href="practicum.html"><span>编程练习</span><strong>写出八个关键函数</strong><p>从一份缺了字段的记录开始，练习参数检查、断线恢复和工具选择。</p><i aria-hidden="true">↗</i></a>
      <a href="loop.html"><span>工具循环</span><strong>让助手自己补查记录</strong><p>把模型和工具接成循环，从每条回执判断该继续查、提交，还是暂停。</p><i aria-hidden="true">↗</i></a>
      <a href="station.html"><span>贯穿工程</span><strong>双站实验助手</strong><p>从一行计数到两个异步工位，经历中断和恢复，交出可独立复核的报告。</p><i aria-hidden="true">↗</i></a>
      <a href="loop.html#transfer"><span>独立挑战</span><strong>给同学找一间自习室</strong><p>只能查两次，你会先看导航，还是直接查登记册？从空白文件写出自己的策略。</p><i aria-hidden="true">↗</i></a>
    </div>
  </section>`;

exports.exportDemo = `<section id="export-demo" class="export-demo" aria-label="检查导出的 CSV">
  <h3>任务：导出 A 批的两条记录</h3>
  <p class="offline-fallback">界面提示导出成功，文件第一列却写着 B。应重新选中 A 批，再检查导出文件的内容。</p>\n  <div class="export-row" hidden>
    <label>选中的批次<select id="csv-batch"><option>B</option><option>A</option></select></label>
    <label>返回的数据<select id="csv-source"><option value="normal">当前批次</option><option value="old">上次缓存</option><option value="partial">只写完第一行</option></select></label>
    <button type="button" id="csv-export">导出 CSV</button>
  </div>
  <p id="csv-message" role="status"></p>
  <button type="button" id="csv-check" disabled hidden>打开文件并核对</button>
  <div id="csv-view" hidden>
    <pre aria-label="文件内容"><code id="csv-data"></code></pre>
    <p id="csv-result" role="status"></p>
  </div>
</section>`;

exports.phaseDemo = `  <div class="signal" id="hero-canvas-stage">
    <div class="signal-top"><span>双端口干涉</span><span>理想模型 · 归一化强度</span></div>
    <div class="signal-legend"><span>端口 1 <b id="beam1">0.81</b></span><span>端口 2 <b id="beam2">0.19</b></span></div>
    <svg viewBox="0 0 480 212" aria-label="两条互补的干涉曲线，端口 1 越亮，端口 2 越暗。两路之和始终为 1。" role="img">
      <g class="signal-grid"><path d="M28 14H452M28 96H452M28 178H452M28 14V178M134 14V178M240 14V178M346 14V178M452 14V178"/></g>
      <g class="signal-ticks"><text x="28" y="203">0°</text><text x="134" y="203">90°</text><text x="240" y="203">180°</text><text x="346" y="203">270°</text><text x="452" y="203">360°</text></g>
      ${[1,-1].map((sign,i)=>`<path id="wave${i+1}" d="${Array.from({length:91},(_,j)=>(j?'L':'M')+(28+424*j/90).toFixed(2)+' '+(96-sign*65.6*Math.cos(j*Math.PI/45)).toFixed(2)).join(' ')}"/>`).join('')}<path id="cursor" d="M0 8V182" transform="translate(75.11 0)"/>
      <circle id="spot1" cx="75.11" cy="45.75" r="6"/><circle id="spot2" cx="75.11" cy="146.25" r="6"/>
    </svg>
    <div class="signal-controls" hidden>
      <button type="button" id="hero-motion-toggle" aria-label="暂停扫描" aria-pressed="false">暂停</button>
      <label for="phase">相位差</label><input type="range" min="0" max="360" value="40" id="phase"><output for="phase" id="degrees">40°</output>
    </div>
    <div class="signal-hint" hidden><button type="button" id="balance">试试 90°</button><span id="observation">拖动标尺，看两路强度怎样交换。</span></div>
  </div>
<section id="phase-comparison" class="phase-comparison" aria-labelledby="practice-label">
  <div class="practice-intro">
    <h2 id="practice-label">两路都读到 60，能说明光路没对准吗？</h2>
    <p>设想有两台外表完全相同的干涉仪。你可以把相位调节器想成一个控制两束光怎样叠加的旋钮。现在旋钮都指着 90°，两台仪器给出一模一样的读数。</p>
    <p>试着把旋钮转到 0°，再转到 180°。哪一台的两个端口会轮流变亮？</p>
    <div class="probe-controls" hidden role="group" aria-label="选择相位差">
      ${[90,0,180].map(a=>`<button type="button" data-angle="${a}" aria-pressed="${a===90}">${a}°</button>`).join('')}
    </div>
  </div>
  <div class="probe-record">
    <div class="probe-head"><strong>模拟计数</strong><span>端口 1</span><span>端口 2</span></div>
    ${['甲','乙'].map((label,i)=>`<div class="probe-row" data-sample="${i}"><strong>干涉仪${label}</strong><span>60</span><span>60</span></div>`).join('')}
    <p id="probe-note" role="status">两台仪器都读到 60 和 60。单看这一帧，两种情况无法区分。</p>
  </div>
</section>`;

exports.checkpoint = require('./checks.cjs');

// Use the actual chapter content to build shortcuts. A chapter may have several entry points.
exports.chapterStart = (i, chapters) => {
  const ch=chapters[i];
  const actions=[];
  const stage=ch.html.match(/data-workbench="(stage-\d+)"/);
  if(ch.hasLab) actions.push(`<a href="#${i===20?'bench':'demo'}">交互演示 ↓</a>`);
  else if(panels[i]) actions.push(i>=18?'<a href="#demo">选读实验 ↓</a>':'<a href="#demo">交互演示 ↓</a>');
  if(stage) actions.push(`<a href="#${stage[1]}">${i===0?'通信实验 02':'实验 '+stage[1].slice(-2)} ↓</a>`);
  if(i===16) actions.unshift('<a href="#gradient">图解导数 ↓</a>');
  if(i===17) actions.push('<a href="#export-demo">练习导出与核验 ↓</a>');
  if(i===21) actions.push(...ch.toc.filter(t=>t.level==='h2').slice(1,3).map((t,k)=>`<a href="#${t.id}">${k?'查论文':'查术语'} ↓</a>`));
  actions.push(journey.jump(i),'<a href="#check">章末自测 ↓</a>');
  return `<nav class="chapter-project" aria-label="本章快捷入口">${actions.join('')}</nav>`;
};
const cues = {
  '00a':'沿着请求和响应各走一遍。历史保存在谁手里，决定了下一轮要传整段消息还是一个引用。',
  '00b':'把汉字的三个字节分两批交给同一个解码器。第一批没有完整字符时，先等下一批。右图横向比较各请求重试的时刻。',
  '01':'顺着回箭头找第二次决策多看到了什么。失败的观测也有用，它能排除一条错误路径。',
  '01b':'先看分支和汇合点，再看谁选下一步。固定流程可以调用模型，关键在于路径何时确定。',
  '02':'先固定一组打分，只改温度。留意第一名与第二名的差距，再比较哪种设置保留了更多选择。',
  '02a':'先划掉语法不允许的候选，再把剩余概率归一化。能写成数值的参数，仍可能超过仪器上限。',
  '03a':'从同一行依次看点积、屏蔽和归一化。被遮住的位置在归一化后权重为零。每行的可见权重之和应为 1。',
  '03b':'沿训练阶段找每一步的反馈来源。模仿示范、比较两个答案和让程序验算，分别提供了什么信息？',
  '04':'重试到达时沿检查顺序走一遍。只有确认是同一操作，才能返回已有结果并跳过再次扣费。',
  '04b':'把自己当成只能看到工具回复的调用者。哪个错误提示足够你修正单位、范围并重新提交？',
  '05':'从宿主出发，分清调用一个具体工具和委托一项任务。接口、传输与任务进度分属不同层次。',
  '05b':'先认版本，再看请求方向。对照两次调用，找到可以补参数重试的业务错误，以及必须先解决的协议错误。',
  '06':'盯住版本号。只要提交了新版本，旧测试就不能决定是否交付。沿着失败路径找下一次测试。',
  '07':'分别跟踪外部文字与真正能产生副作用的请求。只有经过权限检查的请求才可以到达执行端。',
  '07b':'找出能看原文的角色与能调用工具的角色。一个数值字段即使类型正确，也需要来源与范围检查。',
  '07c':'从文件、网络和资源限制三个方向读。运行在单独的进程中，不代表自动失去对宿主文件的访问。',
  '08':'把相邻两次请求叠起来，找出第一处发生变化的词元。再看委派任务结束后哪些信息回到主会话。',
  '08b':'同一条横轴上追踪上下文占用。每次回落都意味着一次整理，缓存实际命中量还需读取服务端统计。',
  '09':'用同一个文档编号追踪字面和语义两路排名。没有进入候选集合的片段，后续精排也找不到。',
  '09b':'比较查询和文档第一次相遇的位置。文档侧能否事先计算，决定了每次查询还剩多少工作。',
  '10':'区分什么时候该想起一条记忆和什么时候可以相信它。高频访问不能代替新的验证。',
  '10b':'假定第一条原始记录失效。沿依赖边找到全部后代，比较仍有独立佐证和已无证据的两种情况。',
  '11':'跟着一笔奖励从叶子回到根节点。下一次选点时，平均分和访问次数都已经变化。',
  '12':'共同前缀只执行一次，之后每条分支仍然要花预算。把完整试验次数和不同路线数分别记下来。',
  '13':'如果拿到第一份就能开始分析，你要等多久？如果必须等全部报告到齐，又要等多久？',
  '14':'留意验证者获得了哪些信息。即便看不到实现，两个角色仍可能共享同一份有误的手册。',
  '15':'固定单次成功率再增加次数。至少成功一次会变得更容易，连续全部成功却变得更难。',
  '15b':'看区间是否横跨零，再看右侧矩阵中的误放行和误拒绝。这两种错误的代价可能相差很大。',
  '16':'找出模型自己生成的词元。环境返回的观测参与下一次决策，但不应被当作模型动作去奖励。',
  '16b':'分别沿正负优势曲线走到裁剪边界。观察哪一侧斜率变为零，哪一侧仍会纠正方向错误的更新。',
  '17':'选两个项目，对照同一件事。谁决定下一步，谁保管状态，谁能真正执行工具？',
  '17b':'先后跟踪暂停与恢复。恢复时重新执行节点开头，外部动作是否有可能做两次？',
  '18':'假如只收到 6 条记录，原计划要用 10 条，下一步该查上传日志，还是直接分析？',
  '19':'区分软件拒绝、设备收到停止请求和独立确认安全状态。三个事件各自需要可检查的证据。',
  '19b':'先读横轴和单位，再比较曲线。随机起伏、缓慢偏移、反向空程与削顶需要不同的处理。',
  '20':'从分束点沿两臂走到合束点。相位改变时两个端口此消彼长。比较同一端口在不同相位的极值，才能求可见度。',
  '20b':'把候选点竖直投影到下面的采集曲线。下一点可能位于尚不确定的区域，不一定是当前均值最高的点。',
  '21':'先看工具实际返回了什么，再沿对应的分支读下去。尤其留意缺了一条记录和设备发出报警时，助手为什么不能采取同一种做法。'
};
exports.figureNote = id => {
  if (!cues[id]) throw Error('Missing diagram explanation '+id);
  return `<p class="figure-note"><strong>读图</strong>${cues[id]}</p>`;
};

const panels = {5:['05b','protocol'],7:['07b','permission'],12:['12','branch'],14:['14','vote'],16:['16b','clip'],18:['18','tags'],19:['19b','dark'],20:['20','phase']};
exports.hasExplorer = i => Boolean(panels[i]);
exports.enrich = (i,html) => {
  if(i===21) {
    const split=html.lastIndexOf('<figure ',html.indexOf('21-agent-review.svg'));
    if(split<0)throw Error('Chapter 21 decision exercise requires introductory figure');
    html=html.slice(0,split)+decision+html.slice(split);
  }
  if (i===20) html=html.replace('data-widget="mzi-align-lab"', 'id="bench" data-widget="mzi-align-lab"');
  else html=html.replace('class="lab-card" data-widget=', 'id="demo" class="lab-card" data-widget=');
  // Keep the established first-demo link and give each later activity its own destination.
  html=html.replace(/<div class="lab-card" data-widget="([\w-]+)"/g,
    (_,name)=>
      `<div id="demo-${name}" class="lab-card" data-widget="${name}"`);
  const panel=panels[i];
  if (!panel) return html;
  const pos=html.indexOf('/diagrams/'+panel[0]+'-');
  if (pos===-1) throw Error('Missing diagram for panel '+panel[0]);
  const end=html.indexOf('</figure>',pos)+9;
  return html.slice(0,end)+`<section id="${html.includes('data-widget=')?panel[1]==='phase'?'phase-sampling':'demo-'+panel[1]:'demo'}" class="explorer" data-explore="${panel[1]}">${fallback(panel[1])}</section>`+html.slice(end);
};
