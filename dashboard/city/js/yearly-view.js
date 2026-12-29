import { gapCents } from './yearly-data.js';
import { dayName, money } from './data.js';
import { el, tone } from './ui.js';

const date = (day) => dayName(day, { month: 'short', day: 'numeric', year: 'numeric' });
const spread = (cents) => cents === 0 ? 'Even with the S&P 500'
  : money(Math.abs(cents) / 100) + (cents > 0 ? ' ahead' : ' behind');

function values(label, pick, index) {
  return el('dl', { class: 'yl-values' },
    el('div', {}, el('dt', {}, label), el('dd', {}, money(pick))),
    el('div', {}, el('dt', {}, 'S&P 500'), el('dd', {}, money(index))));
}

function compare(floor) {
  const gap = gapCents(floor.value_now, floor.index_value_now);
  return el('div', { class: 'yl-floor' },
    el('div', { class: 'yl-row' }, el('h3', {}, floor.ticker),
      el('strong', { class: tone(gap) }, spread(gap))),
    el('p', {}, money(floor.put_in), ' invested on ', date(floor.buy_day)),
    floor.stopped_trading && el('p', { class: 'loss' }, 'This stock stopped trading.'),
    values('Stock value', floor.value_now, floor.index_value_now));
}

export function createYearlyView() {
  const dialog = el('dialog', { class: 'yl-sheet', 'aria-labelledby': 'yl-heading' });
  document.body.append(dialog);
  const close = () => dialog.close();
  dialog.addEventListener('keydown', (event) => event.stopPropagation());
  dialog.addEventListener('click', (event) => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) close();
  });

  function open(data, year) {
    if (data?.status !== 'running' || !data.floors?.length) return close();
    const gap = gapCents(data.total_value_now, data.total_index_value_now);
    const demo = data.demo === true;
    const detail = el('section', { 'aria-live': 'polite', 'aria-atomic': 'true' });
    const options = el('div', { class: 'yl-years', role: 'group', 'aria-label': 'Choose a January purchase' });
    const floors = [...data.floors].sort((a, b) => b.year - a.year);
    function select(floor) {
      for (const [i, button] of Array.from(options.children).entries()) {
        button.setAttribute('aria-pressed', String(floors[i] === floor));
      }
      detail.replaceChildren(compare(floor));
    }
    for (const floor of floors) {
      const delta = gapCents(floor.value_now, floor.index_value_now);
      options.append(el('button', {
        type: 'button', onclick: () => select(floor),
        'aria-label': [floor.year, floor.ticker, spread(delta)].join(', '),
      }, el('span', { 'aria-hidden': 'true', class: tone(delta) }, delta === 0 ? '=' : delta > 0 ? '↑' : '↓'), floor.year));
    }
    select(floors.find((floor) => floor.year === year) ?? floors[0]);
    dialog.replaceChildren(
      el('header', { class: 'yl-row' },
        el('div', {}, el('h2', { id: 'yl-heading' }, 'Yearly Leader'),
          el('p', {}, 'Paper purchases · As of ', date(data.as_of))),
        el('button', { type: 'button', class: 'yl-close', 'aria-label': 'Close Yearly Leader', onclick: close }, '×')),
      demo ? el('strong', { class: 'yl-demo' }, 'Demo · Fictional results') : '',
      el('div', { class: 'yl-total' },
        el('p', {}, 'All years · ', money(data.total_put_in), ' invested'),
        el('strong', { class: tone(gap) }, spread(gap)),
        values('Yearly Leader', data.total_value_now, data.total_index_value_now)),
      el('h3', {}, 'January purchases'), el('p', {}, 'Bright floors beat the index. The beacon lights when the combined picks lead.'), options, detail,
      el('p', { class: 'yl-note' }, 'Each January, the previous year’s top S&P 500 stock gets $10,000 on paper and is held indefinitely. The comparison puts the same amount into the S&P 500 on each purchase date.'));
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    const selected = options.querySelector('[aria-pressed="true"]');
    options.scrollTop = selected.offsetTop - options.offsetTop;
  }

  return { open, close };
}
