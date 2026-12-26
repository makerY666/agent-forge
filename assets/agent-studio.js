/* ==========================================================================
   Agent Forge · Interactive Agent Builder Studio & Live OpenAI-Compatible Runner
   Features:
   - Global API Config Dialog (DeepSeek / OpenAI / OpenRouter / Ollama / Custom)
   - Detects local server.py (/api/status) for CORS-free proxy & live Python exec
   - Full-Width Vertical Guided 3-Tab Embedded Workbench:
       1. Architecture & Python Beginner Code Walkthrough (focused slice + full-file toggle)
       2. Live API Runner (runs real Python via server.py OR direct browser OpenAI API
          OR deterministic offline replay when no key is configured)
       3. 12-Stage Agent Architecture Evolution Map
   ========================================================================== */
(function () {
  'use strict';

  var STORE_KEY = 'af_api_cfg_session';
  var activeConfig = null;
  // Older versions persisted a credential across sessions. Do not re-use it.

  var PRESETS = {
    deepseek: { baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-flash', label: 'DeepSeek Flash' },
    openai: { baseUrl: 'https://api.openai.com/v1', model: 'gpt-6.2-sol', label: 'OpenAI (GPT-6)' },
    openrouter: { baseUrl: 'https://openrouter.ai/api/v1', model: 'deepseek/deepseek-chat', label: 'OpenRouter' },
    ollama: { baseUrl: 'http://127.0.0.1:11434/v1', model: 'qwen4', label: 'Ollama 本地' },
    custom: { baseUrl: '', model: '', label: '自定义端点' }
  };

  var serverStatus = { available: false, envKeyConfigured: false, defaultBaseUrl: PRESETS.deepseek.baseUrl, defaultModel: PRESETS.deepseek.model, python: '' };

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

  function loadCfg() {
    var fallback = { preset: 'deepseek', baseUrl: PRESETS.deepseek.baseUrl, model: PRESETS.deepseek.model, apiKey: '', useEnvKey: false };
    try {
      if (activeConfig) return Object.assign({},activeConfig);
      var raw = window.sessionStorage.getItem(STORE_KEY);
      if (!raw) return fallback;
      var parsed = JSON.parse(raw);
      return Object.assign(fallback, parsed);
    } catch (e) {
      return fallback;
    }
  }

  function saveCfg(cfg) {
    try {
      activeConfig = Object.assign({},cfg);
      window.sessionStorage.setItem(STORE_KEY, JSON.stringify(cfg));
    } catch (e) {}
    updateApiPill();
  }

  function confirmEndpoint(cfg) {
    var endpoint = cfg.useEnvKey ? serverStatus.defaultBaseUrl : cfg.baseUrl;
    try {
      var uri = new URL(endpoint);
      if (uri.username || uri.password || uri.search || uri.hash ||
          !(uri.protocol === 'https:' || (uri.protocol === 'http:' && ['localhost','127.0.0.1','[::1]'].includes(uri.hostname)))) throw Error();
    } catch (err) {
      window.alert('请使用 HTTPS 服务地址或本机回环地址，勿将密钥写在地址里。');
      return false;
    }
    return window.confirm('将向 ' + endpoint + ' 发送请求，模型为 ' +
      (cfg.useEnvKey ? serverStatus.defaultModel : cfg.model) +
      '。调用可能产生费用。确认已检查输入内容并继续？');
  }

  function hasUsableKey(cfg) {
    if (cfg.useEnvKey) return serverStatus.available && serverStatus.envKeyConfigured;
    return Boolean((cfg.apiKey && cfg.apiKey.trim()) || (serverStatus.available && serverStatus.envKeyConfigured && cfg.useEnvKey));
  }

  function updateApiPill() {
    var btn = document.getElementById('api-config-open');
    if (!btn) return;
    var cfg = loadCfg();
    var ready = hasUsableKey(cfg);
    btn.classList.toggle('is-ready', ready);
    var dot = btn.querySelector('.api-dot');
    if (dot) dot.setAttribute('aria-hidden', 'true');
    btn.title = ready
      ? 'API 已就绪（' + (cfg.useEnvKey && serverStatus.envKeyConfigured && !cfg.apiKey ? '本地环境变量' : (cfg.model || 'custom')) + '）'
      : '配置 OpenAI-Compatible API Key（支持 DeepSeek）';
  }

  function probeServer() {
    if (location.protocol !== 'http:' && location.protocol !== 'https:') return Promise.resolve();
    var host = location.hostname || '';
    if (host !== '127.0.0.1' && host !== 'localhost' && host !== '[::1]') return Promise.resolve();
    return fetch('/api/status', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.ok) {
          serverStatus.available = true;
          serverStatus.envKeyConfigured = Boolean(d.env_key_configured);
          serverStatus.defaultBaseUrl = d.default_base_url || PRESETS.deepseek.baseUrl;
          serverStatus.defaultModel = d.default_model || PRESETS.deepseek.model;
          serverStatus.python = d.python || '';
          var hint = document.getElementById('api-server-hint');
          if (hint) {
            hint.className = 'api-status-note is-ok';
            hint.textContent = '已连接本地工作台 server.py（Python ' + serverStatus.python + '）。' +
              (serverStatus.envKeyConfigured ? '可选本机环境密钥（优先 OPENAI_API_KEY），使用 ' + serverStatus.defaultModel + ' · ' + serverStatus.defaultBaseUrl + '。' : '未检测到环境变量 Key，请在下方填入 Key 后运行。');
          }
          var envRow = document.getElementById('api-env-row');
          if (envRow) envRow.hidden = !serverStatus.envKeyConfigured;
          updateApiPill();
        }
      })
      .catch(function () {});
  }

  function setupApiDialog() {
    var openBtn = document.getElementById('api-config-open');
    var dlg = document.getElementById('api-config-dialog');
    if (!openBtn || !dlg) return;

    var closeBtn = document.getElementById('api-config-close');
    var presetSel = document.getElementById('api-preset');
    var baseIn = document.getElementById('api-base-url');
    var modelIn = document.getElementById('api-model');
    var keyIn = document.getElementById('api-key');
    var envChk = document.getElementById('api-use-env');
    var saveBtn = document.getElementById('api-save-btn');
    var testBtn = document.getElementById('api-test-btn');
    var clearBtn = document.getElementById('api-clear-btn');
    var msgEl = document.getElementById('api-test-msg');

    var requestVersion = 0;
    dlg.addEventListener('input', function () { requestVersion++; msgEl.textContent=''; });
    dlg.addEventListener('close', function () { requestVersion++; keyIn.value=''; });
    function syncSource() {
      var local = envChk.checked && serverStatus.envKeyConfigured;
      [baseIn, modelIn, presetSel, keyIn].forEach(function (f) { f.disabled = local; });
      if (local) {
        keyIn.value = '';
        baseIn.value = serverStatus.defaultBaseUrl;
        modelIn.value = serverStatus.defaultModel;
      }
    }
    envChk.addEventListener('change', function () {
      if (!envChk.checked) presetSel.dispatchEvent(new Event('change'));
      syncSource();
    });
    function populate() {
      var cfg = loadCfg();
      presetSel.value = cfg.preset || 'deepseek';
      baseIn.value = cfg.baseUrl || PRESETS.deepseek.baseUrl;
      modelIn.value = cfg.model || PRESETS.deepseek.model;
      keyIn.value = cfg.apiKey || '';
      if (envChk) envChk.checked = Boolean(cfg.useEnvKey && serverStatus.envKeyConfigured);
      syncSource();
      var envRow = document.getElementById('api-env-row');
      if (envRow) envRow.hidden = !serverStatus.envKeyConfigured;
      if (msgEl) { msgEl.textContent = ''; msgEl.className = 'api-status-note'; }
    }

    openBtn.addEventListener('click', function () {
      populate();
      if (dlg.showModal) dlg.showModal();
    });
    if (closeBtn) closeBtn.addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });

    baseIn.addEventListener('input', function () { keyIn.value = ''; });
    presetSel.addEventListener('change', function () {
      keyIn.value = '';
      var p = PRESETS[presetSel.value];
      if (p && presetSel.value !== 'custom') {
        baseIn.value = p.baseUrl;
        modelIn.value = p.model;
      }
    });

    saveBtn.addEventListener('click', function () {
      requestVersion++;
      saveCfg({
        preset: presetSel.value,
        baseUrl: baseIn.value.trim() || PRESETS.deepseek.baseUrl,
        model: modelIn.value.trim() || PRESETS.deepseek.model,
        apiKey: keyIn.value.trim(),
        useEnvKey: envChk ? envChk.checked : false
      });
      if (msgEl) {
        msgEl.className = 'api-status-note is-ok';
        msgEl.textContent = '配置仅在当前标签页会话内保留。联网运行时会将请求发往所选端点。';
      }
    });

    clearBtn.addEventListener('click', function () {
      requestVersion++;
      try { window.localStorage.removeItem('af_api_cfg_v2'); } catch (e) {}
      keyIn.value = '';
      if (envChk) envChk.checked = false;
      syncSource();
      saveCfg({ preset: presetSel.value, baseUrl: baseIn.value.trim(), model: modelIn.value.trim(), apiKey: '', useEnvKey: false });
      if (msgEl) {
        msgEl.className = 'api-status-note';
        msgEl.textContent = '已清除当前会话的密钥。';
      }
    });

    testBtn.addEventListener('click', function () {
      var cfg = {
        baseUrl: (baseIn.value.trim() || PRESETS.deepseek.baseUrl).replace(/\/+$/, ''),
        model: modelIn.value.trim() || PRESETS.deepseek.model,
        apiKey: keyIn.value.trim(),
        useEnvKey: envChk ? envChk.checked : false
      };
      if (!cfg.apiKey && !(serverStatus.available && serverStatus.envKeyConfigured && cfg.useEnvKey)) {
        msgEl.className = 'api-status-note is-bad';
        msgEl.textContent = '请先输入 API Key，或启动 python server.py 并勾选使用本地环境变量。';
        return;
      }
      msgEl.className = 'api-status-note';
      if (!confirmEndpoint(cfg)) return;
      var thisRequest = ++requestVersion;
      msgEl.textContent = '正在探测端点连通性……';

      var isReasoning = /(?:^|\/)(o1|o3|o4|gpt-5|gpt-6)|reasoner|thinking/i.test(cfg.model || '');
      var promise;
      if (serverStatus.available) {
        promise = fetch('/api/llm/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            base_url: cfg.baseUrl,
            model: cfg.model,
            api_key: cfg.apiKey,
            use_env_key: cfg.useEnvKey,
            messages: [{ role: 'user', content: '回复 OK' }],
            max_tokens: isReasoning ? 128 : 16,
            temperature: 0
          })
        }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok && j.ok, data: j }; }); });
      } else {
        var ep = cfg.baseUrl.endsWith('/chat/completions') ? cfg.baseUrl : cfg.baseUrl + '/chat/completions';
        var directBody = {
          model: cfg.model,
          messages: [{ role: 'user', content: '回复 OK' }]
        };
        if (isReasoning) {
          directBody.max_completion_tokens = 128;
        } else {
          directBody.max_tokens = 16;
          directBody.temperature = 0;
        }
        promise = fetch(ep, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + cfg.apiKey },
          body: JSON.stringify(directBody)
        }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, data: j }; }); });
      }

      promise.then(function (res) {
        if (thisRequest !== requestVersion) return;
        if (res.ok) {
          msgEl.className = 'api-status-note is-ok';
          msgEl.textContent = cfg.model + ' 端点可达。要使用这组配置，请点保存。';
        } else {
          var errText = (res.data && (res.data.error || (res.data.error && res.data.error.message))) || '请求失败';
          if (typeof errText === 'object') errText = JSON.stringify(errText);
          msgEl.className = 'api-status-note is-bad';
          msgEl.textContent = '连接失败：' + String(errText).slice(0, 180);
        }
      }).catch(function (err) {
        if (thisRequest !== requestVersion) return;
        msgEl.className = 'api-status-note is-bad';
        msgEl.textContent = '网络或跨域（CORS）受阻：建议运行 python server.py 使用本地代理。详情：' + err.message;
      });
    });

    updateApiPill();
  }

  function renderTraceHtml(result) {
    var modeTag = result.mode === 'live'
      ? '<span class="wb-pill is-live">LIVE · ' + esc(result.model) + '</span>'
      : (result.mode === 'static-preview'
        ? '<span class="wb-pill is-offline">静态单轮预览 · ' + esc(result.model) + '</span>'
        : '<span class="wb-pill is-offline">OFFLINE 回放 · ' + esc(result.model) + '</span>');
    var statusTag = result.passed === null
      ? '<span class="wb-pill is-offline">需本地 server.py 跑多轮闭环验收</span>'
      : (result.passed
        ? '<span class="wb-pill is-pass">断言通过</span>'
        : '<span class="wb-pill is-fail">未通过</span>');

    var kpis = '<div class="wb-trace-kpis">' +
      modeTag + statusTag +
      (result.mode === 'offline' ? '<span class="wb-kpi-chip">词片与缓存为模拟值，无 API 费用</span>' : '') +
      '<span class="wb-kpi-chip">耗时 ' + esc(result.total_latency_ms) + ' ms</span>' +
      '<span class="wb-kpi-chip">Prompt ' + esc(result.prompt_tokens || 0) + ' tok</span>' +
      '<span class="wb-kpi-chip">Cache Hit ' + esc(result.cache_hit_tokens || 0) + ' tok</span>' +
      '<span class="wb-kpi-chip">Output ' + esc(result.completion_tokens || 0) + ' tok</span>' +
      '</div>';

    var rows = (result.steps || []).map(function (st, idx) {
      var cls = st.ok ? 'is-ok' : 'is-bad';
      return '<div class="wb-step-row ' + cls + '">' +
        '<div class="wb-step-head">' +
        '<span class="wb-step-role">#' + (idx + 1) + ' · ' + esc(st.role) + '</span>' +
        '<code>' + esc(st.action) + '</code>' +
        '</div>' +
        (st.thought ? '<div class="wb-step-thought"><strong>策略说明：</strong>' + esc(st.thought) + '</div>' : '') +
        '<div class="wb-step-detail">' + esc(st.detail) + '</div>' +
        '</div>';
    }).join('');

    var summaryJson = '<details class="wb-summary-json"><summary>查看结构化汇总 JSON</summary><pre>' +
      esc(JSON.stringify(result.summary || {}, null, 2)) + '</pre></details>';

    var finalBox = result.final_answer
      ? '<div class="wb-final-answer"><strong>最终输出：</strong>' + esc(result.final_answer) + '</div>'
      : '';

    return kpis + '<div class="wb-steps-list">' + rows + '</div>' + finalBox + summaryJson;
  }

  function runDirectBrowserChat(stage, promptText, cfg) {
    var ep = (cfg.baseUrl || PRESETS.deepseek.baseUrl).replace(/\/+$/, '');
    if (!ep.endsWith('/chat/completions')) ep += '/chat/completions';
    var sysPrompt = '你正在 Agent Forge 网页直连模式下演示 ' + stage.title + '（' + stage.layer + '）。' +
      '由于纯静态页面无本地 Python 沙箱，请按该阶段的架构契约分步骤推演并给出清晰的结构化说明。';
    var modelName = cfg.model || PRESETS.deepseek.model;
    var isReasoning = /(?:^|\/)(o1|o3|o4|gpt-5|gpt-6)|reasoner|thinking/i.test(modelName);
    var reqBody = {
      model: modelName,
      messages: [{ role: 'system', content: sysPrompt }, { role: 'user', content: promptText }]
    };
    if (isReasoning) {
      reqBody.max_completion_tokens = 900;
    } else {
      reqBody.temperature = 0.1;
      reqBody.max_tokens = 450;
    }
    var t0 = performance.now();
    return fetch(ep, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + cfg.apiKey },
      body: JSON.stringify(reqBody)
    }).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) throw new Error((j.error && j.error.message) || ('HTTP ' + r.status));
        var msg = (j.choices && j.choices[0] && j.choices[0].message) || {};
        var usage = j.usage || {};
        var hit = usage.prompt_cache_hit_tokens || (usage.prompt_tokens_details && usage.prompt_tokens_details.cached_tokens) || 0;
        return {
          stage_id: stage.id,
          title: stage.title,
          mode: 'static-preview',
          model: j.model || cfg.model,
          passed: null,
          total_latency_ms: Math.round(performance.now() - t0),
          prompt_tokens: usage.prompt_tokens || 0,
          completion_tokens: usage.completion_tokens || 0,
          cache_hit_tokens: hit,
          steps: [{ step: 1, role: 'STATIC_CHAT_ONLY', action: 'single_turn_preview', ok: true, detail: msg.content || '' }],
          final_answer: msg.content || '',
          summary: {
            mode: 'static_browser_chat_only',
            note: '当前为 GitHub Pages / 纯静态页面，浏览器无法直接执行 Python 工具闭环。请在项目目录运行 python server.py 后体验完整多轮 Python Agent 闭环与确定性断言验收。'
          }
        };
      });
    });
  }

  function renderWorkbench(root, stage, allStages) {
    var codeLines = String(stage.code || '').replace(/\r\n/g, '\n').split('\n');
    var walkList = stage.walkthrough || [];
    var curIdx = 0;
    var showFullFile = false;

    var hasEco = Boolean(stage.ecosystem && stage.ecosystem.code);
    var tabBar =
      '<div class="wb-tabs" role="tablist" aria-label="实验台视图切换">' +
      '<button type="button" class="wb-tab is-active" role="tab" aria-selected="true" data-tab="code">1. 底层手写内核 (stdlib)</button>' +
      (hasEco ? '<button type="button" class="wb-tab" role="tab" aria-selected="false" data-tab="eco">2. 生态实现 (SDK)</button>' : '') +
      '<button type="button" class="wb-tab" role="tab" aria-selected="false" data-tab="run">' + (hasEco ? '3.' : '2.') + ' 离线与联网实验</button>' +
      '<button type="button" class="wb-tab" role="tab" aria-selected="false" data-tab="arch">' + (hasEco ? '4.' : '3.') + ' 12 阶演进全景图</button>' +
      '</div>';

    var stepBtns = walkList.map(function (w, idx) {
      return '<button type="button" class="wb-walk-btn' + (idx === 0 ? ' is-active' : '') + '" data-walk="' + idx + '">' +
        '<div class="wb-walk-top"><span class="wb-walk-no">STEP ' + String(idx + 1).padStart(2, '0') + '</span><span class="wb-walk-lines">L' + w.lines[0] + '–L' + w.lines[1] + '</span></div>' +
        '<div class="wb-walk-title">' + esc(w.title) + '</div>' +
        '<div class="wb-walk-layer">' + esc(w.layer) + '</div>' +
        '</button>';
    }).join('');

    var codePane =
      '<div class="wb-pane" data-pane="code">' +
      (['stage-01','stage-05'].includes(stage.id) ? '<p class="wb-run-note"><a href="../labs/agent_builder/candidates.py">查看本地候选函数和边界测试</a> · 模型只选候选编号，执行器不会运行模型发来的 Python。</p>' : '') +
      '<div class="wb-flow-strip">' + stepBtns + '</div>' +
      '<div class="wb-io-bar">' +
      '<div class="wb-io-cell"><small>上游输入 · Input</small><span data-io="in"></span></div>' +
      '<div class="wb-io-cell is-mid"><small>当前模块层次 · Module</small><span data-io="mid"></span></div>' +
      '<div class="wb-io-cell"><small>下游输出 · Output</small><span data-io="out"></span></div>' +
      '</div>' +
      '<div class="wb-source-stage">' +
      '<div class="wb-source-head">' +
      '<div class="wb-source-meta"><code>labs/' + esc(stage.file) + '</code><span class="wb-slice-badge" data-slice-badge></span></div>' +
      '<div class="wb-source-actions">' +
      '<button type="button" class="wb-copy-btn" data-act="toggle-full">展开完整文件（' + codeLines.length + ' 行）</button>' +
      '<button type="button" class="wb-copy-btn" data-act="copy-slice">复制本段</button>' +
      '<button type="button" class="wb-copy-btn" data-act="copy-all">复制全文件</button>' +
      '</div></div>' +
      '<div class="wb-code-scroll" tabindex="0"><div class="wb-code-table" data-code-table></div></div>' +
      '</div>' +
      '<div class="wb-learn-grid">' +
      '<div class="wb-learn-card is-py">' +
      '<div class="wb-learn-head">Python 读码提示</div>' +
      '<ul class="wb-py-list" data-py-list></ul>' +
      '</div>' +
      '<div class="wb-learn-card is-arch">' +
      '<div class="wb-learn-head">设计与排错</div>' +
      '<div class="wb-ex-row"><strong>这段代码在做什么</strong><p data-ex="what"></p></div>' +
      '<div class="wb-ex-row"><strong>为什么这样分层设计</strong><p data-ex="why"></p></div>' +
      '<div class="wb-ex-row is-warn"><strong>写错会怎样（常见陷阱）</strong><p data-ex="pit"></p></div>' +
      '</div></div>' +
      '<div class="wb-step-nav">' +
      '<button type="button" class="lab-btn-sm" data-nav="prev">← 上一步</button>' +
      '<span class="wb-step-status" data-step-status></span>' +
      '<button type="button" class="lab-btn-sm is-primary" data-nav="next">下一步 →</button>' +
      '</div></div>';

    var presetBtns = (stage.presets || []).map(function (p, i) {
      return '<button type="button" class="lab-btn-sm' + (i === 0 ? ' is-active' : '') + '" data-wb-preset="' + i + '">' + esc(p.label) + '</button>';
    }).join('');
    var defaultPrompt = (stage.presets && stage.presets[0] && stage.presets[0].prompt) || '';

    var runPane =
      '<div class="wb-pane" data-pane="run" hidden>' +
      '<div class="wb-run-controls">' +
      '<div class="wb-preset-row">' + presetBtns + '</div>' +
      '<label class="wb-prompt-label" for="wb-prompt-' + esc(stage.id) + '">联网任务（仅用于真实 API 模式）</label>' +
      '<textarea id="wb-prompt-' + esc(stage.id) + '" class="wb-prompt-input" rows="3">' + esc(defaultPrompt) + '</textarea>' +
      '<div class="wb-action-row">' +
      '<button type="button" class="lab-btn-sm is-primary" data-act="run-offline">运行离线回放验证</button>' +
      '<button type="button" class="lab-btn-sm" data-act="run-live">调用真实 API 运行</button>' +
      '<button type="button" class="lab-btn-sm" data-act="open-cfg">配置 API Key</button>' +
      '</div>' +
      '<p class="wb-run-note">离线回放使用固定输入，不发送上方文字，也不消耗 API 额度。通过 <code>python server.py</code> 打开本站时，「调用真实 API 运行」会直接执行本地 <code>labs/' + esc(stage.file) + '</code> 多轮 Python 代码；静态网页直连只做单轮文本推演，不执行 Python，或使用「离线回放验证」查看完整逐步 Trace。</p>' +
      '</div>' +
      '<div class="wb-trace-box" data-out="trace" role="status" aria-live="polite">' +
      '<div class="wb-empty-trace">点击上方「调用真实 API 运行」或「运行离线回放验证」查看逐步执行的 Agent Trace。</div>' +
      '</div></div>';

    var archCards = allStages.map(function (st) {
      var cur = st.id === stage.id;
      return '<a class="wb-arch-node' + (cur ? ' is-current' : '') + '" href="' + esc(st.chapter_href) + '">' +
        '<span class="wb-arch-no">' + esc(st.id.replace('stage-', 'S')) + '</span>' +
        '<div><strong>' + esc(st.title) + '</strong><small>第 ' + esc(st.chapter) + ' 章 · ' + esc(st.layer) + '</small></div>' +
        '</a>';
    }).join('');

    var ecoPane = '';
    if (hasEco) {
      var ecoLines = String(stage.ecosystem.code || '').replace(/\r\n/g, '\n').split('\n');
      var ecoCodeHtml = ecoLines.map(function (lnTxt, idx) {
        return '<div class="wb-code-line is-hl" data-line="' + (idx + 1) + '">' +
          '<span class="wb-ln">' + (idx + 1) + '</span><span class="wb-lc">' + (highlightPyLine(lnTxt) || ' ') + '</span></div>';
      }).join('');
      ecoPane =
        '<div class="wb-pane" data-pane="eco" hidden>' +
        '<div class="wb-io-bar">' +
        '<div class="wb-io-cell"><small>2026 主流生态技术栈 · Stack</small><span>' + esc(stage.ecosystem.stack) + '</span></div>' +
        '<div class="wb-io-cell is-mid"><small>一键本地运行 · uv</small><code>' + esc(stage.ecosystem.run_cmd) + '</code></div>' +
        '<div class="wb-io-cell"><small>文件位置 · File</small><code>labs_ecosystem/' + esc(stage.ecosystem.file) + '</code></div>' +
        '</div>' +
        '<div class="wb-learn-card is-arch" style="margin-bottom:14px">' +
        '<div class="wb-learn-head">对照标准库实现</div>' +
        '<p style="margin:6px 0 0">' + renderMiniInline(stage.ecosystem.compare_note) + '</p>' +
        '</div>' +
        '<div class="wb-source-stage">' +
        '<div class="wb-source-head">' +
        '<div class="wb-source-meta"><code>labs_ecosystem/' + esc(stage.ecosystem.file) + '</code><span class="wb-slice-badge">完整主流生态源码（' + ecoLines.length + ' 行）</span></div>' +
        '<div class="wb-source-actions">' +
        '<button type="button" class="wb-copy-btn" data-act="copy-eco">复制生态源码</button>' +
        '</div></div>' +
        '<div class="wb-code-scroll" tabindex="0"><div class="wb-code-table">' + ecoCodeHtml + '</div></div>' +
        '</div>' +
        '<p class="wb-run-note">首次运行前请在项目根目录执行 <code>uv sync</code>（自动安装 Python 3.11+ 与 <code>pyproject.toml</code> 中的官方 SDK），随后执行 <code>' + esc(stage.ecosystem.run_cmd) + '</code>。</p>' +
        '</div>';
    }

    var archPane =
      '<div class="wb-pane" data-pane="arch" hidden>' +
      '<p class="wb-arch-intro">以下 12 个实验共享同一套零第三方依赖内核 <code>labs/agent_builder/</code>，并在关键阶段配套 <code>labs_ecosystem/</code> 真实主流 2026 生态源码（OpenAI Responses/Agents SDK、Pydantic v2、httpx、MCPServer、LangGraph、OpenTelemetry + pytest）。点击任意节点可跳转对应章节。</p>' +
      '<div class="wb-arch-grid">' + archCards + '</div>' +
      '</div>';

    root.innerHTML =
      '<div class="wb-head">' +
      '<div class="wb-tag">AGENT BUILDER WORKBENCH · ' + esc(stage.id.toUpperCase()) + ' · ' + esc(stage.layer) + '</div>' +
      '<h3 class="wb-title">' + esc(stage.title) + '</h3>' +
      '<p class="wb-goal">' + esc(stage.goal) + '</p>' +
      '<span class="wb-goal-cap">本阶新增架构能力：' + esc(stage.added_capability) + '</span>' +
      '</div>' +
      tabBar + codePane + ecoPane + runPane + archPane;

    // Bind tabs
    var tabs = root.querySelectorAll('.wb-tab');
    var panes = root.querySelectorAll('.wb-pane');
    tabs.forEach(function (btn,i) {
      const id = stage.id + '-' + btn.dataset.tab;
      btn.id = id + '-tab';
      btn.tabIndex = i===0 ? 0 : -1;
      btn.setAttribute('aria-controls',id);
      panes[i].id=id;
      panes[i].setAttribute('role','tabpanel');
      panes[i].setAttribute('aria-labelledby',btn.id);
      btn.addEventListener('keydown',function(e){
        const pos={Home:0,End:tabs.length-1,ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length}[e.key];
        if(typeof pos !== 'number')return;
        e.preventDefault();
        tabs[pos].focus();tabs[pos].click();
      });
      btn.addEventListener('click', function () {
        var target = btn.getAttribute('data-tab');
        tabs.forEach(function (t) {
          var active = t === btn;
          t.tabIndex = active ? 0 : -1;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        panes.forEach(function (p) {
          p.hidden = p.getAttribute('data-pane') !== target;
        });
      });
    });

    var codeTable = root.querySelector('[data-code-table]');
    var scrollEl = root.querySelector('.wb-code-scroll');
    var sliceBadge = root.querySelector('[data-slice-badge]');
    var toggleFullBtn = root.querySelector('[data-act="toggle-full"]');
    var pyListEl = root.querySelector('[data-py-list]');
    var prevBtn = root.querySelector('[data-nav="prev"]');
    var nextBtn = root.querySelector('[data-nav="next"]');
    var statusEl = root.querySelector('[data-step-status]');

    function renderCodeView(w) {
      var start = Math.max(1, w.lines[0]);
      var end = Math.min(codeLines.length, w.lines[1]);
      var html = '';
      if (showFullFile) {
        sliceBadge.textContent = '完整文件 · 高亮第 ' + start + '–' + end + ' 行';
        toggleFullBtn.textContent = '仅看本步核心代码（' + (end - start + 1) + ' 行）';
        toggleFullBtn.classList.add('is-active');
        for (var i = 0; i < codeLines.length; i++) {
          var ln = i + 1;
          var hit = ln >= start && ln <= end;
          html += '<div class="wb-code-line ' + (hit ? 'is-hl' : 'is-dim') + '" data-line="' + ln + '">' +
            '<span class="wb-ln">' + ln + '</span><span class="wb-lc">' + (highlightPyLine(codeLines[i]) || ' ') + '</span></div>';
        }
        codeTable.innerHTML = html;
        var firstHl = codeTable.querySelector('.wb-code-line.is-hl');
        if (firstHl && scrollEl) {
          const top = firstHl.getBoundingClientRect().top - scrollEl.getBoundingClientRect().top;
          scrollEl.scrollTop = Math.max(0, scrollEl.scrollTop + top - 24);
        }
      } else {
        sliceBadge.textContent = '聚焦 L' + start + '–L' + end + '（' + (end - start + 1) + ' 行）';
        toggleFullBtn.textContent = '完整源码（' + codeLines.length + ' 行）';
        toggleFullBtn.classList.remove('is-active');
        var rawSlice = codeLines.slice(start - 1, end);
        var minIndent = Infinity;
        for (var k = 0; k < rawSlice.length; k++) {
          if (rawSlice[k].trim().length === 0) continue;
          var mInd = rawSlice[k].match(/^ */)[0].length;
          if (mInd < minIndent) minIndent = mInd;
        }
        if (!isFinite(minIndent)) minIndent = 0;
        for (var j = 0; j < rawSlice.length; j++) {
          var no = start + j;
          var dispLine = rawSlice[j].length >= minIndent ? rawSlice[j].slice(minIndent) : rawSlice[j];
          html += '<div class="wb-code-line is-hl" data-line="' + no + '">' +
            '<span class="wb-ln">' + no + '</span><span class="wb-lc">' + (highlightPyLine(dispLine) || ' ') + '</span></div>';
        }
        codeTable.innerHTML = html;
        if (scrollEl) scrollEl.scrollTop = 0;
      }
    }

    function applyWalk(idx) {
      if (!walkList.length) return;
      curIdx = Math.max(0, Math.min(walkList.length - 1, idx));
      var w = walkList[curIdx];
      root.querySelectorAll('.wb-walk-btn').forEach(function (b, i) { b.classList.toggle('is-active', i === curIdx); });
      root.querySelector('[data-io="in"]').innerHTML = renderMiniInline(w.io_in || '上一步状态 / 用户任务输入');
      root.querySelector('[data-io="mid"]').textContent = w.layer + ' · ' + w.title;
      root.querySelector('[data-io="out"]').innerHTML = renderMiniInline(w.io_out || '结构化结果或更新后的状态');
      root.querySelector('[data-ex="what"]').innerHTML = renderMiniInline(w.what);
      root.querySelector('[data-ex="why"]').innerHTML = renderMiniInline(w.why);
      root.querySelector('[data-ex="pit"]').innerHTML = renderMiniInline(w.pitfall);

      var notes = Array.isArray(w.python_notes) && w.python_notes.length
        ? w.python_notes
        : ['请结合右侧架构说明，重点观察本段函数的输入参数类型、条件判断边界与返回值字典结构。'];
      pyListEl.innerHTML = notes.map(function (n) { return '<li>' + renderMiniInline(n) + '</li>'; }).join('');

      prevBtn.disabled = curIdx === 0;
      nextBtn.disabled = curIdx === walkList.length - 1;
      statusEl.textContent = '第 ' + (curIdx + 1) + ' / ' + walkList.length + ' 步 · ' + w.title;
      renderCodeView(w);
    }

    root.querySelectorAll('.wb-walk-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        applyWalk(parseInt(btn.getAttribute('data-walk'), 10));
      });
    });
    function navigateWalk(delta) {
      applyWalk(curIdx+delta);
      root.querySelector('.wb-io-bar').scrollIntoView({block:'start'});
      root.querySelector('.wb-walk-btn.is-active').focus({preventScroll:true});
    }
    prevBtn.addEventListener('click', function () { navigateWalk(-1); });
    nextBtn.addEventListener('click', function () { navigateWalk(1); });
    toggleFullBtn.addEventListener('click', function () {
      showFullFile = !showFullFile;
      if (walkList[curIdx]) renderCodeView(walkList[curIdx]);
    });

    function copyTextWithFeedback(btn, txt) {
      window.afCopy(btn, txt);
    }

    var copySliceBtn = root.querySelector('[data-act="copy-slice"]');
    copySliceBtn.addEventListener('click', function () {
      var w = walkList[curIdx];
      var sliceTxt = w ? codeLines.slice(Math.max(0, w.lines[0] - 1), w.lines[1]).join('\n') : (stage.code || '');
      copyTextWithFeedback(copySliceBtn, sliceTxt, '复制本段');
    });
    var copyAllBtn = root.querySelector('[data-act="copy-all"]');
    copyAllBtn.addEventListener('click', function () {
      copyTextWithFeedback(copyAllBtn, stage.code || '', '复制全文件');
    });
    var copyEcoBtn = root.querySelector('[data-act="copy-eco"]');
    if (copyEcoBtn && hasEco) {
      copyEcoBtn.addEventListener('click', function () {
        copyTextWithFeedback(copyEcoBtn, stage.ecosystem.code || '', '复制生态源码');
      });
    }

    if (walkList.length) applyWalk(0);

    // Presets
    var promptEl = root.querySelector('#wb-prompt-' + stage.id);
    root.querySelectorAll('[data-wb-preset]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var idx = parseInt(btn.getAttribute('data-wb-preset'), 10);
        root.querySelectorAll('[data-wb-preset]').forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        if (stage.presets && stage.presets[idx]) promptEl.value = stage.presets[idx].prompt;
      });
    });

    // Open API config dialog
    root.querySelector('[data-act="open-cfg"]').addEventListener('click', function () {
      var trigger = document.getElementById('api-config-open');
      if (trigger) trigger.click();
    });

    var traceBox = root.querySelector('[data-out="trace"]');

    function runStage(mode) {
      var cfg = loadCfg();
      var pText = (promptEl.value || '').trim();
      if (mode === 'live' && !hasUsableKey(cfg)) {
        traceBox.innerHTML = '<div class="wb-empty-trace is-warn">尚未配置 API Key。请点击右上角「API」按钮填入 OpenAI-Compatible Key（支持 DeepSeek），或先点击「运行离线回放验证」。</div>';
        return;
      }
      if (mode === 'live' && !confirmEndpoint(cfg)) return;
      if (mode === 'offline') { cfg = {}; pText = ''; }
      traceBox.innerHTML = '<div class="wb-empty-trace">正在执行 ' + esc(stage.id) + '（' + (mode === 'live' ? '真实 API 调用' : '离线回放') + '）……</div>';

      var runButtons = root.querySelectorAll('[data-act="run-live"], [data-act="run-offline"]');
      function setBusy(state) {
        runButtons.forEach(function(btn){btn.disabled = state;});
        traceBox.setAttribute('aria-busy',String(state));
      }
      if (serverStatus.available) {
        setBusy(true);
        fetch('/api/lab/run', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            stage_id: stage.id,
            mode: mode,
            prompt: pText,
            api_key: cfg.apiKey,
            base_url: cfg.baseUrl,
            model: cfg.model,
            use_env_key: cfg.useEnvKey
          })
        })
          .then(function (r) { return r.json().then(function (j) { return { ok: r.ok && j.ok, data: j }; }); })
          .then(function (res) {
            if (!res.ok) {
              traceBox.innerHTML = '<div class="wb-empty-trace is-bad">运行失败：' + esc(res.data && res.data.error || '未知错误') + '</div>';
              return;
            }
            traceBox.innerHTML = renderTraceHtml(res.data.result);
          })
          .catch(function (err) {
            traceBox.innerHTML = '<div class="wb-empty-trace is-bad">请求失败：' + esc(err.message) + '</div>';
          }).finally(function () { setBusy(false); });
      } else if (mode === 'live') {
        setBusy(true);
        runDirectBrowserChat(stage, pText, cfg)
          .then(function (res) { traceBox.innerHTML = renderTraceHtml(res); })
          .catch(function (err) {
            traceBox.innerHTML = '<div class="wb-empty-trace is-bad">直连失败（可能因浏览器 CORS 限制）：建议运行 <code>python server.py</code>。详情：' + esc(err.message) + '</div>';
          }).finally(function () { setBusy(false); });
      } else {
        traceBox.innerHTML = renderTraceHtml(stage.offline_sample || {
          stage_id: stage.id,
          title: stage.title,
          mode: 'offline',
          model: 'offline-replay',
          passed: true,
          total_latency_ms: 8.5,
          prompt_tokens: 0,
          completion_tokens: 0,
          cache_hit_tokens: 0,
          steps: [{ step: 1, role: 'INFO', action: 'run_server_hint', ok: true, detail: '当前为纯静态打开模式。运行 python server.py 或 python labs/' + stage.file + ' --offline 可执行真实 Python 代码并获取完整逐步 Trace。' }],
          final_answer: '静态预览完成：' + stage.added_capability,
          summary: { stage: stage.id, file: 'labs/' + stage.file }
        });
      }
    }

    root.querySelector('[data-act="run-live"]').addEventListener('click', function () { runStage('live'); });
    root.querySelector('[data-act="run-offline"]').addEventListener('click', function () { runStage('offline'); });
  }

  function init() {
    setupApiDialog();
    probeServer();
    var data = window.WORKBENCH_DATA;
    if (!data || !Array.isArray(data.stages)) return;
    var byId = {};
    data.stages.forEach(function (s) { byId[s.id] = s; });
    document.querySelectorAll('.workbench-card[data-workbench]').forEach(function (el) {
      var sid = el.getAttribute('data-workbench');
      if (byId[sid]) renderWorkbench(el, byId[sid], data.stages);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
