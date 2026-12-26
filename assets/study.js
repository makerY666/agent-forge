// Reading, attempting a problem and passing a project check are different records.
// No draft, API data, or exported report is written to browser storage.
(() => {
  'use strict';
  const memory = new Map();
  function read(key) {
    try {
      return JSON.parse(localStorage.getItem(key) || 'null') ?? memory.get(key);
    } catch { return memory.get(key); }
  }
  function save(key, value) {
    memory.set(key, value);
    try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
  }
  const chapterKey = n => 'af_quiz_2_' + n;
  const projectKey = n => 'af_project_1_' + n;
  const fields = [...document.querySelectorAll('[data-commit]')];
  function refresh() {
    const all = Array.from({length:22},(_,i)=>String(i).padStart(2,'0'));
    const completed = all.filter(n => read(chapterKey(n))?.rounds === 2);
    const practiced = [1,2,3,4,5,6].filter(n => read(projectKey(n)) === true);
    for(const el of document.querySelectorAll('[data-tracker]')){
      const name = el.dataset.tracker;
      el.textContent = name==='quiz' ? '自测 '+completed.length+' / 22'
        : name==='project' ? '项目自评 '+practiced.length+' / 6'
        : (read(projectKey('exam')) === true ? '换题已通过（自评）' : '独立答辩');
    }
    for (const row of document.querySelectorAll('.chapter-row')) {
      const n = row.dataset.chapter.slice(0,2);
      row.classList.toggle('checked-once', completed.includes(n));
      const badge = row.querySelector('.quiz-indicator');
      if (badge) badge.hidden=!completed.includes(n);
    }
    for(const link of document.querySelectorAll('[data-stop]')){
      const done=read(projectKey(link.dataset.stop))===true;
      link.classList.toggle('finished',done);
      const stamp=link.querySelector('.project-stamp');
      if(stamp)stamp.hidden=!done;
    }
    for(const item of fields) item.checked=read(projectKey(item.dataset.commit))===true;
  }
  fields.forEach(item=>{
    item.addEventListener('change',()=>{
      save(projectKey(item.dataset.commit),item.checked);
      refresh();
    });
    item.closest('label').hidden=false;
  });
  addEventListener('storage',refresh);
  addEventListener('pageshow',refresh);
  refresh();

  const quiz = document.querySelector('#check.checkpoint');
  if (!quiz) return;
  const key = chapterKey(quiz.dataset.chapter);
  const rounds = [...quiz.querySelectorAll('.check-round')];
  const reflect = quiz.querySelector('.reflect');
  const score = quiz.querySelector('.check-score');
  const end = quiz.querySelector('.check-finish');
  const retry = quiz.querySelector('.check-retry');
  const results = [];
  const returnToTest=document.createElement('a');
  returnToTest.className='return-to-test';
  returnToTest.hidden=true;
  returnToTest.href='#check';
  document.body.append(returnToTest);
  const bring = node => {
    node.focus({preventScroll:true});
    const rect = node.getBoundingClientRect();
    if (rect.top < 120 || rect.bottom > innerHeight - 64) node.scrollIntoView({block:'start'});
  };
  const previous = read(key);
  function reset(shuffle) {
    results.length = 0;
    reflect.hidden = true;
    reflect.querySelector('details').open=false;
    end.textContent = '';
    score.textContent = shuffle ? '重新作答' : previous?.rounds===2 ? '上次选对 '+previous.correct+' / 2' : '两次判断 · 一次复述';
    rounds.forEach((box,i)=>{
      box.hidden = i!==0;
      const form = box.querySelector('form');
      form.reset();
      const options = form.querySelector('fieldset');
      options.disabled=false;
      if (shuffle) {
        const labels = [...options.children];
        for (let j=labels.length-1;j>0;j--) {
          const k=Math.floor(Math.random()*(j+1));
          [labels[j],labels[k]]=[labels[k],labels[j]];
        }
        options.append(...labels);
      }
      box.querySelector('.think').hidden=false;
      box.querySelector('.need-choice').textContent='';
      box.querySelector('[data-reason]').hidden=true;
      box.querySelector('.fallback-answer').hidden=true;
      box.querySelector('textarea').readOnly=false;
    });
    if(shuffle){
      rounds[0].querySelector('.check-stem').focus({preventScroll:true});
      rounds[0].scrollIntoView({block:'start'});
    }
  }
  for(const [i,box] of rounds.entries()){
    box.querySelector('.review-link, [data-reason] a')?.addEventListener('click',e=>{
      if(e.altKey||e.metaKey||e.shiftKey||e.ctrlKey)return;
      returnToTest.hidden=false;
      returnToTest.textContent=results.length===1?'继续第 2 题 →':'回到自测 →';
      if(e.detail===0)requestAnimationFrame(()=>returnToTest.focus({preventScroll:true}));
    });
    returnToTest.onclick=e=>{
      e.preventDefault();
      returnToTest.hidden=true;
      history.replaceState(history.state,'','#check');
      const target=results.length<2?rounds[results.length].querySelector('.check-stem'):reflect;
      target.tabIndex=-1;
      target.focus({preventScroll:true});
      (target.closest('.check-round')||target).scrollIntoView({block:'start'});
    };
    const form=box.querySelector('form');
    const options=form.querySelector('fieldset');
    const error=form.querySelector('.need-choice');
    const feedback=form.querySelector('[data-reason]');
    form.addEventListener('change',()=>{error.textContent=''});
    form.onsubmit=e=>{
      e.preventDefault();
      if(options.disabled||results.length!==i)return;
      const chosen=options.querySelector('input:checked');
      if(!chosen){
        error.textContent='请先选一项。';
        options.querySelector('input').focus();
        return;
      }
      const good=chosen.dataset.answer==='true';
      results.push(good);
      options.disabled=true;
      const correct=options.querySelector('[data-answer=true]').nextElementSibling.textContent;
      feedback.dataset.good=String(good);
      feedback.querySelector('strong').textContent=good?'判断正确':'再看这一步';
      feedback.querySelector('.diagnosis').textContent=good?'':chosen.dataset.note+'　参考判断为“'+correct+'”。';
      feedback.querySelector('.diagnosis').hidden=good;
      feedback.hidden=false;
      form.querySelector('textarea').readOnly=true;
      form.querySelector('.think').hidden=!form.querySelector('textarea').value.trim();
      form.querySelector('button').hidden=true;
      score.textContent='已核对 '+results.length+' / 2';
      if(i===0){
        rounds[1].hidden=false;
      }else{
        reflect.hidden=false;
        const correctCount=results.filter(Boolean).length;
        save(key,{rounds:2,correct:correctCount,first:read(key)?.first??correctCount});
        end.textContent='本次选对 '+correctCount+' / 2。分数只统计两次判断，理由请按上面的要点自查。';
        refresh();
      }
      bring(feedback);
    };
  }
  retry.onclick=()=>{
    returnToTest.hidden=true;
    quiz.querySelectorAll('button[type=submit]').forEach(btn=>btn.hidden=false);
    reset(true);
  };
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry])=>{
      if(entry.isIntersecting)returnToTest.hidden=true;
    }).observe(quiz);
  }
  retry.hidden=false;
  reset(false);
  quiz.dataset.ready='true';
})();
