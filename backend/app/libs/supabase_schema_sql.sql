# SQL to create Supabase tables for profiles and sessions.
# Copy-paste this into your Supabase project's SQL Editor and run.

SUPABASE_SCHEMA_SQL = """
-- Enable required extensions (usually enabled by default on Supabase)
create extension if not exists pgcrypto with schema public; -- for gen_random_uuid()

-- PROFILES
create table if not exists public.profiles (
  user_id text primary key,
  risk_level text null,
  capital numeric null,
  horizon text null,
  preferences jsonb not null default '{}',
  watchlist jsonb not null default '[]',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- SESSIONS
create table if not exists public.sessions (
  id uuid primary key default gen_random_uuid(),
  user_id text not null,
  name text not null,
  messages jsonb not null default '[]',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  last_message_at timestamptz null
);

-- Index to speed up listing sessions by user and recency
create index if not exists idx_sessions_user_created_at on public.sessions (user_id, created_at desc);

-- Optional: RLS policies (we typically access via service role from backend, so RLS can stay off)
-- alter table public.profiles enable row level security;
-- alter table public.sessions enable row level security;
-- create policy "profiles_owner_access" on public.profiles
--   for all using (auth.uid()::text = user_id) with check (auth.uid()::text = user_id);
-- create policy "sessions_owner_access" on public.sessions
--   for all using (auth.uid()::text = user_id) with check (auth.uid()::text = user_id);

-- Optional: updated_at trigger
create or replace function public.set_updated_at() returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

create trigger trg_sessions_updated_at
  before update on public.sessions
  for each row execute function public.set_updated_at();
"""
