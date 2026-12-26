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
  return data;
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
  if (closing) {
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
      return b.soldPct == null ? 'Sold today' : `Sold today: ${b.soldPct > 0 ? 'win' : 'loss'} ${pct(b.soldPct)}`;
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
