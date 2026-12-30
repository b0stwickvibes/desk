// Inside a tower: what the two monitors, the clock and the results wall draw, and the same facts as words for the side panel.
// Every figure comes from data.js; nothing here invents a reading, a price or a line between two prices.
import { reading, eventsFor, foldEvents, tradesOf, allocations, series, recap, wall, kindOfBot, clock12, pct, money, dayName, count, plain } from './data.js';
import { el, tone, facts } from './ui.js';

export const TABS = [['room', 'Room'], ['side', 'Side'], ['scanner', 'Scanner'], ['chart', 'Chart'], ['results', 'Results']];
export const SPANS = [[30, 'Last 30 days in the file'], [0, 'Every day in the file']];

const INK = '#0d0920', TEXT = '#f7f2ff', MUTED = '#c3b8e0', LINE = '#43356f', JADE = '#6ee7b0', RED = '#ff7b6b', ORANGE = '#ff9a4a', CYAN = '#52e5ff', AMBER = '#ffc04a';
const SERIF = '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif';
const SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
const short = (iso) => dayName(iso, { month: 'short', day: 'numeric' });
const toneColour = (n) => (n > 0 ? JADE : n < 0 ? RED : AMBER);

function lines(g, text, maxW) {
  const out = [];
  let row = '';
  for (const word of String(text).split(' ')) {
    const next = row ? `${row} ${word}` : word;
    if (row && g.measureText(next).width > maxW) {
      out.push(row);
      row = word;
    } else row = next;
  }
  if (row) out.push(row);
  return out;
}
function para(g, text, x, y, maxW, lh, max = 3) {
  const rows = lines(g, text, maxW);
  rows.slice(0, max).forEach((r, i) => g.fillText(i === max - 1 && rows.length > max ? `${r.replace(/[ .,]+$/, '')}\u2026` : r, x, y + i * lh));
  return y + Math.min(rows.length, max) * lh;
}
function blank(canvas) {
  const g = canvas.getContext('2d');
  g.fillStyle = INK;
  g.fillRect(0, 0, canvas.width, canvas.height);
  g.textBaseline = 'alphabetic';
  g.textAlign = 'left';
  return g;
}

/** The word on the scanner's banner, and its colour. */
export function banner(r) {
  const b = r.state;
  return {
    bought: [r.ibs == null ? 'Bought' : `Bought \u00B7 ${r.ibs.toFixed(2)}`, AMBER], held: [r.ibs == null ? 'Holding' : `Holding \u00B7 ${r.ibs.toFixed(2)}`, AMBER],
    waited: [r.kind === 'dip' && r.ibs != null ? `No buy \u00B7 ${r.ibs.toFixed(2)}` : 'Waited', MUTED],
    sold: [b.soldPct == null ? 'Sold' : `Sold ${pct(b.soldPct)}`, b.soldPct == null ? AMBER : toneColour(b.soldPct)],
    kept: [`Holding ${r.target}%`, AMBER], resized: [`Size changed to ${r.target}%`, CYAN],
    missed: ['Run failed', RED], shut: ['Market closed', MUTED], norecord: ['No record', MUTED], notstarted: ['Not started', MUTED],
  }[r.outcome] ?? ['No record', MUTED];
}

/** How a run of like log lines is counted: failed runs and closed days are not called checks. */
const folded = (f) => (f.kind === 'failed' ? `${f.n} failed runs` : f.kind === 'shut' ? `${f.n} closed days` : `${f.n} checks`);

/** The few words under the decision: what backs it, said once. */
export function evidence(r) {
  if (r.what === 'missed') {
    const a = r.kind === 'sizing' ? 'No new target recorded' : 'No decision recorded';
    const b = r.kind === 'sizing' ? (r.prevTarget ? `Last recorded target ${r.prevTarget.target}% \u00B7 ${short(r.prevTarget.date)}` : 'No earlier target on record') : null;
    return [a, b, r.cause ? `Cause in the log: ${r.cause}` : 'Cause not recorded'].filter(Boolean);
  }
  if (r.what === 'shut') return r.lastCheck ? [`Last recorded check: ${short(r.lastCheck)}`] : [];
  if (r.what === 'norecord') return ['No log line for this day'];
  if (r.what === 'notstarted') return ['No log line yet'];
  // the rail says where the close sat; a reason the rail cannot show (no money free, a time limit) is still said
  if (r.meter) return /^(Waited|Bought|Sold|Kept holding)\. The close sat/.test(r.headline) ? [] : [r.headline];
  return [r.headline];
}

/** Left monitor: the decision, the one line it was measured against, then the log with repeats folded.
 *  `review` is { index, n, of } while a review stands on a line: its place in `events`, and which of the day's own lines it is. */
export function drawScanner(canvas, r, events, date, review = null) {
  const at = review ? review.index : null;
  const g = blank(canvas);
  const W = canvas.width;
  g.font = `600 30px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(`${r.name} \u00B7 ${dayName(date)}`, 36, 54);
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  g.textAlign = 'right';
  g.fillText(review ? `Review log \u00B7 line ${review.n} of ${review.of}` : r.clock ? `log line ${r.clock} New York` : 'no log line', W - 36, 52);
  g.textAlign = 'left';
  const [word, colour] = banner(r);
  g.strokeStyle = colour;
  g.lineWidth = 4;
  g.strokeRect(36, 78, W - 72, 104);
  g.font = `600 62px ${SERIF}`;
  g.fillStyle = colour;
  g.fillText(word, 60, 152);
  let y = 232;
  g.font = `30px ${SANS}`;
  for (const [i, row] of evidence(r).entries()) {
    g.fillStyle = i === 0 ? TEXT : MUTED;
    y = para(g, row, 36, y, W - 72, 40, 2) + 4;
  }
  if (r.meter) {
    // one rail, the reading on it, and the one line the bot was waiting on
    const x0 = 36, w = W - 72, yb = y + 30;
    const buy = r.meter.line < 0.5;
    g.fillStyle = '#35285c';
    g.fillRect(x0, yb, w, 18);
    g.fillStyle = buy ? JADE : ORANGE;
    g.fillRect(buy ? x0 : x0 + w * 0.8, yb, w * 0.2, 18);
    g.fillRect(x0 + w * r.meter.line - 2, yb - 16, 4, 50);
    g.font = `600 24px ${SANS}`;
    g.textAlign = buy ? 'left' : 'right';
    g.fillText(buy ? 'Buy below 0.20' : 'Sell above 0.80', x0 + w * r.meter.line + (buy ? 12 : -12), yb - 22);
    g.fillStyle = TEXT;
    const xr = x0 + w * r.meter.value;
    g.beginPath();
    g.moveTo(xr, yb - 4);
    g.lineTo(xr - 13, yb - 26);
    g.lineTo(xr + 13, yb - 26);
    g.closePath();
    g.fill();
    g.fillRect(xr - 2, yb - 4, 4, 26);
    g.font = `20px ${SANS}`;
    g.fillStyle = MUTED;
    g.textAlign = 'left';
    g.fillText('0 \u00B7 day\u2019s low', x0, yb + 48);
    g.textAlign = 'right';
    g.fillText('day\u2019s high \u00B7 1', x0 + w, yb + 48);
    g.textAlign = 'left';
    y = yb + 66;
  }
  g.fillStyle = LINE;
  g.fillRect(36, y + 4, W - 72, 2);
  g.font = `600 22px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText('From the log, oldest first', 36, y + 40);
  y += 78;
  const room = Math.max(1, Math.floor((canvas.height - y + 20) / 38));
  g.font = `24px ${SANS}`;
  if (!events.length) {
    g.fillStyle = MUTED;
    g.fillText('No log lines up to this day.', 36, y);
  }
  const marked = at == null ? null : events[at];
  const folds = at == null ? foldEvents(events) : events.map((e) => ({ first: e, last: e, n: 1, text: e.text, kind: e.kind, today: e.today, items: [e] }));
  // while a review runs the list is not folded, and it is cut so the line it stands on is always in view
  const upto = at == null ? folds.length : Math.max(at + 1, Math.min(folds.length, room));
  for (const f of folds.slice(Math.max(0, upto - room), upto)) {
    const on = marked && f.first === marked;
    if (on) {
      g.fillStyle = 'rgba(82,229,255,.16)';
      g.fillRect(28, y - 27, W - 56, 36);
      g.fillStyle = CYAN;
      g.fillRect(28, y - 27, 5, 36);
    }
    g.fillStyle = f.kind === 'failed' ? RED : f.today || on ? TEXT : MUTED;
    const when = f.n > 1 ? `${short(f.first.day)} to ${short(f.last.day)}` : `${short(f.first.day)} ${f.first.clock ?? ''}`;
    g.fillText(when, 36, y);
    const said = f.n > 1 ? `${folded(f)} \u00B7 ${f.text}` : f.text;
    const text = lines(g, said, W - 72 - 250)[0];
    g.fillText(text.length < said.length ? `${text}\u2026` : text, 286, y);
    y += 38;
  }
}

/** What the chart monitor needs for one bot up to a day. */
export function chartModel(data, states, index, botId, span, starts) {
  const s = states[index];
  const b = s.bots.find((x) => x.id === botId);
  const kind = kindOfBot(b);
  const pts = series(data, states, index, botId, span, starts);
  const from = pts[0].date;
  const trades = tradesOf(data, botId, s.date);
  const allocs = kind === 'sizing' ? allocations(data, botId, s.date) : [];
  return { id: botId, name: b.name, symbol: b.symbol, kind, pts, from, to: s.date, trades, allocs, open: b.position, inRange: (day) => day >= from && day <= s.date };
}

const PLOTTED = {
  dip: "Plotted: where each day's close sat in the day's range, as the bot logged it.",
  sizing: 'Plotted: the target share of the SPY allocation, as the job logged it.',
  calendar: 'Plotted: the days this bot held shares.',
};
export const NO_BARS = 'No price bars in the feed, so no price line is drawn.';
const TITLE = { dip: 'Dip signal \u00B7 position in daily range', sizing: 'Target size \u00B7 share of the SPY allocation', calendar: 'Month-end window \u00B7 days held' };
// which fund a reading came from is not on a trade or a log line in the feed, so it is said to be missing, never guessed
const SOURCE = {
  dip: (m) => `Signal source: not recorded in the feed. Practice trades: ${m.symbol}.`,
  sizing: (m) => `Target for ${m.symbol}, as the job logged it. Nothing is bought on a dry run.`,
  calendar: (m) => `Practice trades: ${m.symbol}. Held days come from the recorded trades.`,
};
/** Why a chart is empty: nothing logged, readings but no finished trade, or simply no price bars. */
export function chartGap(m) {
  const val = (p) => (m.kind === 'dip' ? p.ibs : m.kind === 'sizing' ? p.target : p.held ? 1 : null);
  const readings = m.pts.filter((p) => val(p) != null).length;
  if (m.kind === 'sizing') return readings ? null : 'No target recorded in these days.';
  if (m.trades.some((t) => m.inRange(t.exit_day))) return null;
  if (m.kind === 'calendar') return m.trades.length ? 'No trade finished in these days. Earlier ones are in the list.' : 'No completed trades yet. The rule buys only in the month\u2019s last five market days.';
  if (!readings) return 'No signal readings recorded in these days.';
  return m.trades.length ? `${readings} signal readings in these days. No trade finished in them.` : `${readings} signal readings recorded. No completed trades yet.`;
}

/** Right monitor: recorded daily values with a marker for each buy and each sale. Returns the markers, for taps. */
export function drawChart(canvas, m, selected = null) {
  const g = blank(canvas);
  const W = canvas.width, H = canvas.height;
  const marks = [];
  g.font = `600 30px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(TITLE[m.kind], 36, 54);
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(`${m.name} \u00B7 ${short(m.from)} to ${short(m.to)} \u00B7 one mark a day \u00B7 not a price chart`, 36, 90);
  g.fillText(SOURCE[m.kind](m), 36, 120);
  const x0 = 96, x1 = W - 40, y0 = 160, y1 = H - 110;
  const n = m.pts.length;
  const xOf = (i) => (n === 1 ? (x0 + x1) / 2 : x0 + ((x1 - x0) * i) / (n - 1));
  const iOf = (day) => m.pts.findIndex((p) => p.date === day);
  const top = m.kind === 'sizing' ? 100 : 1;
  const yOf = (v) => y1 - ((y1 - y0) * v) / top;
  g.strokeStyle = LINE;
  g.lineWidth = 2;
  g.strokeRect(x0, y0, x1 - x0, y1 - y0);
  g.font = `20px ${SANS}`;
  g.fillStyle = MUTED;
  g.textAlign = 'right';
  if (m.kind === 'dip') {
    g.fillStyle = 'rgba(110,231,176,.16)';
    g.fillRect(x0, yOf(0.2), x1 - x0, yOf(0) - yOf(0.2));
    g.fillStyle = 'rgba(255,154,74,.16)';
    g.fillRect(x0, yOf(1), x1 - x0, yOf(0.8) - yOf(1));
    g.fillStyle = MUTED;
    for (const [v, t] of [[0, 'low'], [0.2, '0.20'], [0.8, '0.80'], [1, 'high']]) g.fillText(t, x0 - 10, yOf(v) + 7);
  } else if (m.kind === 'sizing') {
    for (const v of [0, 25, 50, 75, 100]) {
      g.fillText(`${v}%`, x0 - 10, yOf(v) + 7);
      g.fillStyle = 'rgba(67,53,111,.6)';
      g.fillRect(x0, yOf(v), x1 - x0, 1);
      g.fillStyle = MUTED;
    }
  }
  g.textAlign = 'left';
  // the band of the chosen trade, entry day to exit day
  const chosen = m.trades.find((t) => t.key === selected);
  if (chosen && iOf(chosen.exit_day) >= 0) { // a trade that ended before the days on show has no band here
    const a = xOf(Math.max(0, iOf(chosen.entry_day))), b = xOf(iOf(chosen.exit_day) < 0 ? n - 1 : iOf(chosen.exit_day));
    g.fillStyle = 'rgba(82,229,255,.14)';
    g.fillRect(Math.min(a, b) - 8, y0, Math.abs(b - a) + 16, y1 - y0);
  }
  // recorded values: joined only between neighbouring days that both have one
  const val = (p) => (m.kind === 'dip' ? p.ibs : m.kind === 'sizing' ? p.target : null);
  g.strokeStyle = m.kind === 'sizing' ? AMBER : CYAN;
  g.lineWidth = 3;
  m.pts.forEach((p, i) => {
    const v = val(p), w = i ? val(m.pts[i - 1]) : null;
    if (v == null || w == null) return;
    g.beginPath();
    g.moveTo(xOf(i - 1), yOf(w));
    if (m.kind === 'sizing') g.lineTo(xOf(i), yOf(w));
    g.lineTo(xOf(i), yOf(v));
    g.stroke();
  });
  m.pts.forEach((p, i) => {
    const x = xOf(i), v = val(p);
    if (v != null) {
      g.fillStyle = m.kind === 'sizing' ? AMBER : CYAN;
      g.beginPath();
      g.arc(x, yOf(v), 5, 0, 7);
      g.fill();
    }
    if (m.kind === 'calendar' && p.held) {
      g.fillStyle = AMBER;
      g.fillRect(x - 7, y0 + (y1 - y0) * 0.35, 14, (y1 - y0) * 0.3);
    }
    // the day's own state, along the foot: failed, no record, closed
    const yb = y1 + 16;
    if (p.kind === 'failed') {
      g.fillStyle = RED;
      g.font = `600 22px ${SANS}`;
      g.fillText('!', x - 3, yb + 8);
    } else if (p.kind === 'norecord') {
      g.strokeStyle = MUTED;
      g.lineWidth = 1.5;
      g.strokeRect(x - 5, yb - 6, 10, 10);
    } else if (p.kind === 'closed' || p.kind === 'notstarted') {
      g.fillStyle = LINE;
      g.fillRect(x - 5, yb - 1, 10, 2);
    }
  });
  // a marker for each buy and each sale in range; the sale carries the result
  const place = (day) => {
    const i = iOf(day);
    if (i < 0) return null;
    const v = val(m.pts[i]);
    return { x: xOf(i), y: v == null ? (y0 + y1) / 2 : yOf(v) };
  };
  const tri = (x, y, up, colour, on) => {
    g.fillStyle = colour;
    g.beginPath();
    g.moveTo(x, y + (up ? -16 : 16));
    g.lineTo(x - 14, y + (up ? 10 : -10));
    g.lineTo(x + 14, y + (up ? 10 : -10));
    g.closePath();
    g.fill();
    g.lineWidth = on ? 4 : 2;
    g.strokeStyle = on ? TEXT : INK;
    g.stroke();
  };
  for (const t of m.trades) {
    const a = place(t.entry_day), b = place(t.exit_day);
    const on = t.key === selected;
    if (a) {
      tri(a.x, a.y, true, AMBER, on);
      marks.push({ x: a.x, y: a.y, key: t.key });
    }
    if (b) {
      tri(b.x, b.y, false, toneColour(t.result_pct), on);
      const below = b.y - 26 < y0 + 30;
      if (on) {
        // the chosen sale carries its date and result in a small plate beside the marker
        const words = `${short(t.exit_day)}  ${pct(t.result_pct)}`;
        g.font = `600 22px ${SANS}`;
        const pw = g.measureText(words).width + 24;
        const px = Math.max(x0 + 4, Math.min(x1 - pw - 4, b.x - pw / 2)), py = below ? b.y + 24 : b.y - 58;
        g.fillStyle = INK;
        g.fillRect(px, py, pw, 34);
        g.strokeStyle = toneColour(t.result_pct);
        g.lineWidth = 2;
        g.strokeRect(px, py, pw, 34);
        g.fillStyle = TEXT;
        g.fillText(words, px + 12, py + 25);
      } else {
        g.font = `600 20px ${SANS}`;
        g.fillStyle = toneColour(t.result_pct);
        g.textAlign = 'center';
        g.fillText(pct(t.result_pct), Math.max(x0 + 40, Math.min(x1 - 40, b.x)), below ? b.y + 42 : b.y - 26);
        g.textAlign = 'left';
      }
      marks.push({ x: b.x, y: b.y, key: t.key });
    }
  }
  if (m.open?.entry_day && place(m.open.entry_day)) {
    const a = place(m.open.entry_day);
    tri(a.x, a.y, true, AMBER, false);
  }
  for (const a of m.allocs.filter((x) => x.changed && x.previous)) {
    const p = place(a.day);
    if (!p) continue;
    g.fillStyle = a.key === selected ? TEXT : CYAN;
    g.beginPath();
    g.moveTo(p.x, p.y - 15);
    g.lineTo(p.x + 13, p.y);
    g.lineTo(p.x, p.y + 15);
    g.lineTo(p.x - 13, p.y);
    g.closePath();
    g.fill();
    marks.push({ x: p.x, y: p.y, key: a.key });
  }
  g.font = `20px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(short(m.from), x0, y1 + 56);
  g.textAlign = 'right';
  g.fillText(short(m.to), x1, y1 + 56);
  g.textAlign = 'left';
  const legend = m.kind === 'sizing'
    ? '\u25C6 size change   ! run failed   \u25A1 no record'
    : '\u25B2 bought   \u25BC sold, with the result   ! run failed   \u25A1 no record';
  g.fillText(legend, x0, y1 + 90);
  const gap = chartGap(m);
  if (gap) {
    g.font = `26px ${SANS}`;
    const gw = g.measureText(gap).width + 40;
    g.fillStyle = 'rgba(13,9,32,.86)';
    g.fillRect((x0 + x1) / 2 - gw / 2, (y0 + y1) / 2 - 30, gw, 48);
    g.fillStyle = TEXT;
    g.textAlign = 'center';
    g.fillText(gap, (x0 + x1) / 2, (y0 + y1) / 2 + 3);
    g.textAlign = 'left';
  }
  return marks;
}

const HEAT = { win: JADE, loss: RED, even: AMBER, ran: '#5d4fa0', failed: '#8a1d2c', missing: null, closed: null, notstarted: null, nofile: null, later: null };
const HEAT_WORDS = { win: 'sold for a win', loss: 'sold for a loss', even: 'sold even', ran: 'ran, no sale', failed: 'run failed', missing: 'no record', closed: 'market closed', notstarted: 'not started', nofile: 'not in the file', later: 'after the day shown' };

/** The results wall: finished trades, the activity grid, the ranking and the month so far. */
export function drawWall(canvas, w, rc, date, nextRun, more = {}) {
  const g = blank(canvas);
  const W = canvas.width;
  // one thing first: this bot's own count
  g.font = `600 60px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(w.sizer ? `${w.name} \u00B7 no sales by design` : w.n ? `${w.name} \u00B7 ${w.n} completed \u00B7 ${count(w.wins, 'win')}` : `${w.name} \u00B7 no completed trades yet`, 44, 92);
  g.font = `26px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(`This tower only, up to ${dayName(date)}${w.sizer ? '. It changes its size; there are no rounds to count.' : ''}`, 44, 136);
  // the count the judging is waiting on belongs to both dip bots together, so it is named as that
  if (more.dip) {
    const x0 = 44, y0 = 172, bw = 520;
    g.fillStyle = '#35285c';
    g.fillRect(x0, y0, bw, 14);
    g.fillStyle = ORANGE;
    g.fillRect(x0, y0, bw * Math.min(1, more.dip.n / more.dip.need), 14);
    g.font = `600 24px ${SANS}`;
    g.fillStyle = TEXT;
    g.fillText(`Both dip bots \u00B7 ${more.dip.n}/${more.dip.need}`, x0 + bw + 20, y0 + 16);
    g.font = `22px ${SANS}`;
    g.fillStyle = MUTED;
    g.fillText('completed trades needed before any judging', x0 + bw + 20 + 250, y0 + 16);
  }
  // left: the latest trades, or on a quiet wall what is known instead
  let y = 250;
  g.font = `600 24px ${SANS}`;
  g.fillStyle = MUTED;
  const cells = w.weeks.flat();
  const tally = (k) => cells.filter((c) => k.includes(c.kind)).length;
  if (w.recent.length) {
    g.fillText('Latest completed trades', 44, y);
    g.font = `28px ${SANS}`;
    for (const t of w.recent.slice(0, 3)) {
      y += 46;
      g.fillStyle = MUTED;
      g.fillText(`${short(t.entry_day)} to ${short(t.exit_day)}`, 44, y);
      g.fillStyle = toneColour(t.result_pct);
      g.fillText(pct(t.result_pct), 330, y);
      g.fillStyle = MUTED;
      g.fillText(count(t.held_days, 'day'), 470, y);
    }
  } else {
    g.fillText('What is on record', 44, y);
    g.font = `28px ${SANS}`;
    const rows = [
      ['Last recorded check', more.lastCheck ? dayName(more.lastCheck) : 'none yet'],
      ['Runs in eight weeks', `${tally(['ran', 'win', 'loss', 'even'])} ran \u00B7 ${tally(['failed'])} failed \u00B7 ${tally(['missing'])} no record`],
      ['Next milestone', more.milestone ?? 'not known'],
    ].filter(([k]) => !w.sizer || k !== 'Next milestone'); // a bot that never sells has no first trade to wait for
    for (const [k, v] of rows) {
      y += 46;
      g.fillStyle = MUTED;
      g.fillText(k, 44, y);
      g.fillStyle = TEXT;
      g.fillText(v, 330, y);
    }
  }
  // right: eight weeks of weekdays, small, with a swatch for each state
  const hx = 800, hy = 250, cw = 40, ch = 18;
  g.font = `600 24px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText('Activity \u00B7 eight weeks', hx, 232);
  const swatch = (kind, x, yy, w2, h2) => {
    if (HEAT[kind]) {
      g.fillStyle = HEAT[kind];
      g.fillRect(x, yy, w2, h2);
    } else {
      g.strokeStyle = kind === 'missing' ? MUTED : LINE;
      g.lineWidth = kind === 'missing' ? 2 : 1;
      g.setLineDash(kind === 'missing' ? [4, 3] : []);
      g.strokeRect(x + 1, yy + 1, w2 - 2, h2 - 2);
      g.setLineDash([]);
    }
    if (kind === 'failed') {
      g.fillStyle = TEXT;
      g.font = `600 16px ${SANS}`;
      g.fillText('!', x + w2 / 2 - 2, yy + h2 - 3);
    }
  };
  w.weeks.forEach((row, r) => row.forEach((c, i) => {
    if (c.kind !== 'later' && c.kind !== 'nofile') swatch(c.kind, hx + i * (cw + 4), hy + r * (ch + 4), cw, ch);
  }));
  const lx = hx + 5 * (cw + 4) + 20;
  [['win', 'sold, gain'], ['loss', 'sold, loss'], ['ran', 'ran, no sale'], ['failed', 'run failed'], ['missing', 'no record'], ['closed', 'closed']].forEach(([k, name], i) => {
    swatch(k, lx, hy + i * 29, 26, 18);
    g.font = `20px ${SANS}`;
    g.fillStyle = MUTED;
    g.fillText(name, lx + 36, hy + i * 29 + 16);
  });
  // below, across the whole wall: the month so far, a bar a day, measured from a zero line
  const bx = 44, bw = W - 88, by = 650, bh = 92;
  g.font = `600 26px ${SANS}`;
  g.fillStyle = TEXT;
  g.fillText(`${dayName(`${rc.month}-01`, { month: 'long', year: 'numeric' })} \u00B7 percent per completed trade, by day`, bx, 486);
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(rc.sales ? `${count(rc.sales, 'sale')}, ${pct(rc.total)} when added up. This is not how much the pretend book grew.` : 'No sales this month up to this day. A flat tick is a day it ran.', bx, 520);
  const big = Math.max(0.5, ...rc.days.map((d) => Math.abs(d.pct ?? 0)));
  const step = bw / Math.max(rc.days.length, 1);
  g.fillStyle = MUTED;
  g.fillRect(bx, by, bw, 2);
  g.font = `18px ${SANS}`;
  g.fillText('0', bx - 18, by + 7);
  rc.days.forEach((d, i) => {
    const x = bx + i * step + 3, w2 = Math.max(4, step - 6);
    if (d.kind === 'sold') {
      const h = Math.max(4, (Math.abs(d.pct) / big) * bh);
      g.fillStyle = toneColour(d.pct);
      g.fillRect(x, d.pct >= 0 ? by - h : by + 2, w2, h);
      if (rc.best && d.date === rc.best.date) {
        g.strokeStyle = TEXT;
        g.lineWidth = 3;
        g.strokeRect(x - 3, (d.pct >= 0 ? by - h : by) - 3, w2 + 6, h + 8);
        g.font = `600 22px ${SANS}`;
        g.fillStyle = TEXT;
        const words = `Best day \u00B7 ${short(d.date)} \u00B7 ${pct(d.pct)}`;
        const tw = g.measureText(words).width;
        g.fillText(words, Math.max(bx, Math.min(bx + bw - tw, x + w2 / 2 - tw / 2)), by - h - 14);
      }
    } else if (d.kind === 'flat') {
      g.fillStyle = '#5d4fa0';
      g.fillRect(x, by - 3, w2, 8);
    } else if (d.kind === 'failed') {
      g.fillStyle = RED;
      g.font = `600 22px ${SANS}`;
      g.fillText('!', x + w2 / 2 - 3, by - 8);
    } else if (d.kind === 'missing') {
      g.strokeStyle = MUTED;
      g.setLineDash([4, 3]);
      g.lineWidth = 1.5;
      g.strokeRect(x, by - 12, w2, 24);
      g.setLineDash([]);
    }
  });
  g.font = `20px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(short(rc.days[0]?.date ?? date), bx, by + 44);
  g.textAlign = 'right';
  g.fillText(short(rc.days.at(-1)?.date ?? date), bx + bw, by + 44);
  g.textAlign = 'left';
  if (nextRun) g.fillText(nextRun, bx, 772);
}

/** Wall clock: hands at the minute the day's last log line was written. No line, no hands. */
export function drawClock(canvas, time) {
  const g = canvas.getContext('2d');
  const c = canvas.width / 2;
  g.fillStyle = '#130d2c';
  g.fillRect(0, 0, canvas.width, canvas.height);
  g.strokeStyle = MUTED;
  g.lineWidth = 4;
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    g.beginPath();
    g.moveTo(c + Math.sin(a) * (c - 22), c - Math.cos(a) * (c - 22));
    g.lineTo(c + Math.sin(a) * (c - (i % 3 ? 34 : 44)), c - Math.cos(a) * (c - (i % 3 ? 34 : 44)));
    g.stroke();
  }
  g.textAlign = 'center';
  g.fillStyle = MUTED;
  g.font = `600 24px ${SANS}`;
  if (!time) {
    g.fillText('no log line', c, c + 8);
    return;
  }
  const [h, m] = String(time).slice(11, 16).split(':').map(Number);
  const hand = (a, len, w, colour) => {
    g.strokeStyle = colour;
    g.lineWidth = w;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(c, c);
    g.lineTo(c + Math.sin(a) * len, c - Math.cos(a) * len);
    g.stroke();
  };
  hand((((h % 12) + m / 60) / 12) * Math.PI * 2, c * 0.42, 9, TEXT);
  hand((m / 60) * Math.PI * 2, c * 0.66, 6, CYAN);
  g.fillText(clock12(time), c, c + 70);
}

// ---- the same facts as words, for the side panel ----

const KIND_WORDS = { dip: 'Dip buyer', calendar: 'Month-end calendar rule', sizing: 'Sizing rule' };

/** One finished trade, written up. Every row is a recorded field, or says that it was not recorded. */
export function receipt(t, b, { onClose = null, heading = 'Receipt', onDay = null } = {}) {
  const why = /^(month-end|closed|time stop)/.test(t.close_reason) ? plain(t.close_reason) : t.close_reason;
  const rows = [
    ['Bought \u2192 sold', `${short(t.entry_day)} at ${money(t.entry_px)} \u2192 ${short(t.exit_day)} at ${money(t.exit_px)}`],
    ['Shares', String(t.qty)],
    ['Held', count(t.held_days, 'market day')],
    ['Strategy', `${b.name} \u00B7 ${KIND_WORDS[kindOfBot(b)]}`],
    ['Signal read from', 'not recorded on the trade'],
    ['Evidence', 'The trade record in the feed. No fill prices: the dry run sends no orders.'],
  ];
  return el('article', { class: onClose ? 'receipt sheet' : 'receipt', 'data-key': t.key ?? null },
    el('h3', {}, heading),
    // first what was traded, what it made and why it closed
    el('p', { class: `result top ${tone(t.result_pct)}` },
      el('span', {}, t.symbol, el('em', {}, t.result_pct > 0 ? 'won' : t.result_pct < 0 ? 'lost' : 'even')),
      el('strong', {}, pct(t.result_pct))),
    el('p', { class: 'why' }, why),
    facts(rows, ''),
    onDay && el('button', { type: 'button', class: 'slip-close', 'data-focus': 'slip-day', onclick: onDay }, `Open ${short(t.exit_day)} on the scanner`),
    onClose && el('button', { type: 'button', class: 'slip-close', 'data-focus': 'slip-close', onclick: onClose }, 'Close receipt'));
}

/** A sizing bot has no sale to write up: its record is the target before and the target it proposed. */
function allocationSlip(a, b, onClose) {
  const rows = [
    ['Strategy', `${b.name} \u00B7 ${KIND_WORDS.sizing}`],
    ['Instrument', b.symbol],
    ['Day', dayName(a.day)],
    ['Target before', a.previous ? `${a.previous.target}% of the SPY allocation, written ${dayName(a.previous.day)}` : 'none on record'],
    ['Target proposed', `${a.target}% of the SPY allocation`],
    ['Change', !a.previous ? 'first target on record' : a.target === a.previous.target ? 'no change' : `${a.target > a.previous.target ? 'up' : 'down'} ${Math.abs(a.target - a.previous.target)} points`],
    ['The log says', a.said],
    ['Source', `Log line written ${clock12(a.time)} New York time`],
  ];
  return el('article', { class: onClose ? 'receipt sheet' : 'receipt', 'data-key': a.key },
    el('h3', {}, 'Allocation record'),
    facts(rows, ''),
    el('p', { class: 'small-ink' }, 'A proposal only: the dry run sends no orders.'),
    onClose && el('button', { type: 'button', class: 'slip-close', 'data-focus': 'slip-close', onclick: onClose }, 'Close record'));
}

/** The side panel while inside a tower. `on` holds the actions; `has3d` is false when the room could not be drawn. */
export function towerPanel({ data, states, starts, index, botId, tab, slip, span, has3d, nextRun, replaying, dip = null, milestone = null, on }) {
  const s = states[index];
  const b = s.bots.find((x) => x.id === botId);
  const r = reading(data, s, botId, starts);
  const kind = r.kind;
  // the room's own bar is the one set of room controls; these stand in only when the room cannot be drawn
  const tabs = has3d ? null : el('div', { class: 'tabs', role: 'group', 'aria-label': 'What to read' },
    ...TABS.filter(([id]) => id !== 'side').map(([id, name]) => el('button', { type: 'button', 'data-focus': `tab-${id}`, 'aria-pressed': String(tab === id), onclick: () => on.tab(id) }, name)));
  const [word] = banner(r);
  const dayAt = (date) => states.findIndex((x) => x.date === date);
  const ev = evidence(r);
  const lead = el('div', { class: 'lead', 'data-what': r.what === 'missed' ? 'failed' : r.outcome },
    el('strong', {}, word), ...(r.what === 'missed' || r.what === 'shut' ? ev : [r.headline]).map((line) => el('p', {}, line)));
  const todays = eventsFor(data, botId, s.date, 40).filter((e) => e.today);
  // a closed market has no decision to go back over: the way on is the last day the bot really checked
  const last = r.lastCheck && r.lastCheck !== s.date && dayAt(r.lastCheck) >= 0 ? el('button', { type: 'button', 'data-focus': 'last-check', onclick: () => on.go(dayAt(r.lastCheck)) }, `View last recorded check \u00B7 ${short(r.lastCheck)}`) : null;
  const review = r.what === 'shut' || !todays.length
    ? [last, el('p', { class: 'small' }, r.what === 'shut' ? 'Nothing to review on a closed day.' : 'Nothing to review: the log has no line for this day.')]
    : [el('button', { type: 'button', 'data-focus': 'replay', disabled: replaying, onclick: on.replay }, replaying ? 'Reviewing the log\u2026' : 'Review log'),
      el('p', { class: 'small' }, todays.length === 1
        ? `One log line this day, written ${todays[0].clock} New York time: \u201C${todays[0].text}\u201D`
        : `${count(todays.length, 'log line')} this day. The review stands on each in the order written. The feed records lines, not steps, so nothing else is acted out.`)];
  if (tab === 'room' || tab === 'side') {
    const about = { dip: 'On the desk: a rail from the day\u2019s low to its high, with a pointer where the close sat.', calendar: 'On the desk: a month calendar. The bottom row is the month\u2019s last five market days, lit while it holds.', sizing: 'On the desk: a tube filled to the target share of the SPY allocation.' }[kind];
    return [tabs, lead, ...review,
      el('p', { class: 'small' }, about),
      el('p', { class: 'small' }, r.clock ? `The wall clock shows ${r.clock}, when this day\u2019s last log line was written.` : 'The wall clock has no hands: the log has no line for this day.'),
    ];
  }
  if (tab === 'scanner') {
    const folds = foldEvents(eventsFor(data, botId, s.date, 40)).reverse();
    const stamp = (e) => `${short(e.day)}${e.clock ? `, ${e.clock}` : ''}`;
    return [tabs, lead, ...review,
      el('h3', {}, 'Evidence'),
      facts(r.rows),
      el('h3', {}, 'Log, newest first'),
      el('p', { class: 'small' }, 'Every line is from the bot\u2019s own log. Lines that say the same thing in a row are folded into one.'),
      folds.length
        ? el('ol', { class: 'events' }, ...folds.map((f) => el('li', { 'data-kind': f.kind, class: f.today ? 'today' : '' },
          el('time', {}, f.n > 1 ? `${short(f.first.day)} to ${short(f.last.day)}` : stamp(f.first)),
          f.n > 1
            ? el('details', {}, el('summary', {}, `${folded(f)} \u00B7 ${f.text}`), el('p', { class: 'small' }, f.items.map(stamp).join(' \u00B7 ')))
            : el('span', {}, f.kind === 'failed' ? 'Broken run: ' : '', f.text))))
        : el('p', { class: 'empty' }, 'No log lines up to this day.'),
    ];
  }
  if (tab === 'chart') {
    const m = chartModel(data, states, index, botId, span, starts);
    const picked = m.trades.find((t) => t.key === slip) ?? m.allocs.find((a) => a.key === slip) ?? null;
    const select = el('select', { id: 'span', 'data-focus': 'span', onchange: (e) => on.span(Number(e.target.value)) },
      ...SPANS.map(([n, name]) => el('option', { value: n, selected: n === span ? '' : null }, name)));
    const gap = chartGap(m);
    const out = [tabs,
      el('div', { class: 'stat' }, el('strong', {}, TITLE[kind]), el('span', {}, SOURCE[kind](m))),
      gap ? el('p', { class: 'empty' }, gap) : null,
      gap && last ? last : null,
      facts([['Days shown', `${dayName(m.from)} to ${dayName(m.to)}`], ['Resolution', 'One mark a day'], ['Axis', kind === 'dip' ? 'Day\u2019s low (0) to day\u2019s high (1)' : kind === 'sizing' ? 'Share of the SPY allocation, 0% to 100%' : 'Held or not held']]),
      el('label', { class: 'field', for: 'span' }, el('span', {}, 'Range'), select),
      el('p', { class: 'small' }, `${NO_BARS} ${PLOTTED[kind]}`),
    ];
    if (!has3d) {
      const canvas = el('canvas', { class: 'chart-flat', width: 1024, height: 640, role: 'img', 'aria-label': `${PLOTTED[kind]} The records are listed below.` });
      drawChart(canvas, m, slip);
      out.push(canvas);
    }
    if (picked) out.push(picked.key.startsWith('a') ? allocationSlip(picked, b, () => on.slip(null)) : receipt(picked, b, { onClose: () => on.slip(null), onDay: dayAt(picked.exit_day) >= 0 ? () => on.best(dayAt(picked.exit_day)) : null }));
    if (kind === 'sizing') {
      const list = [...m.allocs].reverse();
      out.push(el('h3', {}, 'Allocation records'),
        el('p', { class: 'small' }, 'Each record is the target before and the target proposed, from the job\u2019s log. Nothing is bought or sold on a dry run.'),
        list.length
          ? el('ul', { class: 'records' }, ...list.slice(0, 30).map((a) => el('li', {}, el('button', { type: 'button', 'data-focus': a.key, 'aria-pressed': String(a.key === slip), onclick: () => on.slip(a.key) },
            el('strong', {}, dayName(a.day)), el('span', {}, a.previous && a.previous.target !== a.target ? `${a.previous.target}% to ${a.target}%` : `${a.target}%, no change`)))))
          : el('p', { class: 'empty' }, 'No target on record up to this day.'));
    } else {
      const list = [...m.trades].reverse();
      out.push(el('h3', {}, 'Recorded trades'),
        b.position ? el('p', { class: 'small' }, `Open now: ${b.position.qty} shares of ${b.symbol}, bought ${b.position.entry_day ? dayName(b.position.entry_day) : 'on an earlier day'} at ${money(b.position.entry_px)}. No receipt until it sells.`) : null,
        list.length
          ? el('ul', { class: 'records' }, ...list.map((t) => el('li', {}, el('button', { type: 'button', 'data-focus': t.key, 'aria-pressed': String(t.key === slip), onclick: () => on.slip(t.key) },
            el('strong', {}, `${short(t.entry_day)} to ${short(t.exit_day)}`), el('span', { class: tone(t.result_pct) }, pct(t.result_pct)), m.inRange(t.exit_day) ? null : el('em', {}, 'before the days shown')))))
          : el('p', { class: 'empty' }, 'No finished trade up to this day. A receipt appears here for every sale.'));
    }
    out.push(el('details', {}, el('summary', {}, 'What this chart cannot show'),
      el('p', { class: 'small' }, 'The feed has no daily price bars, so there is no price line and a marker sits on the recorded reading for its day, not on a price. The symbol the signal was read from is not recorded on a trade. Both are listed as missing fields for the feed.')));
    return out;
  }
  // results
  const w = wall(data, states, index, botId, starts);
  const rc = recap(data, states, index, botId, starts);
  const cell = (c) => el('button', { type: 'button', class: `heat ${c.kind}`, disabled: c.index == null, 'aria-label': `${dayName(c.date)}: ${HEAT_WORDS[c.kind]}`, title: `${dayName(c.date)}: ${HEAT_WORDS[c.kind]}`, onclick: () => c.index != null && on.go(c.index) }, c.kind === 'failed' ? '!' : c.kind === 'missing' ? '?' : c.kind === 'win' ? '\u25B2' : c.kind === 'loss' ? '\u25BC' : c.kind === 'even' ? '\u25A0' : '');
  const big = Math.max(0.5, ...rc.days.map((d) => Math.abs(d.pct ?? 0)));
  const bar = (d) => {
    const words = { sold: `sold, ${pct(d.pct ?? 0)}`, flat: 'ran, no sale', failed: 'run failed', missing: 'no record', closed: 'market closed', notstarted: 'not started' }[d.kind];
    const fillBar = el('i');
    if (d.kind === 'sold') fillBar.style.height = `${Math.max(8, Math.round((Math.abs(d.pct) / big) * 100))}%`;
    return el('button', { type: 'button', class: `bar ${d.kind} ${d.kind === 'sold' ? tone(d.pct) : ''}${rc.best?.date === d.date ? ' best' : ''}`, 'aria-current': d.index === index ? 'date' : null, 'aria-label': `${dayName(d.date)}: ${words}`, title: `${dayName(d.date)}: ${words}`, onclick: () => on.go(d.index) }, fillBar, el('span', {}, d.kind === 'failed' ? '!' : d.kind === 'missing' ? '?' : ''));
  };
  const runs = (k) => w.weeks.flat().filter((c) => k.includes(c.kind)).length;
  return [tabs,
    el('div', { class: 'stat' }, el('strong', {}, w.sizer ? `${b.name} \u00B7 no sales by design` : w.n ? `${b.name} \u00B7 ${w.n} completed \u00B7 ${count(w.wins, 'win')}` : `${b.name} \u00B7 no completed trades yet`),
      el('span', {}, `This tower only, up to ${dayName(s.date)}.${w.sizer ? ' It changes its size; there are no rounds to count.' : ''}`)),
    dip ? el('p', { class: 'small' }, `Both dip bots \u00B7 ${dip.n}/${dip.need} completed trades toward judging. The count in the page header is this one.`) : null,
    w.n || w.sizer ? null : facts([['Last recorded check', r.lastCheck ? dayName(r.lastCheck) : 'none yet'], ['Runs in eight weeks', `${runs(['ran', 'win', 'loss', 'even'])} ran, ${runs(['failed'])} failed, ${runs(['missing'])} no record`], ['Next milestone', milestone ?? 'not known']]),
    !w.n && !w.sizer ? last : null,
    el('h3', {}, `${dayName(`${rc.month}-01`, { month: 'long', year: 'numeric' })} by day`),
    el('p', { class: 'small' }, `Percent per completed trade, measured from the zero line. ${rc.sales ? `${count(rc.sales, 'sale')}, ${pct(rc.total)} when added up.` : 'No sales this month up to this day.'} This is not how much the pretend book grew. Pick a bar to open that day.`),
    el('div', { class: 'bars' }, ...rc.days.map(bar)),
    rc.best
      ? el('button', { type: 'button', 'data-focus': 'best', onclick: () => on.best(rc.best.index, true) }, `Best day \u00B7 ${short(rc.best.date)} \u00B7 ${pct(rc.best.pct)} \u00B7 open its record`)
      : null,
    w.recent.length ? el('h3', {}, 'Latest completed trades') : null,
    w.recent.length
      ? el('ul', { class: 'records' }, ...w.recent.map((t) => el('li', {}, el('button', { type: 'button', 'data-focus': `r-${t.key}`, onclick: () => on.slip(t.key, true) }, el('strong', {}, `${short(t.entry_day)} to ${short(t.exit_day)}`), el('span', { class: tone(t.result_pct) }, pct(t.result_pct))))))
      : w.sizer ? el('p', { class: 'empty' }, 'Its records are on the chart monitor.') : null,
    el('details', {}, el('summary', {}, 'Activity \u00B7 eight weeks'),
      el('p', { class: 'small' }, 'Monday to Friday, oldest week first. Pick a day to open it here.'),
      el('div', { class: 'heatgrid' }, ...w.weeks.flat().map(cell)),
      el('p', { class: 'small legend' }, '\u25B2 won \u00B7 \u25BC lost \u00B7 \u25A0 even \u00B7 filled: ran, no sale \u00B7 ! failed \u00B7 ? no record \u00B7 outline: closed, not started or not in the file'),
      el('p', { class: 'small' }, `This month: ${count(rc.flat, 'day')} ran without a sale, ${rc.failed} failed, ${rc.missing} with no record, ${rc.closed} closed.`)),
    w.rankings.length ? el('details', {}, el('summary', {}, 'Comparisons'),
      el('p', { class: 'small' }, 'Average percent per completed trade, for bots that trade in rounds. With this few trades the order means little, so no one is marked as ahead.'),
      el('ol', { class: 'rank plain' }, ...w.rankings.map((x) => el('li', { class: x.id === botId ? 'me' : '' }, el('strong', {}, x.name), el('span', {}, pct(x.avg)), el('em', {}, count(x.trades, 'trade')))))) : null,
    el('details', {}, el('summary', {}, 'Milestones and schedule'),
      facts(w.milestones.map((x) => [x.label, x.date ? dayName(x.date) : 'not yet'])),
      el('p', { class: 'small' }, nextRun || 'Sample data: no schedule is shown.')),
  ];
}
