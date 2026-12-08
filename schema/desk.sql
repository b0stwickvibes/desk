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
