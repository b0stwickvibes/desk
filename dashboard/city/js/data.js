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
  if (s.shut) return 'The market was shut. Nothing was bought or sold.';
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
  if (/market shut/i.test(text)) return 'The market was shut.';
  if ((m = /^(?:ERROR|MISSED):?\s*(.*)$/i.exec(text))) return `The run failed: ${m[1] || 'no reason was written down'}.`;
  const t = text.replace(/^month-end: /i, 'Month-end: ');
  return t.charAt(0).toUpperCase() + t.slice(1) + (/[.!?]$/.test(t) ? '' : '.');
}
