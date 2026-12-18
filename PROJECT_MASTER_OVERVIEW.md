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


Based on an analysis of the Post-Discharge Guardian Agent project structure and code, here is a comprehensive review and feedback:

### 🌟 Project Strengths

1. **Clean Architecture & Separation of Concerns**: 
   - The modular file structure (api, db, agents, prompts, scheduler) is very logical and highly standard for a fastAPI web app.
   - Using routers via FastAPIs `APIRouter` in separate files in api allows for easy scalability as more endpoints are added over time.
   
2. **Proper Use of Context Managers & Lifespan**:
   - The FastAPI `lifespan` in main.py efficiently manages the Supabase client and starts up/tears down the `DailyCallScheduler`. It is the modern way to handle setup/teardown in FastAPI apps.

3. **Domain Specialized AI implementation**:
   - Isolating prompt generation in prompts and providing specific scripts for `doctor_system_prompt.py` vs generic `system_prompt.py` is a highly scalable way to structure LLM-based applications. Adding context around emergency lookups and historical call history is sophisticated.

4. **Async Implementations**:
   - Leveraging `httpx` and `asyncio` for the AI calls / VAPI/Retell hooks shows proper handling of non-blocking I/O operations, which is fundamentally important for web applications invoking external APIs.

### 📈 Areas for Improvement & Feedback

1. **Dependency Pinning (requirements.txt)**:
   - The currently tracked dependencies are floating (`fastapi`, `uvicorn`, `anthropic`, `supabase`, etc.). It's best practice to pin precise versions (e.g. `fastapi==0.110.0`) to avoid your system unexpectedly breaking due to an upstream change in dependencies.

2. **Logging and Monitoring**:
   - While `logging` is utilized, configuring a standardized format or JSON-based logging strategy (like using `structlog`) could drastically improve observability—especially since dealing with voice calls failure states and reasoning around AI misrouting in cloud logs can be difficult without robust structured logs. 

3. **Testing Coverage & Strategy**:
   - The tests are mostly bundled in a tests directory and utilizing a shell script quick_test.sh for API checks. You should integrate `pytest` and specific testing configurations (e.g. `conftest.py`) and standard mocking libraries (like `pytest-asyncio` and `respx` for HTTpx mocking) to provide robust autonomous CI pipelines.

4. **AI/Agent API Implementations Details**:
   - Make sure that webhook endpoints (`POST /calls/webhook`) used for processing the call summaries/transcripts verify their request payloads cryptographically (e.g., verifying signature headers sent by VAPI / Retell). This prevents malicious actors from spoofing automated call updates.
   - For scheduling `APScheduler` is utilized. Since this uses a `BackgroundScheduler` in the FastAPI app space, this poses limitations if deploying multiple workers (e.g., `uvicorn --workers 4`). Multiple workers would each spawn their own scheduler resulting in duplicated calls. Moving to an architecture like Redis with Celery, or using `APScheduler` with a durable database job store rather than local app-memory state is necessary for production scalability.

5. **Type Safety and Pydantic Usage**:
   - While Pydantic schemas are visible (models.py), ensuring that all data interacting with the DB and AI APIs has strict validatation bounds, parsing, and type linting (via `mypy`) will catch runtime bugs in your voice-processing scripts gracefully before hitting standard exceptions.

### 📝 Final Verdict
The codebase is very clean, well-modularized, and reflects a mature design approach to building LLM/Agentic backends. By addressing state coordination in scheduling across multi-process setups, locking dependencies, and tightening webhook security, you will be highly positioned for production reliability.