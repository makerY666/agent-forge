'use strict';

// A continuous ribbon. Each section shares its end tangent with the next.
// The middle thread is also the trajectory of the moving signal.
function strand(u) {
  const twist = Math.sin(u * Math.PI);
  const points = [
    // x, y, tangent x, tangent y
    [169, 222, 44 + 23*u, -48 + 7*u],
    [325 + 39*u, 103 + 47*u, 76 + 6*u, -34 - 23*twist],
    [499, 81, 60 - 15*u, 20 + 29*u],
    [551 + 67*u, 217 + 32*u, -16 - 21*twist, 57 + 15*u],
    [413, 343, -72 - 15*u, 33 + 39*u],
    [166 - 59*u, 351 + 53*u, -58 + 12*twist, -29 - 22*u]
  ];
  const p = v => Math.round(v * 10) / 10;
  let d = 'M169 222';
  points.forEach(([x,y,dx,dy],i) => {
    const [a,b,da,db] = points[(i + 1) % points.length];
    d += 'C' + [x+dx, y+dy, a-da, b-db, a, b].map(p).join(' ');
  });
  return d;
}

function loopArt() {
  const threads = Array.from({length: 60}, (_, i) => {
    const u = (i - 29.5) / 29.5;
    return `<path stroke-width="${i%7 === 0 ? 1.35 : .9}" d="${strand(u)}"/>`;
  });
  const inlet = Array.from({length: 21}, (_, i) => {
    const u = i/10 - 1;
    return `<path d="M29 195C82 ${194-40*u} ${87+20*u} ${284+50*u} 169 222"/>`;
  });
  const route = strand(0);
  const feed = 'M29 195C82 194 87 284 169 222';
  const dots = [[29,195],[169,222],[499,81],[413,343]].map(([x,y]) =>
    `<g transform="translate(${x} ${y})"><circle r="12" fill="var(--paper,#fff)" stroke="currentColor" stroke-width="2"/><circle r="6" fill="currentColor"/></g>`
  );
  const arrows = [[93,228,41],[325,103,-26],[551,217,106],[166,351,207]].map(([x,y,angle]) =>
    `<path transform="translate(${x} ${y}) rotate(${angle})" d="M10 0 -8 -8 -5 0 -8 8Z"/>`
  );
  return `<svg class="af-loop" viewBox="0 0 650 440" role="img" aria-label="智能体根据目标做出决策，调用工具，再把工具的反馈带回决策环节，决定下一步。">
    <defs>
      <linearGradient id="af-loop-dye" gradientUnits="userSpaceOnUse" x1="280" y1="70" x2="430" y2="385">
        <stop stop-color="var(--fiber-blue,#1043cd)"/>
        <stop offset=".5" stop-color="var(--fiber-mid,#197fd0)"/>
        <stop offset="1" stop-color="var(--fiber-green,#009b8a)"/>
      </linearGradient>
    </defs>
    <g fill="none" stroke="url(#af-loop-dye)">
      <g stroke="var(--fiber-blue)" opacity=".42">${inlet.join('')}</g>
      <g class="af-fibers" opacity=".84">${threads.join('')}</g>
    </g>
    <g fill="none" stroke="currentColor" stroke-width="2.4">
      <path d="${feed}"/><path d="${route}"/>
      <path class="af-flight af-entry" display="none" d="${feed}" pathLength="140" stroke-dasharray="21 168" stroke-width="6" stroke-linecap="round"/>
      <path class="af-flight" display="none" d="${route}" pathLength="1000" stroke-dasharray="21 979" stroke-width="6" stroke-linecap="round"/>
    </g>
    <g fill="currentColor" stroke="var(--paper)" stroke-width="3" stroke-linejoin="round" paint-order="stroke">${arrows.join('')}</g>
    ${dots.join('')}
    <g class="af-loop-text" text-anchor="middle" fill="currentColor" font-size="24">
      <text x="29" y="162">目标</text>
      <text x="141" y="194">决策</text>
      <text x="523" y="45">工具</text>
      <text x="440" y="386">反馈</text>
    </g>
  </svg>`;
}

module.exports = function cover() {
  return `<section class="book-cover" aria-labelledby="cover-title">
    <div class="af-cover-copy">
      <h1 id="cover-title">自主智能体工程</h1>
      <p><span>用 Python 写出第一个智能体。</span><span>接入工具、记录证据、处理断线，</span><span>再用 SDK 让同事复核你的实验报告。</span></p>
      <div class="af-cover-actions">
        <a id="resume-reading" href="chapters/00-engineering-launchpad.html">从第 00 章开始</a>
        <a href="#journey">看六次交付</a>
      </div>
      <span id="resume-note" hidden></span>
      <span class="start-note">Python 3.11 及以上 · 首课离线运行，无需密钥</span>
    </div>
    <div class="af-loop-stage">
      ${loopArt()}
      <button type="button" class="af-transport" hidden aria-label="暂停回路动画">
        <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
          <path class="af-pause" d="M5 4h3.4v12H5zM11.6 4H15v12h-3.4z"/>
          <path class="af-play" d="M5.5 3.2 16 10 5.5 16.8Z"/>
        </svg>
      </button>
    </div>
  </section>`;
};
