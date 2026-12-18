with inserted_doctor as (
    insert into public.doctors (name, phone, email, specialty, calendar_id)
    values (
        'Dr. Sharma',
        '+919876543210',
        'dr.sharma@hospital.example',
        'Cardiologist',
        'cal_dr_sharma_001'
    )
    returning id
)
insert into public.patients (
    name,
    phone,
    age,
    language,
    diagnosis,
    discharge_date,
    recovery_days,
    doctor_id,
    is_active
)
select
    'Ramesh Patil',
    '+917066598804',
    68,
    'marathi',
    'cardiac surgery',
    (current_date - interval '5 days')::date,
    30,
    id,
    true
from inserted_doctor;

with doctor_ref as (
    select id from public.doctors where name = 'Dr. Sharma' order by created_at desc limit 1
)
insert into public.patients (
    name,
    phone,
    age,
    language,
    diagnosis,
    discharge_date,
    recovery_days,
    doctor_id,
    is_active
)
select
    'Sunita Devi',
    '+917066598804',
    54,
    'hindi',
    'appendectomy',
    (current_date - interval '2 days')::date,
    14,
    id,
    true
from doctor_ref;
