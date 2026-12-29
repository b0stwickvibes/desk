// A single point-in-time comparison. Never backfill a missing price or borrow a bot's feed.
const empty = (status) => ({ status, floors: [] });
const isDay = (s) => {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s);
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === s;
};
const money = (n) => Number.isFinite(n) && n >= 0 && Number.isSafeInteger(Math.round(n * 100));

export function normalizeYearly(raw) {
  if (raw?.status === 'closed' || raw?.status === 'not_started') return empty(raw.status);
  if (raw?.status !== 'running' || !isDay(raw.as_of) || !Array.isArray(raw.floors) || !raw.floors.length) {
    return empty('invalid');
  }
  const years = new Set();
  for (const f of raw.floors) {
    if (!Number.isInteger(f?.year) || years.has(f.year) || !isDay(f.buy_day) ||
        !f.buy_day.startsWith(f.year + '-01-') || f.buy_day < '2027-01-04' || f.buy_day > raw.as_of ||
        typeof f.ticker !== 'string' || !/^[A-Z][A-Z0-9.-]{0,14}$/.test(f.ticker) ||
        f.put_in !== 10000 || !money(f.value_now) || !money(f.index_value_now) ||
        typeof f.stopped_trading !== 'boolean') return empty('invalid');
    years.add(f.year);
  }
  // Refuse the entire snapshot if the sign and individual floors would disagree.
  for (const key of ['put_in', 'value_now', 'index_value_now']) {
    const total = raw['total_' + key];
    const sum = raw.floors.reduce((n, f) => n + f[key], 0);
    if (!money(total) || Math.round(total * 100) !== Math.round(sum * 100)) return empty('invalid');
  }
  return {
    status: 'running', as_of: raw.as_of,
    floors: [...raw.floors].sort((a, b) => a.year - b.year),
    total_put_in: raw.total_put_in, total_value_now: raw.total_value_now,
    total_index_value_now: raw.total_index_value_now,
  };
}

export async function loadYearly(fetchFn = fetch) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const res = await fetchFn('data/yearly.json', { signal: controller.signal, cache: 'no-store', mode: 'same-origin', redirect: 'error' });
    if (res.status === 404) return empty('not_started');
    if (!res.ok) return empty('invalid');
    const raw = await res.json();
    if (raw?.demo || raw?.mode === 'sample') return empty('invalid');
    return normalizeYearly(raw);
  } catch {
    return empty('invalid');
  } finally {
    clearTimeout(timeout);
  }
}

export function demoYearly(sample, count = 6) {
  const demo = sample?.mode === 'sample' && sample.yearly?.demo === true;
  const record = normalizeYearly(demo && sample.yearly.snapshots?.[count]);
  if (record.status !== 'running' || record.floors.length !== Number(count)) return empty('invalid');
  return { ...record, demo: true };
}

// Use the same cents for the glass, the beacon, the sign and the detail sheet.
export const gapCents = (pick, index) => Math.round(pick * 100) - Math.round(index * 100);
