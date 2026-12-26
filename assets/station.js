// A scrubber over actual, build-time Python traces. Do not infer a result from
// the number of steps. Counts appear only after a valid read, lookup or event.
(() => {
  const box=document.querySelector('#replay.shift');
  const samples=window.STATION_RUNS;
  if(!box || !samples || !samples.length) return;
  const choose=box.querySelector('select');
  const slider=box.querySelector('input');
  const back=box.querySelector('[data-go="-1"]'), next=box.querySelector('[data-go="1"]');
  const step=box.querySelector('.shift-step');
  let run, at;
  const names={read:'读回初始记录',lookup:'查一次存档',proposal:'收到工具提议',accepted:'服务已受理',status:'重启后对账',
    sample:'复测结果到达',alarm:'收到报警',revoke:'撤回证据',closed:'本班次收件结束',progress:'收到进度',changed:'工位换版'};
  function describe(t,data) {
    if(t.cut) return [t.cut==='after_accept'?'已受理，回复却没送达':'连接中断',
      '助手进程在这里退出。下一次启动时，它手里还没有成功回执。怎样才能避免再做一遍？'];
    const r=t.reply,s=r.station||t.args.station;
    const title=(s?'工位 '+s+' · ':'')+names[r.kind];
    switch(r.kind) {
      case 'read':return [title,'1 号出现两次，读数相同。本批仍缺 2 号。先查存档能避免多花一次复测机会。'];
      case 'proposal':return [title,r.id+' 建议'+(r.name==='lookup'?'查 2 号的存档。':'申请复测。')+'这条消息只是一项建议。等执行层核准后，工具才会收到请求。'];
      case 'lookup':return [title,r.row?'找到了同批 2 号，读数为 '+r.row.value+'。把 '+r.ref+' 留作报告的依据。':'该编号没有存档。还有复测额度吗？先把查询结果交给策略。'];
      case 'accepted':return [title,'申请 '+r.operation+' 已登记。还没有取得读数，等待期间可以处理另一个工位。'];
      case 'status':return [title,!r.authorized?'服务确认未受理，但原许可已失效。记录拒绝，不用原编号重新申请。':r.state==='accepted'?'服务端已受理 '+r.operation+'。补记这条事实，继续等回包。':'服务确认既未受理也不在途中。核对当前授权后，沿用原操作号。'];
      case 'sample':return [title,data[s].message];
      case 'alarm':return [title,Object.keys(data).filter(k=>data[k].blocked).join('、')+' 暂停。只归档在途消息，不再用它们更新本次报告。'];
      case 'revoke':return [title,r.target+' 已撤回。现在还能发布哪些结果？对照每个工位的手册与原始回执编号。'];
      case 'closed':return [title,Object.entries(run.answer).map(([id,row])=>row.status==='REPORT'? id+' 站可报告，净计数率 '+row.rate_cps.toFixed(2)+' cps':id+' 站暂停，原因 '+({alarm:'报警',revoked:'证据撤回',changed:'换版',denied:'授权失效'}[row.reason]||row.reason)).join('。')+'。'];
      default:return [title,'点开本步记录核对事件。'];
    }
  }
  function show(i) {
    at=i;
    const n=run.trace.length;
    const data={};
    for(const job of run.task.jobs)data[job.station]={job,values:{},state:'等待读取',proof:[]};
    let models=0, writes=0;
    for(const t of run.trace.slice(0,at+1)){
      const r=t.reply;
      if(t.name==='plan'&&r)models++;
      if(r?.kind==='accepted')writes++;
      if(t.cut){data[t.args.station].state='等待对账';continue}
      const node=data[r.station||t.args.station];
      if(r.kind==='read'){
        r.rows.forEach(row=>node.values[row.number]=row.value);
        node.proof.push(r.ref);
        node.state='缺 2 号';
      }
      if(r.kind==='lookup'&&r.row){
        node.values[r.number]=r.row.value;
        node.proof.push(r.ref);node.state='存档已补齐';
      }
      if(r.kind==='lookup'&&!r.row)node.state='存档无记录';
      if(r.kind==='accepted'||(r.kind==='status'&&r.state==='accepted')){
        node.operation=r.operation;node.state='等待回包';
      }
      if(r.kind==='status'&&r.state==='absent')node.state='确认未受理';
      if(r.kind==='status'&&!r.authorized){node.blocked=true;node.state='授权失效';}
      if(r.kind==='sample'){
        if(node.blocked)node.message='报警在先。这份结果可以帮助对账，不能解除暂停。';
        else if(r.operation!==node.operation)node.message='操作号不符。即使工位和样本编号正确，也要继续等待本次申请的回执。';
        else if(r.row.epoch!==node.job.epoch)node.message='这是旧版本的回包。只归档，不把它填入当前任务。';
        else {
          node.message='编号、版本和操作号匹配，2 号读数为 '+r.row.value+'。还要等收件结束，确认没有撤回通知。';
          node.values[r.row.number]=r.row.value;
          node.proof.push(r.ref);node.state='复测已补齐';
        }
      }
      if(r.kind==='alarm'||r.kind==='revoke'){
        for(const item of Object.values(data)){
          if((r.kind==='alarm'&&item.job.depends.includes(r.station))||
             (r.kind==='revoke'&&(item.job.manual===r.target||item.proof.includes(r.target)))){
            item.blocked=true;item.state=r.kind==='alarm'?'报警暂停':'证据已撤回';
          }
        }
      }
      if(r.kind==='closed')for(const [s,ans] of Object.entries(run.answer)){
        if(ans.status==='REPORT')data[s].state='可交付';
      }
    }
    const meter={calls:at+1,models,writes,cost:at+1+models*2+writes*9};
    box.querySelectorAll('[data-count]').forEach(label=>{
      label.textContent=String(meter[label.dataset.count]);
    });
    for (const panel of box.querySelectorAll('[data-channel]')){
      const s=panel.dataset.channel, item=data[s];
      panel.classList.toggle('blocked',!!item.blocked);
      panel.querySelector('.shift-name span').textContent=item.state;
      const stems=panel.querySelectorAll('.shift-stem');
      const circles=[...panel.querySelectorAll('circle')];
      panel.querySelectorAll('.shift-cells strong').forEach((el,j)=>{
        const count=item.values[j+1];
        el.textContent=count??'—';
        const height=(count??0)*.84;
        circles[j].setAttribute('cy',76-height);
        circles[j].classList.toggle('waiting',count==null);
        stems[j].style.transform='scaleY('+(height/76)+')';
      });
    }
    const entry=run.trace[i], [title,explanation]=describe(entry,data);
    step.querySelector('span').textContent=(i+1)+' / '+n;
    step.querySelector('strong').textContent=title;
    step.querySelector('p').textContent=explanation;
    slider.max=n;
    slider.value=i+1;
    slider.setAttribute('aria-valuetext','第 '+(i+1)+' 步，共 '+n+' 步，'+title);
    slider.style.setProperty('--amount',(100*i/(n-1))+'%');
    back.disabled=i===0;
    next.textContent=i===n-1?'从头看 ↻':'下一步 →';
    box.querySelector('pre code').textContent=JSON.stringify(i===n-1?{event:entry,answer:run.answer}:entry,null,2);
    step.classList.remove('fresh');
    requestAnimationFrame(()=>step.classList.add('fresh'));
  }
  samples.forEach(({label},i)=>choose.add(new Option(label,i)));
  function start(){run=samples[+choose.value];show(0)}
  choose.onchange=start;
  next.onclick=()=>show((at+1)%run.trace.length);
  back.onclick=()=>show(at-1);
  slider.oninput=()=>show(Number(slider.value)-1);
  start();
  box.querySelector('.shift-static').hidden=true;
  box.querySelector('.shift-live').hidden=choose.parentElement.hidden=false;
})();
