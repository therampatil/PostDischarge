# Project Summary: Post-Discharge Guardian Agent

As of March 25, 2026

## 1) What We Are Trying To Create

We are building an AI-assisted post-discharge monitoring platform for hospitals and clinics.

The goal is to make sure patients are actively followed after they leave the hospital, so complications are caught early and doctors can intervene faster.

The system focuses on:
- Daily automated voice follow-up calls.
- Clinical risk scoring from conversation evidence.
- Automatic escalation for concerning cases.
- A dashboard that gives doctors a live operational view of patient recovery.

## 2) Why This Project Matters

After discharge, many patients miss warning signs, skip medication, or delay contacting doctors.

Our product aims to reduce that gap by combining:
- Proactive outreach (daily calls).
- Structured symptom collection.
- AI-driven risk assessment.
- Actionable doctor workflows (alerts, appointments, summaries).

This is especially relevant for multilingual populations where accessibility and consistent follow-up are major challenges.

## 3) What The System Is About (Current Product Scope)

Current scope is a voice-first monitoring system:
- Voice calls in Hindi and Marathi.
- Risk analysis using Claude.
- Appointment booking when risk is high.
- Monitoring dashboard for doctors and operations team.
- Scheduled and manual call triggering.

Important scope decision:
- SMS service has been removed from runtime implementation and is no longer part of the active flow.

## 4) Current Architecture (Implemented)

- Backend: FastAPI app with modular routers for patients, calls, scheduler, doctors, and dashboard.
- AI/Voice:
- Retell AI handles phone call orchestration.
- Claude Sonnet model analyzes transcripts and generates risk output.
- Database: Supabase (PostgreSQL) for patients, doctors, call logs, appointments.
- Scheduler: APScheduler runs daily batch calling and retry logic.
- Frontend: HTML/CSS/JS dashboard pages under `static/`.

Core code organization:
- `api/` for REST endpoints.
- `agents/` for call orchestration and risk engine.
- `scheduler/` for periodic and per-patient call jobs.
- `db/` for models, migrations, and query layer.
- `prompts/` for call messaging/system behavior.

## 5) What Has Been Implemented So Far

### A) Patient Lifecycle
- Register new patient with validation (phone, language, recovery window).
- Prevent duplicate active patient by phone.
- Auto-trigger first call when discharge date is today.
- List active patients with filters and latest risk context.
- Update patient data and deactivate patient.
- Extend recovery period.
- Enable/disable patient-specific daily call schedule.

### B) Call Orchestration
- Initiate outbound AI voice call through Retell.
- Inject dynamic context variables into call prompt:
- Patient profile.
- Diagnosis and recovery day.
- Last-call summary for continuity.
- Store call initiation in DB as call log.
- Fetch external call status by call id.

### C) Webhook + Risk Workflow
- Receive Retell webhook events.
- Handle call lifecycle events (`call_started`, `call_analyzed`, `call_ended`).
- Extract transcript, duration, metadata.
- Run transcript through Risk Engine.
- Persist risk score, level, symptoms, flags, summary, and action.
- High-risk path books next-day appointment automatically.

### D) Risk Engine
- Clinical-style scoring with structured JSON output.
- Risk levels: low / medium / high.
- Safety-first fallback behavior when model fails.
- Action policy:
- Low: no action.
- Medium: monitoring.
- High: appointment booked.

### E) Scheduling
- Daily default call batch at 09:00 IST.
- Retry missed calls at 11:00 IST.
- Manual trigger for all due patients.
- Manual trigger for specific patient.
- Per-patient daily call-time scheduling with reload on startup.
- Guardrails:
- Skip inactive patients.
- Skip if already called today.
- Stop schedule after recovery window ends.

### F) Doctor Dashboard + Reporting APIs
- Overview metrics (calls today, risk distribution, high-risk counts).
- Patient list with recovery progress and status.
- Detailed patient view:
- Risk trend.
- Call history and transcript data.
- Upcoming appointments.
- High-risk feed for attention management.
- Appointments view and status updates.

### G) Test and Operations Utilities
- Quick system test script (`quick_test.sh`) validates end-to-end fundamentals:
- Health check.
- DB connectivity.
- Patient registration.
- Scheduler status.
- Manual call trigger.
- Call history visibility.
- Dashboard data.
- Deactivation cleanup.
- Individual test scripts for call, risk, scheduler, patients, dashboard.

### H) Recent Product/Code Direction Changes
- SMS/Twilio integration removed from active runtime code.
- SMS routes and SMS agent removed.
- Twilio dependency and env wiring removed.
- Quick test and command surface updated to voice-only flow.

## 6) What We Have Built in Product Terms

In practical terms, we now have a working MVP that can:
- Onboard patients post discharge.
- Place daily AI voice follow-up calls.
- Analyze conversations into actionable risk.
- Escalate high-risk cases by creating appointments.
- Give doctors a clear dashboard of patient status and risk trends.

This means the platform already supports the core closed loop:
1. Outreach.
2. Assessment.
3. Escalation.
4. Clinical visibility.

## 7) Current Maturity Snapshot

What is strong today:
- Clear architecture and modular codebase.
- Core workflow is implemented end-to-end.
- Practical scheduling and dashboard workflows are present.
- Good foundation for further iteration.

What still needs hardening before full production:
- Authentication and authorization for sensitive APIs.
- Rate limiting and stronger abuse protection.
- Webhook signature verification.
- Broader automated test coverage and CI rigor.
- Deployment monitoring, error tracking, and operational guardrails.

## 8) Immediate Next Build Priorities (Suggested)

1. Security hardening first:
- Auth, RBAC, webhook verification, rate limiting.
2. Reliability hardening:
- Better retry/circuit-breaker patterns and structured observability.
3. Quality and delivery:
- Expand automated tests and enforce CI quality gates.
4. Product polish:
- Clean remaining legacy references in docs/migrations to match voice-only scope.

## 9) One-Line Summary

Post-Discharge Guardian Agent is a multilingual, AI voice-based post-discharge monitoring platform that automates daily follow-up, scores clinical risk from patient conversations, and escalates high-risk patients into doctor workflows with dashboard visibility.
