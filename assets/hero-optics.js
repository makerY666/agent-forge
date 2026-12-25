/* ==========================================================================
   Agent Forge · Procedural Quantum Optics Hero Canvas
   Renders serene Mach-Zehnder beam-splitter paths, interference fringes,
   traveling photon wavepackets, and 4 interactive waypoints.
   ========================================================================== */
(function () {
  'use strict';

  var stage = document.getElementById('hero-canvas-stage');
  if (!stage) return;

  var canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  stage.appendChild(canvas);

  var ctx = canvas.getContext('2d');
  var toggleBtn = document.getElementById('hero-motion-toggle');
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var playing = !reduced;
  var rafId = null;
  var t = 0;
  var w = 1280;
  var h = 640;
  var dpr = 1;
  var pointerX = 0;
  var pointerY = 0;
  var targetPX = 0;
  var targetPY = 0;

  var WAYPOINTS = [
    { id: '01', label: '闭环底座', en: 'LOOP', ux: 0.56, uy: 0.66 },
    { id: '02', label: '记忆与规划', en: 'MEMORY', ux: 0.71, uy: 0.28 },
    { id: '03', label: '探索与异步', en: 'ASYNC', ux: 0.85, uy: 0.58 },
    { id: '04', label: '量子光学实验', en: 'OPTICS', ux: 0.93, uy: 0.34 }
  ];

  function isDark() {
    return document.documentElement.getAttribute('data-theme') === 'dark';
  }

  function palette() {
    if (isDark()) {
      return {
        bg: '#0b1220',
        grid: 'rgba(110, 155, 224, 0.08)',
        fringe1: 'rgba(90, 155, 255, 0.16)',
        fringe2: 'rgba(84, 218, 242, 0.12)',
        beamA: '#6ea8fe',
        beamB: '#54daf2',
        glowA: 'rgba(110, 168, 254, 0.32)',
        glowB: 'rgba(84, 218, 242, 0.28)',
        nodeFill: '#0e1628',
        labelBg: 'rgba(14, 22, 40, 0.84)',
        labelInk: '#e8f0fe',
        labelSub: '#7ab0ff',
        splitter: 'rgba(200, 224, 255, 0.45)',
        fadeMask: 'rgba(11, 18, 32, 0.86)',
        fadeEnd: 'rgba(11, 18, 32, 0)'
      };
    }
    return {
      bg: '#f7faff',
      grid: 'rgba(27, 83, 205, 0.055)',
      fringe1: 'rgba(27, 83, 205, 0.09)',
      fringe2: 'rgba(11, 143, 184, 0.085)',
      beamA: '#1b53cd',
      beamB: '#0b8fb8',
      glowA: 'rgba(27, 83, 205, 0.22)',
      glowB: 'rgba(11, 143, 184, 0.20)',
      nodeFill: '#ffffff',
      labelBg: 'rgba(255, 255, 255, 0.88)',
      labelInk: '#101f38',
      labelSub: '#1b53cd',
      splitter: 'rgba(27, 83, 205, 0.32)',
      fadeMask: 'rgba(247, 250, 255, 0.90)',
      fadeEnd: 'rgba(247, 250, 255, 0)'
    };
  }

  function resize() {
    var rect = stage.getBoundingClientRect();
    w = Math.max(300, rect.width || window.innerWidth);
    h = Math.max(320, rect.height || 580);
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawFrame(t);
  }

  function cubicPt(p0, p1, p2, p3, u) {
    var mu = 1 - u;
    var x = mu * mu * mu * p0.x + 3 * mu * mu * u * p1.x + 3 * mu * u * u * p2.x + u * u * u * p3.x;
    var y = mu * mu * mu * p0.y + 3 * mu * mu * u * p1.y + 3 * mu * u * u * p2.y + u * u * u * p3.y;
    return { x: x, y: y };
  }

  function drawPhoton(x, y, color, glow, radius) {
    var grad = ctx.createRadialGradient(x, y, 0, x, y, radius * 4.5);
    grad.addColorStop(0, '#ffffff');
    grad.addColorStop(0.28, color);
    grad.addColorStop(0.6, glow);
    grad.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(x, y, radius * 4.5, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(x, y, radius * 0.9, 0, Math.PI * 2);
    ctx.fill();
  }

  function drawRoundRect(x, y, rw, rh, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + rw - r, y);
    ctx.quadraticCurveTo(x + rw, y, x + rw, y + r);
    ctx.lineTo(x + rw, y + rh - r);
    ctx.quadraticCurveTo(x + rw, y + rh, x + rw - r, y + rh);
    ctx.lineTo(x + r, y + rh);
    ctx.quadraticCurveTo(x, y + rh, x, y + rh - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  function drawFrame(time) {
    var pal = palette();
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    var compact = w < 860;
    var px = pointerX * 14;
    var py = pointerY * 10;

    // 1. Subtle optical table coordinate grid
    var step = compact ? 36 : 44;
    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (var gx = step; gx < w; gx += step) {
      ctx.moveTo(gx, 0);
      ctx.lineTo(gx, h);
    }
    for (var gy = step; gy < h; gy += step) {
      ctx.moveTo(0, gy);
      ctx.lineTo(w, gy);
    }
    ctx.stroke();

    // 2. Interference contour wave field
    var ampBase = compact ? h * 0.08 : h * 0.13;
    var fieldCenterY = compact ? h * 0.80 : h * 0.50;
    var waveCount = compact ? 9 : 14;

    for (var k = 0; k < waveCount; k++) {
      var frac = (k / (waveCount - 1)) - 0.5;
      ctx.beginPath();
      var startX = compact ? 0 : w * 0.28;
      for (var x = startX; x <= w + 8; x += 10) {
        var nx = (x - startX) / Math.max(1, w - startX);
        var env = Math.sin(nx * Math.PI);
        var yOffset =
          frac * (compact ? h * 0.34 : h * 0.62) +
          Math.sin(nx * 7.5 - time * 0.7 + k * 0.42) * ampBase * 0.42 * env +
          Math.cos(nx * 4.2 + time * 0.4 - k * 0.25) * ampBase * 0.24 * env;
        var yy = fieldCenterY + yOffset + py * (0.25 + frac * 0.2);
        if (x === startX) ctx.moveTo(x, yy);
        else ctx.lineTo(x, yy);
      }
      ctx.strokeStyle = k % 2 === 0 ? pal.fringe1 : pal.fringe2;
      ctx.lineWidth = k % 3 === 0 ? 1.5 : 1;
      ctx.stroke();
    }

    // 3. Mach-Zehnder inspired optical paths (subtle on mobile beneath text)
    if (!compact) {
      var p0 = { x: w * 0.42 + px * 0.3, y: h * 0.76 + py * 0.3 };
      var p1 = { x: w * 0.56 + px * 0.5, y: h * 0.66 + py * 0.5 };
      var p2 = { x: w * 0.71 + px * 0.7, y: h * 0.28 + py * 0.7 };
      var p3 = { x: w * 0.85 + px * 0.8, y: h * 0.58 + py * 0.6 };
      var p4 = { x: w * 0.93 + px * 0.9, y: h * 0.34 + py * 0.8 };
      var pEnd = { x: w + 30, y: h * 0.40 + py * 0.6 };

      // Lower branch (optical cyan)
      var cLow1 = { x: w * 0.62 + px * 0.4, y: h * 0.86 + py * 0.4 };
      var cLow2 = { x: w * 0.78 + px * 0.6, y: h * 0.80 + py * 0.5 };
      ctx.save();
      ctx.strokeStyle = pal.beamB;
      ctx.globalAlpha = 0.46;
      ctx.lineWidth = 2;
      ctx.setLineDash([6, 6]);
      ctx.lineDashOffset = -time * 18;
      ctx.beginPath();
      ctx.moveTo(p1.x, p1.y);
      ctx.bezierCurveTo(cLow1.x, cLow1.y, cLow2.x, cLow2.y, p3.x, p3.y);
      ctx.stroke();
      ctx.restore();

      // Main upper trajectory (cobalt)
      ctx.save();
      ctx.strokeStyle = pal.beamA;
      ctx.globalAlpha = 0.62;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(p0.x, p0.y);
      ctx.bezierCurveTo(w * 0.49 + px * 0.4, h * 0.72 + py * 0.4, w * 0.52 + px * 0.4, h * 0.68 + py * 0.4, p1.x, p1.y);
      ctx.bezierCurveTo(w * 0.60 + px * 0.6, h * 0.46 + py * 0.5, w * 0.64 + px * 0.6, h * 0.28 + py * 0.6, p2.x, p2.y);
      ctx.bezierCurveTo(w * 0.78 + px * 0.7, h * 0.28 + py * 0.6, w * 0.80 + px * 0.7, h * 0.58 + py * 0.6, p3.x, p3.y);
      ctx.bezierCurveTo(w * 0.89 + px * 0.8, h * 0.58 + py * 0.6, w * 0.89 + px * 0.8, h * 0.36 + py * 0.7, p4.x, p4.y);
      ctx.lineTo(pEnd.x, pEnd.y);
      ctx.stroke();
      ctx.restore();

      // Beam-splitter optical crystal symbols
      var splitters = [p1, p3];
      for (var si = 0; si < splitters.length; si++) {
        var sp = splitters[si];
        ctx.save();
        ctx.translate(sp.x, sp.y);
        ctx.rotate(-Math.PI / 4);
        ctx.strokeStyle = pal.splitter;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(-16, 0);
        ctx.lineTo(16, 0);
        ctx.stroke();
        ctx.restore();
      }

      // Traveling photon wavepackets along upper and lower arms
      var u1 = (time * 0.14) % 1;
      var u2 = (time * 0.11 + 0.52) % 1;
      var phA = cubicPt(p1, { x: w * 0.60 + px * 0.6, y: h * 0.46 + py * 0.5 }, { x: w * 0.64 + px * 0.6, y: h * 0.28 + py * 0.6 }, p2, u1);
      var phB = cubicPt(p1, cLow1, cLow2, p3, u2);
      var u3 = (time * 0.16 + 0.28) % 1;
      var phC = cubicPt(p2, { x: w * 0.78 + px * 0.7, y: h * 0.28 + py * 0.6 }, { x: w * 0.80 + px * 0.7, y: h * 0.58 + py * 0.6 }, p3, u3);

      drawPhoton(phA.x, phA.y, pal.beamA, pal.glowA, 3.2);
      drawPhoton(phB.x, phB.y, pal.beamB, pal.glowB, 3.0);
      drawPhoton(phC.x, phC.y, pal.beamA, pal.glowA, 2.8);

      // 4 glowing waypoints with clear non-overlapping pill tags
      var pts = [p1, p2, p3, p4];
      var offsets = [
        { dx: -12, dy: -46, align: 'center' },
        { dx: 0, dy: -50, align: 'center' },
        { dx: 0, dy: 30, align: 'center' },
        { dx: -18, dy: -46, align: 'right' }
      ];

      for (var i = 0; i < WAYPOINTS.length; i++) {
        var wp = WAYPOINTS[i];
        var pt = pts[i];
        var pulse = 1 + Math.sin(time * 1.8 + i * 1.3) * 0.2;

        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 14 * pulse, 0, Math.PI * 2);
        ctx.fillStyle = i % 2 === 0 ? pal.glowA : pal.glowB;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = pal.nodeFill;
        ctx.fill();
        ctx.lineWidth = 2.4;
        ctx.strokeStyle = i % 2 === 0 ? pal.beamA : pal.beamB;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 3, 0, Math.PI * 2);
        ctx.fillStyle = i % 2 === 0 ? pal.beamA : pal.beamB;
        ctx.fill();

        // Crisp pill label with generous padding
        var off = offsets[i];
        var textMain = wp.id + ' ' + wp.label;
        ctx.font = '600 12px "PingFang SC", "Microsoft YaHei", sans-serif';
        var tw = ctx.measureText(textMain).width + 20;
        var th = 26;
        var lx = pt.x + off.dx - (off.align === 'center' ? tw / 2 : off.align === 'right' ? tw : 0);
        var ly = pt.y + off.dy - th / 2;
        lx = Math.max(w * 0.44, Math.min(w - tw - 16, lx));
        ly = Math.max(18, Math.min(h - th - 18, ly));

        drawRoundRect(lx, ly, tw, th, 13);
        ctx.fillStyle = pal.labelBg;
        ctx.fill();
        ctx.strokeStyle = i % 2 === 0 ? pal.glowA : pal.glowB;
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.fillStyle = pal.labelInk;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(textMain, lx + tw / 2, ly + th / 2 + 0.5);
      }
    }

    // 4. Soft protective left-side fade so hero headline is always ultra-crisp
    if (!compact) {
      var fade = ctx.createLinearGradient(0, 0, w * 0.56, 0);
      fade.addColorStop(0, pal.fadeMask);
      fade.addColorStop(0.68, pal.fadeMask);
      fade.addColorStop(1, pal.fadeEnd);
      ctx.fillStyle = fade;
      ctx.fillRect(0, 0, w * 0.58, h);
    }
  }

  function tick() {
    if (!playing) return;
    t += 0.018;
    pointerX += (targetPX - pointerX) * 0.06;
    pointerY += (targetPY - pointerY) * 0.06;
    drawFrame(t);
    rafId = window.requestAnimationFrame(tick);
  }

  function syncToggleUI() {
    if (!toggleBtn) return;
    toggleBtn.setAttribute('aria-pressed', playing ? 'false' : 'true');
    toggleBtn.setAttribute('aria-label', playing ? '暂停背景动效' : '播放背景动效');
    toggleBtn.setAttribute('title', playing ? '暂停背景动效' : '播放背景动效');
    toggleBtn.innerHTML = playing
      ? '<svg class="ico" viewBox="0 0 24 24"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>'
      : '<svg class="ico" viewBox="0 0 24 24"><polygon points="7,5 19,12 7,19" fill="currentColor"/></svg>';
  }

  if (toggleBtn) {
    toggleBtn.addEventListener('click', function () {
      playing = !playing;
      syncToggleUI();
      if (playing) tick();
      else if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
    });
  }

  stage.parentElement.addEventListener('pointermove', function (e) {
    var rect = stage.getBoundingClientRect();
    targetPX = ((e.clientX - rect.left) / Math.max(1, rect.width)) - 0.5;
    targetPY = ((e.clientY - rect.top) / Math.max(1, rect.height)) - 0.5;
    if (!playing) drawFrame(t);
  }, { passive: true });

  window.addEventListener('af-theme-change', function () {
    drawFrame(t);
  });

  if (window.ResizeObserver) {
    var ro = new ResizeObserver(resize);
    ro.observe(stage);
  } else {
    window.addEventListener('resize', resize);
  }

  syncToggleUI();
  resize();
  if (playing) tick();
})();
