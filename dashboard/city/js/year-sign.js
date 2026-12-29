import { gapCents } from './yearly-data.js';
import { el } from './ui.js';

const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
export function yearSummary(data) {
  if (data.status === 'closed') return 'Closed';
  if (data.status === 'not_started') return 'first purchase January 4, 2027';
  if (data.status !== 'running') return 'Record unavailable';
  const difference = gapCents(data.total_value_now, data.total_index_value_now);
  if (!difference) return 'Level with the S&P 500';
  return dollars.format(Math.abs(difference) / 100) + (difference > 0 ? ' ahead' : ' behind');
}

export function yearSign(host, data, open) {
  const live = data.status === 'running';
  const closed = data.status === 'closed';
  const name = el('strong', {}, closed ? 'Closed' : 'Yearly Leader');
  host.hidden = closed;
  if (!live) {
    host.replaceChildren(el('div', { class: 'year-card' }, name, closed ? null : ': ' + yearSummary(data)));
    return;
  }
  const sum = (label, n) => el('span', {}, label, el('b', {}, dollars.format(n)));
  const dir = Math.sign(gapCents(data.total_value_now, data.total_index_value_now));
  const asOf = new Date(data.as_of + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
  host.replaceChildren(el('button', { type: 'button', class: 'year-card', 'aria-haspopup': 'dialog', onclick: open },
    el('span', { class: 'year-line' }, name, el('b', { 'data-dir':dir }, yearSummary(data))),
    el('span', { class: 'year-line year-values' }, sum('Picks', data.total_value_now), sum('S&P 500', data.total_index_value_now)),
    el('span', { class: 'year-line' }, (data.demo ? 'Demo · ' : '') + 'As of ' + asOf, el('span', {}, 'See floors ›'))));
}
