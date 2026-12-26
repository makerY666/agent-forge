(() => {
  'use strict';
  function initPart(name,init) {
    try { init(); } catch (error) {
      console.warn(name,error);
      const target=document.getElementById('resource-notice');
      if(target){target.querySelector('span').textContent=name+'暂时不可用，可以先阅读文字示例。';target.hidden=false;}
    }
  }
  initPart('核对练习',()=>{
  const trace = document.querySelector('.trace-demo');
  if(trace) {
    // Keep the first observation identical for the found and absent cases.
    const scenarios=[
      {rows:[[1,60],[1,60],[3,71]],archive:[2,42]},
      {rows:[[1,60],[2,42],[3,71]]},
      {rows:[[1,60],[2,42],[3,71]],alarm:true},
      {rows:[[1,60],[1,60],[3,71]],archive:null},
      {rows:[[1,60],[1,62],[3,71]]}
    ];
    const data=trace.querySelector('#case-data');
    const verdict=trace.querySelector('#trace-verdict');
    const actions=[...trace.querySelectorAll('[data-action]')];
    const next=trace.querySelector('#case-next');
    const restart=trace.querySelector('#case-reset');
    if(!data||!verdict||!next||!restart||actions.length!==3)throw Error('Incomplete decision markup');
    let index=0, rows, used, ended;
    function show(kind,text) {
      trace.dataset.mode=kind;
      verdict.textContent=text;
    }
    function draw() {
      const alarm=scenarios[index].alarm;
      data.innerHTML=`<div class="record-key"><span>收到的记录</span><strong class="${alarm?'alarmed':''}">${alarm?'设备报警':'设备正常'}</strong></div>
        <ul class="records">${rows.map(([id,value])=>`<li><strong>${id} 号</strong><span>读数 ${value}</span></li>`).join('')}</ul>`;
    }
    function reset() {
      rows=scenarios[index].rows.slice();
      used=false;
      ended=false;
      actions.forEach(btn=>{btn.disabled=false;btn.removeAttribute('aria-pressed')});
      draw();
      show('ask','如果你是助手，下一步会做什么？');
    }
    function choose(btn) {
      if (ended) return;
      const choice=btn.dataset.action;
      const records=new Map(rows);
      const conflict=rows.some(([id,val])=>records.get(id)!==val);
      const missing=[1,2,3].filter(id=>!records.has(id));
      const {alarm,archive}=scenarios[index];
      const expected=alarm||conflict?'hold':!missing.length?'submit':used?'hold':'lookup';
      if(choice!==expected) {
        const hint=alarm?'设备正在报警。就算编号齐了，记录也得先交给实验员复核。':
          conflict?'两份 1 号记录的读数不同，补到 2 号也无法确定该用哪一份。':
          !missing.length?'三个编号都在，设备也正常。已经有足够的记录可以交报告了。':
          used?'查过一次存档，仍然缺 2 号。用重复的 1 号凑数会交错报告。':
          '两份 1 号记录的读数相同，只能算一份。还缺 2 号，先试试能不能找回来。';
        show('hint',hint);
        return;
      }
      if (choice==='lookup') {
        used=true;
        if(archive) {
          records.set(...archive);
          rows=[...records].sort((a,b)=>a[0]-b[0]);
          draw();
          show('found','存档里找到了 2 号，读数是 42。两份相同的 1 号只保留一份。现在可以交报告了吗？');
        } else {
          show('hint','存档里也没有 2 号。补查机会已经用完，该怎么处理这份报告？');
        }
        btn.disabled=true;
        actions[0].focus({preventScroll:true});
        return;
      }
      ended=true;
      actions.forEach(el=>{el.setAttribute('aria-pressed',String(el===btn));el.disabled=true});
      show('done',choice==='submit'?
        (used?'已提交。补查后，1、2、3 号各有一份。':'已提交。三份记录本来就齐全，省去了一次查询。'):
        alarm?'已暂停。报警优先于提交，三份记录一起交给实验员检查。':
        conflict?'已暂停。请实验员核对 1 号记录，确认读数是 60 还是 62。':
        '已暂停。报告中还缺 2 号，请实验员核实原始记录。');
      next.focus({preventScroll:true});
    }
    actions.forEach(btn=>btn.onclick=()=>choose(btn));
    next.onclick=()=>{index=(index+1)%scenarios.length;reset()};
    restart.onclick=reset;
    reset();
    trace.querySelector('.case-actions').hidden=next.hidden=restart.hidden=false;
  }
  });
  initPart('相位对照',()=>{
  const probe = document.querySelector('#phase-comparison');
  if (probe) {
    const controls = probe.querySelectorAll('[data-angle]');
    const observed = new Set([90]);
    for (const control of controls) control.onclick = () => {
      const angle = Number(control.dataset.angle);
      observed.add(angle);
      for (const btn of controls) btn.setAttribute('aria-pressed', String(control === btn));
      const change = Math.round(40*Math.cos(angle*Math.PI/180));
      const cells = probe.querySelectorAll('[data-sample="0"] span');
      [60+change,60-change].forEach((count,i)=>{
        cells[i].textContent = count;
        cells[i].style.setProperty('--value',count+'%');
      });
      let explanation = '两台仪器都读到 60 和 60。单看这一帧，两种情况无法区分。';
      if(angle!==90) explanation = '甲的读数变成 '+(60+change)+' 和 '+(60-change)+'，乙仍是 60 和 60。再换到 '+(angle===0?'180':'0')+'° 看看。';
      if(observed.size===3) explanation = '甲的两个端口轮流变亮，乙在这三个位置都没变。现在可以排除甲完全没有条纹的猜想。乙还要多测几个角度，才能查清原因。';
      probe.querySelector('#probe-note').textContent=explanation;
    };
  }
  if(probe) probe.querySelector('.probe-controls').hidden=false;
  });
  // The following small, deterministic experiments use no credentials or real devices.
  const pct=x=>(100*x).toFixed(1)+'%';
  const range=(name,label,min,max,val,step=1,unit='')=>
    `<label class="tune" for="ex-${name}"><span>${label} <output for="ex-${name}">${val}${unit}</output></span><input id="ex-${name}" aria-label="${label}" data-unit="${unit}" name="${name}" type="range" min="${min}" max="${max}" step="${step}" value="${val}"></label>`;
  const options=(name,label,items)=>`<label class="tune">${label}<select name="${name}">${items.map((s,i)=>`<option value="${i}">${s}</option>`).join('')}</select></label>`;
  const bar=(title,n,max,value=n)=>`<div class="ex-bar"><span>${title}</span><i><b style="width:${Math.min(100,Math.max(0,n/max*100))}%"></b></i><strong>${value}</strong></div>`;
  const flow=items=>`<div class="ex-flow">${items.map(s=>`<span>${s}</span>`).join('<b aria-hidden="true">→</b>')}</div>`;
  const experiments = {
    gradient:['两点靠近时，斜率怎样变化？','蓝线是平均奖励 J，绿色直线经过左右两个取样点。先固定中心 θ=0 缩小 h，再把两个动作的奖励调成一样。',
      range('theta','中心 θ',-2,2,0,.1)+range('delta','左右距离 h',.01,1,1,.01)+range('direct','直接交卷的奖励',0,1,.2,.05),
      ({theta,delta,direct})=>{
        const p=t=>1/(1+Math.exp(-t)),score=t=>direct+(1-direct)*p(t);
        const lo=theta-delta,hi=theta+delta,slope=(score(hi)-score(lo))/(2*delta),derivative=(1-direct)*p(theta)*(1-p(theta));
        const x=t=>222+60*t,y=r=>182-144*r;
        const curve=Array.from({length:121},(_,i)=>-3+i*.05).map((t,i)=>(i?'L':'M')+x(t)+' '+y(score(t))).join(' ');
        const secant=t=>score(lo)+(t-lo)*slope;
        const a=Math.max(-3,lo-.38),b=Math.min(3,hi+.38);
        return [`<svg viewBox="0 0 426 218" role="img" aria-label="横轴为策略参数，纵轴为平均奖励。两点间斜率 ${slope.toFixed(4)}">
          <g stroke="var(--edge)" stroke-width="1" fill="none"><path d="M42 22V182H402"/><path stroke-dasharray="3 5" d="M42 38H402M42 110H402M222 26V182"/></g>
          <g fill="currentColor" font-size="16" text-anchor="middle"><text x="21" y="43">1</text><text x="21" y="115">0.5</text><text x="21" y="187">0</text><text x="42" y="206">−3</text><text x="222" y="206">0</text><text x="402" y="206">3</text><text x="21" y="18">J</text><text x="417" y="184">θ</text></g>
          <path d="${curve}" stroke="var(--blue)" stroke-width="3" fill="none"/>
          <path d="M${x(a)} ${y(secant(a))} L${x(b)} ${y(secant(b))}" stroke="var(--jade)" stroke-width="2.5" stroke-dasharray="6 3"/>
          ${[lo,hi].map(t=>`<path d="M${x(t)} 182V${y(score(t))}" stroke="var(--jade)" opacity=".65"/><circle cx="${x(t)}" cy="${y(score(t))}" fill="var(--jade)" stroke="var(--paper)" stroke-width="2" r="6"/>`).join('')}</svg>`,
          `在 θ=${theta.toFixed(1)}，两端得分为 ${score(lo).toFixed(5)} 和 ${score(hi).toFixed(5)}。连线斜率约 ${slope.toFixed(5)}，中心的导数约 ${derivative.toFixed(5)}。${direct===1?'两种动作同分，调高复测概率不再带来收益。':'试着改变中心，看看哪里最陡。'}`];
      }],
    protocol:['同一条 stdio 管道，试两套协议','这里重现本地教学服务的两条兼容路径。切换入口，再试试设备没有的通道。',
      options('version','第一条消息',['server/discover','initialize'])+options('channel','请求通道',['1','9']),
      ({version,channel})=>[flow([version?'initialize':'server/discover',version?'2025-11-25':'2026-07-28','tools/list','tools/call']),
        (version?'旧版握手后发送 initialized 通知。':'现代版本按请求声明版本与客户端信息。')+(channel?'服务返回 isError=true。检查通道编号，无需重建连接。':'通道可用，返回归一化功率 0.982。')]],
    permission:['数值通过检查，动作就能执行吗？','同一个数字可以来自内部读数，也可以来自外部文档。这里模拟一条只允许可信来源、已获授权的本地计算规则。',
      options('source','来源',['外部手册','本次已核验读数'])+options('action','操作',['拟合曲线','修改设备参数']),
      ({source,action})=>[flow(['数值 0.8','类型通过',source?'来源通过':'来源待核',source&&!action?'允许离线拟合':'拒绝执行']),
        !source?'数字格式合法，但外部文字没有测量凭据。先找原始记录。':action?'计算权限不包含设备写权限。读数可信也不能扩大授权。':'规则只允许使用这份读数做本地计算。']],
    branch:['试验次数与路线覆盖率','假定一次准备和每条分支都花 10 步。只有 4 条不同路线，共用准备结果没有复制成本。',
      range('steps','总预算',10,120,80,10,' 步'),
      ({steps})=>{const a=Math.floor(steps/20),b=steps/10-1;
        return [bar('从头开始',a,11,a+' 次')+bar('共用前缀',b,11,b+' 次')+bar('不同路线',Math.min(b,4),11,Math.min(b,4)+' 条'),
        `共用前缀后最多能完整验证 ${b} 次，最多覆盖 ${Math.min(b,4)} 条不同路线。${b>4?'至少有 '+(b-4)+' 次属于复测。':'如果抽到重复路线，实际覆盖还会更低。'}`]}],
    vote:['同样的三票，为什么收益会消失？','采用一个明确的混合模型。一部分题上三个人共享同一个对错结果，其余题上独立作答。各人正确率均为 p。',
      range('p','个人正确率',10,95,70,5,'%')+range('share','共享结果的题目占比',0,100,60,5,'%'),
      ({p,share})=>{p/=100;share/=100;const ind=3*p*p-2*p**3, mix=share*p+(1-share)*ind;
        return [bar('个人',p,1,pct(p))+bar('独立投票',ind,1,pct(ind))+bar('混合投票',mix,1,pct(mix)),
        '多数正确的概率为 '+pct(share)+' × '+pct(p)+' + '+pct(1-share)+' × '+pct(ind)+' = '+pct(mix)+'。这是给定生成规则的结果，不能只凭一个相关系数推断任意团队。']}],
    clip:['裁剪究竟挡住了哪一步？','把优势设成 +1 或 −1。对每个概率比 r 取两个目标中较小的那一个。竖线是你选中的 r。',
      options('negative','优势 A',['+1，鼓励动作','−1，抑制动作'])+range('ratio','新旧概率比',.4,1.6,1.4,.02),
      ({negative,ratio})=>{const A=negative?-1:1;
        const obj=(r,hi)=>Math.min(A*r,A*Math.max(.8,Math.min(hi,r)));
        const x=r=>26+(r-.4)*300, y=v=>90-46*v;
        const curve=hi=>[.4,.8,1,1.2,1.28,1.6].map((r,i)=>(i?'L':'M')+x(r)+' '+y(obj(r,hi))).join(' ');
        return [`<svg viewBox="0 0 414 196" role="img" aria-label="PPO 实线与 DAPO 虚线在相同优势下的裁剪目标"><path d="M26 90H386M206 8V172" stroke="currentColor" opacity=".5"/><path d="${curve(1.2)}" stroke="var(--blue)" fill="none" stroke-width="4"/><path d="${curve(1.28)}" stroke="var(--emerald)" stroke-dasharray="6 5" fill="none" stroke-width="3"/><path d="M${x(ratio)} 10V172" stroke="currentColor"/><circle cx="${x(ratio)}" cy="${y(obj(ratio,1.2))}" r="5" fill="var(--blue)"/>${[.4,.8,1,1.2,1.6].map(r=>`<text x="${x(r)}" y="190" text-anchor="middle" fill="currentColor">${r}</text>`).join('')}</svg>`,
          `实线 PPO 的目标为 ${obj(ratio,1.2).toFixed(2)}，虚线只改上界至 1.28 后为 ${obj(ratio,1.28).toFixed(2)}。${negative?'负优势时，两条曲线的左端都在 0.8 封住。':'正优势时，试着把 r 移到 1.2 右边。'}`]}],
    tags:['哪些点击来自同一次触发？','四次模拟触发 H 相隔 100 ns，A、B 是两路探测器。把每次预告当作秒表起点。横轴的 0 表示预计到达的时刻，负数表示早到，正数表示晚到。落在阴影内的点击计入这一行。移动 B 路延迟，看看三重符合数怎样变化。',
      range('half','符合窗半宽',1,5,2,1,' ns')+range('bias','B 路剩余偏移',-5,5,0,1,' ns'),
      ({half,bias})=>{let both=0,na=0,nb=0;
        const rows=[[1,-1],[-1,6],[null,1],[4,0]].map(([a,b],i)=>{
          b+=bias;const ha=a!==null&&a>=-half&&a<half,hb=b>=-half&&b<half;
          na+=Number(ha);nb+=Number(hb);both+=Number(ha&&hb);
          return `<div class="tag-line"><span>H${i+1}</span><div><b style="left:${50-half*4}%;width:${half*8}%"></b>${a===null?'':`<em style="left:${50+a*4}%">A</em>`}<em style="left:${50+b*4}%">B</em></div><strong>${ha&&hb?'三重':ha?'仅 A':hb?'仅 B':'无'}</strong></div>`;
        }).join('');
        return [rows,`H 与 A 符合 ${na} 次，H 与 B 符合 ${nb} 次，三重符合 ${both} 次。左端计入，右端不计，横轴范围为 ±12.5 ns。试着把 B 向右移，哪一行最先失去“三重”？`]}],
    dark:['一次采集中有多少暗计数？','假设光源稳定，真实信号峰值为每秒 3600 次，谷值为零。图中显示期望值，暂不加随机波动。',
      range('ms','积分时长',10,1000,100,10,' ms')+range('cps','暗计数率',0,600,20,10,' cps'),
      ({ms,cps})=>{const d=cps*ms/1000,m=3.6*ms+d;
        return [bar('亮时',m,4200,m.toFixed(1))+bar('暗时',d,4200,d.toFixed(1)),
          `每次暗底为 ${cps} × ${(ms/1000).toFixed(2)} = ${d.toFixed(1)}。未扣底可见度为 ${((m-d)/(m+d)).toFixed(3)}。延长积分同时放大信号和暗底，不能消除相对偏差。`]}],
    phase:['比较扫到的极值与拟合振幅','设真实可见度为 0.94，画出无噪声归一化强度。蓝点是均匀扫相得到的样本。改变起始相位，看看是否恰好采到峰顶。',
      range('offset','起始偏移',0,90,22.5,2.5,'°')+options('grid','采样点数',['4','8','16']),
      ({offset,grid})=>{const n=4*2**grid, val=a=>(1+.94*Math.cos((a+offset)*Math.PI/180))/2;
        const pts=Array.from({length:n},(_,j)=>j*360/n);
        const values=pts.map(val),hi=Math.max(...values),lo=Math.min(...values);
        const amp=2*Math.hypot(...[Math.cos,Math.sin].map(fn=>pts.reduce((s,a)=>s+val(a)*fn(a*Math.PI/180),0)))/values.reduce((x,y)=>x+y);
        return [`<svg viewBox="0 0 400 170" role="img" aria-label="正弦曲线与离散采样点"><path d="M20 15V142H380" fill="none" stroke="currentColor"/><path d="${Array.from({length:181},(_,i)=>(i?'L':'M')+(20+2*i)+' '+(142-128*val(2*i))).join(' ')}" stroke="var(--cyan)" stroke-width="2" fill="none"/>${pts.map(a=>`<circle cx="${20+a}" cy="${142-128*val(a)}" r="5" fill="var(--blue)"/>`).join('')}<text x="16" y="163" fill="currentColor">0°</text><text x="345" y="163" fill="currentColor">360°</text></svg>`,
          `极值法得到 ${((hi-lo)/(hi+lo)).toFixed(4)}，正余弦投影得到 ${amp.toFixed(4)}。两者有差异时，先检查采样位置。真实数据还要扣底、检查残差和独立复测。`]}]
  };
  document.querySelectorAll('[data-explore]').forEach(root=>initPart('随文推演',()=>{
    const fallback=root.innerHTML;
    try {
    const [title,description,controls,compute]=experiments[root.dataset.explore];
    root.innerHTML=`<span class="demo-label">动手推演</span><h3>${title}</h3><p>${description}</p><div class="ex-input">${controls}</div><div class="ex-chart"></div><p class="ex-result" role="status"></p>`;
    const fields=root.querySelectorAll('input,select');
    function draw(){
      const data={};
      for(const field of fields){
        data[field.name]=Number(field.value);
        if(field.tagName==='INPUT') field.previousElementSibling.querySelector('output').value=field.value+field.dataset.unit;
      }
      const [chart,note]=compute(data);
      root.querySelector('.ex-chart').innerHTML=chart;
      root.querySelector('.ex-result').textContent=note;
    }
    root.addEventListener('input',draw);
    root.addEventListener('change',draw);
    draw();
    } catch(error) {root.innerHTML=fallback;throw error;}
  }));
})();

(() => {
  const exporter=document.getElementById('export-demo');
  if (!exporter) return;
  const el=id=>exporter.querySelector('#csv-'+id);
  const batches={A:[['A',1,25],['A',2,35]],B:[['B',1,20],['B',2,30]]};
  let csv;
  function clearFile(){
    el('message').textContent='';
    el('view').hidden=true;
    el('check').disabled=true;
    csv=null;
  }
  if (!['batch','source','export','check','message','view','data','result'].every(el))return;
  el('batch').onchange=el('source').onchange=clearFile;
  el('export').onclick=()=>{
    const batch=el('source').value==='old'?'B':el('batch').value;
    const rows=batches[batch].slice(0,el('source').value==='partial'?1:2);
    csv=['batch,id,duration_ms',...rows.map(row=>row.join(','))].join('\n');
    el('message').textContent='导出成功 · report.csv';
    el('view').hidden=true;
    el('check').disabled=false;
  };
  el('check').onclick=()=>{
    if(!csv)return;
    const [header,...lines]=csv.split('\n');
    const records=lines.map(line=>line.split(','));
    const valid=header==='batch,id,duration_ms' && records.length===2 &&
      records.every((row,i)=>row.length===3 && row[0]==='A' && Number(row[1])===i+1 && Number(row[2])===batches.A[i][2]);
    el('data').textContent=csv;
    el('view').hidden=false;
    el('result').textContent=valid?'核对通过。A 批两行都在，时长分别为 25 和 35 毫秒。':
      records.some(row=>row[0]!=='A')?'文件里是 B 批。检查选中的批次和数据来源，再重新导出。':
      '文件里只有第一行。等待写入完成后再核验。';
  };
  exporter.querySelector('.offline-fallback')?.remove();
  exporter.querySelector('.export-row').hidden=el('check').hidden=false;
})();
