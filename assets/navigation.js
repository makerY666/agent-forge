(() => {
  'use strict';
  const header = document.querySelector('.af-navigation');
  if (!header) return;
  const panels = [...header.querySelectorAll('.af-pop')];
  const closeExcept = target => {
    for (const panel of panels) {
      if (panel.open && !panel.contains(target)) panel.open = false;
    }
  };
  document.addEventListener('focusin', e => closeExcept(e.target));
  document.addEventListener('click', e => {
    closeExcept(e.target.closest('.af-sheet a') ? null : e.target);
  });
  window.matchMedia('(max-width:900px)').addEventListener('change', () => closeExcept(null));
  window.addEventListener('pagehide', () => closeExcept(null));
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || e.defaultPrevented) return;
    const panel = panels.find(p => p.open);
    if (!panel) return;
    panel.open = false;
    panel.querySelector('summary').focus({preventScroll:true});
  });
  header.addEventListener('keydown', e => {
    if (e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
    const panel = e.target.closest('.af-pop');
    if (!panel || !['ArrowDown','ArrowUp','Home','End'].includes(e.key)) return;
    if (!panel.open && (e.key === 'Home' || e.key === 'End')) return;
    const items = [...panel.querySelectorAll('a:not([hidden]), button:enabled:not([hidden])')];
    if (!items.length) return;
    e.preventDefault();
    panel.open = true;
    const index = items.indexOf(e.target);
    let next = index + (e.key === 'ArrowUp' ? -1 : 1);
    if (e.key === 'Home' || next === items.length) next = 0;
    if (e.key === 'End' || next < 0) next = items.length - 1;
    items[next].focus();
  });

  // Keep section links in sync when following an anchor, going back or reading on.
  const section = header.dataset.section;
  const targets = {
    home: [['curriculum','directory']],
    reference: [['glossary','glossary'], ['papers','papers']],
    loop: [['transfer','transfer']],
    station: [['handoff','handoff'],['exam','station']],
  }[section];
  if (!targets) return;
  const points = targets.map(([id, place]) => ({node:document.getElementById(id), place}));
  if (section === 'reference') {
    points.push({node:document.querySelector('#papers ~ h2'), place:'reference'});
  }
  const brand = header.querySelector('.brand');
  const links = header.querySelectorAll('[data-place]');
  let active, frame;
  function reflectPosition() {
    frame = null;
    let place = section;
    const edge = header.offsetHeight + Math.min(180, innerHeight * .32);
    for (const point of points) {
      if (!point.node) continue;
      const bounds = point.node.getBoundingClientRect();
      if (bounds.top <= edge && (section !== 'home' || bounds.bottom > edge)) place = point.place;
    }
    if (active === place) return;
    active = place;
    if (section === 'home') {
      if (place === 'home') brand.setAttribute('aria-current','page');
      else brand.removeAttribute('aria-current');
    }
    for (const link of links) {
      if (link.dataset.place === place) link.setAttribute('aria-current', place === section ? 'page' : 'location');
      else link.removeAttribute('aria-current');
    }
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(reflectPosition);
  }
  for (const event of ['scroll', 'resize', 'pageshow', 'hashchange']) {
    window.addEventListener(event, schedule, {passive:true});
  }
  reflectPosition();
})();
