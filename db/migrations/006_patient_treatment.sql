alter table if exists public.patients
add column if not exists treatment text;

