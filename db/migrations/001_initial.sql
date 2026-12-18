-- Enable UUID generation
create extension if not exists pgcrypto;

-- Doctors
create table if not exists public.doctors (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    phone text not null,
    email text not null,
    specialty text not null,
    calendar_id text not null,
    created_at timestamptz not null default now()
);

-- Patients
create table if not exists public.patients (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    phone text not null,
    age integer not null check (age >= 0 and age <= 120),
    language text not null check (language in ('hindi', 'marathi')),
    diagnosis text not null,
    discharge_date date not null,
    recovery_days integer not null check (recovery_days >= 1),
    doctor_id uuid not null references public.doctors(id) on delete restrict,
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Call Logs
create table if not exists public.call_logs (
    id uuid primary key default gen_random_uuid(),
    patient_id uuid not null references public.patients(id) on delete cascade,
    call_date date not null,
    recovery_day integer not null check (recovery_day >= 1),
    vapi_call_id text not null,
    duration_seconds integer not null default 0 check (duration_seconds >= 0),
    transcript text not null,
    risk_score numeric(3,1) not null check (risk_score >= 0 and risk_score <= 10),
    risk_level text not null check (risk_level in ('low', 'medium', 'high')),
    symptoms_detected jsonb not null default '[]'::jsonb,
    action_taken text not null check (action_taken in ('none', 'monitoring', 'appointment_booked')),
    status text not null check (status in ('initiated', 'completed', 'no_answer', 'failed', 'sms_sent', 'sms_reply')),
    created_at timestamptz not null default now()
);

-- Appointments
create table if not exists public.appointments (
    id uuid primary key default gen_random_uuid(),
    patient_id uuid not null references public.patients(id) on delete cascade,
    doctor_id uuid not null references public.doctors(id) on delete restrict,
    call_log_id uuid not null references public.call_logs(id) on delete restrict,
    scheduled_at timestamptz not null,
    reason text not null,
    status text not null check (status in ('scheduled', 'completed', 'cancelled')),
    created_at timestamptz not null default now()
);

-- Indexes requested
create index if not exists idx_call_logs_patient_id on public.call_logs(patient_id);
create index if not exists idx_call_logs_call_date on public.call_logs(call_date);
create index if not exists idx_call_logs_risk_level on public.call_logs(risk_level);

-- Extra useful indexes
create index if not exists idx_patients_doctor_id on public.patients(doctor_id);
create index if not exists idx_appointments_doctor_id_scheduled_at on public.appointments(doctor_id, scheduled_at);

-- updated_at trigger function
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

-- Trigger for patients table
DROP TRIGGER IF EXISTS trg_patients_updated_at ON public.patients;
create trigger trg_patients_updated_at
before update on public.patients
for each row
execute function public.set_updated_at();
