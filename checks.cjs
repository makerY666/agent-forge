'use strict';

const checks = require('./checks.json');
const escape = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const order = [1,2,0,0,2,1,0,1,2,1,0,2,2,0,1,1,2,0,1,0,2,1];

module.exports = function check(index, chapter) {
  const {title, rounds, reflect, rubric, hint} = checks[index];
  if (rounds.length !== 2 || checks[index].chapter !== chapter.number) throw Error('Review target: '+index);

  const questions = rounds.map(({stem, correct, explain, distractors}, i) => {
    const lesson = rounds[i].lesson || checks[index].lesson;
    const review = chapter.toc.find(t=>t.text.startsWith(lesson+' '));
    if(!review)throw Error('Review target: '+lesson);
    const items = distractors.slice();
    const at = i ? order[(index+7)%order.length] : order[index];
    items.splice(at, 0, [correct, '']);
    if (new Set(items.map(x => x[0])).size !== 3 || items.filter(x => x[1]).length !== 2)
      throw Error('Choice check failed '+index);
    return `<div class="check-round" data-round="${i}">
      <p class="check-stage">${i?'02　改变条件':'01　先做判断'}</p>
      <p id="prompt-${i}" class="check-stem" tabindex="-1">${escape(stem)}</p>
      <form aria-labelledby="prompt-${i}" autocomplete="off">
        <fieldset aria-labelledby="prompt-${i}" disabled>
          ${items.map(([label,note], n)=>`<label class="answer-item">
            <input name="choice" type="radio" value="${n}" data-answer="${label===correct}" data-note="${escape(note)}">
            <span>${escape(label)}</span></label>`).join('')}
        </fieldset>
        <div class="think" hidden>
          <label for="thought-${i}">${i?'条件改变后，依据有什么不同？':escape(hint)}<small>可以口述，或写在这里。草稿不保存。</small></label>
          <textarea id="thought-${i}" rows="2" placeholder="写下关键一步或算式（选填）"></textarea>
          <button type="submit" class="check-go">核对答案</button><span class="need-choice" role="status"></span>
        </div>
        <div data-reason tabindex="-1" hidden><strong></strong><p class="diagnosis"></p>
          <p>${escape(explain)}</p>
          <a href="#${review.id}" class="review-link">回看 ${lesson} 节</a>
        </div>
      </form>
      <details class="fallback-answer"><summary>核对判断</summary><strong>${escape(correct)}</strong><p>${escape(explain)}</p></details>
    </div>`;
  }).join('');
  return `<section id="check" class="checkpoint" data-chapter="${chapter.number}" aria-labelledby="check-title">
    <header class="check-head"><span>章末自测</span><span class="check-score" aria-live="polite"></span></header>
    <h2 id="check-title">${escape(title)}</h2>
    ${questions}
    <div class="reflect">
      <p class="check-stage">03　讲给同伴听</p>
      <p>${escape(reflect)}</p>
      <details><summary>对照推理要点</summary><p>${escape(rubric)}</p></details>
      <p class="check-finish" role="status"></p>
      <button type="button" class="check-retry" hidden>再做一次</button>
    </div>
  </section>`;
};
