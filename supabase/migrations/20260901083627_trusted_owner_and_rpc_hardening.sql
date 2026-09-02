-- Authorization and RPC hardening. This migration is additive so deployed
-- migration history remains immutable.

drop policy if exists "private_library_owner_read" on public.private_library_documents;
create policy "private_library_owner_read" on public.private_library_documents
for select to authenticated
using ((select auth.jwt() -> 'app_metadata' ->> 'role') = 'owner');

drop policy if exists "authenticated users can read app telemetry" on public.app_telemetry_events;
create policy "owner reads app telemetry" on public.app_telemetry_events
for select to authenticated
using ((select auth.jwt() -> 'app_metadata' ->> 'role') = 'owner');

alter table public.quant_trade_journal
  add column if not exists client_record_id uuid;
create unique index if not exists quant_trade_journal_user_client_record_idx
  on public.quant_trade_journal (user_id, client_record_id);

revoke execute on function public.consume_ai_daily_quota(uuid, date, integer) from public, anon, authenticated;
grant execute on function public.consume_ai_daily_quota(uuid, date, integer) to service_role;

revoke execute on function public.create_member(text,text,text,numeric,date) from public, anon;
revoke execute on function public.apply_member_transaction(uuid,text,numeric,date,text) from public, anon;
revoke execute on function public.reverse_member_transaction(uuid,text) from public, anon;
revoke execute on function public.ensure_default_membership_products() from public, anon;
revoke execute on function public.apply_member_order(uuid,jsonb,date,text) from public, anon;
grant execute on function public.create_member(text,text,text,numeric,date) to authenticated;
grant execute on function public.apply_member_transaction(uuid,text,numeric,date,text) to authenticated;
grant execute on function public.reverse_member_transaction(uuid,text) to authenticated;
grant execute on function public.ensure_default_membership_products() to authenticated;
grant execute on function public.apply_member_order(uuid,jsonb,date,text) to authenticated;

revoke execute on function public.set_quant_saved_screen_updated_at() from public, anon, authenticated;

comment on column public.quant_trade_journal.client_record_id is
  'Stable browser-generated UUID used to make local-to-cloud migration idempotent.';
