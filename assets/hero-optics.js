// Two outputs of an ideal balanced interferometer. One moving sample, one phase.
(() => {
  const byId=id=>document.getElementById(id);
  const host=byId('hero-canvas-stage');
  if (!host) return;
  const phase=byId('phase'),toggle=byId('hero-motion-toggle');
  const value=(a,sign)=>.5+sign*.4*Math.cos(a*Math.PI/180);
  const X=a=>28+424*a/360, Y=v=>178-164*v;
  const arms=[1,-1].map((sign,i)=>{
    const n=i+1;
    byId('wave'+n).setAttribute('d',Array.from({length:181},(_,j)=>
      (j?'L':'M')+X(2*j).toFixed(2)+' '+Y(value(2*j,sign)).toFixed(2)).join(' '));
    return {sign,spot:byId('spot'+n),out:byId('beam'+n)};
  });
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let angle=40,play=!reduced.matches, visible=true,frame,then;
  function render(){
    const a=Math.round(angle);
    phase.value=a;
    byId('degrees').value=a+'°';
    byId('cursor').setAttribute('transform','translate('+X(a)+' 0)');
    for(const {sign,spot,out} of arms) {
      const intensity=value(a,sign);
      spot.setAttribute('cx',X(a));
      spot.setAttribute('cy',Y(intensity));
      out.textContent=intensity.toFixed(2);
    }
    byId('observation').textContent=play?'拖动标尺，看两路强度怎样交换。':
      a%180===90?'两路相等，条纹仍有明暗变化。':'两路之和为 1。试试相位相差 180° 的两个位置。';
  }
  function tick(t){
    if(then===undefined)then=t;
    if(t-then>=32){
      angle=(angle+Math.min(90,t-then)*.024)%360;
      then=t;render();
    }
    frame=requestAnimationFrame(tick);
  }
  function update(){
    cancelAnimationFrame(frame);then=undefined;
    toggle.textContent=play?'暂停':'播放';
    toggle.setAttribute('aria-label',play?'暂停扫描':'播放扫描');
    toggle.setAttribute('aria-pressed',String(!play));
    if(play&&visible&&!document.hidden) frame=requestAnimationFrame(tick);
    render();
  }
  toggle.onclick=()=>{play=!play;update()};
  phase.oninput=()=>{angle=+phase.value;play=false;update()};
  byId('balance').onclick=()=>{angle=90;play=false;update()};
  document.addEventListener('visibilitychange',update);
  reduced.addEventListener('change',()=>{if(reduced.matches){play=false;update()}});
  if('IntersectionObserver' in window) new IntersectionObserver(([item])=>{visible=item.isIntersecting;update()}).observe(host);
  update();
  host.querySelectorAll('.signal-controls,.signal-hint').forEach(el=>el.hidden=false);
})();
