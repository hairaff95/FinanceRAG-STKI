create table public.chat_turns (
  id uuid primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  chat_id uuid not null,
  question text not null check (char_length(question) between 1 and 1000),
  source_ids text[] not null,
  answer jsonb not null check (jsonb_typeof(answer) = 'object'),
  context_question text,
  created_at timestamptz not null default now()
);

create index chat_turns_owner_created_idx on public.chat_turns (user_id, created_at, id);
create index chat_turns_owner_chat_idx on public.chat_turns (user_id, chat_id);

alter table public.chat_turns enable row level security;
revoke all on public.chat_turns from anon, authenticated;
grant select, insert, delete on public.chat_turns to authenticated;

create policy "Read own chat turns" on public.chat_turns
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "Insert own chat turns" on public.chat_turns
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Delete own chat turns" on public.chat_turns
  for delete to authenticated using ((select auth.uid()) = user_id);
