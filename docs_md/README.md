# 🏥 Post-Discharge Guardian Agent

**Automated multilingual post-discharge patient monitoring system** using AI-powered voice calls.

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📋 Table of Contents
- [Overview](#overview)
- [Features](#features)
- [Quick Start](#quick-start)
- [Testing](#testing)
- [Architecture](#architecture)
- [API Documentation](#api-documentation)
- [Deployment](#deployment)

---

## 🎯 Overview

This system automatically monitors discharged hospital patients through:
- **Daily AI voice calls** in Hindi/Marathi
- **Smart risk assessment** using Claude AI
- **Automatic doctor alerts** for high-risk patients
- **Real-time dashboard** for monitoring

### Example Workflow
```
Patient Discharged → Registered in System → Daily Calls (30 days)
                                          ↓
                        AI analyzes symptoms & risk
                                          ↓
                    Low Risk → Reassurance → Continue monitoring
                    High Risk → Book appointment → Alert doctor
```

---

## ✨ Features

### 🤖 AI-Powered Voice Calls
- Natural conversational AI (Claude Sonnet 4)
- ElevenLabs voice synthesis
- Bilingual support (Hindi, Marathi)
- Structured clinical interviews
- Call recording & transcription

### 📊 Smart Risk Assessment
- Real-time symptom analysis
- 0-10 risk scoring system
- Three-tier classification (Low/Medium/High)
- Automatic escalation workflows
- Trend analysis over recovery period

### 🗓️ Automated Scheduling
- Daily call batches (9 AM IST)
- Retry for missed calls (11 AM IST)
- Manual trigger support
- Recovery period tracking

### 📈 Doctor Dashboard
- Real-time patient monitoring
- High-risk patient alerts
- Call history & transcripts
- Recovery progress tracking
- Appointment management

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Supabase account (database)
- VAPI account (voice calls)
- Anthropic API key (Claude AI)
- ElevenLabs API key (voice)

### Installation

```bash
# 1. Clone repository
cd /Users/therampatil/Desktop/Projects/post-discharge-agent

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On macOS/Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your API keys

# 5. Apply database migrations
# Go to Supabase SQL Editor and run:
# - db/migrations/001_initial.sql
# - db/migrations/002_seed.sql
# - db/migrations/003_sms_call_status.sql
# - db/migrations/004_patient_daily_schedule.sql
# - db/migrations/005_call_logs_summary_flags.sql

# 6. Start the server
make run
```

Server will start at: `http://localhost:8000`

### First Steps

```bash
# Open dashboard
make open-dashboard

# Or manually browse to:
# http://localhost:8000/static/dashboard.html

# Check API documentation:
# http://localhost:8000/docs
```

---

## 🧪 Testing

### Quick Test (5 minutes)
```bash
# In terminal 1: Start server
make run

# In terminal 2: Run quick test
./quick_test.sh
```

This will:
- ✅ Test all API endpoints
- ✅ Register a test patient
- ✅ Trigger a test call
- ✅ Verify scheduler
- ✅ Check dashboard

### Comprehensive Testing
```bash
# Test individual components
make test-call          # Test VAPI call system
make test-risk          # Test risk engine
make test-scheduler     # Test scheduler
make test-patients      # Test patient APIs
make test-dashboard     # Test dashboard APIs

# Manual trigger for all patients
make trigger-now
```

See [TEST_GUIDE.md](TEST_GUIDE.md) for detailed testing instructions.

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────┐
│            FastAPI Backend Server                │
│  ┌────────────┐  ┌──────────┐  ┌─────────────┐ │
│  │  Patients  │  │  Calls   │  │  Dashboard  │ │
│  │    API     │  │   API    │  │     API     │ │
│  └────────────┘  └──────────┘  └─────────────┘ │
│                                                  │
│  ┌────────────┐  ┌──────────┐  ┌─────────────┐ │
│  │   Call     │  │   Risk   │  │ Scheduler   │ │
│  │   Agent    │  │  Engine  │  │    Jobs     │ │
│  └────────────┘  └──────────┘  └─────────────┘ │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │    APScheduler (9 AM IST Daily)          │   │
│  └──────────────────────────────────────────┘   │
└──────────────────────────────────────────────────┘
         ↓              ↓              ↓
  ┌───────────┐  ┌──────────┐  ┌──────────┐
  │ Supabase  │  │   VAPI   │  │ APScheduler
  │ Database  │  │ + Claude │  │  Jobs     │
  │(Postgres) │  │+ 11Labs  │  │          │
  └───────────┘  └──────────┘  └──────────┘
```

### Tech Stack
- **Backend**: FastAPI, Python 3.10+
- **Database**: Supabase (PostgreSQL)
- **AI**: Claude Sonnet 4 (Anthropic)
- **Voice**: VAPI + ElevenLabs
- **Scheduling**: APScheduler
- **Frontend**: Vanilla HTML/CSS/JS

---

## 📚 API Documentation

### Core Endpoints

#### Patients
```bash
# Register patient
POST /patients/register
{
  "name": "Ramesh Patil",
  "phone": "+917066598804",
  "age": 68,
  "language": "hindi",
  "diagnosis": "cardiac surgery",
  "discharge_date": "2026-03-22",
  "recovery_days": 30,
  "doctor_id": "uuid..."
}

# List patients
GET /patients?language=hindi&risk_level=high

# Get patient details
GET /patients/{patient_id}

# Update patient
PATCH /patients/{patient_id}

# Deactivate patient
DELETE /patients/{patient_id}/deactivate

# Extend recovery period
POST /patients/{patient_id}/extend
{"additional_days": 7}
```

#### Calls
```bash
# Trigger call
POST /calls/trigger/{patient_id}

# Get call status
GET /calls/status/{vapi_call_id}

# Get call history
GET /calls/history/{patient_id}

# VAPI webhook (automatic)
POST /calls/webhook

#### Scheduler
```bash
# Check scheduler status
GET /scheduler/status

# Trigger immediate batch
POST /scheduler/trigger-now

# Trigger specific patient
POST /scheduler/trigger-patient/{patient_id}
```

#### Dashboard
```bash
# Overview metrics
GET /dashboard/overview

# Patient list
GET /dashboard/patients

# High-risk alerts
GET /dashboard/high-risk

# Patient details
GET /dashboard/patient/{patient_id}

# Appointments
GET /dashboard/appointments

# Update appointment
PATCH /dashboard/appointments/{appointment_id}
{"status": "completed"}
```

Full API documentation: `http://localhost:8000/docs`

---

## 🗂️ Project Structure

```
post-discharge-agent/
├── agents/                 # AI agents
│   ├── call_agent.py      # VAPI call orchestration
│   ├── risk_engine.py     # AI risk assessment
│   └── ...
├── api/                   # FastAPI routers
│   ├── calls.py           # Call endpoints
│   ├── dashboard.py       # Dashboard endpoints
│   ├── doctors.py         # Doctor endpoints
│   └── patients.py        # Patient endpoints
├── db/                    # Database layer
│   ├── migrations/        # SQL migrations
│   ├── models.py          # Pydantic models
│   └── queries.py         # Database queries
├── prompts/               # AI prompts
│   ├── scripts.py         # Call scripts
│   └── system_prompt.py   # AI instructions
├── scheduler/             # Job scheduling
│   └── daily_caller.py    # Daily call scheduler
├── static/                # Frontend
│   └── dashboard.html     # Doctor dashboard
├── tests/                 # Test scripts
│   ├── test_call.py
│   ├── test_risk_engine.py
│   ├── test_scheduler.py
│   └── ...
├── utils/                 # Utilities
│   └── validators.py
├── main.py                # FastAPI app
├── config.py              # Settings
├── requirements.txt       # Dependencies
├── Makefile              # Commands
├── quick_test.sh         # Quick test script
├── TEST_GUIDE.md         # Testing guide
└── README.md             # This file
```

---

## 🌍 Environment Variables

Required in `.env`:

```bash
# AI & Voice
ANTHROPIC_API_KEY=sk-ant-...           # Claude AI
VAPI_API_KEY=175edc14-...              # VAPI voice calls
VAPI_PHONE_NUMBER_ID=a31eaab2-...      # VAPI phone
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8... # Voice synthesis

# Database
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_KEY=eyJ...

```

---

## 📱 Usage Examples

### Register a Patient

**Via Dashboard:**
1. Open `http://localhost:8000/static/dashboard.html`
2. Fill registration form
3. Click "Register Patient"

**Via API:**
```bash
curl -X POST http://localhost:8000/patients/register \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Ramesh Patil",
    "phone": "+917066598804",
    "age": 68,
    "language": "hindi",
    "diagnosis": "cardiac surgery",
    "discharge_date": "2026-03-22",
    "recovery_days": 30,
    "doctor_id": "uuid-from-doctors-list"
  }'
```

### Monitor Patient Progress

**View in Dashboard:**
- Real-time risk levels
- Call history with transcripts
- Recovery progress bar
- Upcoming appointments

**Via API:**
```bash
# Get patient details
curl http://localhost:8000/dashboard/patient/{patient_id}

# Response includes:
# - Recovery progress (day X of Y)
# - Risk trend graph data
# - Full call history
# - Upcoming appointments
```

### Handle High-Risk Patient

System **automatically**:
1. ✅ Books next-day appointment
2. ✅ Flags on doctor dashboard
3. ✅ Logs for doctor review

Doctor actions:
1. Review dashboard alert
2. Check call transcript
3. Call patient directly
4. Update appointment if needed

---

## 🚀 Deployment

### Production Checklist

- [ ] Set up production Supabase instance
- [ ] Configure production VAPI phone number
- [ ] Configure environment variables
- [ ] Set up SSL/HTTPS
- [ ] Configure CORS for frontend
- [ ] Set up logging infrastructure
- [ ] Configure error monitoring (Sentry)
- [ ] Set up backup strategy
- [ ] Configure webhook URLs (VAPI)
- [ ] Test with pilot group (5-10 patients)
- [ ] Train hospital staff on dashboard

### Deployment Options

**Option 1: Cloud Platform (Recommended)**
```bash
# Railway, Render, or Heroku
# 1. Connect GitHub repo
# 2. Set environment variables
# 3. Deploy

# Example for Railway:
railway up
```

**Option 2: Docker**
```bash
# Create Dockerfile (coming soon)
docker build -t post-discharge-agent .
docker run -p 8000:8000 post-discharge-agent
```

**Option 3: VPS (DigitalOcean, AWS EC2)**
```bash
# Install dependencies
# Set up systemd service
# Configure nginx reverse proxy
# Set up SSL with Let's Encrypt
```

---

## 🔒 Security Notes

⚠️ **Important for Production:**

1. **Never commit `.env` file** - Contains sensitive API keys
2. **Use webhook signature verification** - Validate VAPI webhooks
3. **Add authentication** - Protect dashboard and APIs
4. **Enable HTTPS** - Required for webhooks
5. **Implement rate limiting** - Prevent API abuse
6. **Sanitize user inputs** - Prevent injection attacks
7. **Follow HIPAA compliance** - If handling PHI in USA
8. **Data encryption** - Encrypt sensitive patient data

---

## 📊 Monitoring & Logs

### View Logs
```bash
# Server logs (when running with make run)
# Watch for:
# - "Call initiated"
# - "Risk assessment complete"
# - HTTP status codes

# Database activity
python3 << 'EOF'
import asyncio
from db.queries import get_todays_calls
async def monitor():
    calls = await get_todays_calls()
    print(f"Today's calls: {len(calls)}")
    for call in calls:
        print(f"  {call.status} - Risk: {call.risk_level}")
asyncio.run(monitor())
EOF
```

### Key Metrics to Track
- Daily call success rate
- Average risk scores
- High-risk escalation rate
- System uptime

---

## 🤝 Contributing

Contributions welcome! Areas for improvement:
- Additional languages (Tamil, Telugu, Bengali)
- Mobile app for doctors
- Video call integration
- Wearable device integration
- Advanced analytics

---

## 📄 License

MIT License - See LICENSE file

---

## 👥 Support

- **Documentation**: See [TEST_GUIDE.md](TEST_GUIDE.md)
- **Issues**: Create GitHub issue
- **Questions**: Contact project maintainer

---

## 🎉 Acknowledgments

Built with:
- [FastAPI](https://fastapi.tiangolo.com/)
- [Anthropic Claude](https://www.anthropic.com/)
- [VAPI](https://vapi.ai/)
- [Supabase](https://supabase.com/)
- [ElevenLabs](https://elevenlabs.io/)

---

**Made with ❤️ for improving post-discharge patient care in India**
