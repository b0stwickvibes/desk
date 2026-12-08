-- desk schema in the BrainOS Supabase project. Do not touch public.* trading tables.
create schema if not exists desk;
create table if not exists desk.desk_config (
  id int primary key default 1 check (id = 1),
  halted boolean not null default true,  -- fail closed until an operator clears it
  updated_at timestamptz not null default now()
);
insert into desk.desk_config (id, halted) values (1, true) on conflict do nothing;
alter table desk.desk_config enable row level security;
-- PostgREST access: also add `desk` to Settings > API > Exposed schemas, or every halt read is 406 and the desk stays halted.
grant usage on schema desk to service_role;
grant all on desk.desk_config to service_role;

-- Run records: one terminal row per job per day. The unique key is the overlap guard.
create table if not exists desk.desk_runs (
  run_key text primary key,            -- '<job>-<YYYY-MM-DD>'
  job text not null check (job in ('submit','recap')),
  day date not null,
  started_at timestamptz not null,
  finished_at timestamptz not null,
  outcome text not null check (outcome in ('ok','findings','skipped','failed')),
  detail text not null default '',
  check (run_key = job || '-' || day::text),
  check (finished_at >= started_at)
);

-- Orders the desk sent. client_order_id is unique: a resend cannot double an order.
create table if not exists desk.desk_orders (
  client_order_id text primary key,    -- 'desk-<day>-<SYMBOL>-<side>'
  day date not null,
  symbol text not null check (symbol in ('QQQ','SPY')),
  side text not null check (side in ('buy','sell')),
  qty int not null check (qty >= 1),
  status text not null check (status in ('submitted','duplicate','refused','unknown','accepted','pending_new','partially_filled','filled','canceled','expired','rejected')),
  broker_order_id text,
  filled_qty numeric,
  filled_avg_price numeric,
  reason text not null default '',
  updated_at timestamptz not null default now()
);

-- Insert order: both desk_orders rows first, then the desk_trades row (the foreign keys require it).
-- Closed round trips. Both order ids are kept so every trade traces to two broker orders.
create table if not exists desk.desk_trades (
  entry_client_order_id text primary key references desk.desk_orders(client_order_id),
  exit_client_order_id text not null unique references desk.desk_orders(client_order_id),
  symbol text not null,
  entry_at timestamptz not null,
  exit_at timestamptz not null,
  qty numeric not null,
  entry_price numeric not null,
  exit_price numeric not null,
  pnl_pct numeric not null,
  pnl_usd numeric not null
);

-- End-of-day snapshot of what the broker holds.
create table if not exists desk.desk_positions (
  day date not null,
  symbol text not null,
  qty numeric not null,
  avg_entry_price numeric,
  market_value numeric,
  primary key (day, symbol)
);

alter table desk.desk_runs enable row level security;
alter table desk.desk_orders enable row level security;
alter table desk.desk_trades enable row level security;
alter table desk.desk_positions enable row level security;
grant all on desk.desk_runs, desk.desk_orders, desk.desk_trades, desk.desk_positions to service_role;
-- Phone dashboard reads (owner only) and the halt switch write are added with the dashboard, not here.
