alter table if exists public.call_logs
drop constraint if exists call_logs_status_check;

alter table if exists public.call_logs
add constraint call_logs_status_check
check (status in ('initiated', 'completed', 'no_answer', 'failed', 'sms_sent', 'sms_reply'));
