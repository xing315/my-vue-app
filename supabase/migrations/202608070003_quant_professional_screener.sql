-- Queryable columns for the public after-close screener.
alter table public.quant_latest_scores
  add column if not exists quality smallint,
  add column if not exists growth smallint,
  add column if not exists valuation smallint,
  add column if not exists trend smallint,
  add column if not exists risk smallint,
  add column if not exists liquidity smallint,
  add column if not exists pe numeric,
  add column if not exists pb numeric,
  add column if not exists roe numeric,
  add column if not exists gross_margin numeric,
  add column if not exists revenue_growth numeric,
  add column if not exists profit_growth numeric,
  add column if not exists cashflow_per_share numeric,
  add column if not exists return_1y numeric,
  add column if not exists ma20_ratio numeric,
  add column if not exists ma60_ratio numeric,
  add column if not exists max_drawdown numeric,
  add column if not exists volatility numeric,
  add column if not exists average_amount_20 numeric;

create index if not exists quant_latest_scores_quality_idx on public.quant_latest_scores (quality desc);
create index if not exists quant_latest_scores_valuation_idx on public.quant_latest_scores (valuation desc);
create index if not exists quant_latest_scores_trend_idx on public.quant_latest_scores (trend desc);

create table if not exists public.quant_saved_screens (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade default auth.uid(),
  name text not null check (char_length(trim(name)) between 1 and 40),
  filters jsonb not null default '{}'::jsonb check (jsonb_typeof(filters) = 'object'),
  sort_field text not null default 'score',
  sort_direction text not null default 'desc' check (sort_direction in ('asc','desc')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, name)
);

alter table public.quant_saved_screens enable row level security;
create policy "users read own quant screens" on public.quant_saved_screens
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "users create own quant screens" on public.quant_saved_screens
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "users update own quant screens" on public.quant_saved_screens
  for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "users delete own quant screens" on public.quant_saved_screens
  for delete to authenticated using ((select auth.uid()) = user_id);

create or replace function public.set_quant_saved_screen_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin new.updated_at = now(); return new; end;
$$;
drop trigger if exists quant_saved_screens_updated_at on public.quant_saved_screens;
create trigger quant_saved_screens_updated_at before update on public.quant_saved_screens
for each row execute function public.set_quant_saved_screen_updated_at();
