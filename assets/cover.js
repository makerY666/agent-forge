(() => {
  const stage = document.querySelector('.book-cover .af-loop-stage');
  const control = stage?.querySelector('.af-transport');
  const loop = stage?.querySelector('.af-loop');
  if (!control || !loop) return;
  // A missing stylesheet leaves the complete static diagram in place.
  if (!getComputedStyle(stage).getPropertyValue('--fiber-blue')) return;

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = reduced.matches;
  let visible = !('IntersectionObserver' in window);

  // Interpolate between nearby threads. Their shared endpoints keep each
  // junction still while a wave travels across the ribbon.
  function startWave() {
    const paths = [...loop.querySelectorAll('.af-fibers path')];
    const curves = paths.map(path => path.getAttribute('d'));
    paths.forEach((path, i) => {
      const phase = i / (paths.length - 1);
      const span = Math.round(6 * Math.sin(phase * Math.PI));
      if (!span) return;
      const motion = document.createElementNS(loop.namespaceURI, 'animate');
      motion.setAttribute('attributeName', 'd');
      motion.setAttribute('values', [curves[i-span], curves[i+span], curves[i-span]].join(';'));
      motion.setAttribute('calcMode', 'spline');
      motion.setAttribute('keySplines', '.4 0 .6 1;.4 0 .6 1');
      motion.setAttribute('dur', '8s');
      motion.setAttribute('begin', `${-8 * phase}s`);
      motion.setAttribute('repeatCount', 'indefinite');
      path.append(motion);
    });
  }

  function refresh() {
    const moving = visible && !paused && !document.hidden;
    if (moving && !stage.classList.contains('af-animated')) {
      startWave();
      stage.classList.add('af-animated');
    }
    if (moving) loop.unpauseAnimations();
    else loop.pauseAnimations();
    stage.classList.toggle('af-moving', moving);
    stage.classList.toggle('af-still', paused);
    control.title = paused ? '播放回路动画' : '暂停回路动画';
    control.setAttribute('aria-label', control.title);
  }
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      refresh();
    }, { rootMargin: '-60px 0px 0px' }).observe(stage);
  }
  document.addEventListener('visibilitychange', refresh);
  reduced.addEventListener('change', () => {
    paused = reduced.matches;
    refresh();
  });
  control.addEventListener('click', () => {
    paused = !paused;
    refresh();
  });
  refresh();
  control.hidden = false;
})();
