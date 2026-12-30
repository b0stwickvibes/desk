const palette = {
  'ibs-qqq': ['#58f8ff', '#0c789d'],
  'ibs-spy': ['#ff71cc', '#a42979'],
  'month-tlt': ['#d3a1ff', '#7440d1'],
  'vol-spy': ['#8ec9ff', '#3963df'],
  yearly: ['#ffdf86', '#ca5485'],
};

export function towerIcon(id) {
  const [light, shade] = palette[id] ?? palette.yearly;
  const ink = '#110e2b', glass = '#292452', pearl = '#fff6d4';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const attrs = { viewBox: '0 0 40 48', width: 40, height: 48, 'aria-hidden': true, 'shape-rendering': 'crispEdges', class: 'tower-icon' };
  for (const [key, value] of Object.entries(attrs)) svg.setAttribute(key, value);

  function path(fill, d) {
    const shape = document.createElementNS(svg.namespaceURI, 'path');
    shape.setAttribute('fill', fill);
    shape.setAttribute('d', d);
    svg.append(shape);
  }
  const box = (x, y, w, h) => `M${x} ${y}h${w}v${h}h-${w}Z`;
  function mast(x, y) {
    path(shade, box(x - 1, y, 2, 6));
    path(light, box(x - 2, y, 4, 2) + box(x - 1, y - 1, 2, 4));
    path(pearl, box(x - 1, y, 2, 2));
  }
  function block(x, y, w, h) {
    path(shade, box(x, y, w, h));
    path(ink, box(x + 1, y + 1, w - 3, h - 1));
    path(glass, box(x + 2, y + 1, Math.floor(w / 2), h - 1));
    path(light, box(x, y, w, 1) + box(x, y, 1, h));
    const panes = ['', '', ''];
    for (let row = y + 2; row + 2 <= y + h; row += 4) {
      for (let col = x + 2; col + 2 <= x + w - 2; col += 4) {
        panes[(col * row + row + col) % 7 % 3] += box(col, row, 2, 2);
      }
    }
    panes.forEach((d, i) => { if (d) path([shade, light, '#ffbc80'][i], d); });
  }

  path(shade, 'M8 40h24v1h4v2h-4v1H8v-1H4v-2h4Z');
  path(ink, box(7, 41, 26, 2));
  if (id === 'ibs-qqq') {
    mast(20, 3);
    block(16, 8, 8, 5);
    block(13, 13, 14, 6);
    block(11, 19, 18, 9);
    block(9, 28, 22, 13);
  } else if (id === 'ibs-spy') {
    path(shade, box(17, 22, 6, 3) + box(17, 32, 6, 3));
    path(light, box(17, 22, 6, 1) + box(17, 32, 6, 1));
    for (const [x, y] of [[12, 3], [28, 8]]) {
      mast(x, y);
      path(shade, box(x - 2, y + 4, 4, 2) + box(x - 4, y + 6, 8, 2));
      block(x - 5, y + 8, 10, 33 - y);
    }
  } else if (id === 'month-tlt') {
    mast(26, 4);
    path(shade, 'M10 12L30 8V14H10Z');
    path(light, 'M9 11L31 7V9L9 13Z');
    block(11, 13, 18, 28);
    for (let y = 14; y <= 38; y += 6) {
      path(shade, box(8, y, 24, 3));
      path(light, box(8, y, 18, 1));
    }
  } else if (id === 'vol-spy') {
    mast(20, 5);
    path(shade, box(13, 10, 14, 3));
    block(10, 13, 20, 28);
    path(shade, box(13, 13, 2, 28) + box(24, 13, 2, 28));
    for (let y = 12; y <= 40; y += 7) {
      path(light, box(9, y, 4, 1) + box(13, y + 1, 14, 1) + box(27, y, 4, 1));
    }
    path(pearl, box(14, 10, 12, 1));
  } else {
    mast(20, 2);
    path(light, box(15, 6, 10, 2) + box(13, 9, 14, 2));
    block(13, 11, 14, 9);
    block(11, 20, 18, 9);
    block(9, 29, 22, 12);
    path('#ff76be', box(16, 10, 1, 31) + box(23, 10, 1, 31));
    path(pearl, box(13, 19, 14, 1) + box(11, 28, 18, 1) + box(9, 40, 22, 1));
  }
  path(light, box(10, 43, 20, 1) + box(14, 45, 6, 1) + box(22, 45, 4, 1));
  path(shade, box(18, 47, 6, 1));
  return svg;
}
