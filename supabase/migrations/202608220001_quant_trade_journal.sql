create table if not exists public.quant_trade_journal (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  symbol text not null check (symbol ~ '^[036][0-9]{5}$'),
  name text not null,
  side text not null check (side in ('buy', 'sell')),
  trade_date date not null,
  price numeric(14,4) not null check (price > 0),
  shares integer not null check (shares > 0 and shares % 100 = 0),
  reason text not null check (char_length(reason) between 1 and 1000),
  review text check (review is null or char_length(review) <= 1000),
  score_at_trade smallint check (score_at_trade between 0 and 100),
  snapshot_date date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.quant_trade_journal enable row level security;
revoke all on table public.quant_trade_journal from anon;
grant select, insert, update, delete on table public.quant_trade_journal to authenticated;

drop policy if exists "users manage own quant trade journal" on public.quant_trade_journal;
create policy "users manage own quant trade journal" on public.quant_trade_journal
  for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create index if not exists quant_trade_journal_user_date_idx
  on public.quant_trade_journal (user_id, trade_date desc, created_at desc);
