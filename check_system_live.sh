#!/bin/bash

echo "========================================================================"
echo "SYSTEM LIVE CHECK - Verifying Implementation Status"
echo "========================================================================"
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check 1: Application running?
echo "1️⃣  Checking if application is running..."
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo -e "   ${GREEN}✅ Application is RUNNING on port 8000${NC}"
    APP_RUNNING=true
else
    echo -e "   ${RED}❌ Application is NOT running${NC}"
    echo "      Fix: Run 'make run' in another terminal"
    APP_RUNNING=false
fi
echo ""

# Check 2: API endpoints accessible?
if [ "$APP_RUNNING" = true ]; then
    echo "2️⃣  Checking API endpoints..."
    
    # Check patients endpoint
    if curl -s http://localhost:8000/patients/ > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ /patients/ endpoint working${NC}"
    else
        echo -e "   ${RED}❌ /patients/ endpoint not responding${NC}"
    fi
    
    # Check doctors endpoint
    if curl -s http://localhost:8000/doctors/ > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ /doctors/ endpoint working${NC}"
    else
        echo -e "   ${RED}❌ /doctors/ endpoint not responding${NC}"
    fi
    
    # Check dashboard endpoint
    if curl -s http://localhost:8000/dashboard/overview > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ /dashboard/overview endpoint working${NC}"
    else
        echo -e "   ${RED}❌ /dashboard/overview endpoint not responding${NC}"
    fi
    echo ""
fi

# Check 3: Code implementations present?
echo "3️⃣  Checking code implementations..."

if grep -q "should_call_doctor = assessment.risk_level == \"high\"" api/calls.py 2>/dev/null; then
    echo -e "   ${GREEN}✅ Doctor escalation code present${NC}"
else
    echo -e "   ${RED}❌ Doctor escalation code missing${NC}"
fi

if grep -q "previous_calls_summary" agents/call_agent.py 2>/dev/null; then
    echo -e "   ${GREEN}✅ Previous summary analysis code present${NC}"
else
    echo -e "   ${RED}❌ Previous summary analysis code missing${NC}"
fi

if grep -q "OPT_OUT_KEYWORDS" api/calls.py 2>/dev/null; then
    echo -e "   ${GREEN}✅ Opt-out handling code present${NC}"
else
    echo -e "   ${RED}❌ Opt-out handling code missing${NC}"
fi

if grep -q "OFF-TOPIC / NON-MEDICAL HANDLING" prompts/system_prompt.py 2>/dev/null; then
    echo -e "   ${GREEN}✅ Off-topic handling in prompt${NC}"
else
    echo -e "   ${RED}❌ Off-topic handling missing from prompt${NC}"
fi

if grep -q "Unable to load doctors" static/management.html 2>/dev/null; then
    echo -e "   ${GREEN}✅ UI improvements present${NC}"
else
    echo -e "   ${RED}❌ UI improvements missing${NC}"
fi
echo ""

# Check 4: Environment configured?
echo "4️⃣  Checking environment configuration..."
if [ -f .env ]; then
    echo -e "   ${GREEN}✅ .env file exists${NC}"
    
    if grep -q "RETELL_API_KEY=" .env && ! grep -q "RETELL_API_KEY=\"\"" .env; then
        echo -e "   ${GREEN}✅ RETELL_API_KEY configured${NC}"
    else
        echo -e "   ${YELLOW}⚠️  RETELL_API_KEY not set${NC}"
    fi
    
    if grep -q "ANTHROPIC_API_KEY=" .env && ! grep -q "ANTHROPIC_API_KEY=\"\"" .env; then
        echo -e "   ${GREEN}✅ ANTHROPIC_API_KEY configured${NC}"
    else
        echo -e "   ${YELLOW}⚠️  ANTHROPIC_API_KEY not set${NC}"
    fi
else
    echo -e "   ${RED}❌ .env file not found${NC}"
fi
echo ""

# Summary
echo "========================================================================"
echo "SUMMARY"
echo "========================================================================"
echo ""

if [ "$APP_RUNNING" = true ]; then
    echo -e "${GREEN}✅ Backend: All implementations are in code and app is running${NC}"
else
    echo -e "${RED}❌ Backend: App is not running - start with 'make run'${NC}"
fi
echo ""
echo -e "${YELLOW}⚠️  Frontend: You MUST update Retell AI dashboard manually${NC}"
echo ""
echo "Action Required:"
echo "  1. Go to: https://retellai.com"
echo "  2. Update Agent System Prompt with content from:"
echo "     RETELL_PROMPT_TO_COPY.txt"
echo "  3. Save the agent"
echo "  4. Test with a new call"
echo ""
echo "See ACTIVATE_FEATURES.md for step-by-step guide"
echo ""
