/* Chapter experiments. Build each workbench off-DOM so the source links survive a failed enhancement. */
(function () {
  'use strict';

  const STORE_KEY = 'af_api_cfg_session';
  let activeConfig = null;
  // Older versions persisted a credential across sessions. Do not re-use it.

  const PRESETS = {
    deepseek: { baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-flash' },
    openai: { baseUrl: 'https://api.openai.com/v1', model: 'gpt-6.2-sol' },
    openrouter: { baseUrl: 'https://openrouter.ai/api/v1', model: 'deepseek/deepseek-chat' },
    ollama: { baseUrl: 'http://127.0.0.1:11434/v1', model: 'qwen4' },
    custom: { baseUrl: '', model: '' }
  };

  let serverStatus = { available: false, envKeyConfigured: false, defaultBaseUrl: PRESETS.deepseek.baseUrl, defaultModel: PRESETS.deepseek.model };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function renderMiniInline(text) {
    return esc(text).replace(/`([^`]+)`/g, '<code>$1</code>');
  }

  function highlightPyLine(line) {
    var re = /(#[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(@[A-Za-z_]\w*)|\b(def|class|return|for|in|if|elif|else|while|import|from|as|with|try|except|finally|raise|pass|break|continue|and|or|not|is|None|True|False|lambda|yield|assert|async|await)\b|\b(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b/g;
    var out = '';
    var last = 0;
    var m;
    while ((m = re.exec(line)) !== null) {
      if (m.index > last) out += esc(line.slice(last, m.index));
      var full = m[0];
      if (m[1]) out += '<span class="tok-com">' + esc(full) + '</span>';
      else if (m[2]) out += '<span class="tok-str">' + esc(full) + '</span>';
      else if (m[3]) out += '<span class="tok-dec">' + esc(full) + '</span>';
      else if (m[4]) out += '<span class="tok-kw">' + esc(full) + '</span>';
      else if (m[5]) out += '<span class="tok-num">' + esc(full) + '</span>';
      else out += esc(full);
      last = m.index + full.length;
    }
    if (last < line.length) out += esc(line.slice(last));
    return out;
  }


  const loopback = host => ['127.0.0.1', 'localhost', '[::1]'].includes(host);
  const byId = id => document.getElementById(id);
  const button = (act, label, cls = '') => `<button type="button" class="ws-button ${cls}" data-act="${act}">${label}</button>`;
  const numbered = n => String(n).padStart(2, '0');
  const layerName = stage => esc(String(stage.layer || '').split('·').pop().trim());

  function loadCfg() {
    try {
      const cfg = activeConfig || JSON.parse(sessionStorage.getItem(STORE_KEY));
      if (cfg && ['model','baseUrl','apiKey'].every(key => typeof cfg[key] === 'string')) return {...cfg};
    } catch { /* File URLs and private tabs may not provide storage. */ }
    return {preset:'deepseek', ...PRESETS.deepseek, apiKey:'', useEnvKey:false};
  }

  function validEndpoint(endpoint) {
    try {
      const url = new URL(endpoint);
      return !url.username && !url.password && !url.search && !url.hash &&
        (url.protocol === 'https:' || (url.protocol === 'http:' && loopback(url.hostname)));
    } catch { return false; }
  }

  function validate(cfg) {
    if (cfg.useEnvKey && !serverStatus.envKeyConfigured) return '本机环境密钥不可用，请重新配置 API。';
    if (!validEndpoint(cfg.baseUrl)) return '请使用 HTTPS 或本机回环地址。地址里不能带密钥或查询参数。';
    if (!cfg.model.trim()) return '请填写模型名称。';
    if (!cfg.useEnvKey && !cfg.apiKey.trim()) return '请先在「配置 API」中填写密钥并保存。';
    return '';
  }

  function confirmRequest(cfg, test) {
    const action = test ? '发送「回复 OK」来测试连接' : serverStatus.available
      ? '运行本章 Python 实验，可能多次调用模型' : '直接发送当前任务，获取单轮回答';
    const retry=serverStatus.available?'本机客户端遇到临时错误时每轮最多尝试三次。\n':'';
    return window.confirm(`${action}。\n${retry}服务地址  ${cfg.baseUrl}\n模型  ${cfg.model}\n调用可能产生费用，确认继续吗？`);
  }

  function syncApiButtons() {
    const cfg = loadCfg();
    const ready = !validate(cfg);
    document.querySelectorAll('[data-act="open-cfg"]').forEach(btn => {
      btn.textContent = ready ? '修改 API 设置' : '配置 API';
      btn.closest('.wb-live').querySelector('[data-model]').textContent = ready
        ? `已选择 ${cfg.useEnvKey ? serverStatus.defaultModel : cfg.model}${cfg.useEnvKey ? '（本机密钥）' : ''}`
        : '尚未配置模型';
    });
  }

  // Cap both transport and JSON parsing. Never resubmit a POST on timeout or malformed response.
  async function request(url, options, timeout) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const res = await fetch(url, {...options, signal:controller.signal, cache:'no-store', redirect:'error'});
      if (!res.ok) {
        const reason = {401:'请检查密钥',403:'请检查模型权限',404:'请检查服务地址和模型名称',429:'已达到请求限制'}[res.status];
        throw new Error(`请求失败（HTTP ${res.status}）${reason ? '，'+reason : ''}。`);
      }
      const data = await res.json();
      if (!data || data.error || data.ok === false) throw new Error('服务未返回有效结果，请检查地址和模型。');
      return data;
    } catch (error) {
      if (controller.signal.aborted) throw new Error('等待响应超时。');
      if (error instanceof SyntaxError) throw new Error('服务返回的内容不是有效的 JSON。');
      if (error instanceof TypeError) throw new Error('无法连接服务。请检查网络和浏览器的跨域设置。');
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  async function probeServer() {
    if (!/^https?:$/.test(location.protocol) || !loopback(location.hostname)) return;
    let info;
    try { info = await request('/api/status', {}, 4000); } catch { return; }
    if (info.ok !== true || !info.python) return;
    serverStatus = {
      available:true, envKeyConfigured:Boolean(info.env_key_configured),
      defaultBaseUrl:info.default_base_url || PRESETS.deepseek.baseUrl,
      defaultModel:info.default_model || PRESETS.deepseek.model
    };
    document.querySelectorAll('[data-act="run-python"]').forEach(btn => btn.hidden = false);
    document.querySelectorAll('[data-act="run-live"]').forEach(btn => btn.textContent = '运行本章实验');
    document.querySelectorAll('[data-live-hint]').forEach(el => el.textContent = '已连接本机 Python。实验可能多次调用模型，临时错误可能触发重试，按服务商标准计费。');
    const hint = byId('api-server-hint');
    hint.classList.add('is-ok');
    hint.textContent = `已连接本机 Python ${info.python}。测试和运行都可能计费。${serverStatus.envKeyConfigured ? '可选用本机环境密钥。' : ''}`;
    byId('api-env-row').hidden = !serverStatus.envKeyConfigured;
    syncApiButtons();
  }

  function retryNote(){
    return serverStatus.available
      ? '本机客户端可能已重试。再次提交前请核对服务商的请求和用量记录。'
      : '本页没有重复发送。再次提交前请核对服务商的请求和用量记录。';
  }

  async function callModel(cfg, stage, prompt) {
    const test = !stage;
    const local = serverStatus.available;
    const started = performance.now();
    const headers = {'Content-Type':'application/json'};
    let url, body;
    if (local) {
      url = test ? '/api/llm/chat' : '/api/lab/run';
      body = {model:cfg.model, base_url:cfg.baseUrl, api_key:cfg.apiKey, use_env_key:cfg.useEnvKey};
      if (test) body.messages = [{role:'user', content:'回复 OK'}];
      else Object.assign(body, {stage_id:stage.id, mode:'live', prompt});
    } else {
      url = cfg.baseUrl.replace(/\/+$/, '');
      if (!url.endsWith('/chat/completions')) url += '/chat/completions';
      headers.Authorization = 'Bearer ' + cfg.apiKey;
      const messages = test ? [{role:'user', content:'回复 OK'}] : [
        {role:'system', content:`本章实验是「${stage.title}」。请说明如何完成任务。网页没有运行 Python 或工具，请明确区分预测和实测。`},
        {role:'user', content:prompt}
      ];
      body = {model:cfg.model, messages};
      if (new URL(url).hostname === 'api.deepseek.com') {
        body.thinking = {type:'disabled'};
        body.max_tokens = test ? 32 : 450;
      } else if (/(?:^|\/)(o1|o3|o4|gpt-5|gpt-6)|reasoner|thinking/i.test(cfg.model)) {
        body.max_completion_tokens = test ? 128 : 900;
      } else {
        body.max_tokens = test ? 16 : 450;
        body.temperature = test ? 0 : 0.1;
      }
    }
    const data = await request(url, {method:'POST',headers,body:JSON.stringify(body)}, test ? 30000 : 120000);
    if (local && !test) {
      if (!data.ok || data.result?.stage_id !== stage.id || data.result.mode !== 'live') throw new Error('实验结果缺失或与本次请求不符。');
      return data.result;
    }
    if (!local && (data.choices?.[0]?.finish_reason !== 'stop' || data.choices?.[0]?.message?.refusal)) {
      throw new Error('模型未正常完成，未采用这次文字。请检查结束原因和输出限制。');
    }
    const text = local ? data.response?.text : data.choices?.[0]?.message?.content;
    if (typeof text !== 'string' || !text.trim()) throw new Error('模型没有返回文字，请核对模型和输出限制。');
    const usage = data.usage || {};
    return {
      mode:'static-preview', model:data.model || cfg.model, passed:null, final_answer:text,
      total_latency_ms:Math.round(performance.now()-started), prompt_tokens:usage.prompt_tokens,
      completion_tokens:usage.completion_tokens,
      cache_hit_tokens:usage.cache_hit_tokens ?? usage.prompt_cache_hit_tokens ?? usage.prompt_tokens_details?.cached_tokens,
      cache_write_tokens:usage.cache_write_tokens ?? usage.prompt_tokens_details?.cache_write_tokens,
      usage_complete:usage.usage_complete ?? (Number.isInteger(usage.prompt_tokens) && Number.isInteger(usage.completion_tokens)),
      usage_attempts:usage.usage_attempts || 1, usage_known:usage.usage_known
    };
  }

  function setupApiDialog() {
    const dlg = byId('api-config-dialog');
    const triggers = [...document.querySelectorAll('[data-act="open-cfg"]')];
    const preset = byId('api-preset'), model = byId('api-model'), base = byId('api-base-url');
    const key = byId('api-key'), env = byId('api-use-env'), test = byId('api-test-btn');
    const save = byId('api-save-btn'), clear = byId('api-clear-btn'), message = byId('api-test-msg');
    const close = byId('api-config-close');
    if (!triggers.length) return;
    // An older, unversioned chapter may still contain its header shortcut.
    document.querySelector('.site-header #api-config-open')?.remove();
    const body = dlg?.querySelector('.api-dialog-body');
    if (![dlg?.showModal,body,preset,model,base,key,env,test,save,clear,message,close,byId('api-env-row'),byId('api-server-hint')].every(Boolean)) {
      triggers.forEach(btn => {
        const group = btn.closest('details');
        group.innerHTML = '<summary>联网实验暂不可用</summary>API 设置未加载，请使用离线回放。';
      });
      return;
    }
    triggers[0].id = 'api-config-open';
    let version = 0, draft;
    function note(text = '', state = '') {
      message.className = 'api-status-note ' + state;
      message.textContent = text;
      if (text && dlg.open) message.scrollIntoView({block:'nearest'});
    }
    function invalidate() { version++; note(); }
    function useSource() {
      [preset,model,base,key].forEach(input => input.disabled = env.checked);
      base.value = env.checked ? serverStatus.defaultBaseUrl : draft.baseUrl;
      model.value = env.checked ? serverStatus.defaultModel : draft.model;
      if (env.checked) key.value = '';
    }
    function read() {
      return {preset:preset.value, baseUrl:base.value.trim().replace(/\/+$/, ''), model:model.value.trim(),
        apiKey:env.checked ? '' : key.value.trim(), useEnvKey:env.checked};
    }
    function populate() {
      invalidate();
      draft = loadCfg();
      preset.value = draft.preset;
      key.value = draft.apiKey;
      env.checked = Boolean(draft.useEnvKey && serverStatus.envKeyConfigured);
      useSource();
    }
    triggers.forEach(btn => btn.addEventListener('click', () => {
      populate();
      dlg.showModal();
      body.scrollTop = 0;
    }));
    close.addEventListener('click', () => dlg.close());
    dlg.addEventListener('close', () => { invalidate(); key.value = ''; draft = null; });
    dlg.addEventListener('input', invalidate);
    env.addEventListener('change', () => {
      if (env.checked) draft = {baseUrl:base.value, model:model.value};
      useSource();
    });
    base.addEventListener('input', () => {
      preset.value = 'custom';
      key.value = '';
    });
    preset.addEventListener('change', () => {
      key.value = '';
      base.value = PRESETS[preset.value].baseUrl;
      model.value = PRESETS[preset.value].model;
    });
    save.addEventListener('click', () => {
      invalidate();
      const cfg = read();
      const problem = validate(cfg);
      if (problem) return note(problem, 'is-bad');
      activeConfig = cfg;
      try {
        sessionStorage.setItem(STORE_KEY, JSON.stringify(cfg));
        activeConfig = null;
        note('已保存到当前标签页，关闭设置后即可使用。', 'is-ok');
      } catch { note('浏览器禁用了存储，设置仅在本页刷新前有效。'); }
      syncApiButtons();
    });
    clear.addEventListener('click', () => {
      invalidate();
      activeConfig = {preset:'deepseek', ...PRESETS.deepseek, apiKey:'', useEnvKey:false};
      let removed = true;
      try {
        sessionStorage.removeItem(STORE_KEY);
        activeConfig = null;
      } catch { removed = false; }
      try { localStorage.removeItem('af_api_cfg_v2'); } catch { removed = false; }
      populate();
      syncApiButtons();
      note(removed ? '已清除本标签页的设置和旧版密钥。' : '已清除本页设置。无法访问浏览器存储，请在浏览器中清除本站数据。');
    });
    test.addEventListener('click', async () => {
      if (test.disabled) return;
      const cfg = read();
      const problem = validate(cfg);
      if (problem) return note(problem, 'is-bad');
      if (!confirmRequest(cfg, true)) return note('已取消测试，未发送请求。');
      const pending = ++version;
      test.disabled = true;
      test.textContent = '测试中…';
      note('正在等待模型回复。');
      try {
        await callModel(cfg);
        if (pending === version) {
          const saved = loadCfg();
          const current = Object.keys(cfg).every(field => saved[field] === cfg[field]);
          note(`${cfg.model} 已回复。${current ? '' : '要使用这组设置，请先保存。'}`, 'is-ok');
        }
      } catch (error) {
        if (pending === version) note(error.message + retryNote(), 'is-bad');
      } finally {
        test.disabled = false;
        test.textContent = '测试连接';
      }
    });
    window.addEventListener('pageshow', event => {
      if (!event.persisted) return;
      if (dlg.open) dlg.close();
      syncApiButtons();
    });
    syncApiButtons();
    probeServer();
  }

  function jsonBlock(label, value) {
    return `<details class="ws-json"><summary>${label}</summary><pre tabindex="0">${esc(JSON.stringify(value, null, 2))}</pre></details>`;
  }

  function renderReceipt(step) {
    let detail = step.detail;
    if (typeof detail === 'string' && /^\s*[\[{]/.test(detail)) {
      try { detail = JSON.parse(detail); } catch { /* A text message can start with a bracket. */ }
    }
    const data = detail?.data;
    let short = '';
    if (data?.candidate_id) short = `版本 ${data.version} · ${data.candidate_id}`;
    if (Array.isArray(data?.failures) && Number.isInteger(data.checked_cases)) {
      const first = data.failures[0];
      short = `检查 ${data.checked_cases} 个用例，${data.failures.length} 个失败。`;
      if (first) short += ` 首个失败输入 ${JSON.stringify(first.args)}，预期 ${first.expected}，实际 ${first.got}。`;
    }
    const structured = detail && typeof detail === 'object';
    const body = !structured ? `<div>${esc(detail || '没有附加回执。')}</div>` :
      (short ? `<div>${esc(short)}</div>` : '') + jsonBlock(step.role === 'TOOL' ? '工具回执' : '查看数据', detail);
    return body + (step.state && Object.keys(step.state).length ? jsonBlock('执行后的状态', step.state) : '');
  }

  function renderTrace(result, rerun) {
    const preview = result?.mode === 'static-preview';
    const steps = result?.steps;
    if (!preview && (!Array.isArray(steps) || !steps.length || typeof result.passed !== 'boolean')) {
      throw new Error('未收到完整的运行记录。');
    }
    const status = preview ? '单轮回答 · 未运行工具' : result.passed ? '断言通过' : '断言未通过';
    const title = result.mode === 'offline' ? (rerun ? '本机 Python · 离线运行' : '离线回放') : esc(result.model);
    const usage = result.mode === 'offline' ? '' : [
      ['耗时','total_latency_ms','ms'], ['输入','prompt_tokens','词元'],
      ['缓存命中','cache_hit_tokens','词元'], ['缓存写入','cache_write_tokens','词元'], ['输出','completion_tokens','词元']
    ].map(([label,key,unit]) => {
      const value=result[key], count=result.usage_known?.[key];
      const partial=Number.isInteger(count) && count<result.usage_attempts;
      const number=Number.isFinite(value) ? value+' '+unit : '未报告';
      const note=partial && count>0 ? '（'+Number(count)+'/'+Number(result.usage_attempts)+' 次）' : '';
      return `<span>${label} ${number}${note}</span>`;
    }).join('')+(result.usage_complete===false?'<span>用量不全，仅列已知小计。请核对服务商账单。</span>':'');
    const rows = preview ? '' : steps.map((step,i) => `
      <li class="ws-entry${step.ok === false ? ' is-bad' : ''}">
        <div class="ws-entry-head"><span>${numbered(i+1)} · ${esc(step.role)}</span>
          <code>${esc(step.action)}</code>${step.ok === false ? '<strong>未通过</strong>' : ''}</div>
        ${step.thought ? `<div>${esc(step.thought)}</div>` : ''}
        <div class="ws-receipt">${renderReceipt(step)}</div>
      </li>`).join('');
    return `<div class="ws-verdict${result.passed === false ? ' is-bad' : ''}">
        <span>${title}</span><strong>${status}</strong></div>
      ${usage ? `<div class="ws-usage">${usage}</div>` : ''}
      ${rows ? `<ol class="ws-log">${rows}</ol>` : ''}
      ${result.final_answer ? `<div class="ws-answer"><strong>${preview ? '模型回复' : '最终输出'}</strong>${esc(result.final_answer)}</div>` : ''}
      ${result.summary && Object.keys(result.summary).length ? jsonBlock('运行摘要（JSON）', result.summary) : ''}`;
  }

  function renderRunner(root, stage) {
    const presets = Array.isArray(stage.presets) ? stage.presets.filter(p => p?.label && p.prompt) : [];
    root.innerHTML = `
      <div class="ws-replay">
        ${button('run-offline','查看离线回放','ws-primary')}
        <button type="button" class="ws-button" data-act="run-python" hidden>在本机离线重跑</button>
      </div>
      <details class="wb-live">
        <summary>联网调用模型</summary>
        <div class="ws-note" data-live-hint>网页只发送一次提问。要运行 Python 工具，请在项目目录执行 <code>python server.py</code>，再打开
          <a href="http://127.0.0.1:3000/chapters/${esc(stage.chapter_href)}#${stage.id}">本地实验台</a>。</div>
        <div class="ws-actions">${button('open-cfg','配置 API')}<span data-model role="status"></span></div>
        <label for="wb-prompt-${stage.id}">发给模型的任务</label>
        <div class="ws-presets">${presets.map((p,i) => `<button type="button" class="ws-button" data-wb-preset="${i}">${esc(p.label)}</button>`).join('')}</div>
        <textarea id="wb-prompt-${stage.id}" rows="4" required>${esc(presets[0]?.prompt)}</textarea>
        ${button('run-live','发送单轮提问','ws-primary')}
      </details>
      <div class="ws-run-status" role="status"></div>
      <div class="ws-trace" data-out="trace" role="region" tabindex="-1" aria-label="运行记录"></div>`;
    const prompt = root.querySelector('textarea');
    const tasks = root.querySelectorAll('[data-wb-preset]');
    function selectTask() {
      tasks.forEach((btn,i) => btn.setAttribute('aria-pressed', String(prompt.value === presets[i].prompt)));
    }
    tasks.forEach((btn,i) => btn.addEventListener('click', () => {
      prompt.value = presets[i].prompt;
      selectTask();
    }));
    prompt.addEventListener('input', selectTask);
    selectTask();
    const rerun = root.querySelector('[data-act="run-python"]');
    const offline = root.querySelector('[data-act="run-offline"]');
    const live = root.querySelector('[data-act="run-live"]');
    const trace = root.querySelector('[data-out="trace"]');
    const status = root.querySelector('.ws-run-status');
    const config = root.querySelector('[data-act="open-cfg"]');
    config.setAttribute('aria-haspopup','dialog');
    config.setAttribute('aria-controls','api-config-dialog');
    function nearControls() {
      const rect = live.getBoundingClientRect();
      return !root.hidden && rect.bottom > 0 && rect.top < innerHeight;
    }
    function notify(text, bad = false) {
      status.textContent = text;
      status.classList.toggle('is-bad', bad);
      if (text && nearControls()) status.scrollIntoView({block:'nearest'});
    }
    function show(result, fromPython = false) {
      trace.innerHTML = renderTrace(result, fromPython);
      notify('');
      if (!root.hidden && (result.mode === 'offline' || (nearControls() && document.activeElement === document.body))) {
        trace.focus({preventScroll:true});
        trace.scrollIntoView({block:'start'});
      }
    }
    offline.addEventListener('click', () => {
      try {
        const sample = stage.offline_sample;
        if (sample?.stage_id !== stage.id || sample.mode !== 'offline') throw new Error();
        show(sample);
      } catch {
        notify(`回放数据不完整。可在项目目录运行 python labs/${stage.file} --offline 查看记录。`, true);
        status.scrollIntoView({block:'nearest'});
      }
    });
    const controls = [offline,rerun,live,config,prompt,...tasks];
    rerun.addEventListener('click', async () => {
      if (!serverStatus.available || rerun.disabled) return;
      controls.forEach(el => el.disabled = true);
      trace.replaceChildren();
      trace.setAttribute('aria-busy','true');
      notify('正在本机运行本章示例…');
      try {
        const {result} = await request('/api/lab/run', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({stage_id:stage.id,mode:'offline'})
        }, 120000);
        if (result?.stage_id !== stage.id || result.mode !== 'offline') throw new Error('未收到本章的离线记录。');
        show(result, true);
      } catch {
        notify(`本机运行失败。请在项目目录执行 python labs/${stage.file} --offline 查看报错。`, true);
      } finally {
        trace.setAttribute('aria-busy','false');
        controls.forEach(el => el.disabled = false);
      }
    });
    live.addEventListener('click', async () => {
      if (live.disabled) return;
      const cfg = loadCfg();
      if (cfg.useEnvKey) Object.assign(cfg,{baseUrl:serverStatus.defaultBaseUrl, model:serverStatus.defaultModel, apiKey:''});
      const problem = validate(cfg);
      if (problem) {
        root.querySelector('[data-model]').textContent = problem;
        config.focus();
        return;
      }
      if (!prompt.value.trim()) { notify('请填写任务或选择一个示例。', true); prompt.focus(); return; }
      if (!confirmRequest(cfg, false)) return notify('已取消，未发送请求。');
      controls.forEach(el => el.disabled = true);
      trace.replaceChildren();
      trace.setAttribute('aria-busy', 'true');
      notify('已发送任务，正在等待模型回复…');
      try {
        show(await callModel(cfg, stage, prompt.value.trim()));
      } catch (error) {
        notify(error.message + retryNote(), true);
      } finally {
        trace.setAttribute('aria-busy', 'false');
        controls.forEach(el => el.disabled = false);
      }
    });
  }

  function linesOf(code) {
    return code.replace(/\r\n/g, '\n').replace(/\n$/, '').split('\n');
  }

  function sourcePanel(file, sdk = false) {
    const controls = sdk ? button('copy-eco','复制源码') : [
      button('toggle-full','完整源码'), button('copy-slice','复制本段'), button('copy-all','复制全文')
    ].join('');
    return `<div class="ws-source">
      <div class="ws-file"><a href="../${esc(file)}">${esc(file)}</a><span data-slice-badge></span></div>
      <div class="ws-tools">${controls}${button('wrap','自动换行')}</div>
      <div class="wb-code-scroll" tabindex="0" role="region" aria-label="${esc(file)} 源码">
        <div class="wb-code-table" data-code-table></div>
      </div></div>`;
  }

  function bindCopy(root, act, content) {
    const btn = root.querySelector('[data-act="'+act+'"]');
    const label = btn.textContent;
    btn.setAttribute('aria-live','polite');
    btn.addEventListener('click', async () => {
      if (btn.textContent !== label) return;
      try {
        await window.afCopy(btn, content());
      } catch {
        btn.textContent = '请手动复制';
        setTimeout(() => btn.textContent = label, 1800);
      }
    });
  }

  function codeView(root, lines) {
    const scroll = root.querySelector('.wb-code-scroll');
    const table = root.querySelector('[data-code-table]');
    const wrap = root.querySelector('[data-act="wrap"]');
    const badge = root.querySelector('[data-slice-badge]');
    const highlighted = lines.map(line => highlightPyLine(line));
    let pref;
    try {pref=localStorage.getItem('af_wrap')} catch {}
    function setWrapped(on){
      const y=scroll.getBoundingClientRect().top;
      const anchor=scroll.clientHeight ? [...table.children].find(row=>row.getBoundingClientRect().bottom>y) : null;
      const previous=anchor?.getBoundingClientRect().top;
      scroll.classList.toggle('ws-wrap',on);
      wrap.setAttribute('aria-pressed',String(on));
      wrap.title=on?'关闭全书代码自动换行':'开启全书代码自动换行';
      if(anchor)scroll.scrollTop+=anchor.getBoundingClientRect().top-previous;
    }
    setWrapped(pref!=='no');
    document.addEventListener('af-code-wrap',e=>setWrapped(e.detail));
    wrap.addEventListener('click', () => {
      const on=!scroll.classList.contains('ws-wrap');
      if(window.afSetCodeWrap)window.afSetCodeWrap(on,wrap);
      else setWrapped(on);
    });
    return (start, end, full) => {
      const first = full ? 1 : start;
      const last = full ? lines.length : end;
      const focused = start && end;
      badge.textContent = focused ? `第 ${start}–${end} 行 / 共 ${lines.length} 行` : `共 ${lines.length} 行`;
      const html = [];
      for (let i=first; i<=last; i++) {
        const hit = focused && i >= start && i <= end;
        html.push(`<div class="wb-code-line${hit ? ' is-hl' : ''}" data-line="${i}"><span aria-hidden="true" class="wb-ln" data-num="${i}"></span><span class="wb-lc">${highlighted[i-1] || ' '}</span></div>`);
      }
      table.innerHTML = html.join('');
      scroll.scrollLeft = 0;
      const target = table.querySelector('.is-hl');
      scroll.scrollTop = full && target ? Math.max(0,target.offsetTop - 24) : 0;
    };
  }

  function renderSdk(root, eco) {
    const lines = linesOf(eco.code);
    const project = eco.step === 6 ? '#handoff' : eco.step ? '#step-'+eco.step : '';
    root.innerHTML = `<div class="ws-upgrade">
      <strong>${esc(eco.title || eco.stack)}</strong><p>${renderMiniInline(eco.problem || '')}</p>
      <small>${esc(eco.stack)}</small></div>
      <div class="ws-note">标准库和 SDK 共用 Python 3.11 及以上的项目环境。首次使用 SDK 时，激活同一份 <code>.venv</code>，按<a href="../chapters/00-engineering-launchpad.html#sdk">第 00 章</a>运行 <code>uv sync --locked --active --inexact</code> 补装依赖，再执行下面的命令。</div>
      <div class="ws-command"><code>${esc(eco.run_cmd)}</code>${button('copy-command', '复制命令')}</div>
      ${sourcePanel('labs_ecosystem/' + eco.file, true)}
      <div class="ws-return"><p>${esc(eco.practice || '')}</p><a href="../station.html${project}">接回双站工程 →</a></div>`;
    codeView(root, lines)(null, null, true);
    bindCopy(root, 'copy-eco', () => eco.code);
    bindCopy(root, 'copy-command', () => eco.run_cmd);
  }

  function renderCode(root, stage) {
    const lines = linesOf(stage.code);
    const walks = Array.isArray(stage.walkthrough) ? stage.walkthrough.filter(w =>
      w?.title && Array.isArray(w.lines) && w.lines.length === 2 && w.lines.every(Number.isInteger) &&
      w.lines[0] > 0 && w.lines[0] <= w.lines[1] && w.lines[1] <= lines.length
    ) : [];
    const steps = walks.map((w,i) => `<button type="button" data-walk="${i}">
      <span>${numbered(i+1)}</span>${esc(w.title)}</button>`).join('');
    const extra = ['stage-01','stage-05'].includes(stage.id)
      ? '<a class="ws-extra" href="../labs/agent_builder/candidates.py">查看候选函数和边界测试 →</a>' : '';
    root.innerHTML = `
      <div class="ws-walks" role="group" aria-label="分步阅读源码">${steps}</div>
      <div class="ws-explainer" tabindex="-1"></div>
      ${sourcePanel('labs/' + stage.file)}
      <div class="ws-notes"></div>${extra}
      <div class="ws-next">
        <button class="ws-button" type="button" data-nav="prev">← 上一步</button>
        <span role="status" data-step-status></span>
        <button class="ws-button ws-primary" type="button" data-nav="next">下一步 →</button>
      </div>`;
    const render = codeView(root, lines);
    const toggle = root.querySelector('[data-act="toggle-full"]');
    const explainer = root.querySelector('.ws-explainer');
    bindCopy(root, 'copy-all', () => stage.code);
    if (!walks.length) {
      explainer.textContent = '分步讲解暂不可用，可直接阅读完整源码。';
      root.querySelector('.ws-next').hidden = true;
      toggle.hidden = root.querySelector('[data-act="copy-slice"]').hidden = true;
      render(null,null,true);
      return;
    }

    const buttons = root.querySelectorAll('[data-walk]');
    const prev = root.querySelector('[data-nav="prev"]');
    const next = root.querySelector('[data-nav="next"]');
    let index = 0, full = false;
    function activate(i) {
      index = i;
      const walk = walks[i];
      buttons.forEach((btn,j) => btn.setAttribute('aria-pressed',String(i === j)));
      const notes = Array.isArray(walk.python_notes) ? walk.python_notes : [];
      const io = (title, value) => value ? `<div><strong>${title}</strong>${renderMiniInline(value)}</div>` : '';
      explainer.innerHTML = `<div class="ws-instruction"><strong>${esc(walk.layer)}</strong>${renderMiniInline(walk.what)}</div>
        <div class="ws-io">${io('输入', walk.io_in)}${io('输出', walk.io_out)}</div>`;
      root.querySelector('.ws-notes').innerHTML = `
        ${io('设计思路',walk.why)}${io('容易出错的地方',walk.pitfall)}
        ${notes.length ? `<strong>Python 读码提示</strong><ul class="wb-py-list">${notes.map(n => `<li>${renderMiniInline(n)}</li>`).join('')}</ul>` : ''}`;
      prev.disabled = i === 0;
      next.textContent = i === walks.length-1 ? '运行实验 →' : '下一步 →';
      root.querySelector('[data-step-status]').textContent = `${i+1} / ${walks.length}`;
      render(...walk.lines, full);
    }
    function jump(i) {
      activate(i);
      explainer.focus({preventScroll:true});
      explainer.scrollIntoView({block:'start'});
    }
    buttons.forEach((btn,i) => btn.addEventListener('click', () => {
      activate(i);
      if (root.querySelector('.wb-code-scroll').getBoundingClientRect().top > window.innerHeight-170) {
        if (innerWidth<=900) explainer.focus({preventScroll:true});
        explainer.scrollIntoView({block:'start'});
      }
    }));
    prev.addEventListener('click', () => jump(index-1));
    next.addEventListener('click', () => {
      if (index < walks.length-1) return jump(index+1);
      const tab = root.parentElement.querySelector('[data-tab="run"]');
      tab.click();
      tab.focus({preventScroll:true});
      tab.closest('.ws-tabs').scrollIntoView({block:'start'});
    });
    toggle.addEventListener('click', () => {
      full = !full;
      toggle.textContent = full ? '只看本段' : '完整源码';
      render(...walks[index].lines, full);
    });
    bindCopy(root, 'copy-slice', () => {
      const [start,end] = walks[index].lines;
      return lines.slice(start-1,end).join('\n');
    });
    activate(0);
  }

  function renderIndex(root, stage, stages) {
    root.innerHTML = `<div class="ws-index">${stages.map(s => {
      const current = s.id === stage.id;
      const label = `<span>${esc(s.chapter)} 章 · ${layerName(s)}${current ? ' · 当前' : ''}</span><strong>${esc(s.title)}</strong>`;
      return current ? `<div class="wb-arch-node" aria-current="location">${label}</div>` :
        `<a class="wb-arch-node" href="${esc(s.chapter_href)}#${esc(s.id)}">${label}</a>`;
    }).join('')}</div>`;
  }

  function renderWorkbench(el, stage, stages) {
    const root = document.createElement('div');
    const views = [['code','读源码',pane => renderCode(pane, stage)],
      ['run','运行实验',pane => renderRunner(pane,stage)]];
    if (stage.ecosystem?.code) views.push(['eco','接入 SDK',pane => renderSdk(pane, stage.ecosystem)]);
    views.push(['arch','全部实验',pane => renderIndex(pane, stage, stages)]);
    root.className = 'ws';
    root.innerHTML = `<div class="ws-head">
        <div class="ws-caption">实验 ${esc(stage.id.slice(6))} · ${layerName(stage)}</div>
        <h3>${esc(stage.title)}</h3>
        <p>${renderMiniInline(stage.goal)}${renderMiniInline(stage.added_capability)}</p>
      </div>
      <div class="ws-tabs" role="tablist" aria-label="实验视图">${views.map(([id,title]) =>
        `<button type="button" role="tab" id="${stage.id}-${id}-tab" data-tab="${id}" aria-controls="${stage.id}-${id}">${title}</button>`
      ).join('')}</div>`;
    const tabs = [...root.querySelectorAll('[data-tab]')];
    const panes = views.map(([id,,build]) => {
      const pane = document.createElement('div');
      pane.className = 'ws-pane';
      pane.dataset.pane = id;
      pane.id = stage.id + '-' + id;
      pane.setAttribute('role','tabpanel');
      pane.setAttribute('aria-labelledby',pane.id+'-tab');
      try {
        build(pane);
      } catch {
        if (id === 'code') throw new Error('Missing source');
        pane.textContent = '这一页的数据不完整，请先查看实验源码。';
      }
      if(id==='run' && stage.ecosystem?.code){
        const more=document.createElement('button');
        more.type='button';
        more.className='ws-button ws-continue';
        more.textContent='下一步 · '+(stage.ecosystem.title || stage.ecosystem.stack)+' →';
        more.addEventListener('click',()=>{
          const tab=tabs.find(t=>t.dataset.tab==='eco');
          tab.click();tab.focus({preventScroll:true});tab.closest('.ws-tabs').scrollIntoView({block:'start'});
        });
        pane.append(more);
      }
      root.append(pane);
      return pane;
    });
    function select(i,remember=true) {
      tabs.forEach((tab,j) => {
        tab.tabIndex = j === i ? 0 : -1;
        tab.setAttribute('aria-selected',String(j === i));
        panes[j].hidden = j !== i;
      });
      if(remember){
        try{history.replaceState({...history.state,lab:stage.id,view:views[i][0]},'')}catch{}
      }
    }
    tabs.forEach((tab,i) => {
      tab.addEventListener('click', () => select(i));
      tab.addEventListener('keydown', event => {
        const next = {Home:0, End:tabs.length-1, ArrowLeft:(i+tabs.length-1)%tabs.length, ArrowRight:(i+1)%tabs.length}[event.key];
        if (!Number.isInteger(next)) return;
        event.preventDefault();
        select(next);
        tabs[next].focus();
      });
    });
    const lastView=history.state?.lab===stage.id?views.findIndex(v=>v[0]===history.state.view):0;
    select(Math.max(0,lastView),false);
    el.replaceChildren(root);
    el.dataset.studioReady = 'true';
  }

  function init() {
    const items = window.WORKBENCH_DATA?.stages;
    const stages = Array.isArray(items) ? items.filter(s => /^stage-\d+$/.test(s?.id) && /^[\w-]+\.html$/.test(s.chapter_href)) : [];
    document.querySelectorAll('.workbench-card[data-workbench]').forEach(el => {
      try {
        const stage = stages.find(s => s.id === el.dataset.workbench);
        if (!stage?.code?.trim() || !stage.file || !stage.title) throw new Error('Missing stage');
        renderWorkbench(el,stage,stages);
      } catch {
        const note = el.querySelector('.fallback-note') || el.appendChild(document.createElement('p'));
        note.textContent = '实验数据未能完整加载。可先阅读源码，再试着重新打开本章。';
      }
    });
    setupApiDialog();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true});
  else init();
})();
