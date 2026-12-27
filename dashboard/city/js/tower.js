// Inside a tower: what the two monitors, the clock and the results wall draw, and the same facts as words for the side panel.
// Every figure comes from data.js; nothing here invents a reading, a price or a line between two prices.
import { reading, eventsFor, tradesOf, allocations, series, recap, wall, kindOfBot, clock12, pct, money, dayName, count, plain } from './data.js';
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
    bought: ['Bought', AMBER], held: ['Holding', AMBER], waited: ['Waited', MUTED],
    sold: [b.soldPct == null ? 'Sold' : `Sold ${pct(b.soldPct)}`, b.soldPct == null ? AMBER : toneColour(b.soldPct)],
    kept: [`Holding ${r.target}%`, AMBER], resized: [`Size changed to ${r.target}%`, CYAN],
    missed: ['Run failed', RED], shut: ['Market closed', MUTED], norecord: ['No record', MUTED], notstarted: ['Not started', MUTED],
  }[r.outcome] ?? ['No record', MUTED];
}

/** Left monitor: why the bot acted, waited or could not decide, then its latest log lines. `upto` cuts the log short while a replay steps through it. */
export function drawScanner(canvas, r, events, date, upto = null) {
  const g = blank(canvas);
  const W = canvas.width;
  g.font = `600 30px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(`${r.name} \u00B7 ${dayName(date)}`, 36, 54);
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  g.textAlign = 'right';
  g.fillText(r.clock ? `log line ${r.clock} New York` : 'no log line', W - 36, 52);
  g.textAlign = 'left';
  const shown = upto == null ? events : events.slice(0, upto);
  const live = upto == null || upto >= events.length;
  const [word, colour] = live ? banner(r) : ['Replaying the log\u2026', MUTED];
  g.strokeStyle = colour;
  g.lineWidth = 4;
  g.strokeRect(36, 78, W - 72, 92);
  g.font = `600 54px ${SERIF}`;
  g.fillStyle = colour;
  g.fillText(word, 60, 144);
  g.font = `30px ${SANS}`;
  g.fillStyle = TEXT;
  let y = para(g, live ? r.headline : 'The lines below are this day\u2019s log, in the order they were written.', 36, 222, W - 72, 40, 3) + 6;
  if (r.meter && live) {
    const x0 = 36, w = W - 72;
    g.fillStyle = '#35285c';
    g.fillRect(x0, y, w, 22);
    g.fillStyle = JADE;
    g.fillRect(x0, y, w * 0.2, 22);
    g.fillStyle = ORANGE;
    g.fillRect(x0 + w * 0.8, y, w * 0.2, 22);
    g.fillStyle = TEXT;
    g.fillRect(x0 + w * r.meter.value - 3, y - 10, 6, 42);
    g.font = `20px ${SANS}`;
    g.fillStyle = MUTED;
    g.fillText('0 \u00B7 buy under 0.20', x0, y + 52);
    g.textAlign = 'right';
    g.fillText('sell over 0.80 \u00B7 1', x0 + w, y + 52);
    g.textAlign = 'left';
    g.font = `24px ${SANS}`;
    g.fillStyle = TEXT;
    g.fillText(r.meter.text, x0, y + 88);
    y += 112;
  }
  g.fillStyle = LINE;
  g.fillRect(36, y + 4, W - 72, 2);
  g.font = `600 22px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText('From the log, oldest first', 36, y + 40);
  y += 76;
  const room = Math.max(1, Math.floor((canvas.height - y + 20) / 36));
  g.font = `24px ${SANS}`;
  if (!shown.length) {
    g.fillStyle = MUTED;
    g.fillText(events.length ? '\u2026' : 'No log lines up to this day.', 36, y);
  }
  for (const e of shown.slice(-room)) {
    g.fillStyle = e.kind === 'failed' ? RED : e.today ? TEXT : MUTED;
    g.fillText(`${short(e.day)} ${e.clock ?? ''}`, 36, y);
    const text = lines(g, e.text, W - 72 - 230)[0];
    g.fillText(text.length < e.text.length ? `${text}\u2026` : text, 266, y);
    y += 36;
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
  sizing: 'Plotted: the target share of the book, as the job logged it.',
  calendar: 'Plotted: the days this bot held shares.',
};
export const NO_BARS = 'No price bars in the feed, so no price line is drawn.';

/** Right monitor: recorded daily values with a marker for each buy and each sale. Returns the markers, for taps. */
export function drawChart(canvas, m, selected = null) {
  const g = blank(canvas);
  const W = canvas.width, H = canvas.height;
  const marks = [];
  g.font = `600 30px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(`${m.name} \u00B7 ${m.symbol} \u00B7 one mark a day`, 36, 54);
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(`${short(m.from)} to ${short(m.to)}. ${NO_BARS}`, 36, 90);
  g.fillText(PLOTTED[m.kind], 36, 120);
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
    for (const [v, t] of [[0, '0'], [0.2, '0.20'], [0.8, '0.80'], [1, '1']]) g.fillText(t, x0 - 10, yOf(v) + 7);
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
      g.font = `600 20px ${SANS}`;
      g.fillStyle = toneColour(t.result_pct);
      g.textAlign = 'center';
      g.fillText(pct(t.result_pct), Math.max(x0 + 40, Math.min(x1 - 40, b.x)), b.y - 26 < y0 + 20 ? b.y + 42 : b.y - 26);
      g.textAlign = 'left';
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
  if (!m.trades.length && m.kind !== 'sizing') {
    g.font = `26px ${SANS}`;
    g.fillStyle = TEXT;
    g.textAlign = 'center';
    g.fillText('No finished trades up to this day.', (x0 + x1) / 2, (y0 + y1) / 2 + (m.kind === 'dip' ? 0 : 8));
    g.textAlign = 'left';
  }
  return marks;
}

const HEAT = { win: JADE, loss: RED, even: AMBER, ran: '#5d4fa0', failed: '#8a1d2c', missing: null, closed: null, notstarted: null, nofile: null, later: null };
const HEAT_WORDS = { win: 'sold for a win', loss: 'sold for a loss', even: 'sold even', ran: 'ran, no sale', failed: 'run failed', missing: 'no record', closed: 'market closed', notstarted: 'not started', nofile: 'not in the file', later: 'after the day shown' };

/** The results wall: finished trades, the activity grid, the ranking and the month so far. */
export function drawWall(canvas, w, rc, date, nextRun) {
  const g = blank(canvas);
  const W = canvas.width;
  g.font = `600 40px ${SERIF}`;
  g.fillStyle = TEXT;
  g.fillText(`${w.name} \u00B7 results up to ${dayName(date)}`, 44, 66);
  // left: the count, then the latest trades
  g.font = `600 64px ${SERIF}`;
  g.fillStyle = w.n ? TEXT : MUTED;
  g.fillText(w.sizer ? 'No sales by design' : w.n ? count(w.n, 'finished trade') : 'No completed trades', 44, 158);
  g.font = `26px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(w.sizer ? 'This bot changes its size; it has no rounds to count.' : w.n ? `${w.wins} won \u00B7 ${w.winShare.toFixed(1)}% of trades` : 'Nothing to count or rank yet. Run history is on the right.', 44, 200);
  let y = 262;
  g.font = `600 24px ${SANS}`;
  g.fillText(w.sizer ? '' : 'Latest finished trades', 44, y);
  g.font = `26px ${SANS}`;
  for (const t of w.recent) {
    y += 42;
    g.fillStyle = MUTED;
    g.fillText(`${short(t.entry_day)} to ${short(t.exit_day)}`, 44, y);
    g.fillStyle = toneColour(t.result_pct);
    g.fillText(pct(t.result_pct), 330, y);
    g.fillStyle = MUTED;
    g.fillText(count(t.held_days, 'day'), 470, y);
  }
  y = 520;
  g.font = `600 24px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText('Average per finished trade, bots that trade in rounds', 44, y);
  g.font = `26px ${SANS}`;
  if (!w.rankings.length) g.fillText('No finished trades to rank.', 44, y + 42);
  w.rankings.forEach((r, i) => {
    g.fillStyle = r.name === w.name ? TEXT : MUTED;
    g.fillText(`${i + 1}. ${r.name}`, 44, y + 42 + i * 40);
    g.fillStyle = toneColour(r.avg);
    g.fillText(pct(r.avg), 330, y + 42 + i * 40);
    g.fillStyle = MUTED;
    g.fillText(count(r.trades, 'trade'), 470, y + 42 + i * 40);
  });
  g.font = `22px ${SANS}`;
  g.fillStyle = MUTED;
  const [nr, cond] = String(nextRun).split(', if ');
  g.fillText(`Next daily run: ${nr}`, 44, 734);
  if (cond) g.fillText(`if ${cond}`, 44, 762);
  // right: eight weeks of weekdays
  const hx = 660, hy = 130, cw = 56, ch = 30;
  g.font = `600 24px ${SANS}`;
  g.fillText('Last eight weeks, Monday to Friday', hx, 110);
  w.weeks.forEach((row, r) => row.forEach((c, i) => {
    const x = hx + i * (cw + 6), yy = hy + r * (ch + 5);
    if (HEAT[c.kind]) {
      g.fillStyle = HEAT[c.kind];
      g.fillRect(x, yy, cw, ch);
    } else if (c.kind !== 'later' && c.kind !== 'nofile') {
      g.strokeStyle = c.kind === 'missing' ? MUTED : LINE;
      g.lineWidth = c.kind === 'missing' ? 2 : 1;
      g.setLineDash(c.kind === 'missing' ? [5, 4] : []);
      g.strokeRect(x + 1, yy + 1, cw - 2, ch - 2);
      g.setLineDash([]);
    }
    if (c.kind === 'failed') {
      g.fillStyle = TEXT;
      g.font = `600 22px ${SANS}`;
      g.fillText('!', x + cw / 2 - 3, yy + 23);
    }
  }));
  g.font = `19px ${SANS}`;
  g.fillStyle = MUTED;
  const lx = hx + 5 * (cw + 6) + 16;
  ['green: sold at a gain', 'red: sold at a loss', 'violet: ran, no sale', '!  the run failed', 'dashed: no record', 'outline: closed,', 'or not started yet'].forEach((line, i) => g.fillText(line, lx, hy + 22 + i * 30));
  // right, below: the month so far, one bar a day
  const bx = 660, bw = W - bx - 44, by = 640, bh = 110;
  g.font = `600 24px ${SANS}`;
  g.fillStyle = MUTED;
  g.fillText(`${dayName(`${rc.month}-01`, { month: 'long', year: 'numeric' })} so far, a day a bar`, bx, 470);
  g.font = `22px ${SANS}`;
  g.fillText(rc.sales ? `${count(rc.sales, 'sale')} add up to ${pct(rc.total)}. Not account growth.` : 'No sales this month up to this day.', bx, 502);
  g.fillText('Bars are percent per finished trade.', bx, 530);
  const big = Math.max(0.5, ...rc.days.map((d) => Math.abs(d.pct ?? 0)));
  const step = bw / Math.max(rc.days.length, 1);
  g.fillStyle = LINE;
  g.fillRect(bx, by, bw, 2);
  rc.days.forEach((d, i) => {
    const x = bx + i * step + 2, w2 = Math.max(4, step - 4);
    if (d.kind === 'sold') {
      const h = Math.max(4, (Math.abs(d.pct) / big) * (bh - 20));
      g.fillStyle = toneColour(d.pct);
      g.fillRect(x, d.pct >= 0 ? by - h : by + 2, w2, h);
      if (rc.best && d.date === rc.best.date) {
        g.strokeStyle = TEXT;
        g.lineWidth = 3;
        g.strokeRect(x - 2, (d.pct >= 0 ? by - h : by) - 2, w2 + 4, h + 6);
      }
    } else if (d.kind === 'flat') {
      g.fillStyle = '#5d4fa0';
      g.fillRect(x, by - 3, w2, 8);
    } else if (d.kind === 'failed') {
      g.fillStyle = RED;
      g.font = `600 20px ${SANS}`;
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
  g.fillText(rc.best ? `Best day: ${dayName(rc.best.date)}, ${pct(rc.best.pct)}` : 'flat tick: ran, no sale \u00B7 dashed: no record \u00B7 ! failed', bx, 760);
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
export function receipt(t, b, { onClose = null, heading = 'Receipt' } = {}) {
  const why = /^(month-end|closed|time stop)/.test(t.close_reason) ? plain(t.close_reason) : t.close_reason;
  const rows = [
    ['Strategy', `${b.name} \u00B7 ${KIND_WORDS[kindOfBot(b)]}`],
    ['Instrument', t.symbol],
    ['Signal read from', 'not recorded on the trade'],
    ['Side', 'Bought, then sold'],
    ['Shares', String(t.qty)],
    ['Bought', `${dayName(t.entry_day)} at ${money(t.entry_px)}`],
    ['Sold', `${dayName(t.exit_day)} at ${money(t.exit_px)}`],
    ['Held', count(t.held_days, 'market day')],
    ['Why it closed', why],
  ];
  return el('article', { class: 'receipt', 'data-key': t.key ?? null },
    el('h3', {}, heading),
    facts(rows, ''),
    el('p', { class: `result ${tone(t.result_pct)}` },
      el('span', {}, t.result_pct > 0 ? 'Won' : t.result_pct < 0 ? 'Lost' : 'Even'),
      el('strong', {}, pct(t.result_pct))),
    onClose && el('button', { type: 'button', class: 'slip-close', 'data-focus': 'slip-close', onclick: onClose }, 'Close receipt'));
}

/** A sizing bot has no sale to write up: its record is the target before and the target it proposed. */
function allocationSlip(a, b, onClose) {
  const rows = [
    ['Strategy', `${b.name} \u00B7 ${KIND_WORDS.sizing}`],
    ['Instrument', b.symbol],
    ['Day', dayName(a.day)],
    ['Target before', a.previous ? `${a.previous.target}% of the book, written ${dayName(a.previous.day)}` : 'none on record'],
    ['Target proposed', `${a.target}% of the book`],
    ['Change', !a.previous ? 'first target on record' : a.target === a.previous.target ? 'no change' : `${a.target > a.previous.target ? 'up' : 'down'} ${Math.abs(a.target - a.previous.target)} points`],
    ['The log says', a.said],
    ['Source', `Log line written ${clock12(a.time)} New York time`],
  ];
  return el('article', { class: 'receipt', 'data-key': a.key },
    el('h3', {}, 'Allocation record'),
    facts(rows, ''),
    el('p', { class: 'small-ink' }, 'A proposal only: the dry run sends no orders.'),
    onClose && el('button', { type: 'button', class: 'slip-close', 'data-focus': 'slip-close', onclick: onClose }, 'Close record'));
}

function gauge(m) {
  const needle = el('i');
  needle.style.left = `${Math.max(0, Math.min(1, m.value)) * 100}%`;
  return el('div', {}, el('span', { class: 'gauge', role: 'img', 'aria-label': m.text }, needle), el('p', { class: 'small' }, `${m.text}. Buys under 0.20, sells over 0.80.`));
}

/** The side panel while inside a tower. `on` holds the actions; `has3d` is false when the room could not be drawn. */
export function towerPanel({ data, states, starts, index, botId, tab, slip, span, has3d, nextRun, replaying, on }) {
  const s = states[index];
  const b = s.bots.find((x) => x.id === botId);
  const r = reading(data, s, botId, starts);
  const kind = r.kind;
  const tabs = el('div', { class: 'tabs', role: 'group', 'aria-label': 'Where to look in the room' },
    ...TABS.filter(([id]) => has3d || id !== 'side').map(([id, name]) => el('button', { type: 'button', 'data-focus': `tab-${id}`, 'aria-pressed': String(tab === id), onclick: () => on.tab(id) }, name)));
  const [word] = banner(r);
  const lead = el('div', { class: 'lead', 'data-what': r.what === 'missed' ? 'failed' : r.outcome },
    el('strong', {}, word), el('p', {}, r.headline));
  if (tab === 'room' || tab === 'side') {
    const about = { dip: 'This desk is about two lines: buy under 0.20, sell over 0.80. The rail on the desk shows where the day\u2019s close sat.', calendar: 'This desk is about the calendar: the five blocks on the desk are the month\u2019s last five market days, lit while it holds.', sizing: 'This desk is about how much to hold: the tube on the desk is filled to the target share of the book.' }[kind];
    return [tabs, lead,
      el('button', { type: 'button', class: 'primary', 'data-focus': 'replay', disabled: replaying || !r.time, onclick: on.replay }, replaying ? 'Replaying\u2026' : 'Replay the recorded decision'),
      el('p', { class: 'small' }, r.time ? `Steps through this day\u2019s log lines for ${b.name}, in the order they were written. The desk button does the same.` : 'Nothing to replay: the log has no line for this day.'),
      el('p', { class: 'small' }, about),
      el('ul', { class: 'roster' },
        el('li', {}, el('button', { type: 'button', 'data-focus': 'go-scanner', onclick: () => on.tab('scanner') }, el('strong', {}, 'Left monitor: scanner'), el('span', {}, 'why it acted or waited'))),
        el('li', {}, el('button', { type: 'button', 'data-focus': 'go-chart', onclick: () => on.tab('chart') }, el('strong', {}, 'Right monitor: chart'), el('span', {}, kind === 'sizing' ? 'targets and records' : 'trades and receipts'))),
        el('li', {}, el('button', { type: 'button', 'data-focus': 'go-results', onclick: () => on.tab('results') }, el('strong', {}, 'Results wall'), el('span', {}, 'counts, run history, the month')))),
      el('p', { class: 'small' }, r.clock ? `The wall clock shows ${r.clock}, when this day\u2019s last log line was written. The log keeps time to the minute.` : 'The wall clock has no hands: the log has no line for this day.'),
    ];
  }
  if (tab === 'scanner') {
    const events = eventsFor(data, botId, s.date, 40);
    return [tabs, lead,
      r.meter ? gauge(r.meter) : null,
      facts(r.rows),
      el('h3', {}, 'Event history'),
      el('p', { class: 'small' }, 'Every line is from the bot\u2019s own log, oldest first. Nothing is added between lines.'),
      events.length
        ? el('ol', { class: 'events' }, ...events.map((e) => el('li', { 'data-kind': e.kind, class: e.today ? 'today' : '' }, el('time', {}, `${short(e.day)}${e.clock ? `, ${e.clock}` : ''}`), el('span', {}, e.kind === 'failed' ? 'Broken run: ' : e.kind === 'shut' ? 'Idle market: ' : '', e.text))))
        : el('p', { class: 'empty' }, 'No log lines up to this day.'),
    ];
  }
  if (tab === 'chart') {
    const m = chartModel(data, states, index, botId, span, starts);
    const picked = m.trades.find((t) => t.key === slip) ?? m.allocs.find((a) => a.key === slip) ?? null;
    const select = el('select', { id: 'span', 'data-focus': 'span', onchange: (e) => on.span(Number(e.target.value)) },
      ...SPANS.map(([n, name]) => el('option', { value: n, selected: n === span ? '' : null }, name)));
    const out = [tabs,
      facts([['Instrument', m.symbol], ['Days shown', `${dayName(m.from)} to ${dayName(m.to)}`], ['Resolution', 'One mark a day']]),
      el('label', { class: 'field', for: 'span' }, el('span', {}, 'Range'), select),
      el('p', { class: 'small' }, `${NO_BARS} ${PLOTTED[kind]}`),
    ];
    if (!has3d) {
      const canvas = el('canvas', { class: 'chart-flat', width: 1024, height: 640, role: 'img', 'aria-label': `${PLOTTED[kind]} The records are listed below.` });
      drawChart(canvas, m, slip);
      out.push(canvas);
    }
    if (picked) out.push(picked.key.startsWith('a') ? allocationSlip(picked, b, () => on.slip(null)) : receipt(picked, b, { onClose: () => on.slip(null) }));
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
  return [tabs,
    el('div', { class: 'stat' }, el('strong', {}, w.sizer ? 'No sales by design' : w.n ? count(w.n, 'finished trade') : 'No completed trades'),
      el('span', {}, w.sizer ? 'It changes its size; there are no rounds to count.' : w.n ? `${w.wins} won, ${w.winShare.toFixed(1)}% of trades, up to ${dayName(s.date)}` : `Nothing to count up to ${dayName(s.date)}.`)),
    el('h3', {}, 'Recent trades'),
    w.recent.length
      ? el('ul', { class: 'records' }, ...w.recent.map((t) => el('li', {}, el('button', { type: 'button', 'data-focus': `r-${t.key}`, onclick: () => on.slip(t.key, true) }, el('strong', {}, `${short(t.entry_day)} to ${short(t.exit_day)}`), el('span', { class: tone(t.result_pct) }, pct(t.result_pct))))))
      : el('p', { class: 'empty' }, w.sizer ? 'None: see the allocation records on the chart monitor.' : 'None yet.'),
    el('h3', {}, 'Worker activity'),
    el('p', { class: 'small' }, 'The last eight weeks, Monday to Friday, oldest week first. Tap a day to replay it here.'),
    el('div', { class: 'heatgrid' }, ...w.weeks.flat().map(cell)),
    el('p', { class: 'small legend' }, '\u25B2 won \u00B7 \u25BC lost \u00B7 \u25A0 even \u00B7 filled: ran, no sale \u00B7 ! failed \u00B7 ? no record \u00B7 outline: closed, not started or not in the file'),
    el('h3', {}, `${dayName(`${rc.month}-01`, { month: 'long', year: 'numeric' })} so far`),
    el('p', { class: 'small' }, `One bar a day: percent per finished trade, added up for the day. ${rc.sales ? `${count(rc.sales, 'sale')} add up to ${pct(rc.total)}.` : 'No sales this month up to this day.'} This is not how much the pretend book grew.`),
    el('div', { class: 'bars' }, ...rc.days.map(bar)),
    el('p', { class: 'small' }, `${count(rc.flat, 'day')} ran without a sale, ${rc.failed} failed, ${rc.missing} with no record, ${rc.closed} closed. A flat tick is a day it ran; a dashed box is a day with no record.`),
    rc.best
      ? el('button', { type: 'button', 'data-focus': 'best', onclick: () => on.best(rc.best.index) }, `Best day: ${dayName(rc.best.date)}, ${pct(rc.best.pct)}. Show its evidence`)
      : el('p', { class: 'empty' }, 'No best day: nothing was sold this month up to this day.'),
    el('h3', {}, 'Ranking'),
    el('p', { class: 'small' }, 'Bots that trade in rounds, by average percent per finished trade. Few trades each, so the order means little yet.'),
    w.rankings.length
      ? el('ol', { class: 'rank' }, ...w.rankings.map((x) => el('li', { class: x.id === botId ? 'me' : '' }, el('strong', {}, x.name), el('span', { class: tone(x.avg) }, pct(x.avg)), el('em', {}, count(x.trades, 'trade')))))
      : el('p', { class: 'empty' }, 'No finished trades to rank.'),
    el('h3', {}, 'Milestones'),
    facts(w.milestones.map((x) => [x.label, x.date ? dayName(x.date) : 'not yet'])),
    el('h3', {}, 'Next scheduled run'),
    el('p', {}, nextRun),
    el('p', { class: 'small' }, 'From today\u2019s clock, not from the day being replayed.'),
  ];
}
