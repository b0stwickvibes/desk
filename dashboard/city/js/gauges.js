import { dayName } from './data.js';
import { el } from './ui.js';

const valid = (n) => Number.isFinite(n) && n >= 0 && n <= 100;
const percent = (n) => `${Math.round(n * 100) / 100}%`;
const scale = (...labels) => el('div', { class: 'cg-scale' }, ...labels.map(label => el('span', {}, label)));

function card(kind, title, value, visual, labels, caption, id) {
  return el('div', { class: 'city-gauge', 'data-kind': kind, 'data-id': id, 'data-empty': value == null },
    el('div', { class: 'cg-head' }, el('strong', {}, title), el('b', { class: value == null ? 'cg-muted' : '' }, value ?? 'No reading')),
    visual, labels, el('div', { class: 'cg-note' }, caption));
}

function track(n) {
  const bar = el('div', { class: 'cg-track', 'aria-hidden': 'true' });
  if (n != null) {
    bar.style.setProperty('--at', percent(n));
    bar.append(el('i'));
  }
  bar.append(el('div', { class: 'cg-ticks' },
    ...Array.from({ length: 21 }, () => el('span'))));
  return bar;
}

function dip(r, recorded) {
  const n = recorded && Number.isFinite(r.ibs) && valid(r.ibs * 100) ? r.ibs * 100 : null;
  return card('dip', 'Day’s price range', n == null ? null : percent(n), track(n),
    scale('Buy below 20%', 'Sell above 80%'),
    '0% marks the daily low and 100% the high. Sell after 10 trading days at the latest.', r.id);
}

function treasury(b, r, recorded) {
  // Only the recorded position or completed sale establishes a session. Weekdays alone miss holidays.
  const days = b.position?.days;
  const step = !recorded ? null : r.outcome === 'sold' ? 5
    : Number.isInteger(days) && days >= 0 && days < 5 ? days + 1 : null;
  const value = step ? `Day ${step} of 5` : recorded && !b.position ? 'Waiting' : null;
  const slots = el('div', { class: 'cg-slots', 'aria-hidden': 'true' },
    ...[1, 2, 3, 4, 5].map(day => el('span', { class: day === step ? 'cg-current' : day < step ? 'cg-past' : '' }, day)));
  return card('treasury', 'Month-end window', value, slots, scale('Buy at open', 'Sell at close'),
    'Day 1 is the first of the month’s last five trading days.');
}

function dial(n) {
  const shape = (tag, attrs) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    return node;
  };
  const svg = shape('svg', { class: 'cg-dial', 'aria-hidden': 'true', viewBox: '-110 -85 220 90' });
  const angle = x => (x / 100 - 0.5) * 144;
  for (let i = 0; i <= 40; i++) {
    const at = i * 2.5;
    svg.append(shape('path', {
      d: i % 4 ? 'M0 -79 V-68' : 'M0 -79 V-62',
      transform: 'rotate(' + angle(at) + ')',
      class: n != null && at <= n && n > 0 ? 'cg-on' : 'cg-off',
    }));
  }
  if (n != null) {
    svg.append(shape('path', { d: 'M-4 0 L0 -64 L4 0 Z', class: 'cg-needle', transform: 'rotate(' + angle(n) + ')' }),
      shape('circle', { cx: 0, cy: 0, r: 5, class: 'cg-hub' }));
  }
  return svg;
}

function risk(s, r, recorded) {
  const n = recorded && valid(r.target) ? r.target : null;
  const prev = r.prevTarget;
  const prior = valid(prev?.target) && prev.date < s.date
    ? `Previous · ${percent(prev.target)} on ${dayName(prev.date, { month: 'short', day: 'numeric', year: 'numeric' })}. ` : '';
  return card('risk', 'SPY allocation', n == null ? null : percent(n), dial(n),
    scale('0%', '100%'), prior + 'Applies only to the money set aside for SPY.');
}

export function gauge(s, b, r) {
  const recorded = !s.shut && !['missed', 'norecord', 'notstarted', 'shut'].includes(r.what);
  if (b.id === 'vol-spy') return risk(s, r, recorded);
  if (b.id === 'month-tlt') return treasury(b, r, recorded);
  return dip(r, recorded);
}
