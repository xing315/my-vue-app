create table if not exists public.quant_research_notes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  symbol text not null check (symbol ~ '^[036][0-9]{5}$'),
  name text not null,
  thesis text not null check (char_length(thesis) between 1 and 5000),
  counter_evidence text check (counter_evidence is null or char_length(counter_evidence) <= 5000),
  buy_condition text check (buy_condition is null or char_length(buy_condition) <= 2000),
  sell_condition text check (sell_condition is null or char_length(sell_condition) <= 2000),
  review_date date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, symbol)
);

alter table public.quant_research_notes enable row level security;
revoke all on table public.quant_research_notes from anon;
grant select, insert, update, delete on table public.quant_research_notes to authenticated;
drop policy if exists "users manage own quant research notes" on public.quant_research_notes;
create policy "users manage own quant research notes" on public.quant_research_notes
  for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
create index if not exists quant_research_notes_review_idx
  on public.quant_research_notes (user_id, review_date) where review_date is not null;
