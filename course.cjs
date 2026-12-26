'use strict';

const {fallback}=require('./publication.cjs');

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
      <a href="loop.html"><span>完整项目</span><strong>让助手自己补查记录</strong><p>把模型和工具接成循环，从每条回执判断该继续查、提交，还是暂停。</p><i aria-hidden="true">↗</i></a>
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

const questions = [
  {
    "question": "改完提示词后，你打开了上次保存的运行记录。能用它判断新提示词有没有效果吗？",
    "correct": "不能，要用新提示词再跑一次",
    "distractor": "能，输入框里的文字已经改了",
    "why": "旧记录只告诉你上次发生了什么。用同一批任务重新运行，确认请求带上了新提示词，再比较结果。"
  },
  {
    "question": "测试刚通过，助手又改了一行代码。可以交付吗？",
    "correct": "先重新测试",
    "distractor": "沿用上次通过的收据",
    "why": "收据对应被测版本。即使只是改一行，旧结果也没有覆盖新版本。"
  },
  {
    "question": "把温度调得很低，能否据此给模型增加写权限？",
    "correct": "不能，授权与采样概率无关",
    "distractor": "可以，低概率动作不会发生",
    "why": "低温只会偏向高分选项，最高分的选项也可能错误。执行器仍要独立检查。"
  },
  {
    "question": "只把句末的“重”换成“小”。在同一个因果模型里，前面相同的词元会怎样？",
    "correct": "相同位置的注意力分布应保持一致",
    "distractor": "会读到句末新词并改变分布",
    "why": "分词和位置都相同时，前面的词元看不到后文。两句话的注意力分布最早在“重”和“小”所在的位置才可能不同。"
  },
  {
    "question": "重试时沿用同一操作号，却把目标从 22.5° 改成了 45°。该怎么办？",
    "correct": "拒绝冲突，核对目标后再发起新操作",
    "distractor": "返回上一次的成功记录",
    "why": "原来的收据只证明 22.5° 的请求已处理。参数改变后，既不应冒充成功，也不能静默重复动作。"
  },
  {
    "question": "两个本地客户端都使用标准输入输出。它们能用不同版本的 MCP 和同一个服务通信吗？",
    "correct": "可以，前提是服务支持这两个版本",
    "distractor": "不可以，传输方式决定版本",
    "why": "同一根管道可以传递不同格式的消息。第 05 章的服务既支持新版发现，也支持旧版握手。"
  },
  {
    "question": "设备可能已动作，进程却在保存结果前退出。恢复后先做什么？",
    "correct": "按操作编号核对执行记录和设备状态",
    "distractor": "再做一遍，确保完成",
    "why": "检查点只能描述已保存的事实。查不到结果时保留未知状态，避免重复副作用。"
  },
  {
    "question": "负责读报告的模型没找到错误率。应当返回什么？",
    "correct": "标明报告中缺少这个值",
    "distractor": "填入 0 再交给规划器",
    "why": "错误率为 0 表示统计过且没有发现错误。缺少这个值时，得先查询原始记录。"
  },
  {
    "question": "第三次压缩后摘要丢了单位，最可靠的补救是哪种？",
    "correct": "按指针取回原始记录",
    "distractor": "让模型根据数值猜",
    "why": "只有能复查来源和版本，摘要才可以作为索引。找不到原始记录时应标记未知。"
  },
  {
    "question": "引用编号确实在召回结果中，就能说明结论正确吗？",
    "correct": "还要核对原文、版本和单位",
    "distractor": "编号匹配已经足够",
    "why": "编号只证明检索命中。读到旧版手册，仍可能得到与当前设备不符的答案。"
  },
  {
    "question": "支持一项结论的两份记录中，有一份刚被作废。还能按原结论自动操作吗？",
    "correct": "暂停引用，用剩余证据复核",
    "distractor": "仍有证据，直接使用",
    "why": "作废的记录可能影响了计算结果。先用剩下的记录重算，再决定哪些操作能恢复。"
  },
  {
    "question": "两个分支均分相同，探索系数为正且父节点访问数大于 1。优先试哪条？",
    "correct": "访问较少的分支",
    "distractor": "访问较多的分支",
    "why": "UCT 的探索项随子节点访问数增加而减小。这里两个分支都已访问过。"
  },
  {
    "question": "4 条候选路线，预算可执行 7 次。最多覆盖多少条不同路线？",
    "correct": "4 条",
    "distractor": "7 条",
    "why": "多余的次数可用来复测。重复次数可以增加，候选集合没有变大。"
  },
  {
    "question": "故障消息进入优先队列，正在运行的设备动作已经停止了吗？",
    "correct": "仍需发出停止请求并核对设备状态",
    "distractor": "最高优先级会立即终止动作",
    "why": "优先队列决定接下来先取哪一项。请求取消与设备确认停止是两个事件。"
  },
  {
    "question": "三个助手查了同一份有误的校准表，给出的答案完全一致。能排除系统误差吗？",
    "correct": "不能，先检查共享证据",
    "distractor": "能，三票比一票稳",
    "why": "三个助手可能把同一个错误重复了三遍。换一份独立来源的记录再检查，才能发现这种问题。"
  },
  {
    "question": "五次有三次成功，不放回地抽两次，两次都成功的比例是多少？",
    "correct": "3 / 10",
    "distractor": "9 / 10",
    "why": "五次试验能组成十对，其中三对全成功。若只要求至少成功一次，再加上六对一成一败，就有九对。"
  },
  {
    "question": "同组奖励相同，能断言整套训练目标的梯度一定为零吗？",
    "correct": "不可以，还要看其他损失项",
    "distractor": "可以，所有梯度都来自相对奖励",
    "why": "相同奖励使组内相对优势归零。若还优化 KL 惩罚等项，目标仍可能变化。"
  },
  {
    "question": "恢复含 interrupt 的节点时，中断前的语句是否可能再次执行？",
    "correct": "可能，应把外部动作放在审批之后并去重",
    "distractor": "不可能，恢复必从中断下一行开始",
    "why": "恢复会重入节点。把读取与动作分开，避免审批前就产生副作用。"
  },
  {
    "question": "数据服务返回 success，却只取回约定的 10 条记录中的 6 条。能直接出具完整报告吗？",
    "correct": "先按批次和编号核查缺失的 4 条",
    "distractor": "能，服务已经返回成功",
    "why": "查询成功只说明服务回应了请求。还要按双方约定核对工位、批次和数据是否齐全。"
  },
  {
    "question": "助手刚提交复测申请，连接就断了。重新连上以后该怎么办？",
    "correct": "用原操作号查询受理记录",
    "distractor": "补发一次新申请",
    "why": "没收到答复不等于对方没收到申请。查不到结果就保留未知状态，等待复核。"
  },
  {
    "question": "两份报告给出的分数相同，只有一份附上独立复测结果。哪份更能说明任务已经完成？",
    "correct": "有复测记录且能从原始数据重算的那份",
    "distractor": "选措辞最肯定的那份",
    "why": "核实记录来自同一次任务，再独立复算。模型的把握程度不能替代测量证据。"
  },
  {
    "question": "已经逐题看过盲测失败并据此调参，这批题还能作最终独立验收吗？",
    "correct": "改作开发集，另取未见任务",
    "distractor": "可以，只要没有改题面",
    "why": "具体错题已经影响了设计。保留原成绩作为改动前的记录，用一批没见过的题检验新版。"
  }
];
// Use the actual chapter content to build shortcuts. A chapter may have several entry points.
exports.chapterStart = (i, chapters) => {
  const ch=chapters[i];
  const actions=[];
  const stage=ch.html.match(/data-workbench="(stage-\d+)"/);
  if(ch.hasLab) actions.push(`<a href="#${i===20?'bench':'demo'}">交互演示 ↓</a>`);
  else if(panels[i]) actions.push(i>=18?'<a href="#demo">选读实验 ↓</a>':'<a href="#demo">交互演示 ↓</a>');
  if(stage) actions.push(`<a href="#${stage[1]}">代码实验 ↓</a>`);
  if(i===17) actions.push('<a href="#export-demo">练习导出与核验 ↓</a>');
  if(i===21) actions.push(...ch.toc.filter(t=>t.level==='h2').slice(1,3).map((t,k)=>`<a href="#${t.id}">${k?'查论文':'查术语'} ↓</a>`));
  actions.push('<a href="#check">章末自测 ↓</a>');
  return `<nav class="chapter-project" aria-label="本章快捷入口">${actions.join('')}</nav>`;
};
exports.checkpoint = i => {
  const {question,correct,distractor,why}=questions[i];
  // Display order can change without changing the answer key.
  const options = [correct,distractor];
  if ([0,2,5,6,7,10,12,14,15,19,21].includes(i)) options.reverse();
  const buttons=options.map(label=>`<button type="button" data-answer="${label===correct}">${label}</button>`).join('');
  return `<section id="check" class="checkpoint" aria-label="章末自测"><span class="demo-label">章末自测</span><h2>${question}</h2>
    <div class="check-actions">${buttons}</div>
    <p role="status" data-reason="${why}"></p>
    <details class="fallback-answer"><summary>查看答案</summary><p>${correct}。${why}</p></details></section>`;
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
  '08':'把相邻两次请求叠起来，找出第一处发生变化的词片。再看委派任务结束后哪些信息回到主会话。',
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
  '16':'找出模型自己生成的词片。环境返回的观测参与下一次决策，但不应被当作模型动作去奖励。',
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
  const panel=panels[i];
  if (!panel) return html;
  const pos=html.indexOf('/diagrams/'+panel[0]+'-');
  if (pos===-1) throw Error('Missing diagram for panel '+panel[0]);
  const end=html.indexOf('</figure>',pos)+9;
  return html.slice(0,end)+`<section ${html.includes('data-widget=')?'':'id="demo" '}class="explorer" data-explore="${panel[1]}">${fallback(panel[1])}</section>`+html.slice(end);
};
