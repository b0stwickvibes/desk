import { check, loadData, isSample, stateAt, stateWords, plain, pct, money, dayName, count, LOT_ID, lastWeekdays, runOf, gapsBefore, dipTrades, brief } from './data.js';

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
const PANELS = ['home', 'ops', 'gate', 'crew']; // panel pages that are not a building
let cam = 'skyline';
let tour = null;
// Drift is nothing but a moving camera, so it is not offered when motion is switched off
const VIEWS = [['skyline', 'Skyline'], ['helicopter', 'Helicopter'], ['waterline', 'Waterline'], ['bridge', 'Bridge'], ['rooftop', 'Rooftop'], ...(reducedMotion ? [] : [['drift', 'Drift']])];
let timer = null;
const labels = {};
// crew members that stand in the city, and the board each one opens
const SPOTS = { keeper: 'crew', judge: 'gate' };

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
  // an address ending in #ibs-spy, #house, #ops, #gate or #crew opens straight there
  const want = location.hash.slice(1);
  if (want !== 'home' && (PANELS.includes(want) || want === 'house' || data.bots.some((b) => b.id === want))) {
    view = want;
    if (!PANELS.includes(want)) cam = want;
  }
  $('book').textContent = `$${Number(data.book_usd).toLocaleString('en-US')}`;
  header();
  buildStrip();
  buildLabels();
  buildViews();
  render();

  // The words and tables above work even if 3D cannot start.
  try {
    const { createScene } = await import('./scene.js');
    scene = createScene($('scene'), { reducedMotion, onPick: (id) => (SPOTS[id] ? visit(id) : open(id)), onFrame: placeLabels, onUserMove: stopTour });
    scene.setState(states[index]);
    scene.select(view);
    if (cam !== 'skyline') scene.setView(cam, true);
    paint(states[index]);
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
        if (next?.generated_et && next.generated_et !== data.generated_et) {
          check(next, 'data/live.json'); // a newer file that cannot be read never replaces a good screen
          location.reload();
        }
      } catch {
        // the next check will try again; the file-age line on the operations board shows if it keeps failing
      }
      if (!timer) {
        updatePanel(states[index]); // "next run" and file age are worked out from the clock
        updateLabels(states[index]);
        paint(states[index]);
      }
    }, 5 * 60 * 1000);
  }
  addEventListener('hashchange', () => {
    const id = location.hash.slice(1) || 'home';
    if (id !== view && (PANELS.includes(id) || id === 'house' || data.bots.some((b) => b.id === id))) open(id);
  });
  $('wire').onclick = () => $('wire').classList.toggle('paused');
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape') open('home');
    if (e.repeat || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input, textarea, select')) return;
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
  const stops = ['helicopter', ...data.bots.map((b) => b.id), 'house', 'keeper', 'judge', 'waterline', 'bridge', 'rooftop', 'skyline'];
  let i = 0;
  const step = () => {
    const id = stops[i++ % stops.length];
    if (SPOTS[id]) visit(id, true);
    else if (VIEWS.some(([v]) => v === id)) {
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
  mark(); // the address catches up with wherever the tour was stopped
  $('tour').setAttribute('aria-pressed', 'false');
  $('tour').textContent = 'Tour';
}

function open(id, touring = false) {
  if (id === LOT_ID) return;
  if (!touring) stopTour();
  const leaving = !VIEWS.some(([v]) => v === cam); // the camera is at a building or a crew member
  view = id;
  if (!touring) mark();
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

/** Keep the address in step with what is open, so the page can be linked to or reloaded in place. A tour's own stops leave it alone. */
function mark() {
  if (location.hash.slice(1) !== (view === 'home' ? '' : view)) history.replaceState(null, '', view === 'home' ? location.pathname + location.search : `#${view}`);
}

/** Fly to a crew member standing in the city and open its board. */
function visit(spot, touring = false) {
  if (!touring) stopTour();
  view = SPOTS[spot];
  if (!touring) mark();
  render();
  scene?.select(view);
  flyTo(spot);
  if (!touring && matchMedia('(max-width: 1023px)').matches) $('panel').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
}

function flyTo(spot) {
  cam = spot;
  for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', 'false');
  scene?.setView(spot);
}

/** Everything the scene shows beyond the towers' own state, from the same sums the boards use. */
function paint(s) {
  if (!scene) return;
  scene.setPatrol(s.bots.filter((b) => b.state === 'missed').map((b) => b.id));
  const recent = lastWeekdays(states, s.index);
  scene.setHistory(Object.fromEntries(s.bots.map((b) => [b.id, runOf(recent, b.id)])));
  scene.setCrew({ keeper: missedRefreshes() ? 'bad' : 'ok', trades: dipTrades(data, s.date).length, needed: data.gate.needed });
}

function render() {
  const s = states[index];
  scene?.setState(s);
  paint(s);
  $('when-day').textContent = dayName(s.date, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
  $('when-note').textContent = s.shut
    ? 'The market was shut'
    : s.latest
      ? `Newest day in the file, written ${data.generated_et.slice(11, 16)} New York time`
      : 'Replaying an earlier day';
  updateLabels(s);
  updatePanel(s);
  updateWire(s);
  if (stripBot() !== stripFor) {
    const held = document.activeElement?.closest?.('#days') ? document.activeElement.dataset.i : null;
    buildStrip();
    if (held != null) $('days').querySelector(`[data-i="${held}"]`)?.focus();
  }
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
  for (const spot of Object.keys(SPOTS)) {
    const node = el('button', { class: 'label mini', 'data-id': spot, type: 'button', onclick: () => visit(spot) });
    $('labels').append(node);
    labels[spot] = node;
  }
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
  const late = missedRefreshes();
  labels.keeper.dataset.state = late ? 'missed' : '';
  labels.keeper.replaceChildren(el('strong', {}, 'Record keeper'), el('span', { class: 'state' }, late ? 'file not rewritten' : `file written ${dayName(String(data.generated_et).slice(0, 10), { month: 'short', day: 'numeric' })}`));
  labels.judge.replaceChildren(el('strong', {}, 'Judge'), el('span', { class: 'state' }, `${dipTrades(data, s.date).length} of ${data.gate.needed} trades`));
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
  // Top to bottom, except that the crew's small labels yield to the buildings', and the empty plot's to all.
  const last = (it) => (it.node.dataset.id === LOT_ID ? 2 : SPOTS[it.node.dataset.id] ? 1 : 0);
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
  panel.replaceChildren(...(bot ? botPanel(bot, s) : view === 'house' ? payBook(s) : view === 'ops' ? opsBoard(s) : view === 'gate' ? judgingBoard(s) : view === 'crew' ? crewBoard() : overview(s)));
  if (hadFocus) panel.querySelector(`[data-focus="${hadFocus}"]`)?.focus();
}

const backButton = () => el('button', { type: 'button', class: 'back', 'data-focus': 'back', onclick: () => open('home') }, 'Back to overview');

function overview(s) {
  return [
    el('h2', {}, s.latest ? 'Where things stand' : `As of ${dayName(s.date)}`),
    el('p', { class: 'brief' }, el('strong', {}, `${dayName(s.date)}: `), brief(s)),
    alertBox(),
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
    el('button', { type: 'button', 'data-focus': 'crew', onclick: () => open('crew') }, 'Open the crew board'),
    ...whatsNext(),
    el('p', { class: 'small keys' }, `Keys: left and right arrows change the day, space plays, 1 to ${VIEWS.length} move the camera, T tours, Esc comes back here.`),
  ];
}

// ---- what happens next: worked out from the clock, not from the log ----

const weekday = (d) => d.getDay() % 6 !== 0;
const fmt = (d) => d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
/** The next weekday 3:45 pm in New York, from the clock. A holiday is not known here, so every use says "if the market is open". */
function nextRun() {
  const run = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
  if (!weekday(run) || run.getHours() * 60 + run.getMinutes() >= 15 * 60 + 45) do run.setDate(run.getDate() + 1); while (!weekday(run));
  return run;
}

function whatsNext() {
  const ny = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
  const run = nextRun();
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

// ---- the crew: the automatic jobs behind the city, and what needs a person ----

const nyNow = () => new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
const fileTime = () => new Date(`${String(data.generated_et).slice(0, 16).replace(' ', 'T')}:00`);
const fileAgeHours = () => Math.round((nyNow() - fileTime()) / 36e5);

/** Weekday runs that should have rewritten the file since it was written (the run is at 3:45 pm; half an hour of grace). */
function missedRefreshes() {
  const now = nyNow();
  const written = fileTime();
  let n = 0;
  for (const d = new Date(written.getFullYear(), written.getMonth(), written.getDate(), 16, 15); d <= now && n < 99; d.setDate(d.getDate() + 1)) {
    // a day counts only if the file was written before that day's run could have written it (runs are accepted from 3:40 pm)
    if (d.getDay() % 6 && written < new Date(d.getFullYear(), d.getMonth(), d.getDate(), 15, 40)) n += 1;
  }
  return n;
}

/** What a person should look at, from the newest file. Each line is something the log itself shows. */
function alerts() {
  const now = states.at(-1);
  const recent = lastWeekdays(states, now.index);
  const out = [];
  for (const b of now.bots) {
    const failed = runOf(recent, b.id).filter((x) => x === 'missed').length;
    if (b.state === 'missed') out.push({ bot: b.id, text: `${b.name}: the newest run failed.` });
    else if (b.state === 'norecord' && !now.shut) out.push({ bot: b.id, text: `${b.name}: no line in the log on the newest day.` });
    if (failed >= 3) out.push({ bot: b.id, text: `${b.name}: failed on ${failed} of the last ${count(recent.length, 'weekday')}.` });
    // a gap on an earlier day stays on the list until it scrolls out of the last ten weekdays
    const gaps = gapsBefore(data, recent, b.id, now.date);
    if (gaps) out.push({ bot: b.id, text: `${b.name}: no line in the log on ${count(gaps, 'earlier weekday')} of the last ${recent.length}.` });
  }
  const late = missedRefreshes();
  if (late) out.push({ bot: null, text: `The data file was not rewritten after ${count(late, 'weekday run')}. The daily run may have stopped; nothing newer than ${String(data.generated_et).slice(0, 16)} is shown.` });
  return out;
}

function alertBox() {
  const list = alerts();
  if (!list.length) return el('p', { class: 'small' }, 'Dispatcher: nothing needs a look on the newest day.');
  return el('div', { class: 'stale alerts' },
    el('strong', {}, `Dispatcher: ${count(list.length, 'thing')} to look at, as of the newest day`),
    el('ul', {}, ...list.map((a, i) => el('li', {}, a.bot ? el('button', { type: 'button', class: 'link', 'data-focus': `alert-${i}`, onclick: () => open(a.bot) }, a.text) : a.text))));
}

function crewBoard() {
  const now = states.at(-1);
  const g = data.gate;
  const of = (id) => now.bots.find((b) => b.id === id);
  const lastLine = (ids) => data.thoughts.filter((t) => ids.includes(t.bot)).map((t) => t.time_et).sort().at(-1);
  const desk = ['ibs-qqq', 'ibs-spy', 'month-tlt'].map(of).filter(Boolean);
  const list = alerts();
  // a job with anything on the dispatcher's list needs a look, even on a day the market was shut
  // and when the file itself was not rewritten, no job can be shown as working: what it did since then is unknown
  const late = missedRefreshes();
  const worst = (bots) => (late || bots.some((b) => b.state === 'missed' || list.some((a) => a.bot === b.id)) ? 'bad' : bots.every((b) => b.state === 'shut' || b.state === 'norecord') ? 'idle' : 'ok');
  const unknown = late ? ` Not confirmed since then: the file missed ${count(late, 'weekday run')}.` : '';
  const sizer = of('vol-spy');
  const crew = [
    ['Daily runner', 'Runs the two dip buyers and the month-end rule each weekday at 3:45 pm.', worst(desk),
      `${desk.map((b) => `${b.name}: ${stateWords(b)}`).join('. ')}. Last line written ${lastLine(desk.map((b) => b.id)) ?? 'never'}.${unknown}`],
    ...(sizer ? [['Sizer', 'Sets how much of the book sits in SPY from how rough the market has been.', worst([sizer]),
      `${stateWords(sizer)}. ${list.filter((a) => a.bot === 'vol-spy').map((a) => a.text.replace('Vol Target SPY: f', 'F')).join(' ')} Last line written ${lastLine(['vol-spy']) ?? 'never'}.${unknown}`]] : []),
    ['Record keeper', 'Turns the daily logs into the file this city reads, after each daily run. Keeps the lighthouse: its lamp turns red when the file is not rewritten.', late ? 'bad' : 'ok',
      `File written ${String(data.generated_et).slice(0, 16)} New York time.${unknown}`, 'keeper'],
    ['Judge', 'Counts finished dip-buyer trades toward the number needed before judging. Keeps the lamp jetty: its lamps light up as finished trades approach the number needed.', 'idle', `${g.trades} of ${g.needed} trades. Nothing to judge yet.`, 'judge'],
    ['Risk officer', 'Stops new buys after a 2% loss in a day once paper orders are switched on.', 'idle',
      'Standing by. This city reads the dry-run log, which sends no orders, so there is nothing to guard yet.'],
    ['Dispatcher', 'Reads the log for failed runs and gaps, and sends a drone to circle any tower whose run failed on the day shown. The mast on each quay shows that bot\'s last ten weekdays: green ran, red failed, an empty frame no record or logged as shut.', list.length ? 'bad' : 'ok',
      list.length ? `${count(list.length, 'thing')} to look at, listed on the overview.` : 'Nothing needs a look.'],
  ];
  const word = { ok: 'Working', bad: 'Needs a look', idle: 'Standing by' };
  if (g.trades >= g.needed) crew[crew.findIndex((c) => c[0] === 'Judge')][3] = `${g.trades} of ${g.needed} trades. Open the judging board.`;
  return [
    backButton(),
    el('h2', {}, 'Crew board'),
    el('p', { class: 'small' }, `The automatic jobs behind the city, as of the newest file (${dayName(now.date)}). These are fixed programs on a timer, not chat assistants; none of them places an order.`),
    el('ul', { class: 'crew' }, ...crew.map(([name, job, status, line, spot]) =>
      el('li', { 'data-status': status },
        el('div', {}, el('strong', {}, name), el('em', {}, word[status])),
        el('p', { class: 'small' }, job),
        el('p', {}, line),
        spot && scene ? el('button', { type: 'button', class: 'link', 'data-focus': `spot-${spot}`, onclick: () => { stopTour(); flyTo(spot); if (matchMedia('(max-width: 1023px)').matches) $('scene').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' }); } }, 'Show in the city') : null))),
  ];
}

// ---- judging board: the six lines the dip buyers must pass before real money is discussed ----

function judgingBoard(s) {
  const mine = dipTrades(data, s.date);
  const n = mine.length;
  const need = data.gate.needed;
  const won = mine.filter((t) => t.result_pct > 0);
  const gain = won.reduce((x, t) => x + t.result_pct, 0);
  const lost = -mine.filter((t) => t.result_pct < 0).reduce((x, t) => x + t.result_pct, 0);
  // the same sum as the bot's own check (desk/ibs.py max_drawdown_pct): returns compounded, worst fall from a high
  let total = 0, eq = 1, peak = 1, worst = 0;
  for (const t of mine) {
    total += t.result_pct;
    eq *= 1 + t.result_pct / 100;
    peak = Math.max(peak, eq);
    worst = Math.min(worst, eq / peak - 1);
  }
  const drop = Math.round(-10000 * worst) / 100;
  const avg = n ? Math.floor((100 * total) / n + 1e-9) / 100 : 0;
  // cut, never rounded up, so a figure just under the line cannot read as on it
  const winShare = n ? Math.floor((1000 * won.length) / n) / 10 : 0;
  const perLost = lost ? Math.floor((100 * gain) / lost + 1e-9) / 100 : 0;
  const none = 'no trades yet';
  const rows = [
    ['Finished trades', `${need} or more`, String(n), n >= need],
    ['Share that won', '56% or more', n ? `${winShare.toFixed(1)}%` : none, n ? winShare >= 56 : null],
    ['Money won for each $1 lost', '$1.30 or more', !n ? none : lost ? `$${perLost.toFixed(2)}` : gain ? 'no losses yet' : 'no wins or losses yet', !n ? null : lost ? perLost >= 1.3 : gain ? true : null],
    ['Average trade', '+0.15% or more', n ? pct(avg) : none, n ? avg >= 0.15 : null],
    ['Worst fall from a high', '15% or less', n ? `${drop.toFixed(2)}%` : none, n ? drop <= 15 : null],
    ['Fill price against the close', 'within 0.05%', 'not measured', null],
  ];
  const word = (ok) => (ok === null ? 'no reading' : ok ? 'passing' : 'not passing');
  return [
    backButton(),
    el('h2', {}, 'Judging board'),
    el('p', { class: 'small' }, `The dip buyers (watching QQQ and SPY, buying QQQM and SPYM), up to ${dayName(s.date)}. Every line must pass, and not before ${need} trades. The bot's own check also wants no missed runs; those are on the operations board.`),
    el('table', { class: 'gate' },
      el('thead', {}, el('tr', {}, ...['Line', 'Needs', 'Now', 'Status'].map((h) => el('th', { scope: 'col' }, h)))),
      el('tbody', {}, ...rows.map(([name, needs, now, ok]) =>
        el('tr', {}, el('th', { scope: 'row' }, name), el('td', {}, needs), el('td', {}, now), el('td', { class: ok === null ? '' : ok ? 'win' : 'loss' }, word(ok)))))),
    el('p', { class: n >= need ? 'small' : 'stale' }, n >= need
      ? 'Enough trades to judge.'
      : `Too early to judge: ${n} of ${need} trades. A line that reads as passing now can still fail later.`),
    el('p', { class: 'small' }, 'Results are in percent a trade, with no costs taken off. The worst fall counts finished trades only, so a dip while shares are still held is not in it. Fill price is not measured because the dry run sends no orders.'),
  ];
}

// ---- operations board: did each bot run, and what did it read ----

function opsBoard(s) {
  const recent = lastWeekdays(states, s.index);
  const hours = fileAgeHours();
  const late = missedRefreshes();
  const age = !Number.isFinite(hours) || hours < 0 ? '' : hours < 48 ? `, about ${count(hours, 'hour')} ago` : `, about ${count(Math.round(hours / 24), 'day')} ago`;
  const mark = { missed: ['bad', 'failed'], norecord: ['gap', 'no record'], shut: ['gap', 'logged the market as shut'] };
  return [
    backButton(),
    el('h2', {}, 'Operations board'),
    el('p', { class: late ? 'stale' : 'small' }, `File written ${String(data.generated_et).slice(0, 16)} New York time${age}.${late ? ` It was not rewritten after ${count(late, 'weekday run')}; the daily run may have stopped.` : ''}`),
    el('h3', {}, 'Did each bot run'),
    el('p', { class: 'small' }, `The last ${count(recent.length, 'weekday')} up to ${dayName(s.date)}, oldest first. A day with no line in the log counts as no record.`),
    el('table', { class: 'health' },
      el('thead', {}, el('tr', {}, ...['Bot', 'Day by day', 'Failed', 'No record'].map((h) => el('th', { scope: 'col' }, h)))),
      el('tbody', {},
        ...s.bots.map((b) => {
          const run = runOf(recent, b.id);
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
  const run = runOf(lastWeekdays(states, s.index), b.id);
  const n = (...keys) => run.filter((x) => keys.includes(x)).length;
  const none = n('norecord'), shut = n('shut');
  if (run.length) out.push(el('h3', {}, run.length === 1 ? 'Last weekday' : `Last ${run.length} weekdays`),
    el('p', {}, el('span', { class: 'dots big', 'aria-hidden': 'true' },
      ...run.map((x) => el('i', { class: x === 'missed' ? 'bad' : x === 'norecord' || x === 'shut' ? 'gap' : '' })))),
    el('p', { class: 'small' }, none === run.length
      ? `No run in the log for ${b.name} on any of these days, so the mast beside its tower shows ${count(run.length, 'empty frame')}. A frame turns green or red once the log shows a run or a failure.${s.latest && !missedRefreshes() ? ` Next daily run: ${fmt(nextRun())}, 3:45 pm New York time, if the market is open.` : ''}`
      : `Ran on ${run.length - none - shut - n('missed')}, failed on ${n('missed')}, no record on ${none}${shut ? `, logged the market as shut on ${shut}` : ''}. Oldest on the left; the mast beside its tower shows the same days, oldest at the foot.`));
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

/** The strip shows every bot together, or, while one tower is open, that bot's own days. */
let stripFor = null;
const stripBot = () => (states[0].bots.some((b) => b.id === view) ? view : null);

function buildStrip() {
  stripFor = stripBot();
  const name = stripFor && states[0].bots.find((b) => b.id === stripFor).name;
  $('days').replaceChildren(
    el('li', { class: 'whose' }, el('span', {}, 'Days for'), el('strong', {}, name ?? 'all bots')),
    ...states.map((s, i) => {
      const one = stripFor && s.bots.find((b) => b.id === stripFor);
      const sold = s.bots.filter((b) => b.state === 'sold');
      const missed = s.bots.some((b) => b.state === 'missed');
      const [kind, text] = s.shut
        ? ['shut', 'shut']
        : stripFor
          ? !one || one.note == null
            ? ['shut', 'no record']
            : one.state === 'missed'
              ? ['missed', 'run failed']
              : one.state === 'sold'
                ? [tone(one.soldPct), pct(one.soldPct)]
                : one.state === 'shut' ? ['shut', 'logged shut'] : ['flat', 'ran']
        : missed
          ? ['missed', 'run failed']
          : sold.length
            ? [tone(s.dayResult), pct(s.dayResult)]
            : ['flat', 'no sale'];
      return el('li', {},
        el('button', { type: 'button', class: kind, 'data-i': i, onclick: () => go(i, true), 'aria-label': `${dayName(s.date)}${name ? `, ${name}` : ''}: ${text}` },
          el('span', {}, dayName(s.date, { weekday: 'short' })),
          el('strong', {}, dayName(s.date, { month: 'short', day: 'numeric' })),
          el('em', {}, text)));
    }),
  );
}

function updateStrip() {
  const list = $('days');
  for (const b of list.querySelectorAll('button')) b.setAttribute('aria-current', Number(b.dataset.i) === index ? 'date' : 'false');
  const tile = list.children[index + 1]; // the first item is the "Days for" caption
  list.scrollLeft = tile.offsetLeft - list.clientWidth / 2 + tile.offsetWidth / 2;
}

function gaugeNeedle(v) {
  const i = document.createElement('i');
  i.style.left = `${Math.max(0, Math.min(1, v)) * 100}%`;
  return i;
}
