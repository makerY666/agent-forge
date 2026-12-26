(() => {
  'use strict';
  const trace = document.querySelector('.trace-demo');
  if(trace) {
    // One task, three tool responses. Never fetch real files or issue device commands.
    const simulate = scenario => {
      const events = [];
      const received = scenario==='complete' ? [1,2,3] : scenario==='gap' ? [1,1,3] : [1,3];
      const ids = new Set(received);
      const alarm = scenario === 'alarm';
      const missing = [1,2,3].filter(n=>!ids.has(n));
      events.push(['读取记录', 'read_batch(17)', '读到编号 '+received.join('、')+(alarm?'，设备同时发出报警。':'。')]);
      if(alarm){
        events.push(['检查状态','check_status()', '报警尚未解除。普通操作已暂停。']);
        events.push(['保留现场','save_log()', '保存原始读数和报警信息，等待实验员复核。']);
        return [events,'暂停报告。即使能补齐记录，也不能据此确认设备已恢复正常。'];
      }
      if(missing.length){
        events.push(['查原始记录','read_archive(17, 2)', '1 号是相同的重发。同批存档里找到了 2 号。']);
        ids.add(2);
      } else {
        events.push(['核对编号','check_ids()', '编号 1、2、3 各有一条，无需补查。']);
      }
      const ok = ids.size===3 && [1,2,3].every(id=>ids.has(id));
      events.push(['验收','verify_batch(17)',ok?'3 条记录的批次、编号和数量相符。':'仍有记录缺失。']);
      return [events, ok?'通过完整性检查。可以整理报告，但还不能说实验结论正确。':'暂缓提交，保留缺失记录的编号。'];
    };
    const update = chosen => {
      for (const btn of trace.querySelectorAll('[data-case]')) btn.setAttribute('aria-pressed',String(btn===chosen));
      const [events,verdict]=simulate(chosen.dataset.case);
      trace.querySelector('#trace-rows').innerHTML=events.map(([name,code,msg])=>`<li><strong>${name}</strong><code>${code}</code><p>${msg}</p></li>`).join('');
      trace.querySelector('#trace-verdict').textContent=verdict;
      trace.dataset.mode=chosen.dataset.case;
    };
    for (const btn of trace.querySelectorAll('[data-case]')) btn.onclick=()=>update(btn);
    update(trace.querySelector('[data-case="gap"]'));
  }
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
  const quiz=document.querySelector('.checkpoint');
  if(quiz)quiz.querySelectorAll('[data-answer]').forEach(btn=>btn.onclick=()=>{
    quiz.querySelectorAll('[data-answer]').forEach(x=>x.setAttribute('aria-pressed',String(btn===x)));
    const note=quiz.querySelector('[data-reason]'),good=btn.dataset.answer==='true';
    note.textContent=(good?'判断正确。':'再想一步。')+note.dataset.reason;
    note.dataset.good=String(good);
  });
  // The following small, deterministic experiments use no credentials or real devices.
  const pct=x=>(100*x).toFixed(1)+'%';
  const range=(name,label,min,max,val,step=1,unit='')=>
    `<label class="tune"><span>${label} <output for="ex-${name}">${val}${unit}</output></span><input id="ex-${name}" data-unit="${unit}" name="${name}" type="range" min="${min}" max="${max}" step="${step}" value="${val}"></label>`;
  const options=(name,label,items)=>`<label class="tune">${label}<select name="${name}">${items.map((s,i)=>`<option value="${i}">${s}</option>`).join('')}</select></label>`;
  const bar=(title,n,max,value=n)=>`<div class="ex-bar"><span>${title}</span><i><b style="width:${Math.min(100,Math.max(0,n/max*100))}%"></b></i><strong>${value}</strong></div>`;
  const flow=items=>`<div class="ex-flow">${items.map(s=>`<span>${s}</span>`).join('<b aria-hidden="true">→</b>')}</div>`;
  const experiments = {
    protocol:['同一条 stdio 管道，试两套协议','这里重现本地教学服务的两条兼容路径。切换入口，再试试设备没有的通道。',
      options('version','第一条消息',['server/discover','initialize'])+options('channel','请求通道',['1','9']),
      ({version,channel})=>[flow([version?'initialize':'server/discover',version?'2025-11-25':'2026-07-28','tools/list','tools/call']),
        (version?'旧版握手后发送 initialized 通知。':'现代版本按请求声明版本与客户端信息。')+(channel?'服务返回 isError=true。检查通道编号，无需重建连接。':'通道可用，返回归一化功率 0.982。')]],
    permission:['数值通过检查，动作就能执行吗？','同一个数字可以来自内部读数，也可以来自外部文档。这里模拟一条只允许可信来源、已获授权的本地计算规则。',
      options('source','来源',['外部手册','本次已核验读数'])+options('action','操作',['拟合曲线','修改设备参数']),
      ({source,action})=>[flow(['数值 0.8','类型通过',source?'来源通过':'来源待核',source&&!action?'允许离线拟合':'拒绝执行']),
        !source?'数字格式合法，但外部文字没有测量凭据。先找原始记录。':action?'计算权限不包含设备写权限。读数可信也不能扩大授权。':'规则只允许使用这份读数做本地计算。这里没有连接仪器。']],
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
    tags:['哪些点击来自同一次触发？','四次模拟触发 H 相隔 100 ns，A、B 是两路探测器。图中是扣除触发时刻与名义传播延迟后的时间。落在阴影内的点击计入这一行。移动 B 路延迟，看看三重符合数怎样变化。',
      range('half','符合窗半宽',1,5,2,1,' ns')+range('bias','B 路剩余偏移',-5,5,0,1,' ns'),
      ({half,bias})=>{let both=0,na=0,nb=0;
        const rows=[[1,-1],[-1,6],[null,1],[4,0]].map(([a,b],i)=>{
          b+=bias;const ha=a!==null&&a>=-half&&a<half,hb=b>=-half&&b<half;
          na+=Number(ha);nb+=Number(hb);both+=Number(ha&&hb);
          return `<div class="tag-line"><span>H${i+1}</span><div><b style="left:${50-half*4}%;width:${half*8}%"></b>${a===null?'':`<em style="left:${50+a*4}%">A</em>`}<em style="left:${50+b*4}%">B</em></div><strong>${ha&&hb?'三重':ha?'仅 A':hb?'仅 B':'无'}</strong></div>`;
        }).join('');
        return [rows,`H 与 A 符合 ${na} 次，H 与 B 符合 ${nb} 次，三重符合 ${both} 次。左端计入，右端不计，横轴范围为 ±12.5 ns。这四次只练习计数，不能判断是否有非经典关联。`]}],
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
  document.querySelectorAll('[data-explore]').forEach(root=>{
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
  });
})();
