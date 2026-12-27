import { loadData, isSample, stateAt, stateWords, plain, pct, money, dayName, count, LOT_ID } from './data.js';

const $ = (id) => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Text from the data file goes in as text, never as markup.
function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  node.append(...kids.filter((k) => k != null && k !== false));
  return node;
}

const tone = (n) => (n > 0 ? 'win' : n < 0 ? 'loss' : 'flat');

let data, states, index, scene;
let view = 'home';
const PANELS = ['home', 'ops', 'gate']; // panel pages that are not a building
let cam = 'skyline';
let tour = null;
const VIEWS = [['skyline', 'Skyline'], ['helicopter', 'Helicopter'], ['waterline', 'Waterline'], ['bridge', 'Bridge']];
let timer = null;
const labels = {};

start().catch((err) => {
  console.error(err);
  $('problem').hidden = false;
  $('problem').textContent = `The city could not be shown. ${err.message}`;
});

async function start() {
  const loaded = await loadData();
  data = loaded.data;
  $('sample').hidden = !isSample(data, loaded.source);
  states = data.days.map((_, i) => stateAt(data, i));
  index = states.length - 1;
  $('book').textContent = `$${Number(data.book_usd).toLocaleString('en-US')}`;
  header();
  buildStrip();
  buildLabels();
  buildViews();
  render();

  // The words and tables above work even if 3D cannot start.
  try {
    const { createScene } = await import('./scene.js');
    scene = createScene($('scene'), { reducedMotion, onPick: open, onFrame: placeLabels, onUserMove: stopTour });
    scene.setState(states[index]);
    scene.select(view);
    if (cam !== 'skyline') scene.setView(cam, true);
    document.body.dataset.scene = 'ready';
  } catch (err) {
    console.error(err);
    $('labels').hidden = true;
    $('views').hidden = true;
    $('problem').hidden = false;
    $('problem').textContent = 'The 3D city could not start in this browser. The figures below still work.';
  }

  $('prev').onclick = () => go(index - 1, true);
  $('next').onclick = () => go(index + 1, true);
  $('latest').onclick = () => go(states.length - 1, true);
  $('play').onclick = () => (timer ? stop() : play());
  // a wall screen: add ?tour to the address and the tour starts by itself
  if (scene && new URLSearchParams(location.search).has('tour')) startTour();
  // when the daily run writes a newer file, show it without anyone pressing reload
  if (loaded.source === 'live') {
    setInterval(async () => {
      try {
        const res = await fetch('data/live.json', { cache: 'no-store' });
        const next = res.ok ? await res.json() : null;
        if (next?.generated_et && next.generated_et !== data.generated_et) location.reload();
      } catch {
        // the next check will try again; the file-age line on the operations board shows if it keeps failing
      }
    }, 5 * 60 * 1000);
  }
  $('wire').onclick = () => $('wire').classList.toggle('paused');
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape') open('home');
    if (e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input, textarea, select')) return;
    const onButton = !!e.target.closest?.('button');
    if (e.key === 'ArrowLeft') go(index - 1, true);
    else if (e.key === 'ArrowRight') go(index + 1, true);
    else if (e.key === ' ' && !onButton) {
      e.preventDefault();
      $('play').click();
    } else if (VIEWS[Number(e.key) - 1] && !onButton) {
      stopTour();
      setCam(VIEWS[Number(e.key) - 1][0]);
    } else if (e.key.toLowerCase() === 't' && !onButton) $('tour').click();
  });
}

function header() {
  const g = data.gate;
  $('progress').hidden = false;
  $('progress-count').textContent = `${g.trades} of ${g.needed} trades`;
  $('meter').setAttribute('aria-valuemin', 0);
  $('meter').setAttribute('aria-valuemax', g.needed);
  $('meter').setAttribute('aria-valuenow', g.trades);
  $('meter').firstElementChild.style.width = `${Math.min(100, (100 * g.trades) / g.needed)}%`;
  const written = String(data.generated_et);
  $('progress-note').textContent = `Dip buyers, as of ${dayName(written.slice(0, 10), { month: 'short', day: 'numeric' })}`;
}

function go(i, byHand) {
  if (byHand) stop();
  index = Math.max(0, Math.min(states.length - 1, i));
  render();
  const s = states[index];
  if (!timer) $('announce').textContent = `${dayName(s.date)}. ${s.bots.map((b) => `${b.name}: ${stateWords(b)}`).join('. ')}`;
}

function play() {
  if (index === states.length - 1) go(0);
  $('play').textContent = 'Pause';
  timer = setInterval(() => {
    go(index + 1);
    if (index === states.length - 1) stop();
  }, 1100);
}

function stop() {
  clearInterval(timer);
  timer = null;
  $('play').textContent = 'Play';
}

// ---- camera ----

function buildViews() {
  $('views').replaceChildren(
    ...VIEWS.map(([id, name]) => el('button', { type: 'button', 'data-cam': id, onclick: () => { stopTour(); setCam(id); } }, name)),
    el('button', { type: 'button', id: 'tour', 'aria-pressed': 'false', onclick: () => (tour ? stopTour() : startTour()) }, 'Tour'),
  );
  setCam(cam);
}

function setCam(id) {
  cam = id;
  for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', b.dataset.cam === id);
  scene?.setView(id);
}

/** A slow flight around the city: each viewpoint, then each tower in turn. */
function startTour() {
  const stops = ['helicopter', ...data.bots.map((b) => b.id), 'house', 'waterline', 'bridge', 'skyline'];
  let i = 0;
  const step = () => {
    const id = stops[i++ % stops.length];
    if (VIEWS.some(([v]) => v === id)) {
      if (view !== 'home') open('home', true);
      setCam(id);
    } else open(id, true);
  };
  $('tour').setAttribute('aria-pressed', 'true');
  $('tour').textContent = 'Stop tour';
  step();
  tour = setInterval(step, reducedMotion ? 9000 : 6500);
}

function stopTour() {
  if (!tour) return;
  clearInterval(tour);
  tour = null;
  $('tour').setAttribute('aria-pressed', 'false');
  $('tour').textContent = 'Tour';
}

function open(id, touring = false) {
  if (id === LOT_ID) return;
  if (!touring) stopTour();
  const leaving = !PANELS.includes(view);
  view = id;
  render();
  scene?.select(view);
  if (PANELS.includes(id)) {
    if (leaving && !touring) setCam('skyline');
  } else {
    cam = id;
    for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', 'false');
    scene?.setView(id);
  }
  if (touring) return;
  if (view !== 'home' && matchMedia('(max-width: 1023px)').matches) {
    $('panel').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
  }
}

function render() {
  const s = states[index];
  scene?.setState(s);
  $('when-day').textContent = dayName(s.date, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
  $('when-note').textContent = s.shut
    ? 'The market was shut'
    : s.latest
      ? `Newest day in the file, written ${data.generated_et.slice(11, 16)} New York time`
      : 'Replaying an earlier day';
  updateLabels(s);
  updatePanel(s);
  updateWire(s);
  updateStrip();
  $('prev').disabled = index === 0;
  $('next').disabled = index === states.length - 1;
}

// ---- floating labels ----

function buildLabels() {
  const make = (id, clickable) => {
    const node = el(clickable ? 'button' : 'div', { class: 'label', 'data-id': id, type: clickable ? 'button' : null, onclick: clickable ? () => open(id) : null });
    $('labels').append(node);
    labels[id] = node;
  };
  for (const b of data.bots) make(b.id, true);
  make('house', true);
  make(LOT_ID, false);
  labels[LOT_ID].append(el('strong', {}, 'Plot reserved'), el('span', { class: 'state' }, 'Future QQQ same-day bot, not built'));
}

function updateLabels(s) {
  for (const b of s.bots) {
    const node = labels[b.id];
    node.dataset.state = b.state === 'sold' ? tone(b.soldPct) : b.state;
    node.setAttribute('aria-pressed', view === b.id);
    node.replaceChildren(
      el('strong', {}, b.name),
      el('span', { class: 'state' }, stateWords(b)),
      el('span', { class: `sum ${tone(b.sum)}` }, b.sizer ? 'no sales to count' : b.trades ? `${pct(b.sum)} total` : 'no sales yet'),
    );
  }
  const sold = s.bots.filter((b) => b.state === 'sold').length;
  labels.house.setAttribute('aria-pressed', view === 'house');
  labels.house.replaceChildren(
    el('strong', {}, 'Counting House'),
    el('span', { class: `big ${tone(s.sum)}` }, pct(s.sum)),
    el('span', { class: 'state' }, `all sales added up${sold ? `, ${sold} today` : ''}`),
  );
}

/** Put each label over its building, then nudge apart any that collide. */
function placeLabels({ w, h }) {
  const items = Object.entries(labels).map(([id, node]) => {
    const p = scene.project(id);
    node.style.visibility = p.hidden ? 'hidden' : '';
    if (p.hidden) return null;
    const width = node.offsetWidth;
    const height = node.offsetHeight;
    const x = Math.max(4, Math.min(w - width - 4, p.x - width / 2));
    const y = p.below ? p.y : p.y - height - 8;
    return { node, x, y: Math.max(4, Math.min(h - height - 4, y)), width, height };
  }).filter(Boolean);
  const when = $('scene').querySelector('.when');
  const bar = $('views');
  const placed = [when, bar].map((n) => ({ x: n.offsetLeft, y: n.offsetTop, width: n.offsetWidth, height: n.offsetHeight }));
  // Top to bottom, except that the empty plot's label always yields to the rest.
  const last = (it) => Number(it.node.dataset.id === LOT_ID);
  items.sort((a, b) => last(a) - last(b) || a.y - b.y);
  const hits = (a, o) => a.x < o.x + o.width + 4 && a.x + a.width + 4 > o.x && a.y < o.y + o.height + 4 && a.y + a.height + 4 > o.y;
  for (const it of items) {
    const blockers = placed.filter((o) => hits(it, o));
    if (blockers.length) {
      // Beside what is in the way first, above or below it only if neither side fits, and only then
      // beside anything else. A fixed order, not the nearest spot: the nearest one changes as the
      // camera sways and the label would jump.
      const around = (list) => [
        ...list.map((o) => [o.x + o.width + 5, it.y]),
        ...list.map((o) => [o.x - it.width - 5, it.y]),
        ...list.map((o) => [it.x, o.y - it.height - 5]),
        ...list.map((o) => [it.x, o.y + o.height + 5]),
      ];
      const free = [...around(blockers), ...around(placed)]
        .map(([x, y]) => ({ x, y, width: it.width, height: it.height }))
        .find((c) => c.x >= 4 && c.y >= 4 && c.x + c.width <= w - 4 && c.y + c.height <= h - 4 && !placed.some((o) => hits(c, o)));
      if (free) Object.assign(it, { x: free.x, y: free.y });
    }
    placed.push(it);
    it.node.style.transform = `translate(${Math.round(it.x)}px, ${Math.round(it.y)}px)`;
    it.node.style.visibility = 'visible';
  }
}

// ---- side panel ----

function updatePanel(s) {
  const panel = $('panel');
  const hadFocus = panel.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  const bot = s.bots.find((b) => b.id === view);
  panel.replaceChildren(...(bot ? botPanel(bot, s) : view === 'house' ? payBook(s) : view === 'ops' ? opsBoard(s) : view === 'gate' ? judgingBoard(s) : overview(s)));
  if (hadFocus) panel.querySelector(`[data-focus="${hadFocus}"]`)?.focus();
}

const backButton = () => el('button', { type: 'button', class: 'back', 'data-focus': 'back', onclick: () => open('home') }, 'Back to overview');

function overview(s) {
  return [
    el('h2', {}, s.latest ? 'Where things stand' : `As of ${dayName(s.date)}`),
    el('p', { class: 'small' }, 'Tap a tower for its last receipt, or the Counting House for the pay book.'),
    el('ul', { class: 'roster' },
      ...s.bots.map((b) =>
        el('li', {},
          el('button', { type: 'button', 'data-focus': b.id, onclick: () => open(b.id) },
            el('strong', {}, b.name),
            el('span', {}, stateWords(b)))))),
    el('button', { type: 'button', class: 'primary', 'data-focus': 'book', onclick: () => open('house') }, 'Open the pay book'),
    el('button', { type: 'button', 'data-focus': 'ops', onclick: () => open('ops') }, 'Open the operations board'),
    el('button', { type: 'button', 'data-focus': 'gate', onclick: () => open('gate') }, 'Open the judging board'),
    ...whatsNext(),
    el('p', { class: 'small keys' }, 'Keys: left and right arrows change the day, space plays, 1 to 4 move the camera, T tours.'),
  ];
}

// ---- what happens next: worked out from the clock, not from the log ----

function whatsNext() {
  const ny = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
  const weekday = (d) => d.getDay() % 6 !== 0;
  const fmt = (d) => d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  const run = new Date(ny);
  if (!weekday(run) || run.getHours() * 60 + run.getMinutes() >= 15 * 60 + 45) do run.setDate(run.getDate() + 1); while (!weekday(run));
  // the last five weekdays of this month; a holiday in that stretch moves the start a day earlier
  const last = new Date(ny.getFullYear(), ny.getMonth() + 1, 0);
  const span = [];
  for (const d = new Date(last); span.length < 5; d.setDate(d.getDate() - 1)) if (weekday(d)) span.unshift(new Date(d));
  const today = new Date(ny.getFullYear(), ny.getMonth(), ny.getDate());
  const month = today > span[4]
    ? 'The window for this month has passed.'
    : today >= span[0]
      ? `Open now, through about ${fmt(span[4])}.`
      : `Opens about ${fmt(span[0])}.`;
  return [
    el('h3', {}, 'What happens next'),
    el('dl', { class: 'next' },
      el('dt', {}, 'Next daily run'), el('dd', {}, `${fmt(run)}, 3:45 pm New York time, if the market is open`),
      el('dt', {}, 'Month-end window'), el('dd', {}, month)),
    el('p', { class: 'small' }, 'Worked out from the date today. A market holiday can move either by a day.'),
  ];
}

// ---- judging board: the six lines the dip buyers must pass before real money is discussed ----

function judgingBoard(s) {
  const mine = data.trades.filter((t) => t.bot.startsWith('ibs-') && t.exit_day <= s.date).sort((a, b) => a.exit_day.localeCompare(b.exit_day));
  const n = mine.length;
  const need = data.gate.needed;
  const won = mine.filter((t) => t.result_pct > 0);
  const gain = won.reduce((x, t) => x + t.result_pct, 0);
  const lost = -mine.filter((t) => t.result_pct < 0).reduce((x, t) => x + t.result_pct, 0);
  let peak = 0, total = 0, drop = 0;
  for (const t of mine) {
    total += t.result_pct;
    peak = Math.max(peak, total);
    drop = Math.max(drop, peak - total);
  }
  const none = 'no trades yet';
  const rows = [
    ['Finished trades', `${need} or more`, String(n), n >= need],
    ['Share that won', '56% or more', n ? `${Math.round((100 * won.length) / n)}%` : none, n ? won.length / n >= 0.56 : null],
    ['Money won for each $1 lost', '$1.30 or more', !n ? none : lost ? `$${(gain / lost).toFixed(2)}` : 'no losses yet', !n ? null : lost ? gain / lost >= 1.3 : true],
    ['Average trade', '+0.15% or more', n ? pct(total / n) : none, n ? total / n >= 0.15 : null],
    ['Worst losing stretch', 'under 15%', n ? `${drop.toFixed(2)}%` : none, n ? drop < 15 : null],
    ['Fill price against the close', 'within 0.05%', 'not measured', null],
  ];
  const word = (ok) => (ok === null ? 'no reading' : ok ? 'passing' : 'not passing');
  return [
    backButton(),
    el('h2', {}, 'Judging board'),
    el('p', { class: 'small' }, `The dip buyers on QQQ and SPY, up to ${dayName(s.date)}. All six lines must pass, and not before ${need} trades.`),
    el('table', { class: 'gate' },
      el('thead', {}, el('tr', {}, ...['Line', 'Needs', 'Now', 'Status'].map((h) => el('th', { scope: 'col' }, h)))),
      el('tbody', {}, ...rows.map(([name, needs, now, ok]) =>
        el('tr', {}, el('th', { scope: 'row' }, name), el('td', {}, needs), el('td', {}, now), el('td', { class: ok === null ? '' : ok ? 'win' : 'loss' }, word(ok)))))),
    el('p', { class: n >= need ? 'small' : 'stale' }, n >= need
      ? 'Enough trades to judge.'
      : `Too early to judge: ${n} of ${need} trades. A line that reads as passing now can still fail later.`),
    el('p', { class: 'small' }, 'Results are in percent a trade, with no costs taken off. The worst losing stretch adds those percents up, so it is a guide, not an account balance. Fill price is not measured because the dry run sends no orders.'),
  ];
}

// ---- operations board: did each bot run, and what did it read ----

function opsBoard(s) {
  // Every weekday up to this one, so a day the log has no line for shows as a gap instead of vanishing.
  const known = new Map(states.slice(0, s.index + 1).map((d) => [d.date, d]));
  const recent = [];
  for (const d = new Date(`${s.date}T12:00:00Z`); recent.length < 10 && d.toISOString().slice(0, 10) >= states[0].date; d.setUTCDate(d.getUTCDate() - 1)) {
    const day = known.get(d.toISOString().slice(0, 10));
    if (d.getUTCDay() % 6 && !day?.shut) recent.unshift(day ?? null);
  }
  const hours = Math.round((Date.now() - Date.parse(`${String(data.generated_et).slice(0, 16).replace(' ', 'T')}:00-05:00`)) / 36e5);
  const age = !Number.isFinite(hours) || hours < 0 ? '' : hours < 48 ? `, about ${count(hours, 'hour')} ago` : `, about ${count(Math.round(hours / 24), 'day')} ago`;
  const mark = { missed: ['bad', 'failed'], norecord: ['gap', 'no record'] };
  return [
    backButton(),
    el('h2', {}, 'Operations board'),
    el('p', { class: hours > 96 ? 'stale' : 'small' }, `File written ${String(data.generated_et).slice(0, 16)} New York time${age}.${hours > 96 ? ' The daily refresh may have stopped.' : ''}`),
    el('h3', {}, 'Did each bot run'),
    el('p', { class: 'small' }, `The last ${count(recent.length, 'weekday')} up to ${dayName(s.date)}, oldest first. A day with no line in the log counts as no record.`),
    el('table', { class: 'health' },
      el('thead', {}, el('tr', {}, ...['Bot', 'Day by day', 'Failed', 'No record'].map((h) => el('th', { scope: 'col' }, h)))),
      el('tbody', {},
        ...s.bots.map((b) => {
          const run = recent.map((d) => {
            const x = d?.bots.find((y) => y.id === b.id);
            return !x || x.note == null ? 'norecord' : x.state;
          });
          const n = (k) => run.filter((x) => x === k).length;
          return el('tr', {},
            el('th', { scope: 'row' }, b.name),
            el('td', {}, el('span', { class: 'dots', 'aria-hidden': 'true' }, ...run.map((x) => el('i', { class: mark[x]?.[0] ?? 'ok', title: mark[x]?.[1] ?? 'ran' })))),
            el('td', { class: n('missed') ? 'loss' : '' }, String(n('missed'))),
            el('td', {}, String(n('norecord'))));
        }))),
    el('h3', {}, 'What each bot read'),
    el('ul', { class: 'signals' }, ...s.bots.map((b) => el('li', {}, el('strong', {}, b.name), signal(b)))),
    el('p', { class: 'small' }, 'Readings come from the same daily log the bots write. Nothing here is a forecast.'),
  ];
}

function signal(b) {
  const ibs = /IBS (\d\.\d+)/.exec(b.note ?? '');
  if (b.state === 'missed') return el('span', { class: 'loss' }, plain(b.note));
  if (ibs) {
    const v = Number(ibs[1]);
    return el('span', {},
      el('span', { class: 'gauge', role: 'img', 'aria-label': `Closing position ${v.toFixed(2)} on a scale of 0 to 1` }, gaugeNeedle(v)),
      `Closed ${Math.round(v * 100)}% of the way up the day's range. Buys under 20%, sells over 80%.`);
  }
  if (b.target !== null && b.target !== undefined) return el('span', {}, `Target ${b.target}% of the book in ${b.symbol}.`);
  return el('span', {}, b.note ? plain(b.note) : 'No reading this day.');
}

// ---- the wire: one line per bot, running under the city ----

function updateWire(s) {
  // each half holds the line three times over, so a wide screen never shows a gap
  const line = () => [0, 1, 2].flatMap(() => s.bots).flatMap((b) => [
    el('span', { class: `item ${b.state === 'missed' ? 'bad' : ''}` }, el('strong', {}, b.name), ` ${b.note ? plain(b.note) : stateWords(b)}`),
  ]);
  const copy = el('div', { class: 'run', 'aria-hidden': 'true' }, ...line());
  // the same words are on the labels and in the panel, so the moving copy is kept from screen readers
  $('wire-track').replaceChildren(el('div', { class: 'run' }, ...line()), copy);
}

function payBook(s) {
  const trades = s.bots.reduce((n, b) => n + b.trades, 0);
  const wins = s.bots.reduce((n, b) => n + b.wins, 0);
  return [
    backButton(),
    el('h2', {}, 'Pay book'),
    el('p', { class: 'small' }, `Counting House, up to ${dayName(s.date)}`),
    el('table', {},
      el('thead', {}, el('tr', {}, ...['Bot', 'Trades', 'Wins', 'Sum of percent'].map((h) => el('th', { scope: 'col' }, h)))),
      el('tbody', {},
        ...s.bots.map((b) =>
          el('tr', {},
            el('th', { scope: 'row' }, b.name),
            el('td', {}, String(b.trades)),
            el('td', {}, String(b.wins)),
            el('td', { class: tone(b.sum) }, b.sizer ? 'no sales to count' : pct(b.sum))))),
      el('tfoot', {}, el('tr', {},
        el('th', { scope: 'row' }, 'All bots'),
        el('td', {}, String(trades)),
        el('td', {}, String(wins)),
        el('td', { class: tone(s.sum) }, pct(s.sum))))),
    el('p', { class: 'small' }, 'Sum of percent adds up what each finished trade made or lost. It is not how much the pretend $10,000 grew.'),
  ];
}

function botPanel(b, s) {
  const out = [
    backButton(),
    el('h2', {}, b.name),
    el('p', {}, b.rule),
    el('p', { class: 'now', 'data-state': b.state === 'sold' ? tone(b.soldPct) : b.state }, stateWords(b)),
    el('p', { class: 'small' }, `${dayName(s.date)}: ${plain(b.note)}`),
  ];
  if (b.position) {
    const p = b.position;
    out.push(el('p', { class: 'small' },
      `Now holding ${p.qty} shares of ${b.symbol}, bought ${p.entry_day ? dayName(p.entry_day) : 'on an earlier day'} at ${money(p.entry_px)}. No result until it sells.`));
  }
  out.push(receipt(b));
  return out;
}

function receipt(b) {
  const t = b.lastTrade;
  if (!t) {
    const why = b.sizer
      ? 'This one does not buy and sell in rounds. It changes how much it holds, so there is no sale to write up.'
      : 'No finished trade yet as of this day.';
    return el('article', { class: 'receipt empty' }, el('h3', {}, 'Last receipt'), el('p', {}, why));
  }
  const why = t.close_reason.startsWith('month-end') || t.close_reason.startsWith('closed') || t.close_reason.startsWith('time stop')
    ? plain(t.close_reason)
    : t.close_reason;
  const rows = [
    ['Bot', b.name],
    ['Symbol', t.symbol],
    ['Bought', `${dayName(t.entry_day)} at ${money(t.entry_px)}`],
    ['Sold', `${dayName(t.exit_day)} at ${money(t.exit_px)}`],
    ['Shares', String(t.qty)],
    ['Days held', count(t.held_days, 'day')],
    ['Why it closed', why],
  ];
  return el('article', { class: 'receipt' },
    el('h3', {}, 'Last receipt'),
    el('dl', {}, ...rows.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)])),
    el('p', { class: `result ${tone(t.result_pct)}` },
      el('span', {}, t.result_pct > 0 ? 'Won' : t.result_pct < 0 ? 'Lost' : 'Even'),
      el('strong', {}, pct(t.result_pct))),
  );
}

// ---- day strip ----

function buildStrip() {
  $('days').replaceChildren(
    ...states.map((s, i) => {
      const sold = s.bots.filter((b) => b.state === 'sold');
      const missed = s.bots.some((b) => b.state === 'missed');
      const [kind, text] = s.shut
        ? ['shut', 'shut']
        : missed
          ? ['missed', 'run failed']
          : sold.length
            ? [tone(s.dayResult), pct(s.dayResult)]
            : ['flat', 'no sale'];
      return el('li', {},
        el('button', { type: 'button', class: kind, 'data-i': i, onclick: () => go(i, true), 'aria-label': `${dayName(s.date)}: ${text}` },
          el('span', {}, dayName(s.date, { weekday: 'short' })),
          el('strong', {}, dayName(s.date, { month: 'short', day: 'numeric' })),
          el('em', {}, text)));
    }),
  );
}

function updateStrip() {
  const list = $('days');
  for (const b of list.querySelectorAll('button')) b.setAttribute('aria-current', Number(b.dataset.i) === index ? 'date' : 'false');
  const tile = list.children[index];
  list.scrollLeft = tile.offsetLeft - list.clientWidth / 2 + tile.offsetWidth / 2;
}

function gaugeNeedle(v) {
  const i = document.createElement('i');
  i.style.left = `${Math.max(0, Math.min(1, v)) * 100}%`;
  return i;
}
