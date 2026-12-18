alter table if exists public.call_logs
drop constraint if exists call_logs_action_taken_check;

alter table if exists public.call_logs
add constraint call_logs_action_taken_check
check (action_taken in ('none', 'monitoring', 'appointment_booked', 'opted_out'));
