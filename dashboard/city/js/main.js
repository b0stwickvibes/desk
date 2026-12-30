import { towerIcon } from './tower-icons.js';
import { strategies } from './strategies.js';
import { gauge } from './gauges.js';
import { loadYearly, demoYearly } from './yearly-data.js';
import { createYearlyView } from './yearly-view.js';
import { yearSign, yearSummary } from './year-sign.js';
import { check, loadData, isSample, stateAt, stateWords, plain, pct, money, dayName, count, LOT_ID, lastWeekdays, runOf, gapsBefore, dipTrades,
  startDays, dayMark, gate, failureNotice, reading, eventsFor, kindOfBot, recap, wall, story, clock12 } from './data.js';
import { el, tone, facts } from './ui.js';
import { TABS, towerPanel, receipt, drawScanner, drawChart, drawWall, drawClock, chartModel } from './tower.js';

const $ = (id) => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const narrow = () => matchMedia('(max-width: 1023px)').matches;
const short = (iso) => dayName(iso, { month: 'short', day: 'numeric' });

let data, states, starts, index, scene, room;
let view = 'home';
const PANELS = ['home', 'ops', 'gate', 'crew', LOT_ID]; // panel pages that are not a tower or the Counting House
let cam = 'skyline';
// Drift is nothing but a moving camera, so it is not offered when motion is switched off
const VIEWS = [['skyline', 'Skyline'], ['helicopter', 'Helicopter'], ['waterline', 'Waterline'], ['bridge', 'Bridge'], ['rooftop', 'Rooftop'], ...(reducedMotion ? [] : [['drift', 'Drift']])];
let timer = null;
const labels = {};
// crew members that stand in the city, and the board each one opens
const SPOTS = { keeper: 'crew', judge: 'gate' };
const TRIM = { 'ibs-qqq': 0x2fe6ff, 'ibs-spy': 0xff2fa8, 'month-tlt': 0x9a5cff, 'vol-spy': 0x4a78ff };

// inside a tower
let inside = null; // the bot whose room is open
let tab = 'room';
let slip = null; // the receipt or allocation record that is open
let span = 30; // days on the chart monitor; kept when a receipt opens and closes
let insideShown = false; // the controls and panel switch to the room only once the lift doors have shut
let monthBack = null; // where 'back to the month' returns to after a day was opened from the results wall
let sampleMode = false;
let yearly, yearView;
function showYear(year) {
  if (yearly.status !== 'running') return;
  stop();
  endGuide(false);
  yearView.open(yearly, year);
}
function displayYear(record) {
  yearly = record;
  scene?.setYearly(record);
  yearSign($('year-sign'), record, () => showYear());
  if (labels.yearly) render();
}
let tabTimer = null;
let replay = null; // while the desk button steps through a day's log lines
let chartMarks = [];
// "Review Dec 24": where to come back to
let review = null;
// the short guided look at the selected day
let guide = null;
// a label opened by hover, focus or tap
let reveal = null;

const isBot = (id) => states[0].bots.some((b) => b.id === id);
const known = (id) => PANELS.includes(id) || id === 'house' || isBot(id);

start().catch((err) => {
  console.error(err);
  $('problem').hidden = false;
  $('problem').textContent = `The city could not be shown. ${err.message}`;
});

async function start() {
  const [loaded, record] = await Promise.all([loadData(), loadYearly()]);
  data = { ...loaded.data, bots: loaded.data.bots.map((b) => ({
    ...b, name: strategies[b.id]?.name ?? b.name,
  })) };
  sampleMode = isSample(data, loaded.source);
  $('sample').hidden = !sampleMode;
  yearView = createYearlyView();
  const count = $('year-count');
  const demo = loaded.source === 'sample' && record.status === 'not_started' && data.yearly;
  if (demo) {
    $('demo-floors').hidden = false;
    const requested = new URLSearchParams(location.search).get('floors');
    count.value = ['1', '3', '6'].includes(requested) ? requested : '0';
    count.onchange = () => displayYear(count.value === '0' ? record : demoYearly(data, Number(count.value)));
    count.onchange();
  } else displayYear(record);
  states = data.days.map((_, i) => stateAt(data, i));
  starts = startDays(data);
  index = states.length - 1;
  // an address ending in #ibs-spy, #house, #ops, #gate or #crew opens straight there; #ibs-spy/scanner opens inside the tower
  const [want, wantTab] = location.hash.slice(1).split('/');
  if (want !== 'home' && known(want)) {
    view = want;
    if (!PANELS.includes(want) || want === LOT_ID) cam = want;
  }
  $('book').textContent = `$${Number(data.book_usd).toLocaleString('en-US')}`;
  buildScope();
  buildStrip();
  buildLabels();
  buildViews();
  render();

  // The words and tables above work even if 3D cannot start.
  try {
    const { createScene } = await import('./scene.js');
    scene = createScene($('scene'), {
      reducedMotion, onFrame: placeLabels, onRoomPick,
      onPick: (id, year) => id === 'yearly' ? showYear(year) : (SPOTS[id] ? visit(id) : open(id)),
      onUserMove: () => endGuide(false),
      onHover: (id) => peek(SPOTS[id] || labels[id] ? id : null),
    });
    scene.setYearly(yearly);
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
  if (isBot(view) && TABS.some(([id]) => id === wantTab)) enterTower(view, wantTab, true);

  $('prev').onclick = () => go(index - 1, true);
  $('next').onclick = () => go(index + 1, true);
  $('latest').onclick = () => go(states.length - 1, true);
  $('play').onclick = () => (timer ? stop() : play());
  // a wall screen: add ?tour to the address and the guided look at the newest day starts by itself
  if (scene && new URLSearchParams(location.search).has('tour')) startGuide();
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
      const snapshot = await loadYearly();
      if (JSON.stringify(snapshot) !== JSON.stringify(yearly)) {
        yearView.close();
        displayYear(snapshot);
      }
      if (!timer) {
        updatePanel(states[index]); // "next run" and file age are worked out from the clock
        updateLabels(states[index]);
        paint(states[index]);
      }
    }, 5 * 60 * 1000);
  }
  addEventListener('hashchange', () => {
    const [id, t] = (location.hash.slice(1) || 'home').split('/');
    if (!known(id)) return;
    if (isBot(id) && TABS.some(([x]) => x === t)) (inside === id ? setTab(t) : enterTower(id, t));
    else if (id !== view || inside) open(id);
  });
  $('wire').onclick = () => $('wire').classList.toggle('paused');
  addEventListener('keydown', (e) => {
    if (document.querySelector('dialog[open]')) return;
    if (e.key === 'Escape') {
      if (guide) endGuide(true);
      else if (inside) exitTower();
      else open('home');
    }
    if (e.repeat || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input, textarea, select')) return;
    const onButton = !!e.target.closest?.('button, summary');
    const n = Number(e.key) - 1;
    if (e.key === 'ArrowLeft') go(index - 1, true);
    else if (e.key === 'ArrowRight') go(index + 1, true);
    else if (e.key === ' ' && !onButton) {
      e.preventDefault();
      $('play').click();
    } else if (inside && TABS[n] && !onButton) setTab(TABS[n][0]);
    else if (!inside && VIEWS[n] && !onButton) {
      endGuide(false);
      setCam(VIEWS[n][0]);
    } else if (e.key.toLowerCase() === 't') (guide ? endGuide(true) : startGuide()); // a letter does nothing on a button, so T works wherever the focus is
  });
}

/** The dip-buyer sample in the page header, counted as of the day shown: a replay never carries a later trade. */
function header(s) {
  const g = gate(data, s.date);
  $('progress').hidden = false;
  $('progress-count').textContent = `${g.n} of ${g.need}`;
  $('progress-word').textContent = g.n >= g.need ? 'completed trades, enough to judge' : 'completed trades \u00B7 collecting evidence';
  $('meter').setAttribute('aria-valuemin', 0);
  $('meter').setAttribute('aria-valuemax', g.need);
  $('meter').setAttribute('aria-valuenow', g.n);
  $('meter').firstElementChild.style.width = `${Math.min(100, (100 * g.n) / g.need)}%`;
  $('progress-note').textContent = s.latest ? `Dip-buyer sample \u00B7 latest, ${short(s.date)}` : `Dip-buyer sample \u00B7 as of ${short(s.date)}, a replay`;
}

function go(i, byHand) {
  if (byHand) {
    stop();
    endGuide(false);
  }
  index = Math.max(0, Math.min(states.length - 1, i));
  if (review && index === review.from && byHand) review = null;
  cancelReplay();
  render();
  const s = states[index];
  if (!timer) $('announce').textContent = `${dayName(s.date)}. ${dayMark(s, starts, stripBot()).detail}`;
}

function play() {
  endGuide(false); // a tour is about one day; playing through the days ends it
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

// ---- camera bar: viewpoints over the city, or where to look inside a room ----

function buildViews() {
  const bar = $('views');
  if (inside && insideShown) {
    bar.setAttribute('aria-label', 'Inside the tower');
    bar.replaceChildren(
      ...TABS.map(([id, name]) => el('button', { type: 'button', 'data-tab': id, 'aria-pressed': String(tab === id), onclick: () => setTab(id) }, name)),
      el('button', { type: 'button', id: 'exit', onclick: () => exitTower() }, 'Exit'));
    return;
  }
  bar.setAttribute('aria-label', 'Camera');
  bar.replaceChildren(
    ...VIEWS.map(([id, name]) => el('button', { type: 'button', 'data-cam': id, onclick: () => { endGuide(false); setCam(id); } }, name)),
    el('button', { type: 'button', id: 'tour', 'aria-pressed': String(!!guide), title: 'A short look at the day shown', onclick: () => (guide ? endGuide(true) : startGuide()) }, guide ? 'End tour' : 'Tour'),
  );
  for (const b of bar.querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', b.dataset.cam === cam);
}

function setCam(id) {
  // a way into a tower that has not reached the room is dropped, so a city view never lands inside a room
  if (inside && !insideShown) {
    leaveDoors();
    exitTower(true);
    render();
  }
  settleDoors(); // a way out of a tower still in progress lands first, so it cannot move the camera after this
  cam = id;
  for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', b.dataset.cam === id);
  scene?.setView(id);
}

// ---- the tour: a short look at the day shown, then it stops on the evidence ----

/** Establish the city, go to the tower with the most to say, show what happened, stop there.
 *  A quiet day is summed up once, and the last day something happened is offered, never jumped to. */
function startGuide() {
  if (!scene) return;
  stop();
  const plan = story(states, index);
  guide = { plan, step: -1, timer: null, saved: { index, view, cam: VIEWS.some(([v]) => v === cam) ? cam : 'skyline', inside, tab } };
  stepGuide();
}

function stepGuide() {
  if (!guide) return;
  clearTimeout(guide.timer);
  const { plan } = guide;
  guide.step += 1;
  const last = plan.focus ? 2 : 0;
  const say = (text, ...buttons) => {
    $('guide').hidden = false;
    $('guide').replaceChildren(el('p', {}, text), el('div', {}, ...buttons.filter(Boolean)));
  };
  const done = el('button', { type: 'button', onclick: () => endGuide(true) }, 'Done');
  const next = (label) => el('button', { type: 'button', class: 'primary', onclick: stepGuide }, label);
  guide.busy = true; // the tour's own moves must not end the tour
  if (guide.step === 0) {
    if (inside) exitTower(true);
    if (view !== 'home') open('home', true);
    setCam('skyline');
    if (plan.focus) say(`${dayName(plan.date)}. ${plan.summary}`, next(`Go to ${plan.focus.name}`), done);
    else {
      const offer = plan.last && el('button', { type: 'button', class: 'primary', onclick: () => { const to = plan.last; endGuide(false); go(to.index, true); open(to.bot); } },
        `Last event: ${plan.last.what}, ${plan.last.name}, ${short(plan.last.date)}. Go there`);
      say(`${dayName(plan.date)}. ${plan.summary} A quiet day: nothing to fly to.`, offer, done);
    }
  } else if (guide.step === 1) {
    open(plan.focus.bot, true);
    say(`${plan.focus.name} had ${plan.focus.what} on ${dayName(plan.date)}.`, next('Show the evidence'), done);
  } else {
    enterTower(plan.focus.bot, 'scanner', false, true);
    const r = reading(data, states[index], plan.focus.bot, starts);
    say(`${plan.focus.name}: ${r.headline} This is the log itself; the tour stops here.`, el('button', { type: 'button', class: 'primary', onclick: () => endGuide(false) }, 'Stay here'), el('button', { type: 'button', onclick: () => endGuide(true) }, 'Back to where I was'));
  }
  guide.busy = false;
  buildViews();
  $('guide').querySelector('button')?.focus({ preventScroll: true });
  // with motion on it moves by itself, slowly enough to read; with motion off each step waits for a press
  if (guide.step < last && !reducedMotion) guide.timer = setTimeout(stepGuide, 5200);
}

/** End the tour. `restore` puts back the camera, the day and the focus it started from. */
function endGuide(restore) {
  if (!guide || guide.busy) return;
  clearTimeout(guide.timer);
  const { saved } = guide;
  guide = null;
  $('guide').hidden = true;
  $('guide').replaceChildren();
  if (restore) {
    if (inside) exitTower(true);
    index = saved.index;
    open(saved.view, true);
    if (saved.inside) enterTower(saved.inside, saved.tab);
    else if (PANELS.includes(saved.view)) setCam(saved.cam);
    render();
  }
  mark();
  buildViews();
}

// ---- opening things ----

function open(id, quiet = false) {
  if (!known(id)) return;
  if (!quiet) endGuide(false);
  leaveDoors();
  if (inside) exitTower(true);
  const fromDetail = document.body.hasAttribute('data-detail');
  const leaving = !VIEWS.some(([v]) => v === cam); // the camera is at a building or a crew member
  if (id === 'home' && !quiet) section = 'Overview';
  view = id;
  if (isBot(id)) warmRoom();
  if (!quiet) mark();
  render();
  scene?.select(view);
  if (PANELS.includes(id) && id !== LOT_ID) {
    if (leaving && !quiet) setCam('skyline');
  } else {
    cam = id;
    for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', 'false');
    scene?.setView(id);
  }
  if (quiet) return;
  if (fromDetail && narrow() && view === 'home') {
    const top = document.querySelector('header.top').getBoundingClientRect().height;
    window.scrollBy({ top: $('panel').getBoundingClientRect().top - top, behavior: 'instant' });
    $('panel-head').querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
  } else if (narrow() && isBot(view) && !guide) {
    $('panel-head').querySelector('h2').focus({ preventScroll: true });
  } else if (narrow() && view !== 'home') $('panel').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
}

/** Keep the address in step with what is open, so the page can be linked to or reloaded in place. A tour's own stops leave it alone. */
function mark() {
  if (guide) return;
  const want = view === 'home' ? '' : inside ? `${view}/${tab}` : view;
  if (location.hash.slice(1) !== want) history.replaceState(null, '', want ? `#${want}` : location.pathname + location.search);
}

/** Fly to a crew member standing in the city and open its board. */
function visit(spot, quiet = false) {
  if (!quiet) endGuide(false);
  leaveDoors();
  if (inside) exitTower(true);
  view = SPOTS[spot];
  if (!quiet) mark();
  render();
  scene?.select(view);
  flyTo(spot);
  if (!quiet && narrow()) $('panel').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' });
}

function flyTo(spot) {
  settleDoors();
  cam = spot;
  for (const b of $('views').querySelectorAll('[data-cam]')) b.setAttribute('aria-pressed', 'false');
  scene?.setView(spot);
}

// ---- inside a tower ----

/** Lift doors: they shut over the picture, it changes behind them, they open. `lead` is time for a camera move first.
 *  From the press to the doors opening on the new picture is `lead` + 0.26 s; they are fully open 0.4 s after that. */
let doorTimer = null;
let roomProblem = false; // the message that a room could not be drawn is on show
let doorChange = null;
/** Finish a door change that is still on its way, now, so it can never land on top of whatever is opened next. */
let doorSeq = 0; // a newer door movement makes an older one's last step a no-op
function settleDoors() {
  clearTimeout(doorTimer);
  doorSeq += 1;
  $('veil').classList.remove('shut');
  const change = doorChange;
  doorChange = null;
  change?.();
}
/** Drop a door change that has not happened yet, without doing it. */
function cancelDoors() {
  clearTimeout(doorTimer);
  doorSeq += 1;
  doorChange = null;
  $('veil').classList.remove('shut');
}
/** Going somewhere else: a way in that has not reached the room yet is dropped, anything else is finished at once. */
function leaveDoors() {
  if (doorChange && scene && !scene.inRoom) cancelDoors();
  else settleDoors();
}
/** `lead` ms for a camera move first; the doors then shut, stay shut for `hold` ms in all while the picture changes, and open.
 *  `sign` is the word over the doors, `dir` which way the lift is going, `bot` whose colour the seam takes. */
function doors(change, { lead = 0, hold = 340, sign = '', dir = 'up', bot = '' } = {}) {
  settleDoors();
  if (reducedMotion) return change();
  const veil = $('veil');
  veil.dataset.dir = dir;
  veil.dataset.bot = bot;
  $('veil-name').textContent = sign;
  doorChange = change;
  const seq = doorSeq;
  doorTimer = setTimeout(() => {
    veil.classList.add('shut');
    doorTimer = setTimeout(() => {
      doorChange = null;
      change();
      // two pictures, so the room is drawn before the doors part
      requestAnimationFrame(() => requestAnimationFrame(() => seq === doorSeq && veil.classList.remove('shut')));
    }, hold);
  }, lead);
}
/** Build the room ahead of time, when a tower is opened, so pressing Enter starts moving at once. */
function warmRoom() {
  if (room || !scene) return;
  import('./room.js').then((m) => { room ??= m.createRoom({ reducedMotion }); }).catch(() => {}); // enterTower reports a failure
}

async function enterTower(id, to = 'room', instant = false, quiet = false) {
  if (!isBot(id)) return;
  if (inside === id && !insideShown) return; // already on the way into this tower, the room still loading or the doors still closing
  if (!quiet) endGuide(false);
  settleDoors();
  view = id;
  cam = id;
  inside = id;
  document.body.removeAttribute('data-detail');
  tab = to;
  slip = null;
  cancelReplay();
  monthBack = null;
  // the room's controls and panel appear behind the shut doors, never while the camera is still outside
  const show = () => {
    if (inside !== id || insideShown) return;
    insideShown = true;
    buildViews();
    render();
    mark();
  };
  insideShown = false;
  if (!scene || instant || reducedMotion) show();
  if (!scene) return;
  if (!quiet && narrow()) $('scene').scrollIntoView({ behavior: 'auto', block: 'start' }); // at once: the picture is in place before the camera moves
  if (!room) {
    try {
      const { createRoom } = await import('./room.js');
      room ??= createRoom({ reducedMotion });
    } catch (err) {
      // the words in the side panel still work; say why the picture did not change
      console.error(err);
      if (inside !== id) return;
      roomProblem = true;
      show();
      updatePanel(states[index]); // the panel now carries the only way out
      $('problem').hidden = false;
      $('problem').textContent = 'The room inside the tower could not be drawn. Its figures are in the panel.';
      return;
    }
  }
  if (inside !== id) return; // left again while the room was loading
  scene.select(id);
  const change = () => {
    if (inside !== id) return;
    const b = states[index].bots.find((x) => x.id === id);
    room.setKind(kindOfBot(b), TRIM[id]);
    // for the layout, and only once the doors are shut: inside a tower the phone picture is shorter, and a screen read close up has no date card over it
    $('scene').dataset.look = tab;
    show();
    scene.enterRoom(room, id);
    room.setView(tab, true);
    paintRoom(false);
    if (!instant) room.arrive(); // a short settle as the doors part; the screens are readable about 1.2 s after the press
  };
  if (instant || reducedMotion) return change();
  // push up to the tower (0.66 s), doors start at 0.47 s and meet at 0.71 s, the room is behind them at 0.77 s, doors open by about 1.15 s
  scene.approach(id, 0.66);
  doors(change, { lead: 470, hold: 300, sign: `\u25B2 ${states[index].bots.find((x) => x.id === id)?.name ?? ''}`, dir: 'up', bot: id });
}

function exitTower(quiet = false) {
  if (!inside) return;
  if (!quiet) endGuide(false); // leaving by hand ends a tour that stopped in here
  // left again before the doors had shut: never show the room, just fly back
  const early = !!doorChange && !!scene && !scene.inRoom;
  if (early) cancelDoors();
  else settleDoors();
  if (!inside) return;
  const id = inside;
  inside = null;
  if (roomProblem) {
    roomProblem = false;
    $('problem').hidden = true;
  }
  slip = null;
  monthBack = null;
  cancelReplay();
  const back = (pull) => {
    delete $('scene').dataset.look;
    scene?.exitRoom();
    // the camera pulls back from the tower as the doors open; not on a phone, where the picture changes height here and the city is laid out again
    if (pull && !narrow()) scene.depart(id, 0.45);
    else scene?.setView(id, true);
  };
  // the city's controls and panel come back behind the shut doors, in step with the picture
  const finish = () => {
    if (inside) return; // already inside another tower
    insideShown = false;
    buildViews();
    if (quiet) return;
    render();
    mark();
    $('panel').querySelector('[data-focus="enter"]')?.focus({ preventScroll: true });
  };
  if (early) {
    scene.setView(id);
    finish();
  } else if (quiet || !scene) {
    back(false);
    finish();
  } else doors(() => { back(true); finish(); }, { hold: 250, sign: '\u25BC Paper City', dir: 'down', bot: id });
}

function setTab(t) {
  if (!inside) return;
  tab = t;
  if (scene?.inRoom) $('scene').dataset.look = t;
  room?.setView(t);
  scene?.redraw();
  for (const b of $('views').querySelectorAll('[data-tab]')) b.setAttribute('aria-pressed', String(b.dataset.tab === t));
  if (t === 'results') monthBack = null;
  mark();
  // the words change as the camera arrives, not before it has left: the picture and the panel stay in the same place
  clearTimeout(tabTimer);
  if (scene?.inRoom && room && !reducedMotion && !narrow()) tabTimer = setTimeout(() => inside && updatePanel(states[index]), 520);
  else updatePanel(states[index]);
}

/** Open or close a receipt (or an allocation record). The chart's range is left as it was. */
function setSlip(key, toChart = false) {
  const from = slip;
  slip = key;
  if (toChart && tab !== 'chart') setTab('chart');
  paintRoom(false);
  updatePanel(states[index]);
  const body = $('panel-body');
  (key ? body.querySelector('[data-focus="slip-close"]') : body.querySelector(`[data-focus="${from}"]`))?.focus({ preventScroll: !key });
  if (key) body.querySelector('.receipt')?.scrollIntoView({ block: 'nearest' });
}

const MILESTONE = 'First completed trade';
const LAMP = { sold: null, bought: 0xffc04a, held: 0xffd59a, waited: 0xffd59a, kept: 0xffd59a, resized: 0x52e5ff, missed: 0xff4d42, shut: 0x8f97c8, norecord: 0x8f97c8, notstarted: 0x8f97c8 };

/** Put the selected day on the room's screens, clock, desk prop and worker. `react` lets the worker move once for the day's outcome. */
function paintRoom(react = true) {
  if (!room || !inside || !scene) return;
  const s = states[index];
  const b = s.bots.find((x) => x.id === inside);
  const r = reading(data, s, inside, starts);
  const events = eventsFor(data, inside, s.date, 12);
  const sc = room.screens;
  const first = events.findIndex((e) => e.today);
  drawScanner(sc.scanner.canvas, r, events, s.date, replay && first >= 0 ? { index: Math.min(events.length - 1, first + replay.n - 1), n: replay.n, of: events.length - first } : null);
  chartMarks = drawChart(sc.chart.canvas, chartModel(data, states, index, inside, span, starts), slip);
  const g = gate(data, s.date);
  drawWall(sc.wall.canvas, wall(data, states, index, inside, starts), recap(data, states, index, inside, starts), s.date, runNote(s),
    { dip: r.kind === 'dip' ? { n: g.n, need: g.need } : null, lastCheck: r.lastCheck, milestone: MILESTONE });
  drawClock(sc.clock.canvas, r.time);
  for (const x of Object.values(sc)) x.refresh();
  const lamp = r.outcome === 'sold' ? (b.soldPct > 0 ? 0x6ee7b0 : b.soldPct < 0 ? 0xff7b6b : 0xffc04a) : LAMP[r.outcome] ?? 0xffd59a;
  const pose = r.what === 'missed' ? 'slump' : r.what === 'shut' ? 'rest' : r.what === 'norecord' || r.what === 'notstarted' ? 'off' : 'work';
  room.setPose(pose, lamp, { mic: r.what === 'missed' ? 0xff4d42 : 0x52e5ff });
  const today = r.target != null;
  room.setProp({
    ibs: r.kind === 'dip' && pose === 'work' ? r.ibs : null,
    held: r.kind === 'calendar' ? (b.state === 'sold' ? 5 : b.position ? Math.min(5, b.position.days + 1) : 0) : null,
    target: r.kind === 'sizing' ? r.target ?? b.lastTarget : null,
    tint: r.kind === 'sizing' && !today ? 0x8f97c8 : 0xffd59a, // a target carried over from an earlier day is shown cold
  });
  // a recorded decision: a look from the input to the outcome, or a hand down on the desk for a trade; a failed run: one drop of the head, then still
  if (react && pose === 'work') room.react(['sold', 'bought', 'resized'].includes(r.outcome) ? 'stamp' : 'glance');
  else if (react && pose === 'slump') room.react('drop');
  scene.redraw();
}

/** The desk button: go back over the day's own log lines. The feed records lines, not steps, so the review only stands on
 *  each line in the order written; the decision on the screens stays the recorded one throughout. */
function replayDecision() {
  if (!inside || replay) return;
  const s = states[index];
  const todays = eventsFor(data, inside, s.date, 12).filter((e) => e.today);
  if (!todays.length) {
    $('announce').textContent = 'Nothing to review: the log has no line for this day.';
    return;
  }
  room?.react('press');
  const say = (e, n) => { $('announce').textContent = `Line ${n} of ${todays.length}, ${e.clock} New York time: ${e.text}`; };
  const finish = () => {
    replay = null;
    paintRoom(true);
    updatePanel(states[index]);
    $('announce').textContent = `${count(todays.length, 'log line')} for ${dayName(s.date)}. ${reading(data, s, inside, starts).headline}`;
  };
  // one line: its time and words are shown at once, with nothing stepped through
  replay = { n: 1, timer: null };
  const step = () => {
    if (!replay) return;
    if (replay.n >= todays.length) return finish();
    replay.n += 1;
    say(todays[replay.n - 1], replay.n);
    paintRoom(false);
    replay.timer = setTimeout(step, 1300);
  };
  say(todays[0], 1);
  paintRoom(false);
  updatePanel(states[index]);
  replay.timer = setTimeout(step, todays.length === 1 || reducedMotion ? 2600 : 1500);
}

function cancelReplay() {
  if (replay) clearTimeout(replay.timer);
  replay = null;
}

/** A tap on something in the room. */
function onRoomPick(id, uv) {
  if (id === 'button') replayDecision();
  else if (id === 'scanner') setTab('scanner');
  else if (id === 'wall') setTab('results');
  else if (id === 'window' || id === 'clock') setTab('room');
  else if (id === 'chart') {
    if (tab !== 'chart' || !uv) return setTab('chart');
    const x = uv.x * 1024, y = uv.y * 640;
    const hit = chartMarks.map((m) => ({ ...m, d: Math.hypot(m.x - x, m.y - y) })).filter((m) => m.d < 34).sort((a, b) => a.d - b.d)[0];
    setSlip(hit ? hit.key : null);
  }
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
  header(s);
  // one caption for the day; a closed market is said here and nowhere else in the picture
  $('when-day').textContent = `${dayName(s.date)} \u00B7 ${s.shut ? 'Market closed' : s.latest ? 'Newest day' : 'Earlier day, replayed'}`;
  $('when-note').textContent = s.latest ? `File written ${clock12(data.generated_et)} New York time, ${short(String(data.generated_et).slice(0, 10))}` : '';
  $('when-note').hidden = !s.latest;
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
  paintRoom(true);
}

// ---- floating labels ----
// Every place in the city has one. A tower shows its short name and a small state mark; the lighthouse, the scales and the
// crane show a dot. A card never changes size under the pointer: hover, keyboard focus or a tap opens a note that hangs
// from the card and takes no room. Only the selected tower and a tower with a fault keep their note open, and that is
// decided by the day shown, not by the pointer. A label that would cover another shrinks before it moves.

const GLYPH = { notstarted: '\u25CB', holding: '\u25CF', watching: '\u25D0', win: '\u25B2', loss: '\u25BC', flat: '\u25A0', resting: '\u25CB', missed: '!', shut: '\u25CB', norecord: '?' };
let labelVersion = 0;
const bump = () => { labelVersion += 1; scene?.redraw(); };
/** Open the note on one label (from the 3D picture or the list of places), or close it with null. */
function peek(id) {
  if (reveal === id) return;
  reveal = id;
  for (const [key, node] of Object.entries(labels)) node.classList.toggle('peek', key === id);
}

function buildLabels() {
  const make = (id, go_) => {
    const node = el('button', { class: 'label', 'data-id': id, 'data-level': 'short', type: 'button', onclick: go_ });
    $('labels').append(node);
    labels[id] = node;
  };
  for (const b of data.bots) make(b.id, () => open(b.id));
  make('yearly', () => showYear());
  make('house', () => open('house'));
  for (const spot of Object.keys(SPOTS)) make(spot, () => visit(spot));
  make(LOT_ID, () => open(LOT_ID));
}

const begun = (b, s) => !!starts[b.id] && starts[b.id] <= s.date;
const stateKey = (b, s = states[index]) => (!begun(b, s) ? 'notstarted' : b.note == null && b.state !== 'shut' ? 'norecord' : b.state === 'sold' ? tone(b.soldPct) : b.state);
/** A bot's state in a few words, the same on its label, in the list of places and on the wire. */
const words = (b, s) => (s.shut ? 'Market closed' : !begun(b, s) ? 'Not started yet'
  : b.note == null ? 'No record' : b.state === 'missed' ? 'Check failed'
  : b.state === 'resting' ? 'Waiting' : b.state === 'watching' ? 'Watching'
  : b.id === 'month-tlt' && b.state === 'holding' ? (b.position?.days === 0 ? 'Bought today' : 'Holding bonds')
  : b.sizer && b.target != null ? (/size changed/i.test(b.note) ? 'Adjusted' : 'Held') + ' · ' + b.target + '% of SPY portion'
  : stateWords(b));
const fill = (node, glyph, name, state, extra, key = '') => {
  node.dataset.state = key;
  node.setAttribute('aria-label', `${name}: ${state}${extra ? `, ${extra}` : ''}`);
  node.replaceChildren(el('i', { class: 'mark', 'aria-hidden': 'true' }, glyph), el('strong', {}, name),
    el('span', { class: 'more' }, el('b', {}, name), el('span', { class: 'state' }, state), ...(extra ? [el('span', { class: 'sum' }, extra)] : [])));
};

function updateLabels(s) {
  const closed = yearly.status === 'closed';
  if (closed) {
    labels.yearly.replaceChildren(el('strong', {}, 'Closed'));
    labels.yearly.setAttribute('aria-label', 'Closed');
  } else fill(labels.yearly, '✦', 'Yearly Leader', yearSummary(yearly), null);
  labels.yearly.disabled = yearly.status !== 'running';
  for (const b of s.bots) {
    const key = s.shut ? 'shut' : stateKey(b, s);
    fill(labels[b.id], GLYPH[key] ?? '?', b.name, words(b, s), null, key);
    labels[b.id].toggleAttribute('data-open', view === b.id); // a label opens a board; it is not a toggle, so it carries no pressed state
  }
  const late = missedRefreshes();
  fill(labels.keeper, late ? '!' : '\u270E\uFE0E', 'Record keeper', late ? 'file not rewritten' : `file written ${short(String(data.generated_et).slice(0, 10))}`, null, late ? 'missed' : '');
  const n = dipTrades(data, s.date).length;
  fill(labels.judge, '\u2696\uFE0E', 'Judge', `${n} of ${data.gate.needed} completed trades`, null);
  fill(labels[LOT_ID], '\u2302', 'Plot reserved', 'nothing built here', null);
  const trades = s.bots.reduce((x, b) => x + b.trades, 0);
  fill(labels.house, '\u25C6', 'Counting House', trades ? `${pct(s.sum)}, all sales added up` : 'No completed trades', null);
  labels.house.toggleAttribute('data-open', view === 'house');
  labels[LOT_ID].toggleAttribute('data-open', view === LOT_ID);
  bump();
}

/** How much of a label to show, and how early it gets its place: 0 first. */
function wanted(id, s) {
  const b = s.bots.find((x) => x.id === id);
  if (b) {
    if (view === id) return ['full', 0];
    const k = stateKey(b, s);
    const fault = !s.shut && (k === 'missed' || k === 'norecord');
    return fault ? ['full', 1] : ['short', 2];
  }
  if (id === 'yearly') return ['short', 0];
  if (id === 'house') return view === 'house' ? ['full', 0] : ['short', 2];
  if (id === 'keeper') return cam === 'keeper' ? ['full', 0] : missedRefreshes() ? ['full', 1] : ['dot', 3];
  if (id === 'judge') return cam === 'judge' ? ['full', 0] : ['dot', 3];
  return view === LOT_ID ? ['full', 0] : ['dot', 3];
}

const LEVELS = ['dot', 'short', 'full'];
const sizes = new Map();
const shown = {}; // per label: the level on screen, and for how many pictures a fuller one has fitted
function sizeOf(id, level, w) {
  const key = `${id}|${level}|${labelVersion}|${w < 700}`;
  let size = sizes.get(key);
  if (!size) {
    if (sizes.size > 400) sizes.clear();
    const node = labels[id];
    const was = node.dataset.level;
    node.dataset.level = level;
    // an open note hangs under the card: it is counted for room, and the card stays centred above it
    const more = level === 'full' ? node.querySelector('.more') : null;
    const width = Math.max(node.offsetWidth, more?.offsetWidth ?? 0);
    size = { width, height: node.offsetHeight + (more ? more.offsetHeight + 3 : 0), pad: (width - node.offsetWidth) / 2 };
    node.dataset.level = was;
    sizes.set(key, size);
  }
  return size;
}

/** Put each label on its own building. Space is kept for the camera bar, the date caption and the tour's caption. */
function placeLabels({ w, h }) {
  if (inside || scene.inRoom) {
    for (const node of Object.values(labels)) node.style.visibility = 'hidden';
    return;
  }
  const s = states[index];
  const hits = (a, o) => a.x < o.x + o.width + 4 && a.x + a.width + 4 > o.x && a.y < o.y + o.height + 4 && a.y + a.height + 4 > o.y;
  const placed = [$('year-sign'), $('scene').querySelector('.when'), $('views'), $('guide')].filter((n) => !n.hidden).map((n) => ({ x: n.offsetLeft, y: n.offsetTop, width: n.offsetWidth, height: n.offsetHeight }));
  const items = Object.keys(labels).map((id) => {
    const p = scene.project(id);
    // off camera: no label, and nothing clamped back into the picture to float over another building
    if (p.hidden || p.x < 0 || p.x > w || p.y < 0 || p.y > h) {
      labels[id].style.visibility = 'hidden';
      shown[id] = null;
      return null;
    }
    const [level, rank] = wanted(id, s);
    return { id, p, level, rank };
  }).filter(Boolean).sort((a, b) => a.rank - b.rank || a.p.y - b.p.y);
  const spire = items.find((item) => item.id === 'yearly')?.p.bounds;
  if (spire) placed.push(spire);
  for (const it of items) {
    const node = labels[it.id];
    /** Where this label sits at one size: on its anchor, or slid a little up or down its own building. Null if nothing is free. */
    const fit = (level) => {
      const { width, height, pad } = sizeOf(it.id, level, w);
      let x = Math.max(4, Math.min(w - width - 4, it.p.x - width / 2));
      const y0 = Math.max(4, Math.min(h - height - 4, it.p.below ? it.p.y : it.p.y - height - 8));
      const at = (y) => ({ x, y, width, height, pad });
      const free = (c) => c.y >= 4 && c.y + c.height <= h - 4 && !placed.some((o) => hits(c, o));
      if (free(at(y0))) return at(y0);
      if (spire && it.id !== 'yearly' && hits(at(y0), spire)) {
        const edge = it.p.x < spire.x + spire.width / 2 ? spire.x - width - 5 : spire.x + spire.width + 5;
        if (edge >= 4 && edge + width <= w - 4 && Math.abs(edge - x) < width / 2) x = edge;
        if (free(at(y0))) return at(y0);
      }
      if (level === 'dot') return [y0 - 30, y0 + 30].map(at).find(free) ?? null;
      const slides = placed.filter((o) => hits(at(y0), o)).flatMap((o) => [o.y - height - 5, o.y + o.height + 5]).filter((y) => Math.abs(y - y0) <= 56);
      const y = slides.find((c) => free(at(c)));
      return y == null ? null : at(y);
    };
    const tries = LEVELS.slice(0, LEVELS.indexOf(it.level) + 1).reverse();
    let level = tries.find((l) => fit(l)) ?? null;
    // a label grows back only after the fuller size has fitted for a while, so it does not flicker as the camera sways
    const mem = (shown[it.id] ??= { level, ok: 0 });
    if (level && mem.level && LEVELS.indexOf(level) > LEVELS.indexOf(mem.level) && it.rank > 0) {
      mem.ok += 1;
      if (mem.ok < 30 && fit(mem.level)) level = mem.level;
      else mem.ok = 0;
    } else mem.ok = 0;
    const spot = level && fit(level);
    if (!spot) {
      node.style.visibility = 'hidden'; // no room even for the dot: it is still in the list of places in the side panel
      mem.level = null;
      continue;
    }
    mem.level = level;
    if (node.dataset.level !== level) node.dataset.level = level;
    placed.push(spot);
    node.style.transform = `translate(${Math.round(spot.x + spot.pad)}px, ${Math.round(spot.y)}px)`;
    node.classList.toggle('up', level !== 'full' && spot.y > h - 120); // near the bottom edge the note opens upward
    node.style.visibility = 'visible';
  }
}

// ---- side panel: a header that stays put, and a body that scrolls ----

let panelKey = '', section = 'Overview';
function switchSection(name) {
  section = name;
  updatePanel(states[index]);
  $('panel-head').querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
}

function updatePanel(s) {
  const body = $('panel-body');
  const hadFocus = $('panel').contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  const bot = s.bots.find((b) => b.id === view);
  const detail = bot && !inside && !guide;
  document.body.toggleAttribute('data-detail', !!detail);
  $('panel').dataset.strategy = bot?.id ?? '';
  const title = bot ? bot.name : { house: 'Pay book', ops: 'Operations board', gate: 'Judging board', crew: 'Crew board', [LOT_ID]: 'Reserved plot' }[view] ?? 'City dashboard';
  $('panel-head').replaceChildren(...[
    el('div', { class: 'row' },
      // inside a room the one way out is the Exit beside the room's views; the panel keeps its own only when the room cannot be drawn
      view === 'home' || (inside && insideShown && scene && !roomProblem) ? null : el('button', { type: 'button', class: 'back', 'data-focus': 'back', onclick: () => (inside && insideShown ? exitTower() : open('home')) }, inside && insideShown ? 'Exit tower' : 'Overview'),
      detail ? el('button', { type: 'button', class: 'to-city', 'data-focus': 'city', onclick: () => {
        open('home', true);
        mark();
        setCam('skyline');
        window.scrollTo(0, 0);
        $('views').querySelector('[data-cam="skyline"]')?.focus({ preventScroll: true });
      } }, 'View city ↗') : null,
      el('h2', { tabindex: '-1' }, detail ? towerIcon(bot.id) : null, title)),
    el('p', { class: 'asof' }, el('strong', {}, dayName(s.date)), s.latest ? ' \u00B7 newest day in the file' : ' \u00B7 replay of an earlier day',
      s.latest ? null : el('button', { type: 'button', class: 'link', 'data-focus': 'newest', onclick: () => go(states.length - 1, true) }, 'Newest')),
    view === 'home' ? el('div', { class: 'city-tabs', role: 'group', 'aria-label': 'Dashboard sections' },
      ...['Overview', 'Performance', 'Activity'].map(name => el('button', {
        type: 'button', 'aria-pressed': String(section === name), onclick: () => switchSection(name),
        'data-focus': 'section-' + name,
      }, name))) : null,
    view === 'home' || bot ? null : sampleMode ? el('p', { class: 'nextrun' }, el('span', {}, 'Sample data'), ' no schedule is shown')
      : el('p', { class: 'nextrun' }, el('span', {}, s.latest ? 'Next run' : 'Next run, outside this replay'), ` ${nextRunText()}`),
  ].filter(Boolean));
  const content = inside && insideShown
    ? towerPanel({ data, states, starts, index, botId: inside, tab, slip, span, has3d: !!scene, nextRun: runNote(s), replaying: !!replay, dip: bot && kindOfBot(bot) === 'dip' ? gate(data, s.date) : null, milestone: MILESTONE,
      on: { tab: setTab, replay: replayDecision, slip: setSlip, span: (n) => { span = n; paintRoom(false); updatePanel(states[index]); }, go: (i) => go(i, true), best: openDay } })
    : bot ? botPanel(bot, s) : view === 'house' ? payBook(s) : view === 'ops' ? opsBoard(s) : view === 'gate' ? judgingBoard(s) : view === 'crew' ? crewBoard() : view === LOT_ID ? lotPanel() : overview(s);
  const monthLink = inside && insideShown && monthBack && tab !== 'results'
    ? el('button', { type: 'button', class: 'link', 'data-focus': 'month-back', onclick: backToMonth }, `\u2190 Back to ${dayName(states[monthBack.index].date, { month: 'long' })} on the results wall`) : null;
  // a section the reader opened stays open when the same board is drawn again
  const wasOpen = new Set(`${view}|${inside ? tab : view === 'home' ? section : ''}` === panelKey ? [...body.querySelectorAll('details[open] > summary')].map((x) => x.textContent) : []);
  body.replaceChildren(...[review || (view === 'home' && section === 'Activity') ? noticeBox(s) : null, monthLink, ...content].filter(Boolean));
  for (const d of body.querySelectorAll('details')) if (wasOpen.has(d.querySelector('summary')?.textContent)) d.open = true;
  // the month's bars scroll sideways when there are many days: the day shown is brought into view
  const cur = body.querySelector('.bars [aria-current]');
  if (cur) cur.parentElement.scrollLeft += cur.getBoundingClientRect().left - cur.parentElement.getBoundingClientRect().left - (cur.parentElement.clientWidth - cur.offsetWidth) / 2;
  // a different board starts at its top; the same board, redrawn, stays where it was read to
  const key = `${view}|${inside ? tab : view === 'home' ? section : ''}`;
  if (key !== panelKey) {
    panelKey = key;
    body.scrollTop = 0;
    $('panel').scrollTop = 0;
  }
  if (hadFocus) $('panel').querySelector(`[data-focus="${hadFocus}"]`)?.focus({ preventScroll: true });
}

/** One compact notice for the bot that failed most in the last ten tracked days: a calm way to the day it last failed, and back. */
function noticeBox(s) {
  const n = failureNotice(states);
  if (!n) return null;
  if (!review && view !== 'home' && view !== n.bot) return null;
  const there = index === n.index && view === n.bot;
  const start = () => {
    review = { from: index, view, cam: VIEWS.some(([v]) => v === cam) ? cam : 'skyline' };
    endGuide(false);
    stop();
    index = n.index;
    open(n.bot);
  };
  const back = () => {
    const to = review;
    review = null;
    stop();
    index = to.from;
    open(to.view);
    if (PANELS.includes(to.view)) setCam(to.cam);
  };
  return el('div', { class: 'notice failed' },
    el('p', {}, el('strong', {}, n.name), ` \u00B7 ${count(n.count, 'failed run')} in the last ${n.days} tracked days`, n.others ? `, and ${count(n.others, 'other bot')} with failures` : ''),
    el('div', {},
      s.latest ? null : el('span', { class: 'small' }, `Counted in the newest file, up to ${short(states.at(-1).date)}, not as of the day shown.`),
      there ? el('span', { class: 'small' }, `Showing ${short(n.date)}, its latest failed run.`) : el('button', { type: 'button', class: 'link', 'data-focus': 'review', onclick: start }, `Review ${short(n.date)} \u2192`),
      review ? el('button', { type: 'button', class: 'link', 'data-focus': 'review-back', onclick: back }, `Back to ${short(states[review.from].date)}`) : null,
      review && !s.latest ? el('button', { type: 'button', class: 'link', 'data-focus': 'review-newest', onclick: () => { review = null; go(states.length - 1, true); } }, 'Newest') : null));
}

function daySummary(s) {
  if (s.shut) return el('p', { class: 'city-status' }, 'Market closed');
  const keys = s.bots.map(b => stateKey(b, s));
  const total = k => keys.filter(x => x === k).length;
  const failed = total('missed'), missing = total('norecord'), idle = total('notstarted');
  const good = keys.length - failed - missing - idle;
  const parts = [good && good + ' checked in', failed && failed + ' failed',
    missing && missing + ' without a record', idle && idle + ' not started'].filter(Boolean);
  const dns = s.bots.filter(b => stateKey(b, s) === 'missed' && /nodename nor servname|name resolution|getaddrinfo/i.test(b.note));
  return el('div', { class: 'city-status', 'data-fault': failed + missing > 0 },
    el('strong', {}, parts.join(' · ')),
    dns.length ? el('p', {}, 'Market data connection failed for ' + (dns.length === 1 ? 'one strategy' : dns.length + ' strategies') + '.') : null);
}

function overview(s) {
  const action = (id, label, fn = () => open(id)) => el('button', { type: 'button', 'data-focus': id, onclick: fn }, label);
  const progress = dipTrades(data, s.date).length;
  const goal = data.gate.needed;
  const score = el('button', { type: 'button', class: 'city-score', 'data-focus': 'judge', onclick: () => visit('judge') },
    el('span', {}, 'Dip buyers · completed trades', el('b', {}, progress + ' / ' + goal)),
    el('progress', { max: goal, value: Math.min(progress, goal), 'aria-label': 'Dip buyer trade count' }),
    el('small', {}, 'View all requirements →'));
  if (section === 'Performance') return [
    score, el('h3', {}, 'Closed trades'), ...payBook(s), action('house', 'Visit Counting House'),
  ];
  if (section === 'Activity') return [
    el('h3', {}, 'Selected day'),
    ...s.bots.map(b => el('details', { class: 'city-log' }, el('summary', {}, b.name + ' · ' + words(b, s)),
      el('p', {}, b.note || 'No log entry on this date.'), action(b.id, 'Open strategy'))),
    el('div', { class: 'boards' }, action('ops', 'Operations'), action('crew', 'Crew'),
      action('keeper', 'Record keeper', () => visit('keeper')), action(LOT_ID, 'Reserved plot')),
    ...whatsNext(),
    el('details', {}, el('summary', {}, 'Keys'),
      el('p', { class: 'small' }, `Left and right arrows change the day. Space plays. 1 to ${VIEWS.length} move the camera, or pick where to look inside a tower. T starts or ends the tour. Esc steps back out.`)),
  ];

  const row = (id, name, code, status, act, fault = false) =>
    el('button', { class: 'city-row', type: 'button', 'data-focus': id, 'data-fault': fault,
      'data-strategy': id,
      onclick: act, disabled: !act, onfocus: () => peek(id), onblur: () => reveal === id && peek(null) },
    towerIcon(id), el('span', {}, el('strong', {}, name), el('small', {}, code)),
    el('span', { class: 'city-decision' }, status), act ? el('i', { 'aria-hidden': 'true' }, '›') : null);
  return [
    daySummary(s),
    missedRefreshes() ? action('ops', 'Data may be stale · Check operations →') : null,
    el('div', { class: 'city-list' },
      ...s.bots.map(b => row(b.id, b.name, strategies[b.id].code, words(b, s), () => open(b.id),
        !s.shut && ['missed', 'norecord'].includes(stateKey(b, s)))),
      yearly.status === 'closed' ? null : row('yearly', 'Yearly Leader', yearly.status === 'running' ? 'As of ' + short(yearly.as_of) + ', ' + yearly.as_of.slice(0,4) : 'Annual',
        yearly.status === 'not_started' ? 'Awaiting first purchase' : yearSummary(yearly), yearly.status === 'running' ? () => showYear() : null)),
    score,
    sampleMode ? null : el('p', { class: 'small' }, 'Next scheduled check · ' + nextRunText()),
  ];
}

function lotPanel() {
  return [
    el('p', {}, 'A plot kept for a future QQQ same-day bot. It is not built, nothing runs here and there is nothing to report.'),
    el('p', { class: 'small' }, 'The crane marks the plot in the city. Its label opens on hover, focus or tap.'),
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
/** The schedule as a note for the room: none for sample data, and marked as outside the replay on an earlier day. */
const runNote = (s) => (sampleMode ? '' : s.latest ? `Next daily run: ${nextRunText()}` : `Next daily run (today\u2019s schedule, outside this replay): ${nextRunText()}`);
/** Open a day from a bar or a receipt: its receipt if this bot finished a trade that day, otherwise its scanner. */
function openDay(i, fromMonth = false) {
  if (fromMonth) monthBack = { index };
  const date = states[i].date;
  go(i, true);
  const t = data.trades.findIndex((x) => x.bot === inside && x.exit_day === date);
  if (t >= 0 && fromMonth) setSlip(`t${t}`, true);
  else {
    slip = null;
    setTab('scanner');
  }
  clearTimeout(tabTimer);
  updatePanel(states[index]); // at once, so the way back exists to take the focus
  $('panel-body').querySelector('[data-focus="month-back"]')?.focus({ preventScroll: true });
}
function backToMonth() {
  if (!monthBack) return;
  const m = monthBack;
  monthBack = null;
  slip = null;
  go(m.index, true);
  setTab('results');
  clearTimeout(tabTimer);
  updatePanel(states[index]);
  $('panel-body').querySelector('[data-focus="best"]')?.focus({ preventScroll: true });
}
const nextRunText = () => `${fmt(nextRun())}, 3:45 pm New York time, if the market is open`;

function whatsNext() {
  const ny = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
  // the last five weekdays of this month; a holiday in that stretch moves the start a day earlier
  const last = new Date(ny.getFullYear(), ny.getMonth() + 1, 0);
  const days = [];
  for (const d = new Date(last); days.length < 5; d.setDate(d.getDate() - 1)) if (weekday(d)) days.unshift(new Date(d));
  const today = new Date(ny.getFullYear(), ny.getMonth(), ny.getDate());
  const month = today > days[4]
    ? 'The window for this month has passed.'
    : today >= days[0]
      ? `Open now, through about ${fmt(days[4])}.`
      : `Opens about ${fmt(days[0])}.`;
  return [
    el('h3', {}, 'What happens next'),
    el('dl', { class: 'next' },
      el('dt', {}, 'Next daily run'), el('dd', {}, sampleMode ? 'not shown for sample data' : nextRunText()),
      el('dt', {}, 'Month-end window'), el('dd', {}, month)),
    el('p', { class: 'small' }, 'Worked out from the date today, not from the day being replayed. A market holiday can move either by a day.'),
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
    if (failed >= 3) out.push({ bot: b.id, past: true, text: `${b.name}: failed on ${failed} of the last ${count(recent.length, 'weekday')}.` });
    // a gap on an earlier day stays on the list until it scrolls out of the last ten weekdays
    const gaps = gapsBefore(data, recent, b.id, now.date);
    if (gaps) out.push({ bot: b.id, text: `${b.name}: no line in the log on ${count(gaps, 'earlier weekday')} of the last ${recent.length}.` });
  }
  const late = missedRefreshes();
  if (late) out.push({ bot: null, text: `The data file was not rewritten after ${count(late, 'weekday run')}. The daily run may have stopped; nothing newer than ${String(data.generated_et).slice(0, 16)} is shown.` });
  return out;
}

function crewBoard() {
  const now = states.at(-1);
  const g = gate(data, now.date);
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
    ...(sizer ? [['Sizer', 'Sets the percentage of its own allocation invested in SPY from how rough the market has been.', worst([sizer]),
      `${stateWords(sizer)}. ${list.filter((a) => a.bot === 'vol-spy').map((a) => a.text.replace('Risk Manager: f', 'F')).join(' ')} Last line written ${lastLine(['vol-spy']) ?? 'never'}.${unknown}`]] : []),
    ['Record keeper', 'Turns the daily logs into the file this city reads, after each daily run. Keeps the lighthouse: its lamp turns red when the file is not rewritten.', late ? 'bad' : 'ok',
      `File written ${String(data.generated_et).slice(0, 16)} New York time.${unknown}`, 'keeper'],
    ['Judge', 'Counts completed dip-buyer trades toward the number needed before judging. Keeps the lamp jetty: its lamps light up as completed trades approach the number needed.', 'idle',
      g.n >= g.need ? `${g.n} of ${g.need} completed trades. Open the judging board.` : `Collecting evidence: ${g.n} of ${g.need} completed trades.`, 'judge'],
    ['Risk officer', 'Stops new buys after a 2% loss in a day once paper orders are switched on.', 'idle',
      'Standing by. This city reads the dry-run log, which sends no orders, so there is nothing to guard yet.'],
    ['Dispatcher', 'Reads the log for failed runs and gaps, and sends a drone to circle any tower whose run failed on the day shown. The mast on each quay shows that bot\'s last ten weekdays: green ran, red failed, an empty frame no record or logged as shut.', list.length ? 'bad' : 'ok',
      list.length ? `${count(list.length, 'thing')} to look at.` : 'Nothing needs a look.'],
  ];
  const word = { ok: 'Working', bad: 'Needs a look', idle: 'Standing by' };
  return [
    el('p', { class: 'small' }, `The automatic jobs behind the city, as of the newest file (${dayName(now.date)}), whatever day is being replayed. These are fixed programs on a timer, not chat assistants; none of them places an order.`),
    el('ul', { class: 'crew' }, ...crew.map(([name, job, status, line, spot]) =>
      el('li', { 'data-status': status },
        el('div', {}, el('strong', {}, name), el('em', {}, word[status])),
        el('p', { class: 'small' }, job),
        el('p', {}, line),
        spot && scene ? el('button', { type: 'button', class: 'link', 'data-focus': `spot-${spot}`, onclick: () => { endGuide(false); flyTo(spot); bump(); if (narrow()) $('scene').scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' }); } }, 'Show in the city') : null))),
  ];
}

// ---- judging board: the six lines the dip buyers must pass before real money is discussed ----

function judgingBoard(s) {
  const g = gate(data, s.date);
  const early = g.n < g.need;
  const word = { pass: early ? 'meets the mark so far' : 'meets the mark', fail: early ? 'misses the mark so far' : 'misses the mark', none: 'no reading', collecting: 'collecting', conflict: 'in dispute, no verdict', unmeasured: 'not measured, unverified' };
  return [
    el('div', { class: `verdict ${g.verdict.kind}` }, el('strong', {}, g.verdict.text), el('p', {}, g.verdict.more)),
    el('p', { class: 'small' }, `The dip buyers (watching QQQ and SPY, buying QQQM and SPYM), up to ${dayName(s.date)}. Every line has to meet its mark, and not before ${g.need} completed trades.`),
    el('ul', { class: 'metrics' }, ...g.rows.map((r) =>
      el('li', { 'data-status': r.status },
        el('div', {}, el('strong', {}, r.name), el('b', {}, r.now)),
        el('p', {}, el('span', {}, `Needs ${r.needs}`), el('em', {}, word[r.status])),
        r.note && el('p', { class: 'small' }, r.note)))),
    el('details', {}, el('summary', {}, 'How these are worked out'),
      el('p', { class: 'small' }, 'Results are in percent a trade, with no costs taken off. The share that won and the average are cut, never rounded up, so a figure just under a line cannot read as on it.'),
      el('p', { class: 'small' }, 'The worst fall compounds the completed trades and takes the deepest drop from a high. A dip while shares are still held is not in it.'),
      el('p', { class: 'small' }, 'The rule for the worst fall is under 15%. The bot\u2019s own check (desk/ibs.py) accepts a fall of 15.00% or less, so the two disagree at exactly 15%. This board flags that case and gives no verdict on it.'),
      el('p', { class: 'small' }, 'The bot\u2019s own check also wants no missed runs; those are on the operations board.')),
  ];
}

// ---- operations board: did each bot run, and what did it read ----

function opsBoard(s) {
  const recent = lastWeekdays(states, s.index);
  const hours = fileAgeHours();
  const late = missedRefreshes();
  const age = !Number.isFinite(hours) || hours < 0 ? '' : hours < 48 ? `, about ${count(hours, 'hour')} ago` : `, about ${count(Math.round(hours / 24), 'day')} ago`;
  const mk = { missed: ['bad', 'failed'], norecord: ['gap', 'no record'], shut: ['gap', 'logged the market as shut'] };
  return [
    el('p', { class: late ? 'stale' : 'small' }, `File written ${String(data.generated_et).slice(0, 16)} New York time${age}.${late ? ` It was not rewritten after ${count(late, 'weekday run')}; the daily run may have stopped.` : ''}`),
    el('h3', {}, 'Did each bot run'),
    el('p', { class: 'small' }, `The last ${count(recent.length, 'weekday')} up to ${dayName(s.date)}, oldest first. A day with no line in the log counts as no record.`),
    el('ul', { class: 'runs' }, ...s.bots.map((b) => {
      const run = runOf(recent, b.id);
      const n = (k) => run.filter((x) => x === k).length;
      return el('li', {},
        el('strong', {}, b.name),
        el('span', { class: 'dots', 'aria-hidden': 'true' }, ...run.map((x) => el('i', { class: mk[x]?.[0] ?? 'ok', title: mk[x]?.[1] ?? 'ran' }))),
        el('span', { class: n('missed') ? 'loss' : 'small' }, `${n('missed')} failed, ${n('norecord')} no record`));
    })),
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
  if (b.target !== null && b.target !== undefined) return el('span', {}, `Target ${b.target}% of its SPY allocation.`);
  return el('span', {}, b.note ? plain(b.note) : 'No reading this day.');
}

// ---- the wire: one line per bot, running under the city, only when the bots have different things to say ----

function updateWire(s) {
  const say = (b) => words(b, s);
  const distinct = new Set(s.bots.map(say));
  $('wire').hidden = s.shut || distinct.size < 2;
  if ($('wire').hidden) return $('wire-track').replaceChildren();
  // each half holds the line three times over, so a wide screen never shows a gap
  const line = () => [0, 1, 2].flatMap(() => s.bots).flatMap((b) => [
    el('span', { class: `item ${b.state === 'missed' ? 'bad' : ''}` }, el('strong', {}, b.name), ` ${say(b)}`),
  ]);
  const copy = el('div', { class: 'run', 'aria-hidden': 'true' }, ...line());
  // the same words are on the labels and in the panel, so the moving copy is kept from screen readers
  $('wire-track').replaceChildren(el('div', { class: 'run' }, ...line()), copy);
}

function payBook(s) {
  const trades = s.bots.reduce((n, b) => n + b.trades, 0);
  const wins = s.bots.reduce((n, b) => n + b.wins, 0);
  const sum = (b) => (b.sizer ? 'no sales by design' : b.trades ? pct(b.sum) : 'none yet');
  return [
    el('p', { class: 'small' }, `Counting House, up to ${dayName(s.date)}`),
    trades ? null : el('p', { class: 'verdict collecting' }, el('strong', {}, 'No completed trades'), ' Nothing has been sold up to this day, so there is nothing to add up.'),
    el('ul', { class: 'book' },
      ...s.bots.map((b) => el('li', {}, el('strong', {}, b.name), el('span', {}, b.sizer ? '' : `${count(b.trades, 'trade')}, ${b.wins} won`), el('b', { class: b.trades && !b.sizer ? tone(b.sum) : 'none' }, sum(b)))),
      el('li', { class: 'total' }, el('strong', {}, 'All bots'), el('span', {}, `${count(trades, 'trade')}, ${wins} won`), el('b', { class: trades ? tone(s.sum) : 'none' }, trades ? pct(s.sum) : 'none yet'))),
    el('p', { class: 'small' }, 'The figure on the right adds up what each completed trade made or lost, in percent. 0.00% means trades that came out even; "none yet" means no trade. It is not how much the pretend $10,000 grew.'),
  ];
}

/** The quick summary outside a tower. The room inside has the decision, every receipt and the results wall. */
function botPanel(b, s) {
  const r = reading(data, s, b.id, starts);
  const info = strategies[b.id];
  const decision = r.outcome === 'kept' ? 'Allocation unchanged'
    : r.outcome === 'resized' ? 'Allocation updated' : words(b, s);
  const out = [
    el('p', { class: 'city-purpose' }, info.purpose),
    el('div', { class: 'city-deck' },
      el('div', { class: 'city-heading', 'data-fault': ['missed', 'norecord'].includes(r.what) }, el('strong', {}, decision), el('small', {}, info.code)),
      r.what === 'missed' ? el('p', {}, 'No decision recorded. See run details below.') : null,
      el('div', { class: 'city-gauge-wrap' }, gauge(s, b, r))),
    el('button', { type: 'button', class: 'primary enter', 'data-focus': 'enter', onclick: () => enterTower(b.id) }, 'Enter tower'),
    el('details', {}, el('summary', {}, 'How this works'), el('p', {}, info.rule)),
  ];
  if (b.position) {
    const p = b.position;
    out.splice(2, 0, el('p', { class: 'small' },
      `Recorded position · ${p.qty} shares of ${b.symbol}, bought ${p.entry_day ? dayName(p.entry_day) : 'on an earlier day'} at ${money(p.entry_px)}. No result until it sells.`));
  }
  const run = runOf(lastWeekdays(states, s.index), b.id);
  const n = (...keys) => run.filter((x) => keys.includes(x)).length;
  const none = n('norecord'), shut = n('shut');
  const history = el('details', { class: 'city-log' }, el('summary', {}, 'Run details'),
    el('p', {}, r.clock ? 'Logged at ' + r.clock + ' New York time' : 'No time recorded'), el('p', {}, b.note || 'No log entry on this date.'));
  if (run.length) history.append(el('h3', {}, 'Last ' + count(run.length, 'tracked weekday')),
    el('span', { class: 'dots big', 'aria-hidden': 'true' },
      ...run.map(x => el('i', { class: x === 'missed' ? 'bad' : x === 'norecord' || x === 'shut' ? 'gap' : '' }))),
    el('p', { class: 'small' }, [run.length - none - shut - n('missed') + ' successful', n('missed') + ' failed', none + ' missing', shut + ' closed'].join(' · ')));
  out.push(history);
  if (b.lastTrade) out.push(el('details', {}, el('summary', {}, 'Last completed trade'), receipt(b.lastTrade, b, { heading: 'Last receipt' })));
  if (!sampleMode) out.push(el('p', { class: 'small' }, 'Next scheduled check · ' + nextRunText()));
  return out;
}

// ---- day strip ----

/** The strip shows every bot together, or, while one tower is open, that bot's own days. The scope has its own control. */
let stripFor = null;
const stripBot = () => (isBot(view) ? view : null);

function buildScope() {
  $('scope').replaceChildren(el('option', { value: '' }, 'All bots'), ...data.bots.map((b) => el('option', { value: b.id }, b.name)));
  // the scope and the open tower are one thing: choosing a bot opens its tower, choosing all bots goes back to the overview
  $('scope').onchange = (e) => {
    const id = e.target.value;
    if (id) open(id);
    else if (isBot(view)) open('home');
  };
}

function buildStrip() {
  stripFor = stripBot();
  $('scope').value = stripFor ?? '';
  const name = stripFor && states[0].bots.find((b) => b.id === stripFor).name;
  $('days').replaceChildren(...states.map((s, i) => {
    const m = dayMark(s, starts, stripFor);
    // run health sits beside the result, never instead of it
    const flags = [m.failed.length && (m.result || !stripFor) && m.kind !== 'failed' ? `! ${m.failed.length} failed` : null, m.missing.length && m.result ? `? ${m.missing.length} no record` : null].filter(Boolean);
    const also = !stripFor && m.kind === 'failed' && m.failed.length > 1 ? ` (${m.failed.length})` : '';
    return el('li', {},
      el('button', { type: 'button', class: m.kind, 'data-i': i, onclick: () => go(i, true), 'aria-label': `${dayName(s.date)}${name ? `, ${name}` : ''}: ${m.detail}` },
        el('span', {}, dayName(s.date, { weekday: 'short' })),
        el('strong', {}, dayName(s.date, { month: 'short', day: 'numeric' })),
        el('em', {}, el('i', { 'aria-hidden': 'true' }, m.icon), ` ${m.text}${also}`),
        ...flags.map((f) => el('b', {}, f))));
  }));
}

let stripTimer = null;
addEventListener('resize', () => {
  clearTimeout(stripTimer);
  stripTimer = setTimeout(() => states?.length && $('days').children[index] && updateStrip(), 160);
});
function updateStrip() {
  const list = $('days');
  for (const b of list.querySelectorAll('button')) b.setAttribute('aria-current', Number(b.dataset.i) === index ? 'date' : 'false');
  const tile = list.children[index];
  // read every position first, then write the scroll once.
  // The selected day stays in view, near the middle, and the list rests with a tile's edge just clear of the fade at the left.
  const FADE = 30;
  const wide = list.clientWidth;
  const max = Math.max(0, list.scrollWidth - wide);
  const lefts = [...list.children].map((li) => li.offsetLeft); // the list is the tiles' offset parent
  const left = lefts[index], width = tile.offsetWidth;
  const want = Math.max(0, Math.min(max, left - (wide - width) / 2));
  const fits = (x) => left - x >= FADE - 1 && left + width - x <= wide;
  const best = lefts.map((x) => x - FADE).filter((x) => x > 0 && x <= max && fits(x)).sort((a, b) => Math.abs(a - want) - Math.abs(b - want))[0];
  list.scrollLeft = want > 0 && best != null ? best : want;
}

function gaugeNeedle(v) {
  const i = document.createElement('i');
  i.style.left = `${Math.max(0, Math.min(1, v)) * 100}%`;
  return i;
}
