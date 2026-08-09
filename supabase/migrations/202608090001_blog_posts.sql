create table if not exists public.blog_posts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 120),
  category text not null check (category in ('技术手记', '生活随笔', '成长思考')),
  excerpt text not null default '',
  content text not null check (char_length(content) between 1 and 50000),
  status text not null default 'published' check (status in ('draft', 'published')),
  read_minutes smallint not null default 1 check (read_minutes between 1 and 999),
  color text not null default '#dfe8c7',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists blog_posts_status_created_at_idx
  on public.blog_posts (status, created_at desc);
create index if not exists blog_posts_user_id_idx
  on public.blog_posts (user_id);

alter table public.blog_posts enable row level security;
revoke all on table public.blog_posts from anon, authenticated;
grant select on table public.blog_posts to anon, authenticated;
grant insert, update, delete on table public.blog_posts to authenticated;

drop policy if exists "published blogs are readable" on public.blog_posts;
create policy "published blogs are readable"
on public.blog_posts for select to anon, authenticated
using (status = 'published' or (select auth.uid()) = user_id);

drop policy if exists "users insert own blogs" on public.blog_posts;
create policy "users insert own blogs"
on public.blog_posts for insert to authenticated
with check ((select auth.uid()) = user_id);

drop policy if exists "users update own blogs" on public.blog_posts;
create policy "users update own blogs"
on public.blog_posts for update to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "users delete own blogs" on public.blog_posts;
create policy "users delete own blogs"
on public.blog_posts for delete to authenticated
using ((select auth.uid()) = user_id);
