# 🚀 Quick Start Guide - Post Improvements

## 📋 Files Added

1. **`.gitignore`** - Prevents sensitive file commits
2. **`.env.example`** - Fixed (removed real API keys)
3. **`Dockerfile`** - Container deployment
4. **`docker-compose.yml`** - Local development
5. **`pyproject.toml`** - Testing & linting config
6. **`.github/workflows/ci.yml`** - CI/CD pipeline
7. **`IMPROVEMENTS.md`** - Detailed 22-point plan
8. **`ANALYSIS_SUMMARY.md`** - Executive summary

---

## ⚠️ CRITICAL: Do This NOW

### 1. Rotate Your API Keys (URGENT!)
Your keys were exposed in `.env.example`. Rotate immediately:

```bash
# 1. Anthropic API Key
# → Go to: https://console.anthropic.com/settings/keys
# → Delete old key, create new one

# 2. Retell AI Key
# → Go to: https://app.retellai.com/settings
# → Regenerate API key

# 3. Supabase Key
# → Go to: https://supabase.com/dashboard/project/[YOUR_PROJECT]/settings/api
# → Generate new anon/service role key

# 4. Twilio Credentials
# → Go to: https://console.twilio.com/
# → Regenerate Auth Token

# 5. Update your .env file with NEW keys
cp .env.example .env
# Edit .env with your NEW keys
```

### 2. Check Git History
```bash
# Search for exposed secrets in git history:
git log -p | grep -i "api.*key\|secret\|password" | head -20

# If you find secrets, use git-filter-repo or BFG to clean:
# https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository
```

---

## 🔧 Install New Dev Tools

```bash
# Install development dependencies
pip install black ruff mypy pytest pytest-asyncio pytest-cov pytest-mock pre-commit

# Or update requirements.txt with:
cat >> requirements.txt << 'EOF'

# Development dependencies
black==24.0.0
ruff==0.3.0
mypy==1.9.0
pytest==8.1.0
pytest-asyncio==0.23.0
pytest-cov==4.1.0
pytest-mock==3.12.0
pre-commit==3.6.0
EOF

pip install -r requirements.txt
```

---

## 🐳 Run with Docker

```bash
# Build image
docker build -t post-discharge-agent .

# Run locally
docker-compose up

# Or run directly:
docker run -p 8000:8000 --env-file .env post-discharge-agent
```

---

## ✅ Set Up Testing

```bash
# Run tests
pytest

# With coverage
pytest --cov=. --cov-report=html

# View coverage report
open htmlcov/index.html
```

---

## 🎨 Code Formatting

```bash
# Format all code
black .

# Check without changing
black --check .

# Lint with ruff
ruff check .

# Auto-fix issues
ruff check --fix .

# Type checking
mypy . --ignore-missing-imports
```

---

## 🔒 Add Authentication (Next Step)

Create `auth.py`:
```python
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

security = HTTPBearer()

def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, "YOUR_SECRET_KEY", algorithms=["HS256"])
        return payload
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

# Use in routes:
@app.get("/patients", dependencies=[Depends(verify_token)])
async def get_patients():
    ...
```

---

## 📊 Set Up Monitoring

### Option A: Prometheus (Recommended)
```bash
pip install prometheus-client

# Add to main.py:
from prometheus_client import Counter, Histogram, make_asgi_app

# Metrics
REQUEST_COUNT = Counter('http_requests_total', 'Total requests')
REQUEST_LATENCY = Histogram('http_request_duration_seconds', 'Request latency')

# Mount metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)
```

### Option B: Sentry (Error Tracking)
```bash
pip install sentry-sdk[fastapi]

# Add to main.py:
import sentry_sdk
sentry_sdk.init(dsn="YOUR_SENTRY_DSN", traces_sample_rate=1.0)
```

---

## 📝 Updated Makefile Commands

Add to your `Makefile`:
```makefile
# Code quality
format:
	black .

lint:
	ruff check .

typecheck:
	mypy . --ignore-missing-imports

# Testing
test:
	pytest

test-cov:
	pytest --cov=. --cov-report=html

# Docker
docker-build:
	docker build -t post-discharge-agent .

docker-run:
	docker-compose up

# CI
ci: format lint test

# All checks before commit
pre-commit: format lint typecheck test
```

---

## 🔐 Environment Variables Needed

Update your `.env`:
```bash
# AI & Voice (ROTATE THESE!)
ANTHROPIC_API_KEY=sk-ant-YOUR_NEW_KEY_HERE
RETELL_API_KEY=key_YOUR_NEW_KEY_HERE
RETELL_PHONE_NUMBER=+1XXXXXXXXXX
RETELL_AGENT_ID=agent_YOUR_ID_HERE
ELEVENLABS_API_KEY=YOUR_KEY_HERE

# Database (ROTATE!)
SUPABASE_URL=https://YOUR_PROJECT.supabase.co
SUPABASE_KEY=YOUR_NEW_KEY_HERE

# SMS (Optional)
TWILIO_ACCOUNT_SID=ACXXXXXXXX
TWILIO_AUTH_TOKEN=YOUR_NEW_TOKEN
TWILIO_PHONE_NUMBER=+1XXXXXXXXXX

# New: Security
JWT_SECRET_KEY=generate-random-secret-here
JWT_ALGORITHM=HS256

# New: Monitoring (Optional)
SENTRY_DSN=https://your-sentry-dsn
```

---

## 🚦 Health Check Endpoints

Add these to your API:
```python
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/health/detailed")
async def health_detailed():
    # Check database
    try:
        await get_supabase_client().table('doctors').select('*').limit(1).execute()
        db_status = "ok"
    except:
        db_status = "error"
    
    return {
        "status": "ok",
        "database": db_status,
        "scheduler": app.state.scheduler.scheduler.running
    }
```

---

## 📚 Read These Documents

1. **`ANALYSIS_SUMMARY.md`** - Executive summary of issues
2. **`IMPROVEMENTS.md`** - Detailed 22-point improvement plan
3. **`README.md`** - Updated with security notes

---

## 🎯 Priority Order

### Week 1:
1. ✅ Rotate API keys
2. ⬜ Add authentication
3. ⬜ Add rate limiting
4. ⬜ Set up monitoring

### Week 2:
1. ⬜ Set up CI/CD
2. ⬜ Deploy to staging
3. ⬜ Add tests
4. ⬜ Code quality fixes

### Week 3-4:
1. ⬜ Full test coverage
2. ⬜ Performance optimization
3. ⬜ Documentation
4. ⬜ Production deployment

---

## 🆘 Need Help?

- **Security Questions**: Check OWASP guidelines
- **FastAPI Help**: https://fastapi.tiangolo.com/
- **Testing Help**: https://docs.pytest.org/
- **Docker Issues**: https://docs.docker.com/

---

**Good luck! 🚀**
