alter table if exists public.patients
add column if not exists daily_call_time text;

alter table if exists public.patients
add column if not exists daily_calls_enabled boolean not null default false;

create index if not exists idx_patients_active_daily_calls
on public.patients (is_active, daily_calls_enabled);
