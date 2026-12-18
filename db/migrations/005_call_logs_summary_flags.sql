alter table if exists public.call_logs
add column if not exists summary text;

alter table if exists public.call_logs
add column if not exists flags jsonb;

