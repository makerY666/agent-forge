'use strict';

exports.cover = `<div class="hero-inner">
  <div class="hero-copy">
    <div class="eyebrow" style="--i:0">Agent Forge · Python 交互教程</div>
    <h1 class="hero-title" id="hero-title" style="--i:1">自主智能体工程</h1>
    <p class="hero-deck" style="--i:2">大模型有了工具，离独立完成任务还有多远？</p>
    <p class="hero-intro" style="--i:3">假如你请一个助手整理实验报告，它很快就写出了“数据完整，一切正常”。可它真的读过原始文件吗？如果有一条记录丢了，它能自己发现、补查，再决定这份报告能不能交吗？</p>
    <div class="hero-actions" style="--i:4">
      <a class="glass-primary" href="chapters/00-engineering-launchpad.html">从第 00 章开始 →</a>
      <a class="glass-btn" href="#curriculum">浏览全部 22 章</a>
    </div>
    <p class="hero-note" style="--i:5">会写简单的 Python 函数就能开始。无需量子光学基础、仪器或 API 密钥。</p>
  </div>
  <section class="trace-demo" aria-labelledby="trace-title">
    <h2 id="trace-title">换一份数据，看看助手会怎么做</h2>
    <div class="probe-controls" role="group" aria-label="选择输入情形">
      <button type="button" data-case="gap" aria-pressed="true">缺失与重复</button>
      <button type="button" data-case="complete" aria-pressed="false">数据齐全</button>
      <button type="button" data-case="alarm" aria-pressed="false">设备报警</button>
    </div>
    <div role="status" aria-atomic="true">
      <ol id="trace-rows"></ol>
      <p id="trace-verdict"></p>
    </div>
    <small>本地规则演示 · 修改输入只会重算模拟结果，不向设备发指令。</small>
  </section>
</div>`;

exports.practice = () => `<section id="practice" class="practice" aria-label="动手写一个 Agent">
  <div><h2>自己写一个 Agent，从哪里下手？</h2>
  <p>实验团队把设备封装成了 Python 函数。你负责让助手选对工具、检查返回值、在失败时恢复，并留下别人能复核的记录。遇到噪声分析或曲线拟合，直接调用现成的函数就可以。</p>
  <a href="chapters/01-what-is-agent.html#stage-01">看一次从测试失败到修正的完整过程 →</a></div>
  <div class="practice-terminal"><span>在仓库根目录运行 · 离线示范</span>
    <code>python practicum/run.py --agent</code>
    <a href="practicum.html">打开编程手册，写自己的版本 →</a>
  </div>
</section>`;

exports.phaseDemo = `  <div class="signal" id="hero-canvas-stage">
    <div class="signal-top"><span>双端口干涉</span><span>理想模型 · 归一化强度</span></div>
    <div class="signal-legend"><span>端口 1 <b id="beam1">0.80</b></span><span>端口 2 <b id="beam2">0.20</b></span></div>
    <svg viewBox="0 0 480 212" aria-label="两条互补的干涉曲线，端口 1 越亮，端口 2 越暗。两路之和始终为 1。" role="img">
      <g class="signal-grid"><path d="M28 14H452M28 96H452M28 178H452M28 14V178M134 14V178M240 14V178M346 14V178M452 14V178"/></g>
      <g class="signal-ticks"><text x="28" y="203">0°</text><text x="134" y="203">90°</text><text x="240" y="203">180°</text><text x="346" y="203">270°</text><text x="452" y="203">360°</text></g>
      <path id="wave1"/><path id="wave2"/><path id="cursor" d="M0 8V182"/>
      <circle id="spot1" r="6"/><circle id="spot2" r="6"/>
    </svg>
    <div class="signal-controls">
      <button type="button" id="hero-motion-toggle" aria-label="暂停扫描" aria-pressed="false">暂停</button>
      <label for="phase">相位差</label><input type="range" min="0" max="360" value="40" id="phase"><output for="phase" id="degrees">40°</output>
    </div>
    <div class="signal-hint"><button type="button" id="balance">试试 90°</button><span id="observation">拖动标尺，看两路强度怎样交换。</span></div>
  </div>
<section id="phase-comparison" class="phase-comparison" aria-labelledby="practice-label">
  <div class="practice-intro">
    <h2 id="practice-label">两路都读到 60，能说明光路没对准吗？</h2>
    <p>设想有两台外表完全相同的干涉仪。你可以把相位调节器想成一个控制两束光怎样叠加的旋钮。现在旋钮都指着 90°，两台仪器给出一模一样的读数。</p>
    <p>试着把旋钮转到 0°，再转到 180°。哪一台的两个端口会轮流变亮？</p>
    <div class="probe-controls" role="group" aria-label="选择相位差">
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
['只改了网页上的提示词，再点静态离线回放。能验证新提示词的效果吗？','能，输入框已经变了','不能，回放读取预先保存的轨迹','离线轨迹用来练习读日志。要验证新输入，需要实际执行对应程序，并确认它用到了这次输入。'],
['测试刚通过，助手又改了一行代码。可以交付吗？','先重新测试','沿用上次通过的收据','收据对应被测版本。即使只是改一行，旧结果也没有覆盖新版本。'],
['把温度调得很低，能否据此给模型增加写权限？','可以，低概率动作不会发生','不能，授权与采样概率无关','低温只会偏向高分选项，最高分的选项也可能错误。执行器仍要独立检查。'],
['只换掉句末的词。固定权重的因果模型在推理时，前面相同的词片会怎样？','相同位置的注意力分布应保持一致','会读到句末新词并改变分布','固定相同的分词、位置和前缀。因果掩码挡住了后文，变化从首次不同的输入开始。'],
['重试使用同一操作号，目标从 22.5° 改成 45°。该返回旧成功吗？','可以，同一编号就代表同一意图','拒绝冲突，核对目标后再发起新操作','原来的收据只证明 22.5° 的请求已处理。参数改变后，既不应冒充成功，也不能静默重复动作。'],
['同样使用本机标准输入输出，可以同时支持两代 MCP 吗？','可以，先分清协议代际','不可以，传输方式决定版本','对同一服务分别做现代发现和旧握手。传输是信道，协议代际决定消息结构。'],
['设备可能已动作，进程却在保存结果前退出。恢复后先做什么？','再做一遍，确保完成','按操作编号核对执行记录和设备状态','检查点只能描述已保存的事实。查不到结果时保留未知状态，避免重复副作用。'],
['隔离读手没找到错误率。哪个结果更合适？','显式返回缺测','填入 0 再交给规划器','0 是测量值，缺测是没有证据。二者会触发不同的后续操作。'],
['第三次压缩后摘要丢了单位，最可靠的补救是哪种？','让模型根据数值猜','按指针取回原始记录','只有能复查来源和版本，摘要才可以作为索引。找不到原始记录时应标记未知。'],
['引用编号确实在召回结果中，就能说明结论正确吗？','还要核对原文、版本和单位','编号匹配已经足够','编号只证明检索命中。读到旧版手册，仍可能得到与当前设备不符的答案。'],
['两条证据撤销了一条，能继续自动使用原结论吗？','仍有证据，直接使用','暂停引用，用剩余证据复核','被撤销的记录可能改变拟合值。保留可用证据，向依赖它的流程传播待核状态。'],
['两个分支均分相同，探索系数为正且父节点访问数大于 1。优先试哪条？','访问较少的分支','访问较多的分支','UCT 的探索项随子节点访问数增加而减小。这里两个分支都已访问过。'],
['4 条候选路线，预算可执行 7 次。最多覆盖多少条不同路线？','7 条','4 条','多余的次数可用来复测。重复次数可以增加，候选集合没有变大。'],
['故障消息进入优先队列，正在运行的设备动作已经停止了吗？','仍需独立停止和状态确认','最高优先级会立即终止动作','优先队列决定接下来先取哪一项。请求取消与设备确认停止是两个事件。'],
['三个验证者读取同一份错误校准表。多数同意能否排除系统误差？','能，三票比一票稳','不能，先检查共享证据','共同来源会让多个判断同向偏离。独立仪器或独立数据比增添同源投票更有用。'],
['五次有三次成功，不放回地抽两次，两次都成功的比例是多少？','3 / 10','9 / 10','十对里有三对全成功。九对是至少一次成功，包含一成一败的六对。'],
['同组奖励相同，能断言整套训练目标的梯度一定为零吗？','可以，所有梯度都来自相对奖励','不可以，还要看其他损失项','相同奖励使组内相对优势归零。若还优化 KL 惩罚等项，目标仍可能变化。'],
['恢复含 interrupt 的节点时，中断前的语句是否可能再次执行？','可能，应把外部动作放在审批之后并去重','不可能，恢复必从中断下一行开始','恢复会重入节点。把读取与动作分开，避免审批前就产生副作用。'],
['数据服务返回 success，却只取回约定的 10 条记录中的 6 条。能直接出具完整报告吗？','先按批次和编号核查缺失的 4 条','能，服务已经返回成功','查询成功只说明服务回应了请求。还要按双方约定核对工位、批次和数据是否齐全。'],
['助手刚提交复测申请，连接就断了。重新连上以后该怎么办？','补发一次新申请','用原操作号查询受理记录','没收到答复不等于对方没收到申请。查不到结果就保留未知状态，等待复核。'],
['两份报告给出的分数相同，只有一份附上独立复测结果。哪份更能说明任务已经完成？','有复测记录且能从原始数据重算的那份','选措辞最肯定的那份','核实记录来自同一次任务，再独立复算。模型的把握程度不能替代测量证据。'],
['已经逐题看过盲测失败并据此调参，这批题还能作最终独立验收吗？','改作开发集，另取未见任务','可以，只要没有改题面','失败信息已经影响设计。保留原结果供审计，另锁一批数据评估迁移能力。']
];
// Use the actual chapter content to build shortcuts. A chapter may have several entry points.
exports.chapterStart = (i, chapters) => {
  const ch=chapters[i];
  const actions=[];
  const stage=ch.html.match(/data-workbench="(stage-\d+)"/);
  if(ch.hasLab) actions.push(`<a href="#${i===20?'bench':'demo'}">动手试一试 ↓</a>`);
  else if(panels[i]) actions.push(i>=18?'<a href="#demo">选读实验 ↓</a>':'<a href="#demo">动手试一试 ↓</a>');
  if(stage) actions.push(`<a href="#${stage[1]}">读源码与运行实验 ↓</a>`);
  if(i===21) actions.push(...ch.toc.filter(t=>t.level==='h2').slice(1,3).map((t,k)=>`<a href="#${t.id}">${k?'查论文':'查术语'} ↓</a>`));
  actions.push('<a href="#check">章末自测 ↓</a>');
  return `<nav class="chapter-project" aria-label="本章快捷入口">${actions.join('')}</nav>`;
};
exports.checkpoint = i => {
  const [q,a,b,why]=questions[i];
  return `<section id="check" class="checkpoint" aria-label="章末自测"><span class="demo-label">合上讲义，做一次判断</span><h2>${q}</h2>
    <div class="check-actions"><button type="button" data-answer="${i%2===1}">${a}</button><button type="button" data-answer="${i%2===0}">${b}</button></div>
    <p role="status" data-reason="${why}">选择后查看理由，可以重新作答。</p></section>`;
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
  '13':'从时间轴读出第一条有用结果和最后一条结果出现的时刻。它们回答的是两个不同的问题。',
  '14':'留意验证者获得了哪些信息。即便看不到实现，两个角色仍可能共享同一份有误的手册。',
  '15':'固定单次成功率再增加次数。至少成功一次会变得更容易，连续全部成功却变得更难。',
  '15b':'看区间是否横跨零，再看右侧矩阵中的误放行和误拒绝。这两种错误的代价可能相差很大。',
  '16':'找出模型自己生成的词片。环境返回的观测参与下一次决策，但不应被当作模型动作去奖励。',
  '16b':'分别沿正负优势曲线走到裁剪边界。观察哪一侧斜率变为零，哪一侧仍会纠正方向错误的更新。',
  '17':'选两个项目，对照同一件事。谁决定下一步，谁保管状态，谁能真正执行工具？',
  '17b':'先后跟踪暂停与恢复。恢复时重新执行节点开头，外部动作是否有可能做两次？',
  '18':'先顺着控制方向找到执行端，再从读数返回研究假设。什么观测会使原计划需要修改？',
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
  if (i===20) html=html.replace('data-widget="mzi-align-lab"', 'id="bench" data-widget="mzi-align-lab"');
  else html=html.replace('class="lab-card" data-widget=', 'id="demo" class="lab-card" data-widget=');
  const panel=panels[i];
  if (!panel) return html;
  const pos=html.indexOf('/diagrams/'+panel[0]+'-');
  if (pos===-1) throw Error('Missing diagram for panel '+panel[0]);
  const end=html.indexOf('</figure>',pos)+9;
  return html.slice(0,end)+`<section ${html.includes('data-widget=')?'':'id="demo" '}class="explorer" data-explore="${panel[1]}"></section>`+html.slice(end);
};
