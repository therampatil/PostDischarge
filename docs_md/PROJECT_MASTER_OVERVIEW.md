# Post-Discharge Guardian Agent - Project Overview

## 🎯 Overview
The Post-Discharge Guardian Agent is an automated multilingual post-discharge patient monitoring system that uses AI-powered voice calls to track patient recovery. It initiates daily AI voice calls (supporting Hindi and Marathi), performs smart risk assessment using Claude AI, alerts doctors for high-risk patients, and provides a real-time dashboard for monitoring.

## 🏗️ Tech Stack & Architecture
- **Backend**: FastAPI (Python 3.10+)
- **Database**: Supabase (PostgreSQL)
- **AI Engine**: Claude Sonnet 4 (Anthropic)
- **Voice System**: VAPI + ElevenLabs
- **Scheduling**: APScheduler (Daily schedules, retry logic)
- **Frontend**: Vanilla HTML/CSS/JS

## 📁 Project Structure

### Core Components
- **`main.py` & `api/`**: FastAPI application and routing logic. Endpoints are divided into `calls.py`, `dashboard.py`, `doctors.py`, and `patients.py`.
- **`agents/`**: Contains AI logic for executing calls and analyzing risk (e.g. `call_agent.py`, `summary_risk.py`).
- **`db/`**: Database configuration, queries, and Pydantic models. Also includes SQL migrations (`db/migrations/`).
- **`prompts/`**: AI system prompts and call scripts (`system_prompt.py`, `scripts.py`).
- **`scheduler/`**: Automated job scheduling logic (`daily_caller.py`).
- **`static/`**: Frontend files for the dashboard and management UI.
- **`utils/`**: Helper files (e.g. `validators.py`, `emergency_contacts.py`).

### Workflow
1. **Patient Registration**: Patient is registered via the API or dashboard.
2. **Daily Calls**: APScheduler triggers calls daily at 9 AM IST. If missed, retried at 11 AM IST.
3. **Assessment**: The conversation is processed using Claude to evaluate the patient's symptoms and classify the risk (Low, Medium, High).
4. **Action**: If high risk, the system automatically books an appointment and flags the patient for doctor review on the dashboard.

## 🧪 Testing & Deployment
- The project includes testing scripts (e.g., `quick_test.sh` and individual python test files in `tests/`).
- Database migrations manage schemas via Supabase.
- A `Makefile` provides shortcut commands for running and testing the app.

## 📂 Documentation
All detailed markdown files and guides for deployment, integration, improvements, and feature setups have been consolidated into the `docs_md/` directory. Check `docs_md/README.md` for the original exhaustive documentation.
