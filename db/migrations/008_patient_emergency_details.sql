alter table if exists public.patients
add column if not exists family_contact_phone text;

alter table if exists public.patients
add column if not exists address text;
