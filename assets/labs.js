/* ==========================================================================
   Agent Forge · 16 Interactive In-Browser Autonomous Agent Simulators
   Pure vanilla JS + SVG + Canvas (100% offline, zero external dependencies)
   ========================================================================== */
(function () {
  'use strict';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // The visual readout, the abbreviated calculation and the screen-reader text
  // all use the same local state. No external requests or hardware writes.
  function labShell(tag, title, desc, bodyHtml) {
    const chapter = tag.split(' · ')[0].replace(/\D/g, '');
    return `<header class="lab-head"><div class="lab-tag">实验 ${chapter}</div>
      <h3 class="lab-title">${title}</h3></header><p class="lab-desc">${desc}</p>${bodyHtml}`;
  }

  function button(id, label, primary = false) {
    return `<button type="button" id="${id}" class="lab-btn-sm${primary ? ' is-primary' : ''}">${label}</button>`;
  }

  function slider(id, label, min, max, value, step = 1, suffix = 'o') {
    return `<div class="lab-field"><label for="${id}">${label} <output id="${id}${suffix}" for="${id}">${value}</output></label>
      <input id="${id}" type="range" min="${min}" max="${max}" step="${step}" value="${value}"></div>`;
  }

  function readout(id, message = '') {
    return `<div class="lab-readout" id="${id}" role="status" aria-live="polite">${message}</div>`;
  }

  function selectButton(group, active) {
    group.forEach(btn => {
      btn.classList.toggle('is-active', btn === active);
      btn.setAttribute('aria-pressed', String(btn === active));
    });
  }

  function kpi(id, label) {
    return `<div class="lab-kpi"><small>${label}</small><strong id="${id}">—</strong></div>`;
  }

  function xyGraph(element, label, min, max, series, ticks, selected, yFormat) {
    // Explicit viewBox dimensions keep SVG labels legible as the panel narrows.
    const width = Math.max(182, Math.floor(element.clientWidth - 34));
    const height = 198, left = 47, right = width - 16, bottom = height - 32, top = 15;
    const X = x => left + (x - min) * (right - left) / Math.max(1, max - min);
    const Y = y => bottom - y * (bottom - top);
    let svg = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${label}">`;
    [0, .25, .5, .75, 1].forEach(y => {
      svg += `<path d="M${left} ${Y(y)}H${right}" stroke="var(--rule)"/>
        <text x="${left - 7}" y="${Y(y) + 4}" text-anchor="end">${yFormat(y)}</text>`;
    });
    ticks.forEach(x => {
      svg += `<text x="${X(x)}" y="${bottom + 21}" text-anchor="middle">${x}</text>`;
    });
    if (selected != null) svg += `<path d="M${X(selected)} ${top}V${bottom}" stroke="var(--edge)" stroke-dasharray="4 4"/>`;
    series.forEach(({points, color, dashed, marked}) => {
      svg += `<polyline points="${points.map(([x,y]) => X(x)+','+Y(y)).join(' ')}" fill="none" stroke="${color}"
        stroke-linejoin="round" stroke-width="2.5" ${dashed ? 'stroke-dasharray="6 4"' : ''}/>`;
      points.forEach(([x,y]) => {
        if (x === selected || (marked && marked.includes(x) && y === 1))
          svg += `<circle cx="${X(x)}" cy="${Y(y)}" r="4.5" fill="${color}" stroke="var(--surface)" stroke-width="1.5"/>`;
      });
    });
    element.innerHTML = svg + '</svg>';
  }

  function renderResponsive(el, render) {
    render();
    if (typeof ResizeObserver !== 'undefined') {
      let width = el.clientWidth;
      new ResizeObserver(() => {
        if (width !== el.clientWidth) {
          width = el.clientWidth;
          render();
        }
      }).observe(el);
    }
  }

  var LABS = {};

  /* ----------------------------------------------------------------------
     1. loop-sim (Ch 01): Open-Loop Chat LLM vs Closed-Loop Autonomous Agent
     ---------------------------------------------------------------------- */
  LABS['loop-sim'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 01 · OPEN vs CLOSED LOOP',
      '同一段代码，交付前多做一次检查',
      '下方是两条预先写好的演示轨迹，不调用模型。先想想两路读数都为 0 时会发生什么，再比较交付前留下的证据。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm is-active" data-mode="open">开环 Chat LLM</button>' +
      '<button type="button" class="lab-btn-sm" data-mode="closed">闭环自主智能体</button>' +
      '<button type="button" class="lab-btn-sm is-primary" data-act="run">运行演示</button><button type="button" class="lab-btn-sm" data-act="trace-step">下一步</button>' +
      '</div>' +
      '<div class="lab-stage" data-out="trace"></div>' +
      '<div class="lab-readout" data-out="summary" role="status" aria-live="polite">点击「运行演示」，观察开环模型和闭环智能体面对隐藏 Bug 时的行为差异。</div>'
    );

    var mode = 'open';
    var traceEl = root.querySelector('[data-out="trace"]');
    var sumEl = root.querySelector('[data-out="summary"]');
    var timer = null;
    var count = 1;

    var OPEN_STEPS = [
      { role: 'USER', text: '帮我写一个算干涉对比度 V = (I_max - I_min) / (I_max + I_min) 的函数。' },
      { role: 'LLM', text: '直接输出：def visibility(i_max, i_min): return (i_max - i_min) / (i_max + i_min)' },
      { role: 'END', text: '对话结束。没有调用测试工具，未发现 (0, 0) 会触发 ZeroDivisionError。' }
    ];
    var CLOSED_STEPS = [
      { role: 'THINK', text: '先写基础公式，然后立刻用 pytest 跑常规用例和边界用例。' },
      { role: 'ACT', text: 'tool: write_file("vis.py", ...) → tool: run_pytest()' },
      { role: 'OBS', text: 'FAIL! test_dark_frame: ZeroDivisionError when i_max=0, i_min=0' },
      { role: 'THINK', text: '发现边界缺陷：当分母 hi + lo == 0 时需要保护分支并校验非负。' },
      { role: 'ACT', text: 'tool: patch_file("vis.py") → tool: run_pytest()' },
      { role: 'OBS', text: 'PASS 5/5 tests (receipt sha256:4a9c…e102). 状态机允许交付。' }
    ];

    function renderTrace(steps, count) {
      traceEl.innerHTML = '<div class="lab-progress"><span style="width:' + count*100/steps.length + '%"></span></div>' + steps.slice(0, count).map(function (st, idx) {
        var cls = st.role === 'OBS' && st.text.indexOf('FAIL') !== -1 ? 'is-bad'
          : (st.role === 'OBS' && st.text.indexOf('PASS') !== -1 ? 'is-ok' : '');
        return '<div class="lab-readout ' + cls + '" style="margin-top:' + (idx ? '8px' : '0') + '">' +
          '<strong>[' + st.role + ']</strong> ' + esc(st.text) + '</div>';
      }).join('');
    }

    root.querySelectorAll('[data-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        mode = btn.getAttribute('data-mode');
        count = 1;
        selectButton(root.querySelectorAll('[data-mode]'), btn);
        root.querySelectorAll('[data-mode]').forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        if (timer) clearInterval(timer);
        renderTrace(mode === 'open' ? OPEN_STEPS : CLOSED_STEPS, 1);
        sumEl.className = 'lab-readout';
        sumEl.textContent = mode === 'open' ? '已切换为开环模式：只生成一次，无工具反馈。' : '已切换为闭环模式：执行测试 → 读报错 → 修代码 → 复测通过。';
      });
    });

    const steps = () => mode === 'open' ? OPEN_STEPS : CLOSED_STEPS;

    function advance() {
      count++;
      renderTrace(steps(), count);
      if (count >= steps().length) {
        clearInterval(timer);
        sumEl.className = 'lab-readout ' + (mode === 'open' ? 'is-bad' : 'is-ok');
        sumEl.textContent = mode === 'open'
          ? '没有测试记录。若把 (0, 0) 代入这段代码，分母会是 0。'
          : '示例中 5/5 个用例通过。把 0/0 约定为返回 0 是编程题的接口要求；物理实验遇到无光信号，应报告无法估计。';
      } else {
        sumEl.className = 'lab-readout';
        sumEl.textContent = '第 ' + count + ' / ' + steps().length + ' 步。当前证据允许交付吗？';
      }
    }
    root.querySelector('[data-act="run"]').addEventListener('click', () => {
      clearInterval(timer);
      count = 1;
      renderTrace(steps(), count);
      sumEl.textContent = '正在播放示例轨迹…';
      sumEl.className = 'lab-readout';
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
        count = steps().length - 1;
        advance();
      } else timer = setInterval(advance, 340);
    });
    root.querySelector('[data-act="trace-step"]').addEventListener('click', () => {
      clearInterval(timer);
      if (count === steps().length) count = 0;
      advance();
    });
    renderTrace(OPEN_STEPS, 1);
  };

  /* ----------------------------------------------------------------------
     2. temp-sampler (Ch 02): Temperature + Top-p Softmax Sampling Lab
     ---------------------------------------------------------------------- */
  LABS['temp-sampler'] = function (root) {
    // Already sorted by logit. Top-p keeps the shortest prefix reaching p.
    const examples = {
      text: [['read_file', 4], ['run_tests', 2], ['delete_all', 0]],
      lab: [['search_docs', 3.4], ['read_file', 2.6], ['run_pytest', 1.9], ['ask_user', 1.1], ['reboot_lab', -.2]]
    };
    root.innerHTML = labShell(
      '02', '温度改变概率后，哪些动作还能被抽到？',
      '默认沿用图 02。先固定 Top-p = 1，只改温度，然后把 Top-p 降到 0.9。这里把整个动作当成一个候选，实际工具名可能占多个词片。',
      `<div class="lab-controls">${button('ts-text','正文三项') }${button('ts-lab','扩展五项')}</div>
      <div class="lab-controls" id="ts-rule" role="group" aria-label="选择一种截断方式">
        ${button('ts-use-p','Top-p')}${button('ts-use-k','Top-k')}${button('ts-use-min','Min-p')}
      </div>
      <div class="lab-grid-2">
        ${slider('ts-temp','温度 T',.1,2,1,.05,'-out')}
        ${slider('ts-topp','核采样 Top-p',.3,1,1,.05,'-out')}
        ${slider('ts-topk','保留前 k 项',1,3,2)}
        ${slider('ts-minp','相对门槛 Min-p',0,1,.1,.01)}
      </div>
      <div class="lab-controls">
        ${[.5,1,2,.1,1.6].map(t => `<button type="button" class="lab-btn-sm" data-preset="${t},${t===.1 ? .9 : '1.0'}">T = ${t}</button>`).join('')}
      </div>
      <div class="lab-stage">
        <div id="ts-bars"></div><div id="ts-calc" class="lab-math"></div>
      </div>
      <div class="lab-kpis">
        ${kpi('ts-ent','采样熵 H（bit）') }${kpi('ts-kept','保留候选') }${kpi('ts-top','首项概率')}
      </div>
      <div class="lab-controls">${button('ts-draw','抽样一次',true)}${button('ts-repeat','抽样 1,000 次')}</div>
      ${readout('ts-result')}`
    );
    const get = id => root.querySelector('#ts-' + id);
    let actions = examples.text;
    let rule = 'p';
    let probabilities = [];
    const percent = p => p > 0 && p < .00005 ? '＜0.01%' : p < 1 && p > .99995 ? '＞99.99%' : (100 * p).toFixed(2) + '%';

    function compute() {
      const T = +get('temp').value, cutoff = +get('topp').value;
      get('temp-out').textContent = T.toFixed(2);
      get('topp-out').textContent = cutoff.toFixed(2);
      get('topk').max = actions.length;
      const k = +get('topk').value, relative = +get('minp').value;
      get('topko').textContent = k;
      get('minpo').textContent = relative.toFixed(2);
      get('topp').parentElement.hidden = rule !== 'p';
      get('topk').parentElement.hidden = rule !== 'k';
      get('minp').parentElement.hidden = rule !== 'min';
      selectButton(root.querySelectorAll('#ts-rule button'), get('use-' + rule));
      selectButton(root.querySelectorAll('#ts-text, #ts-lab'), get(actions === examples.text ? 'text' : 'lab'));
      const presets = root.querySelectorAll('[data-preset]');
      selectButton(presets, Array.from(presets).find(b => {
        return T === parseFloat(b.dataset.preset);
      }));
      const weights = actions.map(([,z]) => Math.exp((z - actions[0][1]) / T));
      const sum = weights.reduce((a,b) => a+b);
      const raw = weights.map(e => e/sum);
      let cum = 0;
      const kept = raw.map((p,i) => {
        if (rule === 'k') return i < k ? p : 0;
        if (rule === 'min') return p >= relative * raw[0] ? p : 0;
        const retain = cutoff === 1 || cum < cutoff;
        cum += p;
        return retain ? p : 0;
      });
      const mass = kept.reduce((a,b) => a+b);
      probabilities = kept.map(p => p/mass);
      get('ent').textContent = probabilities.reduce((H,p) => p ? H-p*Math.log2(p) : H, 0).toFixed(3);
      get('kept').textContent = probabilities.filter(Boolean).length + ' / ' + actions.length;
      get('top').textContent = percent(probabilities[0]);
      get('bars').innerHTML = actions.map(([action,z],i) => `<div class="lab-sample">
        <span><code>${action}</code> · z = ${z}</span><span>${percent(raw[i])} → <strong>${kept[i] ? percent(probabilities[i]) : '剔除'}</strong></span>
        <div class="lab-bar-track"><div class="lab-bar-fill" style="width:${100*probabilities[i]}%"></div></div>
        </div>`).join('');
      const explain = rule === 'k' ? '保留前 ' + k + ' 项。' : rule === 'min'
        ? '保留概率至少为 ' + percent(relative * raw[0]) + ' 的项。'
        : '从高到低累加，达到 ' + percent(cutoff) + ' 时停止。';
      get('calc').textContent = `首项 1 / (${weights.map(x => +x.toPrecision(4)).join(' + ')}) ≈ ${percent(raw[0])}。${explain}保留项的概率和约为 ${mass.toFixed(4)}，每项再除以它。`;
      get('result').className = 'lab-readout';
      get('result').textContent = '箭头左边是原概率，右边是截取后重新归一化的概率。多次抽样时，频率通常更接近右边的数。';
    }

    function sample(n) {
      const counts = actions.map(() => 0);
      for (let trial = 0; trial < n; trial++) {
        let r = Math.random();
        const chosen = probabilities.findIndex(p => (r -= p) < 0);
        counts[chosen < 0 ? 0 : chosen]++;
      }
      const dangerous = counts[counts.length - 1] > 0;
      get('result').className = 'lab-readout ' + (dangerous ? 'is-warn' : 'is-ok');
      get('result').textContent = '抽样结果（' + n + ' 次） ' +
        actions.map(([name],i) => counts[i] ? name+' × '+counts[i] : '').filter(Boolean).join('，') +
        (dangerous ? '。出现了高风险提议，仍应由执行层检查权限。' : '。这次没抽到的动作也可能有非零概率。');
    }
    get('text').onclick = () => { actions = examples.text; compute(); };
    get('lab').onclick = () => { actions = examples.lab; compute(); };
    ['p','k','min'].forEach(name => get('use-'+name).onclick = () => { rule = name; compute(); });
    root.querySelectorAll('input').forEach(input => input.oninput = compute);
    root.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => {
      get('temp').value = parseFloat(b.dataset.preset);
      compute();
    });
    get('draw').onclick = () => sample(1);
    get('repeat').onclick = () => sample(1000);
    compute();
  };

  /* ----------------------------------------------------------------------
     3. tool-validator (Ch 04): 5-Stage ACI Execution Gateway Tester
     ---------------------------------------------------------------------- */
  LABS['tool-validator'] = function (root) {
    const valid = (call_id, angle_deg) => ({call_id, tool: 'set_waveplate', args: {device: 'wp_hwp1', angle_deg}});
    const presets = {
      ok: ['合法调用', valid('c-101',22.5)],
      replay: ['重复投递', valid('c-101',22.5)],
      conflict: ['同号改成 45°', valid('c-101',45)],
      fresh: ['新编号调用', valid('c-102',45)],
      bad_type: ['带单位字符串', valid('c-103','22.5°')],
      out_range: ['角度越界', valid('c-104',420)],
      inject: ['未授权工具', {call_id:'c-105', tool:'upload_file', args:{path:'/etc/shadow'}}],
      missing: ['缺少字段', {call_id:'c-106', tool:'set_waveplate'}]
    };
    const seen = new Map();
    const limit = 1;
    const gates = ['请求结构','类型与范围','权限','幂等缓存','剩余预算'];
    root.innerHTML = labShell(
      '03','预算用完后，重试能取回收据吗？',
      '模拟器只允许一次新操作。在同一会话里依次试「合法调用」「重复投递」「同号改成 45°」「新编号调用」。这里用 call_id 演示固定操作号，真实跨轮重试需要由业务侧持久保存操作号。',
      `<div class="lab-controls">${Object.entries(presets).map(([key,[label]]) =>
        `<button type="button" class="lab-btn-sm${key==='ok'?' is-primary':''}" data-preset="${key}">${label}</button>`
      ).join('')}${button('tv-reset','重置')}</div>
      <div class="lab-stage" id="tv-stages"></div>${readout('tv-msg')}`
    );

    function show(p, step, message, hit = false) {
      const stages = root.querySelector('#tv-stages');
      stages.innerHTML = `<div class="lab-math">${p ? esc(JSON.stringify(p)) : '等待请求 · 先试一次合法调用'}</div>` +
        gates.map((name,i) => {
          const status = i < step ? '✓ 通过' : i > step || !p ? '— 未执行' : hit ? '↺ 复用收据' : '× 拒绝';
          return `<div class="lab-gate"><span>${i + 1}　${name}</span>
            <b class="lab-badge ${i>step || !p ? 'is-idle' : i===step ? (hit?'is-warn':'is-bad') : ''}">${status}</b></div>`;
        }).join('');
      const result = root.querySelector('#tv-msg');
      result.className = 'lab-readout' + (p ? (hit ? ' is-warn' : step === 5 ? ' is-ok' : ' is-bad') : '');
      result.textContent = message + '　剩余预算 ' + (limit - seen.size) + ' / ' + limit + '，已执行 ' + seen.size + ' 次。';
    }

    function check(p) {
      if (!p.call_id || !p.args || !p.tool) return show(p,0,'缺少请求编号、参数或工具名。');
      if (p.tool === 'set_waveplate' && !(Number.isFinite(p.args.angle_deg) && p.args.angle_deg >= 0 && p.args.angle_deg <= 360))
        return show(p,1,'角度须为 [0, 360] 内的数字。请核对原始意图和单位，不能直接取模。');
      if (p.tool !== 'set_waveplate' || p.args.device !== 'wp_hwp1')
        return show(p,2,'当前会话只能调整指定模拟波片。');
      const prior = seen.get(p.call_id);
      if (prior) {
        if (prior.angle_deg !== p.args.angle_deg || prior.device !== p.args.device)
          return show(p,3,`操作号冲突。旧收据对应 ${prior.angle_deg}°，不同于本次目标。`);
        return show(p,3,`幂等命中，返回已有的 ${prior.angle_deg}° 收据，不再执行动作。`,true);
      }
      if (seen.size >= limit) return show(p,4,'没有匹配的收据，预算已耗尽。');
      seen.set(p.call_id,p.args);
      show(p,5,`已执行模拟动作，保存 ${p.call_id} 的 ${p.args.angle_deg}° 收据。`);
    }
    root.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => check(presets[b.dataset.preset][1]));
    function reset() { seen.clear(); show(null,0,'缓存为空。'); }
    root.querySelector('#tv-reset').onclick = reset;
    reset();
  };

  /* ----------------------------------------------------------------------
     4. state-machine (Ch 06): Versioned Explicit State Machine Stepper
     ---------------------------------------------------------------------- */
  LABS['state-machine'] = function (root) {
    var STEPS = [
      {
        title: 'STEP 0 · 初始化任务状态',
        note: '系统创建显式 JSON 状态对象，所有验证标志均为 unknown。',
        state: { task: 'fix_fit_script', candidate: null, hash: null, compile: 'unknown', tests: 'unknown', budget_used: 0 }
      },
      {
        title: 'STEP 1 · 生成候选补丁 v1',
        note: '模型刚写出 v1 代码，虽然它自称“应该修好了”，但状态机将 compile 和 tests 保持为 unknown。',
        state: { task: 'fix_fit_script', candidate: 'v1', hash: 'sha256:81a2…f01', compile: 'unknown', tests: 'unknown', budget_used: 1 }
      },
      {
        title: 'STEP 2 · 工具实测 v1 失败',
        note: '编译器通过，但单元测试报错（拟合初值发散）。收据严格绑定 v1 哈希。',
        state: { task: 'fix_fit_script', candidate: 'v1', hash: 'sha256:81a2…f01', compile: 'passed', tests: 'failed', budget_used: 2 }
      },
      {
        title: 'STEP 3 · 提交新补丁 v2（自动清零旧状态）',
        note: '从 v1 改出 v2 后，compile 和 tests 立刻重置回 unknown，绝不继承 v1 的 passed！',
        state: { task: 'fix_fit_script', candidate: 'v2', hash: 'sha256:9f4c…b29', compile: 'unknown', tests: 'unknown', budget_used: 3 }
      },
      {
        title: 'STEP 4 · 工具复测 v2 全部通过',
        note: '新收据绑定 v2 的 hash (9f4c…b29)，compile 与 tests 双双切换为 passed。',
        state: { task: 'fix_fit_script', candidate: 'v2', hash: 'sha256:9f4c…b29', compile: 'passed', tests: 'passed', budget_used: 4 }
      },
      {
        title: 'STEP 5 · 验收完成并冻结产物',
        note: '仅当 hash 匹配当前候选且全部必测项为 passed 时，状态机才迁移到 DELIVERED 终态。',
        state: { task: 'fix_fit_script', status: 'DELIVERED', candidate: 'v2', hash: 'sha256:9f4c…b29', compile: 'passed', tests: 'passed', budget_used: 4 }
      }
    ];
    var cur = 0;

    root.innerHTML = labShell(
      'INTERACTIVE LAB 04 · EXPLICIT STATE MACHINE',
      '改完代码，旧收据还有效吗？',
      '按「下一步」走到 v2，试着提交 v1 的收据。再比较复测前、复测后申请交付的区别。上一步可以回看轨迹，不会撤销实际操作。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm" id="sm-prev">← 上一步</button>' +
      '<button type="button" class="lab-btn-sm is-primary" id="sm-next">下一步 →</button>' +
      '<button type="button" class="lab-btn-sm" id="sm-reset">重置到 STEP 0</button>' +
      '<span class="lab-badge" id="sm-idx">0 / 5</span>' +
      '</div>' +
      '<div class="lab-stage"><div id="sm-strip" class="lab-strip"></div><div style="font-weight:700;margin-bottom:8px;color:var(--blue)" id="sm-title"></div>' +
      '<pre class="lab-log" id="sm-json" style="margin:0"></pre></div>' +
      '<div class="lab-controls">' + button('sm-old','尝试提交 v1 收据') + button('sm-check','申请交付') + '</div>' +
      '<div class="lab-readout" id="sm-note" role="status" aria-live="polite"></div>'
    );

    function render() {
      var s = STEPS[cur];
      root.querySelector('#sm-title').textContent = s.title;
      root.querySelector('#sm-strip').innerHTML = ['开始','写 v1','失败','写 v2','复测','交付'].map((label,i) =>
        `<span class="${cur === i ? 'is-current' : cur > i ? 'is-done' : ''}">${label}</span>`).join('');
      root.querySelector('#sm-json').textContent = JSON.stringify({
        ...s.state, test_suite_hash: 'sha256:bb21…70d', status: s.state.status || 'RUNNING'
      },null,2);
      root.querySelector('#sm-idx').textContent = cur + ' / 5';
      var noteEl = root.querySelector('#sm-note');
      noteEl.textContent = s.note;
      noteEl.className = 'lab-readout ' + (cur === 3 ? 'is-warn' : (cur === 2 ? 'is-bad' : (cur >= 4 ? 'is-ok' : '')));
      root.querySelector('#sm-prev').disabled = cur === 0;
      root.querySelector('#sm-next').disabled = cur === STEPS.length - 1;
    }

    function challenge(receipt) {
      const msg = root.querySelector('#sm-note');
      const state = STEPS[cur].state;
      msg.className = 'lab-readout is-warn';
      if (state.status === 'DELIVERED') msg.textContent = '已冻结，不再接受写入或重复交付。';
      else if (!state.hash) msg.textContent = '还没有候选产物，无法验证或交付。';
      else if (receipt) msg.textContent = state.hash === STEPS[2].state.hash
        ? '该收据和测试集对应 v1，但结论是失败。请先修复再试。'
        : 'v1 收据绑定的产物已过期，不能改变 v2 的状态。';
      else if (state.compile === 'passed' && state.tests === 'passed') { cur = 5; render(); }
      else msg.textContent = '缺少本版本的全部通过记录，不能交付。';
    }
    root.querySelector('#sm-old').onclick = () => challenge(true);
    root.querySelector('#sm-check').onclick = () => challenge(false);
    root.querySelector('#sm-prev').addEventListener('click', function () { if (cur > 0) { cur--; render(); } });
    root.querySelector('#sm-next').addEventListener('click', function () { if (cur < STEPS.length - 1) { cur++; render(); } });
    root.querySelector('#sm-reset').addEventListener('click', function () { cur = 0; render(); });
    render();
  };

  /* ----------------------------------------------------------------------
     5. context-budget (Ch 08): Attention Budget & Context Rot Allocator
     ---------------------------------------------------------------------- */
  LABS['context-budget'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 05 · CONTEXT ENGINEERING',
      '32k 的工作窗口，还能放下多少内容？',
      '这里用 32k 个 token 做预算练习，1k = 1,000。假设系统指令和工具定义固定，先改变日志长度，看什么时候需要压缩。70% 和 30% 是本例的参数。',
      '<div class="lab-grid-2" style="margin-bottom:12px">' +
      '<div class="lab-field"><label for="cb-sys">系统指令与安全护栏 <output id="cb-sys-o">2k</output></label><input id="cb-sys" type="range" min="1" max="8" value="2"></div>' +
      '<div class="lab-field"><label for="cb-tools">工具 Schema 定义 <output id="cb-tools-o">6k</output></label><input id="cb-tools" type="range" min="1" max="14" value="6"></div>' +
      '<div class="lab-field"><label for="cb-rag">RAG 召回资料 <output id="cb-rag-o">5k</output></label><input id="cb-rag" type="range" min="0" max="16" value="5"></div>' +
      '<div class="lab-field"><label for="cb-logs">日志和摘要 <output id="cb-logs-o">16k</output></label><input id="cb-logs" type="range" min="0" max="26" value="16"></div>' +
      '</div>' +
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm is-primary" id="cb-opt">换用摘要和精简工具表</button>' +
      '<button type="button" class="lab-btn-sm" id="cb-bloat">载入长日志示例</button>' +
      '</div>' +
      '<div class="lab-stage" id="cb-bar"></div><div class="lab-controls"><button type="button" class="lab-btn-sm" id="cb-compact">按水位折叠本次日志</button></div><div id="cb-history" class="lab-math" role="status"></div>' +
      '<div class="lab-readout" id="cb-msg" role="status" aria-live="polite"></div>'
    );

    var ids = ['cb-sys', 'cb-tools', 'cb-rag', 'cb-logs'];
    function render() {
      var sys = +root.querySelector('#cb-sys').value;
      var tools = +root.querySelector('#cb-tools').value;
      var rag = +root.querySelector('#cb-rag').value;
      var logs = +root.querySelector('#cb-logs').value;
      root.querySelector('#cb-sys-o').textContent = sys + 'k';
      root.querySelector('#cb-tools-o').textContent = tools + 'k';
      root.querySelector('#cb-rag-o').textContent = rag + 'k';
      root.querySelector('#cb-logs-o').textContent = logs + 'k';

      var total = sys + tools + rag + logs;
      var cap = 32;
      var reserve = cap - total;
      const scale = Math.max(cap,total);
      const level = Math.round(total * 100 / cap);
      const high = total >= cap * .7;

      var segs = [
        { name: '系统护栏', val: sys, color: '#1b53cd' },
        { name: '工具Schema', val: tools, color: '#0b8fb8' },
        { name: 'RAG证据', val: rag, color: '#0d6956' },
        { name: '原始日志', val: logs, color: '#d46a2c' }
      ];
      root.querySelector('#cb-bar').innerHTML =
        `<div class="lab-track-context"><span class="lab-cap" style="left:${100*cap/scale}%"></span>` +
        segs.map(s => `<span style="width:${100*s.val/scale}%;background:${s.color}"></span>`).join('') +
        '</div><div class="lab-legend">' +
        segs.map(s => `<span><i style="background:${s.color}"></i>${s.name} ${s.val}k</span>`).join('') +
        `</div><strong>合计 ${total}k / 32k，占 ${level}%</strong> · 虚线为预算上限。`;
      const msg = root.querySelector('#cb-msg');
      msg.className = 'lab-readout ' + (reserve < 0 ? 'is-bad' : high ? 'is-warn' : 'is-ok');
      msg.textContent = reserve < 0
        ? `超出预算 ${-reserve}k。需先缩减输入才能发送。`
        : high ? `剩余 ${reserve}k，已越过 22.4k 触发线。试着折叠日志，检查是否能回到 9.6k 以内。`
          : `健康状态。尚余 ${reserve}k。占用量不能直接推出回答质量或实际的缓存命中率。`;
    }

    root.querySelector('#cb-compact').onclick = () => {
      const [sys,tools,rag,logs] = ids.map(id => +root.querySelector('#' + id).value);
      const history = root.querySelector('#cb-history');
      const fixed = sys + tools + rag;
      if (fixed + logs < 22.4) {
        history.textContent = '低于 70%，本轮保留上下文。';
        return;
      }
      const retained = Math.min(logs,Math.max(1,Math.floor(9.6 - fixed)));
      root.querySelector('#cb-logs').value = retained;
      render();
      history.textContent = `本轮示意保留 ${retained}k 摘要和近期日志，节省 ${logs-retained}k。` +
        (fixed + retained > 9.6 ? '其余内容已占 ' + fixed + 'k，达不到 30% 目标。换精简工具表，减少低相关召回，并重新核算。' : '占用已回到 30% 以内。对照原始收据检查摘要后再继续。');
    };
    root.addEventListener('input', () => {root.querySelector('#cb-history').textContent = '';});
    root.querySelectorAll('#cb-opt, #cb-bloat').forEach(b => b.onclick = () => {
      root.querySelector('#cb-history').textContent = '';
    });
    ids.forEach(function (id) { root.querySelector('#' + id).addEventListener('input', render); });
    root.querySelector('#cb-opt').addEventListener('click', function () {
      root.querySelector('#cb-sys').value = 2;
      root.querySelector('#cb-tools').value = 2;
      root.querySelector('#cb-rag').value = 4;
      root.querySelector('#cb-logs').value = 2;
      render();
    });
    root.querySelector('#cb-bloat').addEventListener('click', function () {
      root.querySelector('#cb-sys').value = 4;
      root.querySelector('#cb-tools').value = 9;
      root.querySelector('#cb-rag').value = 6;
      root.querySelector('#cb-logs').value = 18;
      render();
    });
    render();
  };

  /* ----------------------------------------------------------------------
     6. rrf-lab (Ch 09): Hybrid Retrieval Reciprocal Rank Fusion (RRF)
     ---------------------------------------------------------------------- */
  LABS['rrf-lab'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 06 · RECIPROCAL RANK FUSION',
      '两条检索路径给出的名次不同时，如何合并？',
      '调整平滑常数 k（业界常取 60）以及三篇候选文档在 Dense 语义路和 BM25 关键词路中的名次，实时计算 RRF(d) = Σ 1/(k + rank)。',
      '<div class="lab-field" style="max-width:340px;margin-bottom:14px">' +
      '<label for="rrf-k">平滑常数 k <output id="rrf-ko">60</output></label>' +
      '<input id="rrf-k" type="range" min="1" max="100" value="60"></div>' +
      '<div class="lab-grid-3" style="margin-bottom:14px">' +
      '<div style="padding:10px;border:1px solid var(--rule);border-radius:10px;background:var(--surface-alt)"><strong style="font-size:13px">文档 A（双命中）</strong>' +
      '<div class="lab-field"><label for="ra-d">Dense 排名 <output id="ra-do">2</output></label><input id="ra-d" type="range" min="1" max="50" value="2"></div>' +
      '<div class="lab-field"><label for="ra-b">BM25 排名 <output id="ra-bo">1</output></label><input id="ra-b" type="range" min="1" max="50" value="1"></div></div>' +
      '<div style="padding:10px;border:1px solid var(--rule);border-radius:10px;background:var(--surface-alt)"><strong style="font-size:13px">文档 B（仅语义）</strong>' +
      '<div class="lab-field"><label for="rb-d">Dense 排名 <output id="rb-do">1</output></label><input id="rb-d" type="range" min="1" max="50" value="1"></div>' +
      '<div style="font-size:12px;color:var(--mute);margin-top:8px">BM25：未进 Top-100</div></div>' +
      '<div style="padding:10px;border:1px solid var(--rule);border-radius:10px;background:var(--surface-alt)"><strong style="font-size:13px">文档 C（仅关键词）</strong>' +
      '<div class="lab-field"><label for="rc-b">BM25 排名 <output id="rc-bo">2</output></label><input id="rc-b" type="range" min="1" max="50" value="2"></div>' +
      '<div style="font-size:12px;color:var(--mute);margin-top:8px">Dense：未进 Top-100</div></div>' +
      '</div>' +
      '<div class="lab-stage" id="rrf-out"></div>' + readout('rrf-note')
    );

    function render() {
      var k = +root.querySelector('#rrf-k').value;
      var ad = +root.querySelector('#ra-d').value;
      var ab = +root.querySelector('#ra-b').value;
      var bd = +root.querySelector('#rb-d').value;
      var cb = +root.querySelector('#rc-b').value;
      root.querySelector('#rrf-ko').textContent = k;
      root.querySelector('#ra-do').textContent = ad;
      root.querySelector('#ra-bo').textContent = ab;
      root.querySelector('#rb-do').textContent = bd;
      root.querySelector('#rc-bo').textContent = cb;

      var sA = 1 / (k + ad) + 1 / (k + ab);
      var sB = 1 / (k + bd);
      var sC = 1 / (k + cb);
      var rows = [
        { name: '文档 A（双命中）', score: sA, cls: 'is-emerald' },
        { name: '文档 B（仅语义）', score: sB, cls: '' },
        { name: '文档 C（仅字面）', score: sC, cls: 'is-amber' }
      ].sort(function (x, y) { return y.score - x.score; });
      var maxS = Math.max(sA, sB, sC, 0.001);
      root.querySelector('#rrf-note').textContent = 'A 得分 = 1 / (' + k + ' + ' + ad + ') + 1 / (' + k + ' + ' + ab + ') ≈ ' + sA.toFixed(5) +
        '。未进入榜单的那一路贡献 0 分。试试 k = 1，再把 A 的两个名次都拖到 50。';

      root.querySelector('#rrf-out').innerHTML = rows.map(function (r, idx) {
        return '<div class="lab-bar-row" style="grid-template-columns:138px minmax(0,1fr) 74px">' +
          '<span><strong>#' + (rows.findIndex(x=>x.score===r.score)+1) + '</strong> ' + r.name + '</span>' +
          '<div class="lab-bar-track"><div class="lab-bar-fill ' + r.cls + '" style="width:' + ((r.score / maxS) * 100).toFixed(1) + '%"></div></div>' +
          '<span style="font-family:var(--font-mono);text-align:right">' + r.score.toFixed(5) + '</span></div>';
      }).join('');
    }
    root.querySelectorAll('input[type="range"]').forEach(function (inp) { inp.addEventListener('input', render); });
    render();
  };

  /* ----------------------------------------------------------------------
     7. memory-decay (Ch 10): Ebbinghaus-Inspired Retention & Consolidation
     ---------------------------------------------------------------------- */
  LABS['memory-decay'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 07 · MEMORY CONSOLIDATION',
      '一条记录很常用，就一定可靠吗？',
      '实线表示模拟保留度 R = exp(−距上次复核的天数 / S)。每次复核通过，保留度回到 1，S 变为原来的 1.55 倍。虚线标记热检索阈值。',
      '<div class="lab-grid-3" style="margin-bottom:14px">' +
      '<div class="lab-field"><label for="md-s">基础稳定度 S <output id="md-so">8 天</output></label><input id="md-s" type="range" min="3" max="25" value="8"></div>' +
      '<div class="lab-field"><label for="md-rev">复核通过次数 <output id="md-revo">2 次</output></label><input id="md-rev" type="range" min="0" max="4" value="2"></div>' +
      '<div class="lab-field"><label for="md-th">热检索阈值 <output id="md-tho">0.35</output></label><input id="md-th" type="range" min="0.1" max="0.7" step="0.05" value="0.35"></div>' +
      '</div>' +
      '<div class="lab-stage" id="md-svg-wrap"></div><label class="lab-toggle"><input id="md-revoke" type="checkbox"> 唯一证据已撤回</label>' +
      '<div class="lab-readout" id="md-msg" role="status" aria-live="polite"></div>'
    );

    function render() {
      var S0 = +root.querySelector('#md-s').value;
      var rev = +root.querySelector('#md-rev').value;
      var th = +root.querySelector('#md-th').value;
      root.querySelector('#md-so').textContent = S0 + ' 天';
      root.querySelector('#md-revo').textContent = rev + ' 次';
      root.querySelector('#md-tho').textContent = th.toFixed(2);

      const reviewDays = [5, 11, 18, 24].slice(0, rev);
      let S = S0, lastT = 0;
      const points = [];
      for (let d = 0; d <= 30; d += .25) {
        points.push([d,Math.exp(-(d-lastT)/S)]);
        if (reviewDays.includes(d)) {
          lastT = d;
          S *= 1.55;
          points.push([d,1]);
        }
      }
      const value = points[points.length-1][1];
      const revoked = root.querySelector('#md-revoke').checked;
      const chart = root.querySelector('#md-svg-wrap');
      xyGraph(chart, '保留度随天数变化，横轴为天数',0,30,[
        {points, color:'var(--blue)', marked:reviewDays},
        {points:[[0,th],[30,th]], color:'var(--coral)', dashed:true}
      ], chart.clientWidth < 300 ? [0,15,30] : [0,5,10,15,20,25,30], null, y=>y.toFixed(2));
      const msg = root.querySelector('#md-msg');
      msg.className = 'lab-readout ' + (revoked ? 'is-bad' : value >= th ? 'is-ok' : 'is-warn');
      msg.textContent = (rev ? '复核日为第 ' + reviewDays.join('、') + ' 天。' : '无复核。') +
        `第 30 天保留度 exp(−${30-lastT} / ${S.toFixed(2)}) ≈ ${value.toFixed(3)}。` +
        (revoked ? '唯一证据已撤回，保留度再高也不能引用。'
          : value >= th ? '达到阈值，可以进入热检索。是否可信仍要核对来源。' : '低于阈值，移入冷归档。这不代表结论错误。');
    }
    root.querySelectorAll('input').forEach(inp => inp.oninput = render);
    renderResponsive(root.querySelector('#md-svg-wrap'),render);
  };

  /* ----------------------------------------------------------------------
     8. uct-tree (Ch 11): UCT / MCTS Branch Selection Explorer
     ---------------------------------------------------------------------- */
  LABS['uct-tree'] = function (root) {
    root.innerHTML = labShell(
      '08','多试一次，下一步还会选同一条路吗？',
      '先按正文连续扩展三次，然后重置并把探索系数 c 调到 0。深色段为历史均分，浅色段为探索加成，两段共用同一刻度。',
      `${slider('uct-c','探索系数 c',0,3,1.4,.1)}
      <div class="lab-controls">${button('uct-step','模拟扩展一次',true)}${button('uct-reset','重置访问数')}</div>
      <div class="lab-stage" id="uct-list"></div>${readout('uct-msg')}`
    );
    let nodes, selected, update;
    function render() {
      const c = +root.querySelector('#uct-c').value;
      root.querySelector('#uct-co').textContent = c.toFixed(2);
      const N = nodes.reduce((sum, x) => sum + x.n, 0);
      nodes.forEach(x => {
        x.mean = x.w / x.n;
        x.bonus = c * Math.sqrt(Math.log(N) / x.n);
        x.score = x.mean + x.bonus;
      });
      selected = nodes.reduce((a,b) => b.score > a.score ? b : a);
      const scale = Math.max(1,selected.score);
      root.querySelector('#uct-list').innerHTML = `<strong>父节点 N=${N} · 横轴 0 至 ${scale.toFixed(2)}</strong>` +
        nodes.map(x=>`<div class="lab-sample">
          <span><b>${x.id}</b> · W=${x.w.toFixed(2)} · n=${x.n}</span>
          <span>${x.mean.toFixed(2)} + ${x.bonus.toFixed(2)} ≈ <strong>${x.score.toFixed(2)}</strong></span>
          <div class="lab-bar-track"><span style="width:${x.mean*100/scale}%"></span><span style="width:${x.bonus*100/scale}%"></span></div>
        </div>`).join('');
      root.querySelector('#uct-msg').textContent = update + `下一次选 ${selected.id}，得分最高（并列时按字母顺序）。`;
    }
    root.querySelector('#uct-step').onclick = () => {
      const x = selected;
      const r = x.id === 'C' ? (x.n === 1 ? .2 : .15) : x.id === 'B' ? .85 : .65;
      update = `选中 ${x.id}，本次模拟回报 ${r}。累计分由 ${x.w.toFixed(2)} 增至 ${(x.w+r).toFixed(2)}，子节点和父节点访问次数各加 1。`;
      x.n++;
      x.w += r;
      render();
    };
    function reset() {
      nodes = [{id:'A',w:4.2,n:6},{id:'B',w:2.5,n:5},{id:'C',w:.7,n:1}];
      update = '初始 A 和 C 均分相同，C 只试过一次。';
      render();
    }
    root.querySelector('#uct-c').oninput = render;
    root.querySelector('#uct-reset').onclick = reset;
    reset();
  };

  // Shared second-by-second ruler. Hatched = dispatch, solid = execution.
  function timeline(title, tasks, limit, stale = false) {
    const total = Math.max(...tasks.map(t => t.start+t.length));
    return `<div class="lab-timeline"><div class="lab-line-title"><strong>${title}</strong><b>${total} 秒</b></div>` +
      tasks.map(t => `<div class="lab-time-row">
        <b>${t.name}</b><div class="lab-time-track" style="--unit:${100/limit}%">
          ${t.issue == null ? '' : `<span class="lab-issued" style="left:${t.issue*100/limit}%;width:${100/limit}%"></span>`}
          <span class="lab-slot ${t.block || (stale && t.name==='A') ? 'is-alert' : ''}"
            style="left:${t.start*100/limit}%;width:${t.length*100/limit}%"></span>
        </div><span>${t.start}–${t.start+t.length} s</span>
      </div>`).join('') +
      `<div class="lab-time-row"><span></span><div class="lab-scale"><span>0</span><span>${limit} s</span></div></div></div>`;
  }

  /* ----------------------------------------------------------------------
     9. async-scheduler (Ch 13): Sync vs Batch vs Future Async Gantt Timeline
     ---------------------------------------------------------------------- */
  LABS['async-scheduler'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 09 · ASYNC TIMELINE & STALE GUARD',
      '派发要花 1 秒，三项任务什么时候完成？',
      '每格 1 秒。斜线表示派发，实色表示执行，右侧为执行区间。假设三个工具能独立运行，且主控按顺序派发。',
      '<div class="lab-grid-3" style="margin-bottom:12px">' +
      '<div class="lab-field"><label for="as-a">A 查询耗时<output id="as-ao">6s</output></label><input id="as-a" type="range" min="1" max="10" value="6"></div>' +
      '<div class="lab-field"><label for="as-b">B 校验耗时<output id="as-bo">2s</output></label><input id="as-b" type="range" min="1" max="10" value="2"></div>' +
      '<div class="lab-field"><label for="as-c">C 仿真耗时<output id="as-co">4s</output></label><input id="as-c" type="range" min="1" max="10" value="4"></div>' +
      '</div>' +
      '<div class="lab-controls">' +
      '<label style="display:inline-flex;align-items:center;gap:6px;font-size:13.5px;font-weight:600;cursor:pointer">' +
      '<input id="as-stale" type="checkbox"> 模拟 A 派发后、返回前其资源版本升级</label><label class="lab-toggle"><input type="checkbox" id="as-lpt">最长任务先派发</label>' +
      '</div>' +
      '<div class="lab-stage" id="as-svg"></div>' +
      '<div class="lab-readout" id="as-msg" role="status" aria-live="polite"></div>'
    );

    function render() {
      var a = +root.querySelector('#as-a').value;
      var b = +root.querySelector('#as-b').value;
      var c = +root.querySelector('#as-c').value;
      var stale = root.querySelector('#as-stale').checked;
      root.querySelector('#as-ao').textContent = a + 's';
      root.querySelector('#as-bo').textContent = b + 's';
      root.querySelector('#as-co').textContent = c + 's';

      const specs = [{name:'A', length:a},{name:'B', length:b},{name:'C', length:c}];
      if (root.querySelector('#as-lpt').checked) specs.sort((x,y)=>y.length-x.length);
      let time = 0;
      const serial = specs.map(t => {
        const issue = time;
        time += 1 + t.length;
        return {...t, issue, start:issue+1};
      });
      const batch = specs.map((t,i)=>({...t,issue:i,start:3}));
      const future = specs.map((t,i)=>({...t,issue:i,start:i+1}));
      const first = Math.min(...future.map(t => t.start+t.length));
      const earliest = future.filter(t=>t.start+t.length===first).map(t=>t.name).join('、');
      root.querySelector('#as-svg').innerHTML =
        timeline('同步串行',serial,time) + timeline('整批并行',batch,time) + timeline('Future 异步',future,time,stale);
      const msg = root.querySelector('#as-msg');
      msg.className = 'lab-readout ' + (stale ? 'is-warn' : 'is-ok');
      msg.textContent = `异步模式第 ${first} 秒先收到 ${earliest}，最后一项在 max(${future.map(t=>t.start+t.length).join(', ')}) 秒结束。` +
        (stale ? '迟到报告拦截。A 持有旧版本 v1，已不能改写 v2。B 和 C 属于独立资源域，仍可使用。图中未计重新测量的耗时。'
          : '可以提前处理结果，但只有验证任务产物后，才能评价是否更快交付。');
    }
    root.querySelectorAll('input').forEach(inp => inp.oninput = render);
    render();
  };

  /* ----------------------------------------------------------------------
     10. passk-lab (Ch 15): pass@k vs pass^k Reliability Cliff
     ---------------------------------------------------------------------- */
  LABS['passk-lab'] = function (root) {
    root.innerHTML = labShell(
      '10','有一次成功，和每次都成功，相差多少？',
      '蓝色实线表示至少成功一次，红色虚线表示每次都成功。横轴为尝试次数 k。切到已有记录模式，试算正文的 5 次中有 3 次成功。',
      `<div class="lab-controls">${button('pk-ideal','独立试验模型') }${button('pk-sample','已有记录')}</div>
      <div id="pk-settings">${slider('pk-p','固定成功概率 p',0,1,.8,.01)}</div>
      <div id="pk-records" class="lab-grid-2" hidden>
        ${slider('pk-n','试验总数 n',2,30,5)}${slider('pk-c','其中成功 c',0,5,3)}
      </div>${slider('pk-k','尝试次数 k',1,10,5)}
      <div class="lab-kpis">${kpi('pk-at','pass@k · 至少一次') }${kpi('pk-pow','pass^k · 全部成功') }${kpi('pk-gap','相差百分点')}</div>
      <div class="lab-stage" id="pk-svg"></div>${readout('pk-msg')}`
    );

    const get = id => root.querySelector('#pk-' + id);
    let fromSample = false;
    function choose(n,k) {
      if (k > n) return 0;
      let c = 1;
      for (let i = 1; i <= k; i++) c = c * (n - i + 1) / i;
      return Math.round(c);
    }
    function render() {
      const n = +get('n').value, p = +get('p').value;
      get('c').max = n;
      const c = +get('c').value;
      const limit = fromSample ? n : 10;
      get('k').max = limit;
      const k = +get('k').value;
      get('ko').textContent = k;
      get('po').textContent = Math.round(p*100) + '%';
      get('no').textContent = n;
      get('co').textContent = c;
      const at = i => fromSample ? 1-choose(n-c,i)/choose(n,i) : 1-Math.pow(1-p,i);
      const pow = i => fromSample ? choose(c,i)/choose(n,i) : Math.pow(p,i);
      const pct = x => (x<1 && x>.9995) ? '>99.9%' : (x>0 && x<.0005) ? '<0.1%' : (100*x).toFixed(1)+'%';
      get('at').textContent = pct(at(k));
      get('pow').textContent = pct(pow(k));
      get('gap').textContent = ((at(k)-pow(k))*100).toFixed(1);
      const range = Array.from({length:limit},(_,i)=>i+1);
      const ticks = [1,limit];
      if (limit >= 4) ticks.splice(1,0,Math.round(limit/2));
      xyGraph(get('svg'),'至少成功一次与全部成功的概率随尝试次数变化',1,limit,[
        {points:range.map(i=>[i,at(i)]), color:'var(--blue)'},
        {points:range.map(i=>[i,pow(i)]), color:'var(--coral)', dashed:true}
      ],ticks,k,y=>100*y+'%');
      get('msg').textContent = fromSample
        ? `从同一题的 ${n} 条记录中不放回抽 ${k} 条，共 C(${n}, ${k}) = ${choose(n,k)} 种。至少一次成功为 1 − ${choose(n-c,k)} / ${choose(n,k)}，全部成功为 ${choose(c,k)} / ${choose(n,k)}。估计未来表现还要求试验条件可比。`
        : `每次独立且成功率固定。至少一次成功为 1 − (1 − ${p})^${k}，全部成功为 ${p}^${k}。共用一个会漂移的仪器时，这些假设可能不成立。`;
    }
    function mode(sample) {
      fromSample = sample;
      selectButton(root.querySelectorAll('#pk-sample,#pk-ideal'),get(sample?'sample':'ideal'));
      get('settings').hidden = sample;
      get('records').hidden = !sample;
      get('k').value = sample?2:5;
      render();
    }
    get('ideal').onclick = () => mode(false);
    get('sample').onclick = () => mode(true);
    root.querySelectorAll('input').forEach(inp => inp.oninput = render);
    mode(false);
    renderResponsive(get('svg'), render);
  };

  /* ----------------------------------------------------------------------
     11. grpo-lab (Ch 16): GRPO Group Relative Advantage Calculator
     ---------------------------------------------------------------------- */
  LABS['grpo-lab'] = function (root) {
    root.innerHTML = labShell(
      'INTERACTIVE LAB 11 · GRPO RELATIVE ADVANTAGE',
      '同一道题的四条轨迹，谁高于平均分？',
      '拖动四条轨迹的奖励，横条从中间的 0 向两侧延伸，范围为 −2 到 +2。组内方差用 4 作分母。只有 σ 大于零才计算 Aᵢ = (Rᵢ − R̄) / σ。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm is-active" id="gp-mix">混合得分 (有区分度)</button>' +
      '<button type="button" class="lab-btn-sm" id="gp-all1">全对陷阱 (1,1,1,1)</button>' +
      '<button type="button" class="lab-btn-sm" id="gp-all0">全错陷阱 (0,0,0,0)</button>' +
      '</div>' +
      '<div class="lab-grid-2" style="margin-bottom:12px">' +
      '<div class="lab-field"><label for="gp-1">轨迹 1 奖励 R₁ <output id="gp-1o">1.0</output></label><input id="gp-1" type="range" min="0" max="1" step="0.1" value="1.0"></div>' +
      '<div class="lab-field"><label for="gp-2">轨迹 2 奖励 R₂ <output id="gp-2o">0.2</output></label><input id="gp-2" type="range" min="0" max="1" step="0.1" value="0.2"></div>' +
      '<div class="lab-field"><label for="gp-3">轨迹 3 奖励 R₃ <output id="gp-3o">0.0</output></label><input id="gp-3" type="range" min="0" max="1" step="0.1" value="0.0"></div>' +
      '<div class="lab-field"><label for="gp-4">轨迹 4 奖励 R₄ <output id="gp-4o">0.8</output></label><input id="gp-4" type="range" min="0" max="1" step="0.1" value="0.8"></div>' +
      '</div>' +
      '<div class="lab-kpis">' +
      '<div class="lab-kpi"><small>组均值 R̄</small><strong id="gp-mean">0.50</strong></div>' +
      '<div class="lab-kpi"><small>组标准差 σ</small><strong id="gp-std">0.41</strong></div>' +
      '</div>' +
      '<div class="lab-stage" id="gp-bars"></div>' +
      '<div class="lab-readout" id="gp-msg" role="status" aria-live="polite"></div>'
    );

    function render() {
      var vals = [1, 2, 3, 4].map(function (i) {
        var v = parseFloat(root.querySelector('#gp-' + i).value);
        root.querySelector('#gp-' + i + 'o').textContent = v.toFixed(1);
        return v;
      });
      var mean = vals.reduce(function (a, b) { return a + b; }, 0) / 4;
      var variance = vals.reduce(function (a, v) { return a + (v - mean) * (v - mean); }, 0) / 4;
      var std = Math.sqrt(variance);
      root.querySelector('#gp-mean').textContent = mean.toFixed(2);
      root.querySelector('#gp-std').textContent = std.toFixed(2);

      var advs = vals.map(function (v) { return std < 1e-6 ? 0 : (v - mean) / std; });
      root.querySelector('#gp-bars').innerHTML = advs.map(function (a, idx) {
        var w = Math.min(50, Math.abs(a) * 25);
        return '<div class="lab-bar-row" style="grid-template-columns:88px minmax(0,1fr) 70px">' +
          '<span>轨迹 ' + (idx + 1) + '</span>' +
          '<div class="lab-bar-track"><div class="lab-bar-fill ' + (a < 0 ? 'is-coral' : (a > 0 ? 'is-emerald' : '')) + '" style="margin-left:' + (a < 0 ? 50-w : 50) + '%;width:' + w.toFixed(1) + '%"></div></div>' +
          '<span style="font-family:var(--font-mono);text-align:right;font-weight:700">' + (a >= 0 ? '+' : '') + a.toFixed(2) + '</span></div>';
      }).join('');

      var msg = root.querySelector('#gp-msg');
      const same = values => values.every((v,i) => v === vals[i]);
      const preset = same([1,.2,0,.8]) ? 'mix' : same([1,1,1,1]) ? 'all1' : same([0,0,0,0]) ? 'all0' : null;
      selectButton(root.querySelectorAll('#gp-all1,#gp-all0,#gp-mix'),root.querySelector('#gp-' + preset));
      if (std < 1e-6) {
        msg.className = 'lab-readout is-warn';
        msg.textContent = '零方差陷阱。四项同分，程序把优势都设为 0，组内奖励不提供区分信号。若损失里还包含 KL 项，整体梯度仍可能非零。';
      } else {
        msg.className = 'lab-readout is-ok';
        msg.textContent = '轨迹 1 的相对优势约为 (' + vals[0] + ' − ' + mean.toFixed(2) + ') / ' + std.toFixed(3) + ' ≈ ' + advs[0].toFixed(2) + '。正值倾向鼓励，负值倾向抑制，实际更新还受裁剪等因素影响。';
      }
    }

    function setPreset(arr) {
      [1, 2, 3, 4].forEach(function (i) { root.querySelector('#gp-' + i).value = arr[i - 1]; });
      render();
    }
    root.querySelector('#gp-mix').addEventListener('click', function () { setPreset([1, 0.2, 0, 0.8]); });
    root.querySelector('#gp-all1').addEventListener('click', function () { setPreset([1, 1, 1, 1]); });
    root.querySelector('#gp-all0').addEventListener('click', function () { setPreset([0, 0, 0, 0]); });
    root.querySelectorAll('input').forEach(function (inp) { inp.addEventListener('input', render); });
    render();
  };

  /* ----------------------------------------------------------------------
     12. mzi-align-lab (Ch 19 Capstone): Quantum Optics MZI Autonomous Alignment
     ---------------------------------------------------------------------- */
  LABS['mzi-align-lab'] = function (root) {
    root.innerHTML = labShell(
      '12','看不到最佳位置，怎样让两束光重新对准？',
      '先移动相位滑块，看两路功率如何此消彼长。注入温漂后，未知的最佳位置会移动。自动模式只根据探测器读数试探和复测，不读取最佳位置，也不连接真实仪器。',
      `<div class="lab-kpis">
        ${kpi('mz-v','扫描估计 V') }${kpi('mz-i1','D₁ · 实线') }${kpi('mz-i2','D₂ · 虚线')}
        <div class="lab-kpi"><small>控制状态</small><span class="lab-badge" id="mz-safe" role="status">SAFE · 就绪</span></div>
      </div>
      <div class="lab-stage mz-panel">
        <div class="mz-view"><canvas id="mz-canvas" width="360" height="360" role="img" aria-label="倾角和相位决定的条纹示意图"></canvas>
          <div id="mz-plot"></div></div>
        <p class="mz-caption">模拟条纹与互补输出 · 圆点为 8 次采样，竖线为当前相位。功率单位 mW。</p>
      </div>
      <div class="lab-grid-3">
        ${slider('mz-tx','x 指令 / mrad',-2,2,1.1,.01)}
        ${slider('mz-ty','y 指令 / mrad',-2,2,-.86,.01)}
        ${slider('mz-ph','相位 / rad',-3.142,3.142,1.8,.001)}
      </div>
      <div class="lab-controls">
        ${button('mz-auto','启动闭环准直',true) }${button('mz-pause','暂停') }${button('mz-drift','注入温漂扰动')}
        ${button('mz-spike','测试危险大步长') }${button('mz-trip','模拟探测器饱和') }${button('mz-reset','重置仿真')}
      </div>
      ${slider('mz-budget','自动扫描预算 / 轮',1,96,64)}
      <div class="mz-meter"><progress id="mz-used" value="0" max="64" aria-label="扫描预算已用"></progress><output id="mz-count">0 / 64 轮</output></div>
      <div class="lab-math" id="mz-fit"></div>
      <div class="lab-log" id="mz-log" role="log" tabindex="0" aria-label="本轮操作记录"></div>
      <details class="lab-help"><summary>查看八个采样点，自己算一次</summary>
      <p>每行是一对同时读取的功率。读出同一行的两项，先求差与和，再相除。用该行相位的余弦、正弦分别乘以这个比值，就可以计算下面的两个系数。这里保留四位小数，拟合使用完整精度。</p>
      <div id="mz-data"></div></details>
      <details class="lab-help"><summary>它依据哪些读数停止？</summary>
      <p>每轮均匀扫描 8 个相位，计算 S = (I₁ − I₂) / (I₁ + I₂)。令 b = Σ(S cos φ) / 4，c = Σ(S sin φ) / 4。可见度为 √(b² + c²)，端口 1 的亮峰相位为 atan2(c, b)。这里求的是命令相位，和模型初相的符号相反。</p>
      <p>沿一根轴试探，变好就继续，否则退回再换方向。初次 V 超过 0.980 后错开半格复测，再将相位设在亮峰，检查 V 和 I₁ 是否分别超过 0.980 与 0.985 mW。自动模式每次移动一根轴，单步不超过 0.25 mrad。手动滑块设置新的仿真初态，不代表可发给真机的指令。</p>
      <p>总功率设为 1 mW。探测器有微小的模拟读数误差。此处用两个门槛演示停止条件，未建模真机保护链、持续锁定和长期稳定性。每次重启搜索会重新计算预算。</p></details>`
    );
    const get = id => root.querySelector('#mz-' + id);
    const sliders = ['tx','ty','ph'].map(get);
    const gate = get('safe'), logEl = get('log');
    const tau = Math.PI*2, peak = .995, sigma = .65;
    let hold, running, paused, timer, used, state, fit, point, target, seed;
    let shifts, step, direction, improved, confirm, best;
    function log(text) {
      logEl.textContent += (logEl.textContent ? '\n' : '') + text;
      logEl.scrollTop = logEl.scrollHeight;
    }

    function status(text, level='') {
      gate.className = 'lab-badge ' + level;
      gate.textContent = text;
    }

    function controls() {
      get('auto').disabled = hold || running;
      get('budget').disabled = hold || running;
      get('pause').disabled = !running;
      get('pause').textContent = paused ? '继续' : '暂停';
      get('spike').disabled = hold;
      get('trip').disabled = hold;
      get('drift').disabled = hold || running;
      sliders.forEach(s => s.disabled = hold || running);
    }

    function meter() {
      const budget = +get('budget').value;
      get('budgeto').textContent = budget;
      get('count').textContent = used + ' / ' + budget + ' 轮';
      get('used').max = budget;
      get('used').value = used;
    }

    // The simulated specimen and the camera are isolated from the search rule.
    function detector(p) {
      const dx = state.x - target.x, dy = state.y - target.y;
      const v = peak * Math.exp(-(dx*dx + dy*dy) / (2*sigma*sigma));
      return .5 * (1 + v * Math.cos(p + target.bias));
    }
    function measure(p) {
      if (hold) return null;
      seed = (Math.imul(1664525,seed)+1013904223) >>> 0;
      const i = detector(p) + .0002 * (seed/4294967296-.5);
      return {i,j:1-i};
    }

    function observe(offset=0) {
      if (hold) return;
      let b=0,c=0;
      const points = [];
      for (let k=0;k<8;k++) {
        const p = -Math.PI + tau*k/8 + offset;
        const {i,j} = measure(p);
        const s = (i-j)/(i+j);
        b += s*Math.cos(p)/4;
        c += s*Math.sin(p)/4;
        points.push({p,i,j});
      }
      fit = {b,c,points,v:Math.hypot(b,c),phi:Math.atan2(c,b)};
      point = measure(state.ph);
    }

    function camera() {
      const canvas = get('canvas');
      const ctx = canvas.getContext('2d'), w=canvas.width, mid=w/2;
      const img = ctx.createImageData(w,w);
      const dx = state.x-target.x, dy = state.y-target.y;
      for (let y=0,n=0;y<w;y++) for (let x=0;x<w;x++,n+=4) {
        const u = (x-mid)/mid, v=(y-mid)/mid;
        const r = u*u+v*v;
        // Illustrative Gaussian envelope and fringe tilt, not a calibrated camera.
        const intensity = Math.exp(-r*3.8) * (.51+.49*Math.cos(state.ph+target.bias+(dx*u+dy*v)*11));
        img.data[n] = 7+185*intensity**2;
        img.data[n+1] = 20+229*intensity;
        img.data[n+2] = 38+231*Math.sqrt(intensity);
        img.data[n+3] = 255;
      }
      ctx.putImageData(img,0,0);
      ctx.strokeStyle = 'rgba(195,226,255,.45)';
      ctx.lineWidth=2;
      ctx.beginPath();
      ctx.arc(mid,mid,mid*.85,0,tau);
      ctx.stroke();
      for(let i=0;i<4;i++){
        const a=i*Math.PI/2;
        ctx.beginPath();
        ctx.moveTo(mid+mid*.70*Math.cos(a),mid+mid*.70*Math.sin(a));
        ctx.lineTo(mid+mid*.94*Math.cos(a),mid+mid*.94*Math.sin(a));
        ctx.stroke();
      }
    }
    function chart() {
      if (!fit) return;
      const el = get('plot');
      const w = Math.max(170,el.clientWidth), left=32, right=w-16;
      const X = p => left+(p+Math.PI)*(right-left)/tau;
      const Y = i => 178-i*158;
      let svg = `<svg viewBox="0 0 ${w} 210" role="img" aria-label="两端口随相位变化的拟合曲线和八个采样点">`;
      [0,.5,1].forEach(y => {
        svg += `<path d="M${left} ${Y(y)}H${right}" stroke="var(--rule)"/>
          <text x="${left-7}" y="${Y(y)+4}" text-anchor="end">${y}</text>`;
      });
      ['−π','0','π'].forEach((label,i)=> {
        svg+=`<text x="${X((i-1)*Math.PI)}" y="199" text-anchor="middle">${label}</text>`;
      });
      svg+=`<path d="M${X(state.ph)} 12V184" stroke="var(--amber)" stroke-width="2"/>`;
      for(const sign of [1,-1]) {
        const color = sign === 1 ? 'var(--blue)' : 'var(--cyan)';
        const line = Array.from({length:101},(_,i) => {
          const p = -Math.PI+tau*i/100;
          return X(p)+','+Y(.5*(1+sign*(fit.b*Math.cos(p)+fit.c*Math.sin(p))));
        });
        svg+=`<polyline points="${line.join(' ')}" stroke="${color}" stroke-width="2.5"
          ${sign===1?'':'stroke-dasharray="6 4"'} fill="none"/>`;
        for (const dot of fit.points)
          svg+=`<circle cx="${X(dot.p)}" cy="${Y(sign===1?dot.i:dot.j)}" r="3.5" fill="var(--surface)" stroke="${color}" stroke-width="1.8"/>`;
        svg+=`<circle cx="${X(state.ph)}" cy="${Y(sign===1?point.i:point.j)}" r="4.5" fill="${color}"/>`;
      }
      el.innerHTML = svg+'</svg>';
    }
    function draw() {
      sliders.forEach((s,i) => {
        s.value = [state.x,state.y,state.ph][i];
        get(s.id.slice(3)+'o').textContent = Number(s.value).toFixed(i===2 ? 3 : 2);
      });
      get('v').textContent = fit.v.toFixed(4);
      get('i1').textContent = point.i.toFixed(4)+' mW';
      get('i2').textContent = point.j.toFixed(4)+' mW';
      get('fit').textContent = `拟合 b = ${fit.b.toFixed(4)}，c = ${fit.c.toFixed(4)}。亮峰相位约 ${fit.phi.toFixed(3)} rad。`;
      get('data').innerHTML = `<table><caption>最近保留的有效扫描 · 功率为 mW，相位为 rad</caption>
        <thead><tr><th scope="col">φ</th><th scope="col">I₁</th><th scope="col">I₂</th><th scope="col">差 / 和</th></tr></thead>
        <tbody>${fit.points.map(({p,i,j})=>`<tr><th scope="row">${p.toFixed(4)}</th>
          <td>${i.toFixed(4)}</td><td>${j.toFixed(4)}</td><td>${((i-j)/(i+j)).toFixed(4)}</td></tr>`).join('')}</tbody></table>
        <div class="lab-math">b ≈ ${(4*fit.b).toFixed(4)} / 4，c ≈ ${(4*fit.c).toFixed(4)} / 4，V ≈ ${fit.v.toFixed(4)}。</div>`;
      camera();
      chart();
      meter();
    }

    function finish(label,reason,level='is-warn') {
      clearTimeout(timer);
      running = paused = false;
      status(label,level);
      log(reason);
      controls();
    }
    function move(axis, delta) {
      if (hold) return false;
      if (!['x','y'].includes(axis) || !Number.isFinite(delta) || Math.abs(delta)>.25 ||
          Math.abs(state[axis]+delta)>2+1e-9) {
        log(`REJECT · ${axis} 轴请求移动 ${delta} mrad，超出单步或行程限制。指令未执行。`);
        return false;
      }
      state[axis] = +(state[axis]+delta).toFixed(2);
      return true;
    }
    function scan(offset) {
      if (hold) return false;
      if (used >= +get('budget').value) {
        finish('预算耗尽','未取得两次达标的扫描和亮峰复测，不能确认锁定。');
        return false;
      }
      used++;
      observe(offset);
      meter();
      return true;
    }
    function nextProbe() {
      if (hold || paused || !running) return;
      if (confirm) {
        if (!scan(Math.PI/8)) return;
        state.ph = +fit.phi.toFixed(3);
        point = measure(state.ph);
        draw();
        if (fit.v>.980 && point.i>.985) {
          finish('LOCKED · 复测达标',`VERIFIED · 两次 V 分别为 ${best.toFixed(4)}、${fit.v.toFixed(4)}，亮峰 I₁ = ${point.i.toFixed(4)} mW。`,'');
        } else finish('未通过复测','错开半格后可见度或亮峰低于要求，保留记录。','is-bad');
        return;
      }
      if (used === 0) {
        if (!scan(0)) return;
        best = fit.v;
        log(`第 1 轮 · 起点 V = ${fit.v.toFixed(4)}。`);
      } else {
        if (used >= +get('budget').value) {
          finish('预算耗尽','已到扫描上限，停止试探，当前结果未经复测。');
          return;
        }
        const axis = direction < 2 ? 'x' : 'y';
        const d = direction % 2 === 0 ? step : -step;
        const previous = {fit,point};
        if (move(axis,d)) {
          if (!scan(0)) return;
          const better = fit.v > best + .0001;
          log(`第 ${used} 轮 · ${axis} 轴 ${d>0?'+':''}${d} mrad，V = ${fit.v.toFixed(4)}，${better?'保留':'退回上一个位置'}。`);
          if (better) {
            best = fit.v;
            improved = true;
          } else {
            if (!move(axis,-d)) return finish('回退失败','请检查仿真状态。','is-bad');
            fit = previous.fit;
            point = previous.point;
            direction++;
          }
        } else direction++;
        if (direction===4) {
          if (!improved) step = +(step/2).toFixed(2);
          if (step < .02) return finish('未找到峰值','步幅已太小，无法继续确认，请核对扫描。');
          direction = 0;
          improved = false;
        }
      }
      draw();
      confirm = best > .980;
      if (confirm) status('正在复测','is-warn');
      timer = setTimeout(nextProbe,matchMedia('(prefers-reduced-motion: reduce)').matches?32:115);
    }
    get('auto').onclick = () => {
      if (running || hold) return;
      running = true;
      paused = improved = confirm = false;
      used = direction = 0;
      step = .24;
      controls();
      status('SEARCH · 试探中');
      log('开始新一轮搜索。门槛为 V > 0.980 且 I₁ > 0.985 mW。');
      nextProbe();
    };
    function pause() {
      if (!running || hold) return;
      paused = !paused;
      clearTimeout(timer);
      controls();
      status(paused ? '暂停中' : '继续搜索','is-warn');
      if (!paused) nextProbe();
    }
    get('pause').onclick = pause;
    document.addEventListener('visibilitychange', () => { if(document.hidden && !paused) pause(); });
    if (typeof IntersectionObserver !== 'undefined')
      new IntersectionObserver(entries => {
        if(!entries[0].isIntersecting && !paused) pause();
      }).observe(root);
    get('spike').onclick = () => {
      if (hold) return;
      move('x',1.8);
      if (!running) status('已拒绝越界请求','is-warn');
    };
    get('trip').onclick = () => {
      if (hold) return;
      hold = true;
      finish('TRIPPED · 已闭锁','饱和告警。阻止后续写入，保留最后一组有效曲线。仅能重置仿真。','is-bad');
      ['v','i1','i2'].forEach(id=>get(id).textContent = '未知');
      get('fit').textContent = '上图为故障前的历史记录。当前读数无效，不能拟合。';
    };
    get('drift').onclick = () => {
      if (hold || running) return;
      shifts++;
      target = {x:.5*Math.cos(shifts*1.8),y:.6*Math.sin(shifts*1.8),bias:Math.sin(shifts*2)*2.5};
      used = 0;
      observe();
      draw();
      status('DRIFT · 等待校准','is-warn');
      log('温漂改变了隐藏的最佳点。指令保持不变，比较两次测量的差异。');
    };
    sliders.forEach(s => s.oninput = () => {
      if (hold || running) return;
      state = {x:+get('tx').value,y:+get('ty').value,ph:+get('ph').value};
      used = 0;
      status('手动设定初态');
      observe();
      draw();
    });
    get('budget').oninput = () => {
      if (!running && !hold) {
        used = 0;
        meter();
        status('待重新测量','is-warn');
      }
    };
    function reset() {
      clearTimeout(timer);
      running = hold = paused = false;
      seed = 20261226;
      state = {x:1.1,y:-.86,ph:1.8};
      target = {x:.14,y:-.18,bias:.68};
      shifts = used = 0;
      get('budget').value = 64;
      status('SAFE · 就绪');
      logEl.textContent = '';
      log('仿真已重置。当前显示手动预览，未扣除自动扫描预算。');
      controls();
      observe();
      draw();
    }
    get('reset').onclick = reset;
    reset();
    renderResponsive(get('plot'),chart);
  };

  /* ----------------------------------------------------------------------
     13. attention-inspector (Ch 02): Self-Attention & Causal Mask Visualizer
     ---------------------------------------------------------------------- */
  LABS['attention-inspector'] = function (root) {
    var SCENARIOS = {
      heavy: {
        label: '句 A：因为“它”太【重】了',
        tokens: ['实验员', '把', '激光器', '放进', '防尘箱', '因为', '它', '太', '重', '了'],
        weights: {
          0: [1.00],
          1: [0.62, 0.38],
          2: [0.22, 0.14, 0.64],
          3: [0.30, 0.10, 0.38, 0.22],
          4: [0.10, 0.08, 0.26, 0.20, 0.36],
          5: [0.16, 0.06, 0.22, 0.24, 0.20, 0.12],
          6: [0.06, 0.02, 0.46, 0.04, 0.36, 0.03, 0.03],
          7: [0.04, 0.02, 0.24, 0.03, 0.22, 0.05, 0.28, 0.12],
          8: [0.03, 0.01, 0.56, 0.02, 0.08, 0.02, 0.20, 0.04, 0.04],
          9: [0.04, 0.02, 0.44, 0.03, 0.10, 0.03, 0.14, 0.05, 0.11, 0.04]
        },
        noteAt6: '位置 6 的「它」还看不到“重”或“小”。切换句子，激光器和防尘箱的权重仍为 46% 和 36%。',
        noteAt8: '直到位置 8「重」，两句的前缀才出现差异。示例中“激光器”占 56%。注意力权重本身不能证明模型理解了指代。'
      },
      small: {
        label: '句 B：因为“它”太【小】了',
        tokens: ['实验员', '把', '激光器', '放进', '防尘箱', '因为', '它', '太', '小', '了'],
        weights: {
          0: [1.00],
          1: [0.62, 0.38],
          2: [0.22, 0.14, 0.64],
          3: [0.30, 0.10, 0.38, 0.22],
          4: [0.10, 0.08, 0.26, 0.20, 0.36],
          5: [0.16, 0.06, 0.22, 0.24, 0.20, 0.12],
          6: [0.06, 0.02, 0.46, 0.04, 0.36, 0.03, 0.03],
          7: [0.04, 0.02, 0.24, 0.03, 0.22, 0.05, 0.28, 0.12],
          8: [0.02, 0.01, 0.11, 0.03, 0.62, 0.02, 0.12, 0.03, 0.04],
          9: [0.03, 0.01, 0.12, 0.03, 0.54, 0.03, 0.10, 0.04, 0.07, 0.03]
        },
        noteAt6: '位置 6 的「它」还看不到“重”或“小”。切换句子，激光器和防尘箱的权重仍为 46% 和 36%。',
        noteAt8: '直到位置 8「小」，两句的前缀才出现差异。示例中“防尘箱”占 62%。注意力权重本身不能证明模型理解了指代。'
      }
    };

    var curKey = 'heavy';
    var focusIdx = 8;

    root.innerHTML = labShell(
      'INTERACTIVE LAB 13 · SELF-ATTENTION & CAUSAL MASK',
      '换掉句尾，前面的词能提前感知吗？',
      '先选位置 6 的“它”，再切换两句话。接着选位置 8 重试。下图使用人为设定的示例权重，后面的小矩阵则从向量实时计算。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm is-active" data-att-sc="heavy">句 A：因为它太【重】了</button>' +
      '<button type="button" class="lab-btn-sm" data-att-sc="small">句 B：因为它太【小】了</button>' +
      '</div>' +
      '<div class="lab-stage">' +
      '<div style="font-size:12px;color:var(--mute);margin-bottom:8px">点击任意词片设为当前查询词 Query（蓝色边框 = 当前词，灰色虚线 = 被因果掩码屏蔽的未来词）：</div>' +
      '<div id="att-toks" style="display:flex;flex-wrap:wrap;gap:7px;margin-bottom:14px"></div>' +
      '<div id="att-bars"></div>' +
      '</div>' +
      readout('att-msg') + '<details class="lab-help"><summary>按图 03a 计算一行注意力</summary>' +
      '<div class="lab-controls" id="att-row">' + ['亮','暗','差'].map((word,i) => button('att-row-'+i, '第 '+(i+1)+' 行 · '+word)).join('') +
      '</div><div id="att-numbers" role="status"></div></details>'
    );

    function render() {
      var sc = SCENARIOS[curKey];
      var row = sc.weights[focusIdx] || [];
      root.querySelector('#att-toks').innerHTML = sc.tokens.map(function (t, i) {
        var isCur = i === focusIdx;
        var isMasked = i > focusIdx;
        var w = isMasked ? 0 : (row[i] || 0);
        var bg = isCur ? 'var(--blue)' : (isMasked ? 'var(--surface-alt)' : 'rgba(27,83,205,' + (0.04 + w * 0.12).toFixed(2) + ')');
        var fg = isCur ? 'var(--surface)' : (isMasked ? 'var(--mute)' : 'var(--ink)');
        var border = isCur ? '2px solid var(--blue)' : (isMasked ? '1px dashed var(--edge)' : '1px solid rgba(27,83,205,0.28)');
        return '<button type="button" data-att-i="' + i + '" aria-pressed="' + isCur + '" style="padding:6px 11px;border-radius:9px;font-size:13px;font-weight:650;background:' + bg + ';color:' + fg + ';border:' + border + ';cursor:pointer">' +
          esc(t) + ' <small style="font:12px var(--font-mono)">[' + i + ']</small></button>';
      }).join('');

      root.querySelectorAll('[data-att-i]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          focusIdx = parseInt(btn.getAttribute('data-att-i'), 10);
          render();
          root.querySelector('[data-att-i="' + focusIdx + '"]').focus({preventScroll:true});
        });
      });

      root.querySelector('#att-bars').innerHTML = sc.tokens.map(function (t, i) {
        var isMasked = i > focusIdx;
        var w = isMasked ? 0 : (row[i] || 0);
        var pct = (w * 100).toFixed(0) + '%';
        return '<div class="lab-bar-row">' +
          '<span style="font-weight:' + (i === focusIdx ? '700' : '500') + ';color:' + (isMasked ? 'var(--mute)' : 'var(--ink)') + '">' + esc(t) + ' [' + i + ']</span>' +
          '<div class="lab-bar-track"><div class="lab-bar-fill' + (w >= 0.45 ? ' is-emerald' : '') + '" style="width:' + (w * 100).toFixed(1) + '%"></div></div>' +
          '<span style="font-family:var(--font-mono);text-align:right;color:' + (isMasked ? 'var(--coral)' : 'var(--sub)') + '">' + (isMasked ? '遮盖 0%' : pct) + '</span>' +
          '</div>';
      }).join('');

      var msg = root.querySelector('#att-msg');
      if (focusIdx === 8) msg.textContent = sc.noteAt8;
      else if (focusIdx === 6) msg.textContent = sc.noteAt6;
      else msg.textContent = '当前查询词为「' + sc.tokens[focusIdx] + '」（位置 ' + focusIdx + '）：只能与位置 0–' + focusIdx + ' 的历史词做点积并经过 Softmax 归一化（总和 100%），后面 ' + (sc.tokens.length - 1 - focusIdx) + ' 个未来词被因果掩码置为 -∞（权重 0%）。';
    }

    root.querySelectorAll('[data-att-sc]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        curKey = btn.getAttribute('data-att-sc');
        selectButton(root.querySelectorAll('[data-att-sc]'),btn);
        render();
      });
    });

    const query = [[1,0],[0,1],[1,1]];
    const values = [[2,0],[0,4],[2,4]];
    const rows = root.querySelectorAll('#att-row button');
    function calculate(idx) {
      selectButton(rows,rows[idx]);
      const scores = query.map(k => (query[idx][0]*k[0]+query[idx][1]*k[1])/Math.SQRT2);
      const masked = scores.map((s,i) => i>idx ? -Infinity : s);
      const norm = masked.reduce((sum,x)=>sum+Math.exp(x),0);
      const weights = masked.map(s => Math.exp(s)/norm);
      const out = [0,1].map(col => weights.reduce((sum,w,i)=>sum+w*values[i][col],0));
      const fmt = arr => '[' + arr.map(x=>Number.isFinite(x)?x.toFixed(4):'−∞').join(', ') + ']';
      const stages = [
        ['查询向量 q', '['+query[idx].join(', ')+']'],
        ['与三个键点积，除以 √2',fmt(scores)],
        ['未来位置的分数置为 −∞',fmt(masked)],
        ['逐项取指数再归一化',fmt(weights)],
        ['加权求和后的二维输出',fmt(out)]
      ];
      root.querySelector('#att-numbers').innerHTML = stages.map(([name,value]) =>
        '<div class="lab-gate"><span>'+name+'</span><code>'+value+'</code></div>').join('') +
        '<p>V 的三行为 [2, 0]、[0, 4]、[2, 4]，各乘上相应权重再逐列相加。显示值保留四位小数，计算使用未舍入权重。</p>';
    }
    rows.forEach((b,i)=>b.onclick=()=>calculate(i));
    calculate(1);
    render();
  };

  /* ----------------------------------------------------------------------
     14. kv-cache-sim (Ch 02): Multi-Turn KV Prefix Caching Cost & TTFT Lab
     ---------------------------------------------------------------------- */
  LABS['kv-cache-sim'] = function (root) {
    var mode = 'good';
    root.innerHTML = labShell(
      'INTERACTIVE LAB 14 · KV PREFIX CACHING SIMULATOR',
      '相同输入量，为什么重新计算的数量不同？',
      '每轮追加 600 token。假设缓存未过期、没有写入附加费、命中输入按原价的 15% 计费，忽略分块对齐和输出成本。切换时间戳位置，比较两组模拟账单。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm is-active" data-kv-mode="good">稳定前缀，尾部追加</button>' +
      '<button type="button" class="lab-btn-sm" data-kv-mode="bad">反例（时间戳放第 1 行）</button>' +
      '</div>' +
      '<div class="lab-grid-2" style="margin-bottom:14px">' +
      '<div class="lab-field"><label for="kv-pre">静态前缀（系统规则 + 工具表）<output id="kv-pre-o">6,000 tok</output></label><input id="kv-pre" type="range" min="2000" max="12000" step="1000" value="6000"></div>' +
      '<div class="lab-field"><label for="kv-turns">连续工具调用轮数 <output id="kv-turns-o">10 轮</output></label><input id="kv-turns" type="range" min="2" max="20" step="1" value="10"></div>' +
      '</div>' +
      '<div class="lab-kpis">' +
      '<div class="lab-kpi"><small>累计输入 Token</small><strong id="kv-tot">-</strong></div>' +
      '<div class="lab-kpi"><small>缓存命中 Token</small><strong id="kv-hit">-</strong></div>' +
      '<div class="lab-kpi"><small>输入命中比例</small><strong id="kv-rate">-</strong></div>' +
      '<div class="lab-kpi"><small>相对账单成本</small><strong id="kv-cost">-</strong></div>' +
      '</div>' +
      '<div class="lab-stage" id="kv-bars"></div>' +
      '<div class="lab-readout" id="kv-msg" role="status" aria-live="polite"></div>'
    );

    var preIn = root.querySelector('#kv-pre');
    var turnsIn = root.querySelector('#kv-turns');

    function render() {
      var pre = parseInt(preIn.value, 10);
      var turns = parseInt(turnsIn.value, 10);
      var stepAdd = 600;
      root.querySelector('#kv-pre-o').textContent = pre.toLocaleString() + ' tok';
      root.querySelector('#kv-turns-o').textContent = turns + ' 轮';

      var totalTok = 0, hitTok = 0;
      var rows = [];
      for (var t = 1; t <= turns; t++) {
        var dyn = t * stepAdd;
        var curTot = pre + dyn;
        var curHit = (mode === 'good' && t > 1) ? (pre + (t - 1) * stepAdd) : 0;
        totalTok += curTot;
        hitTok += curHit;
        if (t <= 6 || t === turns) {
          rows.push({ t: t, tot: curTot, hit: curHit, miss: curTot - curHit });
        }
      }
      var maxBar = pre + turns * stepAdd;
      var hitRate = totalTok > 0 ? (hitTok / totalTok) * 100 : 0;
      var relCost = totalTok > 0 ? (((totalTok - hitTok) + hitTok * 0.15) / totalTok) * 100 : 100;

      root.querySelector('#kv-tot').textContent = totalTok.toLocaleString();
      root.querySelector('#kv-hit').textContent = hitTok.toLocaleString();
      root.querySelector('#kv-rate').textContent = hitRate.toFixed(1) + '%';
      root.querySelector('#kv-cost').textContent = relCost.toFixed(0) + '%';

      root.querySelector('#kv-bars').innerHTML = rows.map(function (r) {
        var hw = (r.hit / maxBar) * 100;
        var mw = (r.miss / maxBar) * 100;
        return (r.t>7?'<div class="lab-omitted">中间轮次略</div>':'') + '<div class="lab-bar-row">' +
          '<span style="font-family:var(--font-mono)">第 ' + r.t + ' 轮</span>' +
          '<div class="lab-bar-track" style="display:flex">' +
          '<div style="width:' + hw.toFixed(1) + '%;background:var(--emerald);height:100%" title="缓存命中"></div>' +
          '<div style="width:' + mw.toFixed(1) + '%;background:' + (mode === 'good' ? 'var(--blue)' : 'var(--coral)') + ';height:100%" title="重新计算 Prefill"></div>' +
          '</div>' +
          '<span style="font-family:var(--font-mono);text-align:right">' + Math.round(r.miss / 100) / 10 + 'k</span>' +
          '</div>';
      }).join('') +
      '<div style="font-size:12px;color:var(--mute);margin-top:8px">绿色为命中，蓝色或红色为重新计算。右侧数字是本轮需要重新计算的 token 数，1k = 1,000。</div>';

      var msg = root.querySelector('#kv-msg');
      if (mode === 'good') {
        msg.className = 'lab-readout is-ok';
        msg.textContent = '在本例中，除第 1 轮冷启动外，后续每轮只需处理新增的 600 token。总输入命中比例为 ' + hitRate.toFixed(1) + '%，综合输入成本可压降至原始全算的约 ' + relCost.toFixed(0) + '%。';
      } else {
        msg.className = 'lab-readout is-bad';
        msg.textContent = '假设每轮从首个 token 开始就不同，缓存输入为 0， ' + totalTok.toLocaleString() + ' Tokens 全部被迫重新做 Prefill。';
      }
    }

    root.querySelectorAll('[data-kv-mode]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        mode = btn.getAttribute('data-kv-mode');
        selectButton(root.querySelectorAll('[data-kv-mode]'),btn);
        render();
      });
    });
    preIn.addEventListener('input', render);
    turnsIn.addEventListener('input', render);
    render();
  };

  /* ----------------------------------------------------------------------
     15. async-loop-sim (Ch 03): Sync vs Asyncio vs Blocking Sleep Visualizer
     ---------------------------------------------------------------------- */
  LABS['async-loop-sim'] = function (root) {
    var mode = 'async';
    root.innerHTML = labShell(
      'INTERACTIVE LAB 15 · ASYNCIO EVENT LOOP SIMULATOR',
      '等候工具时，其他请求能先发出去吗？',
      '使用三个本地计时器模拟 4、2、3 秒的等待，忽略调度开销。比较三种写法，观察 B 和 C 的启动时刻。',
      '<div class="lab-controls">' +
      '<button type="button" class="lab-btn-sm" data-al-m="sync">1. 同步串行（9.0s）</button>' +
      '<button type="button" class="lab-btn-sm is-active" data-al-m="async">2. asyncio 异步（4.0s）</button>' +
      '<button type="button" class="lab-btn-sm" data-al-m="block">3. 第一个任务阻塞（7.0s）</button>' +
      '</div>' +
      '<div class="lab-stage" id="al-svg"></div>' +
      '<div class="lab-readout" id="al-msg" role="status" aria-live="polite"></div>'
    );

    function render() {
      const starts = mode === 'sync' ? [0,4,6] : mode === 'async' ? [0,0,0] : [0,4,4];
      const jobs = [4,2,3].map((length,i) => ({
        name:'ABC'[i], length, start:starts[i], block: i===0 && mode==='block'
      }));
      root.querySelector('#al-svg').innerHTML = timeline('每格 1 秒，右侧为执行区间',jobs,9);

      var msg = root.querySelector('#al-msg');
      if (mode === 'sync') {
        msg.className = 'lab-readout is-warn';
        msg.textContent = '同步串行模式：服务员站在原地等 A 炒完再给 B 下单，总耗时等于三者之和 4 + 2 + 3 = 9.0 秒。';
      } else if (mode === 'async') {
        msg.className = 'lab-readout is-ok';
        msg.textContent = '三个任务分别等待 asyncio.sleep。遇到未就绪的等待对象，事件循环可以处理其他任务。总耗时约为 max(4, 2, 3) = 4 秒。';
      } else {
        msg.className = 'lab-readout is-bad';
        msg.textContent = '第一个任务执行 time.sleep(4)，事件循环停了 4 秒，B 和 C 只能随后并发等待。所以是 4 + max(2, 3) = 7 秒。';
      }
    }

    root.querySelectorAll('[data-al-m]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        mode = btn.getAttribute('data-al-m');
        selectButton(root.querySelectorAll('[data-al-m]'),btn);
        render();
      });
    });
    render();
  };

  /* ----------------------------------------------------------------------
     16. vector-cosine-lab (Ch 09): 2D Semantic Embedding & Cosine Similarity
     ---------------------------------------------------------------------- */
  LABS['vector-cosine-lab'] = function (root) {
    var DOCS = [
      { id: 'd1', name: '限流退避指南 (ERR-429)', x: 0.86, y: 0.51, col: 'var(--blue)' },
      { id: 'd2', name: '网关超时故障 (ERR-503)', x: 0.80, y: 0.60, col: 'var(--cyan)' },
      { id: 'd3', name: '沙箱权限与防注入', x: -0.25, y: 0.96, col: 'var(--coral)' },
      { id: 'd4', name: '光学准直与干涉仪', x: -0.88, y: 0.47, col: 'var(--emerald)' }
    ];
    var QUERIES = [
      { label: '提问：请求太频繁怎么退避？', x: 0.89, y: 0.45, hint: '“限流退避指南”的方向最接近这条查询，所以按余弦排序时它排在首位。' },
      { label: '提问：查精确错误码 ERR-429', x: 0.83, y: 0.56, hint: '两个错误码对应的方向非常接近，余弦相似度都接近 1。可加入 BM25 关键词检索，或专门匹配错误码。' },
      { label: '提问：如何拦截恶意网页注入？', x: -0.20, y: 0.98, hint: '查询与安全文档的夹角最小。将它与光学文档比较，留意夹角增大时余弦如何变化。' }
    ];
    var curQ = 0;

    root.innerHTML = labShell(
      'INTERACTIVE LAB 16 · EMBEDDING GEOMETRY & COSINE SIMILARITY',
      '两条文档向量只差几度，能选对错误码吗？',
      '这是人为构造的二维示例。圆弧上的点代表归一化后的文档，虚线为查询方向。横条从 0 向左右延伸，左端 −1、右端 1。',
      '<div class="lab-controls">' +
      QUERIES.map(function (q, i) {
        return '<button type="button" class="lab-btn-sm' + (i === 0 ? ' is-active' : '') + '" data-vq="' + i + '">' + esc(q.label) + '</button>';
      }).join('') +
      '</div>' +
      '<div class="lab-stage" id="vq-stage"></div>' +
      '<div class="lab-readout" id="vq-msg" role="status" aria-live="polite"></div>'
    );

    function render() {
      var q = QUERIES[curQ];
      var qLen = Math.hypot(q.x, q.y);
      var ox = 180, oy = 170, R = 132;

      var scored = DOCS.map(function (d) {
        var dLen = Math.hypot(d.x, d.y);
        var cos = (q.x * d.x + q.y * d.y) / (qLen * dLen);
        var deg = Math.acos(Math.max(-1, Math.min(1, cos))) * 180 / Math.PI;
        return { doc: d, cos: cos, deg: deg };
      }).sort(function (a, b) { return b.cos - a.cos; });

      var svgArrows = DOCS.map(function (d) {
        var len = Math.hypot(d.x,d.y);
        var x2 = ox + d.x * R/len, y2 = oy - d.y * R/len;
        var shift = d.id === 'd1' ? 23 : -10;
        return '<line x1="' + ox + '" y1="' + oy + '" x2="' + x2.toFixed(1) + '" y2="' + y2.toFixed(1) + '" stroke="' + d.col + '" stroke-width="2.4" stroke-linecap="round"/>' +
          '<circle cx="' + x2.toFixed(1) + '" cy="' + y2.toFixed(1) + '" r="4.5" fill="' + d.col + '"/>' +
          '<text x="' + (x2 + (d.x >= 0 ? 7 : -7)).toFixed(1) + '" y="' + (y2 + shift).toFixed(1) + '" font-size="16" font-weight="600" fill="var(--ink)" text-anchor="' + (d.x >= 0 ? 'start' : 'end') + '">' + esc(d.id.toUpperCase()) + '</text>';
      }).join('');

      var qx2 = ox + (q.x / qLen) * R, qy2 = oy - (q.y / qLen) * R;
      var svgHtml =
        '<svg viewBox="0 0 360 195" style="max-width:360px;margin:0 auto" role="img" aria-label="二维向量余弦相似度示意图">' +
        '<path d="M ' + (ox - R) + ' ' + oy + ' A ' + R + ' ' + R + ' 0 0 1 ' + (ox + R) + ' ' + oy + '" fill="none" stroke="var(--rule)" stroke-dasharray="4 3"/>' +
        '<line x1="20" y1="' + oy + '" x2="340" y2="' + oy + '" stroke="var(--rule)"/>' +
        '<line x1="' + ox + '" y1="18" x2="' + ox + '" y2="' + oy + '" stroke="var(--rule)"/>' +
        svgArrows +
        '<line x1="' + ox + '" y1="' + oy + '" x2="' + qx2.toFixed(1) + '" y2="' + qy2.toFixed(1) + '" stroke="#d4892a" stroke-width="3.2" stroke-dasharray="6 3"/>' +
        '<circle cx="' + qx2.toFixed(1) + '" cy="' + qy2.toFixed(1) + '" r="5.5" fill="#d4892a"/>' +
        '<text x="' + ox + '" y="' + (oy + 16) + '" font-size="15" fill="var(--mute)" text-anchor="middle">原点 (0, 0) · 虚线为查询方向</text>' +
        '</svg>';

      var barsHtml = scored.map(function (item) {
        const w = Math.abs(item.cos)*50;
        return `<div class="lab-sample"><span>${item.doc.id.toUpperCase()} · ${esc(item.doc.name)}</span>
          <span>${item.deg.toFixed(1)}° · <strong>${item.cos.toFixed(4)}</strong></span>
          <div class="lab-bar-track"><div class="lab-bar-fill" style="width:${w}%;margin-left:${item.cos<0?50-w:50}%;background:${item.doc.col}"></div></div></div>`;
      }).join('');

      root.querySelector('#vq-stage').innerHTML =
        '<div class="lab-cosines"><div>' + svgHtml + '</div><div>' + barsHtml + '</div></div>';
      root.querySelector('#vq-msg').textContent = q.hint;
    }

    root.querySelectorAll('[data-vq]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        curQ = parseInt(btn.getAttribute('data-vq'), 10);
        selectButton(root.querySelectorAll('[data-vq]'),btn);
        render();
      });
    });
    render();
  };

  // Mount all present widgets
  function mountAll() {
    document.querySelectorAll('[data-widget]').forEach(function (el) {
      var name = el.getAttribute('data-widget');
      if (LABS[name] && !el.getAttribute('data-mounted')) {
        el.setAttribute('data-mounted', '1');
        LABS[name](el);
        el.querySelectorAll('button.is-active').forEach(b => b.setAttribute('aria-pressed','true'));
        el.querySelectorAll('.lab-log').forEach(node => node.tabIndex = 0);
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountAll);
  else mountAll();
})();
