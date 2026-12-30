// Loading and replay logic. No DOM and no 3D in here, so it can be checked on its own.

export const LOT_ID = 'lot';

export async function loadData(fetchFn = fetch) {
  const live = await fetchFn('data/live.json', { cache: 'no-store' });
  // Only "file is not there" falls back to the sample. A broken or unreadable
  // live file is an error, never quietly replaced by made-up numbers.
  if (live.status !== 404) return { data: await readJson(live, 'data/live.json'), source: 'live' };
  const sample = await fetchFn('data/sample.json', { cache: 'no-store' });
  return { data: await readJson(sample, 'data/sample.json'), source: 'sample' };
}

async function readJson(res, name) {
  if (!res.ok) throw new Error(`${name} could not be read (status ${res.status}).`);
  let data;
  try {
    data = await res.json();
  } catch {
    throw new Error(`${name} is not valid JSON.`);
  }
  for (const key of ['bots', 'trades', 'thoughts', 'days']) {
    if (!Array.isArray(data?.[key])) throw new Error(`${name} is missing the "${key}" list.`);
  }
  if (!data.bots.length || !data.days.length || !data.gate) throw new Error(`${name} has no bots, days or progress.`);
  check(data, name);
  return data;
}

export const BOT_IDS = ['ibs-qqq', 'ibs-spy', 'month-tlt', 'vol-spy'];
const STATES = ['holding', 'sold', 'watching', 'resting', 'missed', 'shut', 'norecord'];
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Every field the screens read must be there and be the right kind, or the file is refused whole.
 *  A wrong or missing figure must never be drawn as 0.00% or as a loss. */
export function check(data, name = 'data') {
  const bad = (what) => {
    throw new Error(`${name} cannot be shown: ${what}.`);
  };
  const num = (v) => typeof v === 'number' && Number.isFinite(v);
  const str = (v) => typeof v === 'string' && v.length > 0;
  // the same floor loadData asks for, so a refresh can never swap a good screen for an empty one
  for (const key of ['bots', 'trades', 'thoughts', 'days']) if (!Array.isArray(data?.[key])) bad(`the "${key}" list is missing`);
  if (!data.bots.length || !data.days.length || !data.gate) bad('it has no bots, days or progress');
  if (!str(data.generated_et) || !DAY.test(data.generated_et.slice(0, 10))) bad('the time it was written is missing');
  if (!num(data.book_usd)) bad('the book size is not a number');
  if (!num(data.gate.trades) || !num(data.gate.needed) || data.gate.needed <= 0) bad('the trade count is missing');
  const seen = new Set();
  data.bots.forEach((b) => {
    if (!BOT_IDS.includes(b?.id) || seen.has(b.id)) bad(`bot "${b?.id}" is unknown or listed twice`);
    seen.add(b.id);
    if (![b.name, b.symbol, b.rule].every(str)) bad(`bot ${b.id} has no name, symbol or rule`);
    if (!STATES.includes(b.state)) bad(`bot ${b.id} has an unknown state`);
    if (![b.trades, b.wins, b.sum_pct, b.held_qty, b.held_days].every(num)) bad(`bot ${b.id} has a figure that is not a number`);
    if (b.entry_px !== null && !num(b.entry_px)) bad(`bot ${b.id} has an unreadable entry price`);
    if (b.note !== null && typeof b.note !== 'string') bad(`bot ${b.id} has an unreadable note`);
  });
  data.trades.forEach((t, i) => {
    if (!seen.has(t?.bot)) bad(`trade ${i + 1} belongs to no bot`);
    if (!DAY.test(t.entry_day) || !DAY.test(t.exit_day) || t.exit_day < t.entry_day) bad(`trade ${i + 1} has unreadable dates`);
    if (![t.entry_px, t.exit_px, t.qty, t.held_days, t.result_pct].every(num)) bad(`trade ${i + 1} has a figure that is not a number`);
    if (!str(t.symbol) || !str(t.close_reason)) bad(`trade ${i + 1} has no symbol or reason`);
  });
  data.thoughts.forEach((t, i) => {
    if (!seen.has(t?.bot) || !str(t.text) || !DAY.test(String(t.time_et).slice(0, 10))) bad(`log line ${i + 1} is unreadable`);
  });
  if (data.holds !== undefined) {
    if (!Array.isArray(data.holds)) bad('the list of holdings is unreadable');
    data.holds.forEach((h, i) => {
      if (!seen.has(h?.bot) || !DAY.test(h.entry_day) || !(h.end_day === null || DAY.test(h.end_day)) || !num(h.qty) || !num(h.entry_px)) bad(`holding ${i + 1} is unreadable`);
    });
  }
  data.days.forEach((d, i) => {
    if (!DAY.test(d?.date) || !num(d.result_pct)) bad(`day ${i + 1} is unreadable`);
    if (i && d.date <= data.days[i - 1].date) bad('the days are out of order');
  });
}

export const isSample = (data, source) => source !== 'live' || data.mode !== 'paper';

const thoughtOn = (data, botId, date) =>
  data.thoughts.filter((t) => t.bot === botId && String(t.time_et).startsWith(date)).at(-1)?.text ?? null;

const isShut = (text) => /market (is )?shut/i.test(text ?? '');
const isMissed = (text) => /^(ERROR|MISSED)\b/i.test(text ?? '');
const targetIn = (text) => {
  const m = /target (\d+(?:\.\d+)?)%/i.exec(text ?? '');
  return m ? Number(m[1]) : null;
};

/** Market sessions after `from` up to `to`: weekdays, less the days this file itself marks as shut. */
function sessionsBetween(data, from, to) {
  const shut = new Set(data.days.filter((_, i) => shutDay(data, i)).map((d) => d.date));
  let n = 0;
  for (const d = new Date(`${from}T12:00:00Z`); ; ) {
    d.setUTCDate(d.getUTCDate() + 1);
    const iso = d.toISOString().slice(0, 10);
    if (iso > to) return n;
    if (d.getUTCDay() % 6 && !shut.has(iso)) n += 1;
  }
}

export function shutDay(data, index) {
  const date = data.days[index].date;
  const mine = data.thoughts.filter((t) => String(t.time_et).startsWith(date));
  return mine.length > 0 && mine.every((t) => isShut(t.text));
}

/** Everything the screen needs for one bot as of the end of day `index`. Nothing later leaks in. */
export function botAt(data, bot, index) {
  const date = data.days[index].date;
  const latest = index === data.days.length - 1;
  const past = data.trades.filter((t) => t.bot === bot.id && t.exit_day <= date);
  const lastTrade = [...past].sort((a, b) => a.exit_day.localeCompare(b.exit_day)).at(-1) ?? null;
  const text = thoughtOn(data, bot.id, date);
  const sessions = data.days.map((_, i) => i).filter((i) => !shutDay(data, i));
  const pos = sessions.filter((i) => i <= index).length - 1;

  // a sizing bot changes how much it holds; it never has finished trades to count
  const sizer = data.thoughts.some((t) => t.bot === bot.id && targetIn(t.text) !== null) || targetIn(bot.note) !== null;
  // the last target it wrote down by this day, so a failed or shut day does not look like "nothing held"
  const lastTarget = data.thoughts
    .filter((t) => t.bot === bot.id && String(t.time_et).slice(0, 10) <= date && targetIn(t.text) !== null)
    .map((t) => targetIn(t.text))
    .at(-1) ?? null;

  // A position: either a trade that closes later, or the one still open today.
  let position = null;
  const closing = data.trades.find((t) => t.bot === bot.id && t.entry_day <= date && date < t.exit_day);
  // The feed lists every stretch a bot held shares, by date, so a day with no log line cannot shift it.
  const hold = Array.isArray(data.holds)
    ? data.holds.find((h) => h.bot === bot.id && h.entry_day <= date && (h.end_day === null || date < h.end_day))
    : null;
  if (hold) {
    position = { days: sessionsBetween(data, hold.entry_day, date), entry_px: hold.entry_px, qty: hold.qty, entry_day: hold.entry_day };
  } else if (Array.isArray(data.holds)) {
    position = null;
  } else if (closing) {
    const entryPos = sessions.findIndex((i) => data.days[i].date === closing.entry_day);
    position = { days: entryPos >= 0 ? pos - entryPos : null, entry_px: closing.entry_px, qty: closing.qty, entry_day: closing.entry_day };
  } else if (bot.held_qty > 0 && !sizer) {
    // held_qty, not today's state: a bot still owns its shares on a shut or missed day
    const entryPos = sessions.length - 1 - bot.held_days;
    if (latest || pos >= entryPos) {
      position = {
        days: pos - entryPos,
        entry_px: bot.entry_px,
        qty: bot.held_qty,
        entry_day: entryPos >= 0 ? data.days[sessions[entryPos]].date : null,
      };
    }
  }

  const soldToday = past.filter((t) => t.exit_day === date);
  const soldPct = soldToday.length ? round2(soldToday.reduce((s, t) => s + t.result_pct, 0)) : null;
  const ibs = /IBS (\d\.\d+)/.exec(text ?? '');
  const target = targetIn(latest ? bot.note : text);

  let state;
  if (isShut(text)) state = 'shut';
  else if (isMissed(text)) state = 'missed';
  else if (soldToday.length) state = 'sold';
  else if (position || target !== null) state = 'holding';
  else if (/window is close/i.test(text ?? '') || (ibs && Number(ibs[1]) < 0.3)) state = 'watching';
  else if (text) state = 'resting';
  else state = 'norecord';

  const out = {
    id: bot.id,
    name: bot.name,
    symbol: bot.symbol,
    rule: bot.rule,
    sizer,
    lastTarget,
    state,
    position,
    target,
    soldPct,
    note: text,
    lastTrade,
    trades: past.length,
    wins: past.filter((t) => t.result_pct > 0).length,
    sum: round2(past.reduce((s, t) => s + t.result_pct, 0)),
  };
  // On the newest day the feed's own word wins over anything worked out here.
  if (latest) {
    Object.assign(out, { state: bot.state, trades: bot.trades, wins: bot.wins, sum: bot.sum_pct, note: bot.note });
    if (!(bot.held_qty > 0) || sizer) out.position = null;
    else if (out.position) out.position.days = bot.held_days;
  }
  return out;
}

export function stateAt(data, index) {
  const bots = data.bots.map((b) => botAt(data, b, index));
  return {
    index,
    date: data.days[index].date,
    latest: index === data.days.length - 1,
    shut: shutDay(data, index) || bots.every((b) => b.state === 'shut'),
    dayResult: data.days[index].result_pct,
    sum: round2(bots.reduce((s, b) => s + b.sum, 0)),
    bots,
  };
}

// ---- run history: one derivation for the operations board, the dispatcher and the masts in the scene ----

/** Up to `n` weekdays ending at day `index`, oldest first, less the days the file marks as shut.
 *  `day` is null for a weekday the file has no entry for: a gap, never guessed at. */
export function lastWeekdays(states, index, n = 10) {
  const known = new Map(states.slice(0, index + 1).map((d) => [d.date, d]));
  const recent = [];
  for (const d = new Date(`${states[index].date}T12:00:00Z`); recent.length < n && d.toISOString().slice(0, 10) >= states[0].date; d.setUTCDate(d.getUTCDate() - 1)) {
    const date = d.toISOString().slice(0, 10);
    const day = known.get(date) ?? null;
    if (d.getUTCDay() % 6 && !day?.shut) recent.unshift({ date, day });
  }
  return recent;
}

/** What one bot did on each of those days: its state, or 'norecord' when the log has no line. */
export const runOf = (recent, botId) => recent.map(({ day }) => {
  const x = day?.bots.find((y) => y.id === botId);
  return !x || x.note == null ? 'norecord' : x.state;
});

/** Weekdays before `newest` with no line for this bot, counted only after its first line ever: before that it had not started.
 *  By date, not by position: when the newest day is shut it is not in `recent`, and the last open weekday must still count. */
export function gapsBefore(data, recent, botId, newest) {
  const first = data.thoughts.filter((t) => t.bot === botId).map((t) => String(t.time_et).slice(0, 10)).sort()[0];
  if (!first) return 0;
  const run = runOf(recent, botId);
  return recent.filter((r, i) => r.date < newest && r.date > first && run[i] === 'norecord').length;
}

/** Finished dip-buyer trades up to a day, oldest first: what the judge counts. */
export const dipTrades = (data, date) =>
  data.trades.filter((t) => t.bot.startsWith('ibs-') && t.exit_day <= date).sort((a, b) => a.exit_day.localeCompare(b.exit_day));

const listOf = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`);

/** One day in a sentence or two, built only from that day's log lines. It claims nothing the log does not say:
 *  a bot with no line is a gap even if it still holds shares, and the quiet-day sentence needs every bot's word. */
export function brief(s) {
  if (s.shut) return 'The market was closed. Nothing was bought or sold.';
  const names = (list) => listOf(list.map((b) => b.name));
  const kind = (b) => (b.note == null ? 'norecord' : b.state); // the same test the masts and the operations board use
  const pick = (k) => s.bots.filter((b) => kind(b) === k);
  const [missed, gone, shut, sold] = ['missed', 'norecord', 'shut', 'sold'].map(pick);
  // the sum ran but the message to the owner did not get out: the page counts that run as failed, and says why
  const undelivered = missed.filter((b) => /alert could not be delivered/i.test(b.note));
  const failed = missed.filter((b) => !undelivered.includes(b));
  const bought = s.bots.filter((b) => kind(b) === 'holding' && !b.sizer && b.position?.days === 0);
  const resized = s.bots.filter((b) => b.sizer && kind(b) === 'holding' && /size changed/i.test(b.note));
  const clean = s.bots.length - missed.length - gone.length - shut.length;
  const out = [clean === s.bots.length ? `All ${s.bots.length} bots ran without a fault.` : `${clean} of ${count(s.bots.length, 'bot')} ran without a fault.`];
  if (failed.length) out.push(`${names(failed)} had a failed or missed run.`);
  for (const b of undelivered) out.push(`${b.name}'s run counts as failed: a size change is due but the alert could not be delivered.`);
  if (gone.length) out.push(`No line in the log for ${names(gone)}.`);
  if (shut.length) out.push(`${names(shut)} logged the market as shut.`);
  for (const b of sold) out.push(b.soldPct == null ? `${b.name} sold.` : b.soldPct === 0 ? `${b.name} sold even.` : `${b.name} sold for a ${b.soldPct > 0 ? 'win' : 'loss'} of ${pct(b.soldPct)}.`);
  if (bought.length) out.push(`${names(bought)} bought.`);
  for (const b of resized) out.push(b.target == null ? `${b.name} changed its size.` : `${b.name} changed its size to ${b.target}%.`);
  if (clean === s.bots.length && !sold.length && !bought.length && !resized.length) out.push('No buy counted today, and nothing added to the pay book.'); // only what this page counted, never "nothing happened"
  return out.join(' ');
}

export const round2 = (n) => Math.round((n + Number.EPSILON) * 100) / 100;

// ---- plain words ----

export const pct = (n) => (n > 0 ? `+${n.toFixed(2)}%` : n < 0 ? `\u2212${Math.abs(n).toFixed(2)}%` : '0.00%');
export const money = (n) => (n == null ? 'not recorded' : `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
export const dayName = (iso, opts = { weekday: 'short', month: 'short', day: 'numeric' }) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { ...opts, timeZone: 'UTC' });
export const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

export function stateWords(b) {
  switch (b.state) {
    case 'holding':
      if (b.target !== null) return `Holding ${b.target}% in ${b.symbol}`;
      if (b.position?.days === 0) return 'Bought today';
      return b.position?.days > 0 ? `Holding ${count(b.position.days, 'day')}` : 'Holding';
    case 'sold':
      return b.soldPct == null ? 'Sold today' : `Sold today: ${b.soldPct > 0 ? 'win' : b.soldPct < 0 ? 'loss' : 'even'} ${pct(b.soldPct)}`;
    case 'watching':
      return 'Watching: close to a buy';
    case 'missed':
      return 'Missed: the run failed';
    case 'shut':
      return 'Market shut';
    case 'resting':
      return 'Resting: nothing held';
    default:
      return 'No record for this day';
  }
}

/** The log lines use the bot's own shorthand; say the same thing in everyday words. */
export function plain(text) {
  if (!text) return 'Nothing written down for this day.';
  let m;
  if (/no room to buy/i.test(text)) return 'It wanted to buy, but no money was free, so it did not.';
  if (/closed near the low/i.test(text)) return 'Finished near the bottom of its day, so it bought.';
  if (/closed near the high/i.test(text)) return 'Finished near the top of its day, so it sold.';
  if ((m = /time stop: held (\d+)/i.exec(text))) return `Sold because it had been held ${m[1]} days, the limit.`;
  if (/^holding \(IBS/i.test(text)) return 'Still holding. Not strong enough yet to sell.';
  if (/^no signal/i.test(text)) return 'No buy signal today.';
  if (/out at the month's last close/i.test(text)) return "Sold at the month's last close.";
  if ((m = /^target (\d+)% in (\w+): (.+)$/i.exec(text))) return `Target is ${m[1]}% in ${m[2]}: ${m[3]}.`;
  if (/market shut/i.test(text)) return 'The market was closed.';
  if ((m = /^(?:ERROR|MISSED):?\s*(.*)$/i.exec(text))) {
    // a reason that already says the run failed is not said twice
    if (/run failed/i.test(m[1])) return `${m[1][0].toUpperCase()}${m[1].slice(1)}.`;
    return `The run failed: ${m[1] || 'no reason was written down'}.`;
  }
  const t = text.replace(/^month-end: /i, 'Month-end: ');
  return t.charAt(0).toUpperCase() + t.slice(1) + (/[.!?]$/.test(t) ? '' : '.');
}

// ---- one derivation each for the timeline, the judging board, the failure notice and the tower rooms ----

/** The day each bot wrote its first log line. Before that day it had not started, which is not a gap. */
export const startDays = (data) => Object.fromEntries(data.bots.map((b) => [b.id, data.thoughts.filter((t) => t.bot === b.id).map((t) => String(t.time_et).slice(0, 10)).sort()[0] ?? null]));

const kindOf = (b) => (b.note == null ? 'norecord' : b.state);

/** One timeline tile. The result (was anything sold, and for how much) and the run health (who failed, who left no line)
 *  are worked out apart, so a failure never hides a sale and a missing line never reads as "no sale". */
export function dayMark(s, starts, botId = null) {
  const none = { result: null, tone: null, failed: [], missing: [], sold: [] };
  if (s.shut) return { ...none, kind: 'closed', icon: '\u25CB', text: 'closed', detail: 'The market was closed.' };
  const active = s.bots.filter((b) => (!botId || b.id === botId) && starts[b.id] && starts[b.id] <= s.date);
  if (!active.length) {
    const text = botId ? 'not started' : 'no record';
    return { ...none, kind: 'none', icon: '?', text, detail: botId ? 'This bot had not written its first log line yet.' : 'No bot had written a log line yet.' };
  }
  const pick = (k) => active.filter((b) => kindOf(b) === k);
  const [sold, failed, missing, shut] = ['sold', 'missed', 'norecord', 'shut'].map(pick);
  const ran = active.length - failed.length - missing.length - shut.length;
  const sum = round2(sold.reduce((n, b) => n + (b.soldPct ?? 0), 0));
  const names = (list) => listOf(list.map((b) => b.name));
  const tone = sold.length ? (sum > 0 ? 'win' : sum < 0 ? 'loss' : 'flat') : null;
  const result = sold.length ? pct(sum) : ran ? (botId ? 'ran' : 'no sale') : shut.length && !failed.length && !missing.length ? 'logged shut' : null;
  const icon = sold.length ? (sum > 0 ? '\u25B2' : sum < 0 ? '\u25BC' : '\u25A0') : failed.length ? '!' : missing.length && !ran ? '?' : '\u00B7';
  const kind = sold.length ? tone : failed.length && !ran ? 'failed' : missing.length && !ran ? 'none' : 'ran';
  const parts = [];
  for (const b of sold) parts.push(`${b.name} sold ${b.soldPct === 0 ? 'even, 0.00%' : `for ${pct(b.soldPct)}`}.`);
  if (failed.length) parts.push(`Run failed: ${names(failed)}.`);
  if (missing.length) parts.push(`No line in the log: ${names(missing)}.`);
  if (shut.length) parts.push(`Logged the market as shut: ${names(shut)}.`);
  const quiet = active.filter((b) => !sold.includes(b) && !failed.includes(b) && !missing.includes(b) && !shut.includes(b));
  if (quiet.length) parts.push(`Ran without a sale: ${names(quiet)}.`);
  return { kind, icon, text: result ?? (failed.length ? 'run failed' : 'no record'), result, tone, sold, failed, missing, detail: parts.join(' ') };
}

/** The six lines the dip buyers must pass, as of a day. Devin's rule for the worst fall is strictly under 15%.
 *  The bot's own check (desk/ibs.py pass_bar) accepts a fall that rounds to 15.00% or less, so a fall of
 *  15.00% is in dispute: it is flagged and gets no verdict here. */
export function gate(data, date) {
  const mine = dipTrades(data, date);
  const n = mine.length;
  const need = data.gate.needed;
  const won = mine.filter((t) => t.result_pct > 0);
  const gain = won.reduce((x, t) => x + t.result_pct, 0);
  const lost = -mine.filter((t) => t.result_pct < 0).reduce((x, t) => x + t.result_pct, 0);
  let total = 0, eq = 1, peak = 1, worst = 0;
  for (const t of mine) {
    total += t.result_pct;
    eq *= 1 + t.result_pct / 100;
    peak = Math.max(peak, eq);
    worst = Math.min(worst, eq / peak - 1);
  }
  const drop = -100 * worst; // not rounded: a fall a hair over the line must not round down onto it
  const shown = Math.round(drop * 100) / 100;
  const avg = n ? Math.floor((100 * total) / n + 1e-9) / 100 : 0;
  const winShare = n ? Math.floor((1000 * won.length) / n) / 10 : 0; // cut, never rounded up
  const perLost = lost ? Math.floor((100 * gain) / lost + 1e-9) / 100 : 0;
  const none = 'no completed trades';
  const ok = (v) => (v ? 'pass' : 'fail');
  // the bot's own check rounds to two places and accepts 15.00; Devin's rule is under 15. They disagree only for a fall of 15 or a hair over
  // that still rounds to 15.00. A fall a hair under 15 passes both, and is shown cut, not rounded up onto the line.
  const under = drop < 15 - 1e-9;
  const dropStatus = !n ? 'none' : under ? 'pass' : shown === 15 ? 'conflict' : 'fail';
  const dropText = under && shown === 15 ? '14.99' : shown.toFixed(2);
  const rows = [
    { key: 'trades', name: 'Completed trades', now: `${n} of ${need}`, needs: `${need} or more`, status: n >= need ? 'pass' : 'collecting' },
    { key: 'win', name: 'Share that won', now: n ? `${winShare.toFixed(1)}%` : none, needs: '56% or more', status: n ? ok(winShare >= 56) : 'none' },
    { key: 'pf', name: 'Money won for each $1 lost', now: !n ? none : lost ? `$${perLost.toFixed(2)}` : gain ? 'no losses yet' : 'no wins or losses yet', needs: '$1.30 or more', status: !n ? 'none' : lost ? ok(perLost >= 1.3) : gain ? 'pass' : 'none' },
    { key: 'avg', name: 'Average trade', now: n ? pct(avg) : none, needs: '+0.15% or more', status: n ? ok(avg >= 0.15) : 'none' },
    { key: 'drop', name: 'Worst fall from a high', now: n ? `${dropText}%` : none, needs: 'under 15%', status: dropStatus,
      note: dropStatus === 'conflict' ? "On the line. Devin's rule is under 15%; the bot's own check accepts 15.00% or less. The two disagree here, so this line gets no verdict." : null },
    { key: 'fill', name: 'Fill price against the close', now: 'not measured', needs: 'within 0.05%', status: 'unmeasured', note: 'The dry run sends no orders, so there are no fills to measure. Unverified.' },
  ];
  const failing = rows.filter((r) => r.status === 'fail').map((r) => r.name);
  const verdict = n < need
    ? { kind: 'collecting', text: `Collecting evidence \u00B7 ${n} of ${need} completed trades`, more: 'Too early to judge. A line that meets its mark now can still miss it later.' }
    : failing.length
      ? { kind: 'failing', text: `Not passing: ${listOf(failing)}`, more: 'Enough trades to judge, and at least one line misses its mark.' }
      : dropStatus === 'conflict'
        ? { kind: 'conflict', text: 'No verdict: the worst fall is 15.00% to two places', more: "Devin's rule and the bot's own check disagree when the fall is 15% or a hair over and still rounds to 15.00%. A person has to settle it." }
        : { kind: 'unverified', text: 'No passing verdict: the fill price is not measured', more: 'Every measured line meets its mark, but one line cannot be checked, so nothing has passed.' };
  return { n, need, rows, verdict, drop };
}

/** The bot with the most failed runs in the last ten tracked weekdays of the newest file, and its latest failed day. */
export function failureNotice(states) {
  const now = states.at(-1);
  const recent = lastWeekdays(states, now.index);
  let best = null;
  let others = 0;
  for (const b of now.bots) {
    const run = runOf(recent, b.id);
    const failed = recent.filter((_, i) => run[i] === 'missed');
    if (!failed.length) continue;
    others += 1;
    if (!best || failed.length > best.count) best = { bot: b.id, name: b.name, count: failed.length, days: recent.length, date: failed.at(-1).date, index: failed.at(-1).day.index };
  }
  return best && { ...best, others: others - 1 };
}

/** The last target a sizing bot wrote down by a day, with the day it wrote it. */
export function lastTargetAt(data, botId, date) {
  const t = data.thoughts.filter((x) => x.bot === botId && String(x.time_et).slice(0, 10) <= date && targetIn(x.text) !== null).at(-1);
  return t ? { target: targetIn(t.text), date: String(t.time_et).slice(0, 10), time: t.time_et } : null;
}

export const kindOfBot = (b) => (b.sizer ? 'sizing' : b.id.startsWith('ibs-') ? 'dip' : 'calendar');
const ibsIn = (text) => {
  const m = /IBS (\d(?:\.\d+)?)/.exec(text ?? '');
  return m ? Number(m[1]) : null;
};
const clock12 = (time) => {
  const [h, m] = String(time).slice(11, 16).split(':').map(Number);
  return Number.isFinite(h) ? `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}` : null;
};
export { clock12 };

/** What the scanner monitor shows for one bot on one day: only what the log recorded, in plain words. */
export function reading(data, s, botId, starts = startDays(data)) {
  const b = s.bots.find((x) => x.id === botId);
  const kind = kindOfBot(b);
  const lines = data.thoughts.filter((t) => t.bot === botId && String(t.time_et).startsWith(s.date));
  const time = lines.at(-1)?.time_et ?? null;
  const note = b.note;
  const ibs = ibsIn(note);
  const started = starts[botId] && starts[botId] <= s.date;
  const what = s.shut ? 'shut' : !started ? 'notstarted' : kindOf(b);
  const prev = b.sizer ? lastTargetAt(data, botId, prevDate(s.date)) : null;
  // what the log gives as the reason for a failed run, if it gives one beyond saying that it failed
  const said = /^(?:ERROR|MISSED):?\s*(.*)$/i.exec(note ?? '')?.[1]?.trim() ?? '';
  const cause = said && !/run failed\.?$/i.test(said) ? said.replace(/[.\s]+$/, '') : null;
  // the last day, up to this one, on which this bot wrote a line that was a real check: not a closed market, not a failed run
  const lastLine = data.thoughts.filter((t) => t.bot === botId && String(t.time_et).slice(0, 10) <= s.date && !isShut(t.text) && !isMissed(t.text)).at(-1);
  const lastCheck = lastLine ? String(lastLine.time_et).slice(0, 10) : null;
  let outcome = what;
  let headline;
  if (what === 'shut') headline = 'The market was closed, so there was nothing to decide.';
  else if (what === 'notstarted') headline = 'This bot had not written a log line by this day, so it had not started.';
  else if (what === 'norecord') headline = 'No line in the log for this day, so what the bot did is not known.';
  else if (what === 'missed') headline = cause ? `No decision was recorded. The log gives this cause: ${cause}.` : 'No decision was recorded. Cause not recorded: the log says only that the run failed.';
  else if (kind === 'dip') {
    const at = ibs == null ? 'a reading that was not written down' : ibs.toFixed(2);
    // a day that wanted to buy but had no money free did not buy, whatever else its line says
    if (/no room to buy/i.test(note)) [outcome, headline] = ['waited', plain(note)];
    else if (/closed near the low/i.test(note)) [outcome, headline] = ['bought', `Bought. The close sat at ${at}, under the buy line of 0.20.`];
    else if (/closed near the high/i.test(note)) [outcome, headline] = ['sold', `Sold. The close sat at ${at}, over the sell line of 0.80.`];
    else if (/time stop/i.test(note)) [outcome, headline] = ['sold', plain(note)];
    else if (/^holding/i.test(note)) [outcome, headline] = ['held', `Kept holding. The close sat at ${at}, not over the sell line of 0.80.`];
    else if (/^no signal/i.test(note)) [outcome, headline] = ['waited', `Waited. The close sat at ${at}, not under the buy line of 0.20.`];
    else [outcome, headline] = [what === 'sold' ? 'sold' : 'waited', plain(note)];
  } else if (kind === 'sizing') {
    if (b.target == null) [outcome, headline] = ['waited', plain(note)];
    else if (/size changed/i.test(note)) [outcome, headline] = ['resized', prev && prev.target !== b.target ? `Changed its size. The target moved from ${prev.target}% to ${b.target}% of the amount set aside for ${b.symbol}.` : `Changed its size. The target is now ${b.target}% of the amount set aside for ${b.symbol}.`];
    else [outcome, headline] = ['kept', `Kept its size. The target stays at ${b.target}% of the amount set aside for ${b.symbol}.`];
  } else {
    outcome = what === 'sold' ? 'sold' : b.position?.days === 0 ? 'bought' : b.position ? 'held' : 'waited';
    headline = outcome === 'held' ? `Holding for the month-end window, day ${b.position.days + 1}. ${plain(note)}` : plain(note);
  }
  const source = time ? `Log line written ${clock12(time)} New York time, ${dayName(s.date)}` : 'No log line for this day';
  const rows = kind === 'dip'
    ? [['Input', "Where the day's close sat between its low (0) and its high (1)"], ['Rule', b.rule], ['Threshold', 'Buy under 0.20. Sell over 0.80, or after 10 days held.'], ['Observed', ibs == null ? 'not recorded this day' : ibs.toFixed(2)]]
    : kind === 'sizing'
      ? [['Input', 'How rough the market has been lately. The reading itself is not in the feed.'], ['Rule', b.rule], ['Threshold', 'No fixed line. The target moves with the reading.'], ['Observed', b.target == null ? 'not recorded this day' : `Target ${b.target}% of the amount set aside for ${b.symbol}`]]
      : [['Input', 'The calendar: market days left in the month'], ['Rule', b.rule], ['Threshold', "Buy at the start of the month's last 5 market days. Sell at the month's last close."], ['Observed', what === 'norecord' || what === 'notstarted' || what === 'shut' || what === 'missed' ? 'not recorded this day' : b.position ? `Holding, day ${b.position.days + 1}` : 'Nothing held']];
  rows.push(['Outcome', /no room to buy/i.test(note ?? '') && what !== 'shut' ? 'Did not buy: no room for a share' : what === 'notstarted' ? 'Not started' : stateWords(what === 'shut' ? { ...b, state: 'shut' } : what === 'norecord' ? { ...b, state: 'norecord' } : b)], ['Source', source]);
  // a bar only where the distance to a line means something: the dip reading against the line it is waiting on
  let meter = null;
  if (kind === 'dip' && ibs != null && what !== 'missed' && what !== 'shut') {
    // measured against the line the bot was waiting on when the day closed: the buy line on the day it bought
    const holding = outcome !== 'bought' && outcome !== 'waited' && (!!b.position || outcome === 'sold' || outcome === 'held');
    const line = holding ? 0.8 : 0.2;
    const gap = round2(Math.abs(ibs - line));
    const past = holding ? ibs > line : ibs < line;
    meter = { value: ibs, line, marks: [0.2, 0.8], text: `${ibs.toFixed(2)} is ${gap.toFixed(2)} ${past ? 'past' : 'short of'} the ${holding ? 'sell' : 'buy'} line (${line.toFixed(2)})` };
  }
  return { id: botId, name: b.name, symbol: b.symbol, kind, what, outcome, headline, rows, meter, time, clock: time ? clock12(time) : null, ibs, target: b.target, prevTarget: prev, cause, lastCheck, state: b };
}

const prevDate = (iso) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
};

/** The bot's own log lines up to a day, oldest first: the recorded evidence, nothing in between. */
export function eventsFor(data, botId, date, limit = 12) {
  return data.thoughts
    .filter((t) => t.bot === botId && String(t.time_et).slice(0, 10) <= date)
    .slice(-limit)
    .map((t) => ({ time: t.time_et, day: String(t.time_et).slice(0, 10), clock: clock12(t.time_et), text: plain(t.text), kind: isMissed(t.text) ? 'failed' : isShut(t.text) ? 'shut' : 'ok', today: String(t.time_et).startsWith(date) }));
}

/** Log lines with neighbours that say the same thing folded into one entry: { first, last, n, text, kind, today, items }. */
export function foldEvents(events) {
  const out = [];
  for (const e of events) {
    const g = out.at(-1);
    if (g && g.text === e.text && g.kind === e.kind) {
      g.items.push(e);
      g.last = e;
      g.n += 1;
      g.today = g.today || e.today;
    } else out.push({ first: e, last: e, n: 1, text: e.text, kind: e.kind, today: e.today, items: [e] });
  }
  return out;
}

/** Finished trades of one bot up to a day, oldest first, each with a stable key. */
export const tradesOf = (data, botId, date) =>
  data.trades.map((t, i) => ({ ...t, key: `t${i}` })).filter((t) => t.bot === botId && t.exit_day <= date).sort((a, b) => a.exit_day.localeCompare(b.exit_day));

/** A sizing bot's allocation records up to a day: the last line of each day that wrote a target, with the target before it. */
export function allocations(data, botId, date) {
  const byDay = new Map();
  for (const t of data.thoughts) {
    const day = String(t.time_et).slice(0, 10);
    if (t.bot === botId && day <= date && targetIn(t.text) !== null) byDay.set(day, t);
  }
  const out = [];
  let prev = null;
  for (const [day, t] of [...byDay].sort((a, b) => a[0].localeCompare(b[0]))) {
    const target = targetIn(t.text);
    out.push({ key: `a${day}`, day, time: t.time_et, target, previous: prev, changed: prev ? prev.target !== target : /size changed/i.test(t.text), said: /size changed/i.test(t.text) ? 'size changed' : 'no change' });
    prev = { target, day };
  }
  return out;
}

/** What the chart monitor draws: one entry per day in the file up to the selected day, with only recorded values. */
export function series(data, states, index, botId, span = 0, starts = startDays(data)) {
  const from = span ? Math.max(0, index - span + 1) : 0;
  return states.slice(from, index + 1).map((s) => {
    const b = s.bots.find((x) => x.id === botId);
    const started = starts[botId] && starts[botId] <= s.date;
    return { date: s.date, index: s.index, kind: s.shut ? 'closed' : !started ? 'notstarted' : kindOf(b) === 'missed' ? 'failed' : kindOf(b), ibs: s.shut ? null : ibsIn(b.note), target: b.sizer ? b.target : null, soldPct: b.state === 'sold' ? b.soldPct : null, held: !!b.position };
  });
}

/** The month of the selected day, up to that day. Units: percent per finished trade, added up for the day. Not account growth. */
export function recap(data, states, index, botId, starts = startDays(data)) {
  const month = states[index].date.slice(0, 7);
  const days = states.filter((s) => s.index <= index && s.date.startsWith(month)).map((s) => {
    const b = s.bots.find((x) => x.id === botId);
    const started = starts[botId] && starts[botId] <= s.date;
    const k = s.shut ? 'closed' : !started ? 'notstarted' : kindOf(b);
    return { date: s.date, index: s.index, kind: k === 'missed' ? 'failed' : k === 'norecord' ? 'missing' : k === 'sold' ? 'sold' : k === 'closed' || k === 'notstarted' || k === 'shut' ? (k === 'shut' ? 'closed' : k) : 'flat', pct: k === 'sold' ? b.soldPct ?? 0 : null };
  });
  const sold = days.filter((d) => d.kind === 'sold');
  const best = sold.length ? sold.reduce((a, d) => (d.pct > a.pct ? d : a)) : null;
  const n = (k) => days.filter((d) => d.kind === k).length;
  return { month, days, total: sold.length ? round2(sold.reduce((x, d) => x + d.pct, 0)) : null, sales: sold.length, best, flat: n('flat'), missing: n('missing'), failed: n('failed'), closed: n('closed') };
}

/** The results wall for one bot as of a day. Rankings compare only bots that finish trades, by average percent per finished trade. */
export function wall(data, states, index, botId, starts = startDays(data)) {
  const s = states[index];
  const b = s.bots.find((x) => x.id === botId);
  const trades = tradesOf(data, botId, s.date);
  const wins = trades.filter((t) => t.result_pct > 0).length;
  // eight weeks ending with the week of the selected day, Monday to Friday
  const known = new Map(states.filter((x) => x.index <= index).map((x) => [x.date, x]));
  const end = new Date(`${s.date}T12:00:00Z`);
  end.setUTCDate(end.getUTCDate() + (5 - (end.getUTCDay() || 7))); // that week's Friday
  const weeks = [];
  for (let w = 7; w >= 0; w--) {
    const row = [];
    for (let d = 4; d >= 0; d--) {
      const day = new Date(end);
      day.setUTCDate(end.getUTCDate() - w * 7 - d);
      const date = day.toISOString().slice(0, 10);
      const st = known.get(date);
      const x = st?.bots.find((y) => y.id === botId);
      const started = starts[botId] && starts[botId] <= date;
      const kind = date > s.date ? 'later' : !st ? 'nofile' : st.shut ? 'closed' : !started ? 'notstarted' : kindOf(x) === 'missed' ? 'failed' : kindOf(x) === 'norecord' ? 'missing' : kindOf(x) === 'sold' ? (x.soldPct > 0 ? 'win' : x.soldPct < 0 ? 'loss' : 'even') : kindOf(x) === 'shut' ? 'closed' : 'ran';
      row.push({ date, kind, index: st?.index ?? null });
    }
    weeks.push(row);
  }
  const rankings = s.bots.filter((x) => !x.sizer && x.trades > 0)
    .map((x) => ({ id: x.id, name: x.name, trades: x.trades, avg: Math.round((100 * x.sum) / x.trades) / 100, wins: x.wins }))
    .sort((a, z) => z.avg - a.avg);
  const firstWin = trades.find((t) => t.result_pct > 0);
  const milestones = [
    { label: 'First log line', date: starts[botId] && starts[botId] <= s.date ? starts[botId] : null },
    ...(b.sizer ? [{ label: 'First size change on record', date: allocations(data, botId, s.date).find((a) => a.previous && a.changed)?.day ?? null }] : [
      { label: 'First finished trade', date: trades[0]?.exit_day ?? null },
      { label: 'First winning trade', date: firstWin?.exit_day ?? null },
    ]),
  ];
  return { name: b.name, sizer: b.sizer, recent: trades.slice(-5).reverse(), n: trades.length, wins, winShare: trades.length ? Math.floor((1000 * wins) / trades.length) / 10 : null, weeks, rankings, milestones };
}

/** What a short guided look at one day should show: the day in a sentence, the tower with the most to say, and,
 *  on a quiet day, the last earlier day on which something happened (offered, never jumped to). */
export function story(states, index) {
  const weight = (b) => (b.note == null ? 0 : b.state === 'missed' ? 5 : b.state === 'sold' ? 4 : b.state === 'holding' && !b.sizer && b.position?.days === 0 ? 3 : b.sizer && b.state === 'holding' && /size changed/i.test(b.note) ? 3 : 0);
  const what = (b) => (b.state === 'missed' ? 'a failed run' : b.state === 'sold' ? 'a sale' : b.sizer ? 'a size change' : 'a buy');
  const top = (s) => (s.shut ? null : [...s.bots].sort((a, b) => weight(b) - weight(a)).find((b) => weight(b) >= 3) ?? null);
  const s = states[index];
  const focus = top(s);
  let last = null;
  if (!focus) {
    for (let i = index - 1; i >= 0 && !last; i--) {
      const b = top(states[i]);
      if (b) last = { index: i, date: states[i].date, bot: b.id, name: b.name, what: what(b) };
    }
  }
  return { date: s.date, summary: brief(s), focus: focus && { bot: focus.id, name: focus.name, what: what(focus) }, quiet: !focus, last };
}
