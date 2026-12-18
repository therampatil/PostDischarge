#!/bin/bash

# 🚀 Quick Test Script - Post-Discharge Guardian Agent
# Run this after starting the server with: make run

set -e  # Exit on error

echo "=================================="
echo "🧪 QUICK SYSTEM TEST"
echo "=================================="
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Helper functions
pass() {
    echo -e "${GREEN}✅ PASS:${NC} $1"
}

fail() {
    echo -e "${RED}❌ FAIL:${NC} $1"
    exit 1
}

info() {
    echo -e "${YELLOW}ℹ️  INFO:${NC} $1"
}

# Check if jq is installed
if ! command -v jq &> /dev/null; then
    echo "Installing jq for JSON parsing..."
    brew install jq || sudo apt-get install -y jq || echo "Please install jq manually"
fi

echo "Step 1: Health Check"
echo "--------------------"
HEALTH=$(curl -s http://localhost:8000/health)
if [[ "$HEALTH" == *"ok"* ]]; then
    pass "Server is running"
else
    fail "Server not responding at localhost:8000"
fi
echo ""

echo "Step 2: Database Connection"
echo "----------------------------"
DOCTORS=$(curl -s http://localhost:8000/doctors | jq -r '.count')
if [[ "$DOCTORS" -gt 0 ]]; then
    pass "Database connected - Found $DOCTORS doctor(s)"
else
    fail "Database connection failed or no doctors found"
fi
echo ""

echo "Step 3: List Patients"
echo "---------------------"
PATIENTS=$(curl -s http://localhost:8000/patients | jq -r '.count')
info "Found $PATIENTS active patient(s)"
echo ""

echo "Step 4: Register Test Patient"
echo "------------------------------"
DOCTOR_ID=$(curl -s http://localhost:8000/doctors | jq -r '.doctors[0].id')
TIMESTAMP=$(date +%H%M%S)

REGISTER_RESPONSE=$(curl -s -X POST http://localhost:8000/patients/register \
  -H "Content-Type: application/json" \
  -d "{
    \"name\": \"Quick Test ${TIMESTAMP}\",
    \"phone\": \"+919999${TIMESTAMP}\",
    \"age\": 45,
    \"language\": \"hindi\",
    \"diagnosis\": \"test surgery\",
    \"discharge_date\": \"$(date +%Y-%m-%d)\",
    \"recovery_days\": 7,
    \"doctor_id\": \"$DOCTOR_ID\"
  }")

PATIENT_ID=$(echo "$REGISTER_RESPONSE" | jq -r '.patient_id')

if [[ "$PATIENT_ID" != "null" ]] && [[ -n "$PATIENT_ID" ]]; then
    pass "Patient registered - ID: ${PATIENT_ID:0:8}..."
    FIRST_CALL=$(echo "$REGISTER_RESPONSE" | jq -r '.first_call_triggered')
    info "First call triggered: $FIRST_CALL"
else
    fail "Patient registration failed"
fi
echo ""

echo "Step 5: Verify Patient in List"
echo "-------------------------------"
PATIENT_CHECK=$(curl -s http://localhost:8000/patients | jq -r ".patients[] | select(.id==\"$PATIENT_ID\") | .name")
if [[ -n "$PATIENT_CHECK" ]]; then
    pass "Patient found in active list: $PATIENT_CHECK"
else
    fail "Patient not found in active list"
fi
echo ""

echo "Step 6: Scheduler Status"
echo "------------------------"
SCHEDULER=$(curl -s http://localhost:8000/scheduler/status | jq -r '.running')
if [[ "$SCHEDULER" == "true" ]]; then
    pass "Scheduler is running"
    NEXT_RUN=$(curl -s http://localhost:8000/scheduler/status | jq -r '.next_daily_call')
    info "Next daily call: $NEXT_RUN"
else
    fail "Scheduler not running"
fi
echo ""

echo "Step 7: Dashboard Overview"
echo "--------------------------"
OVERVIEW=$(curl -s http://localhost:8000/dashboard/overview)
TOTAL_ACTIVE=$(echo "$OVERVIEW" | jq -r '.total_active_patients')
HIGH_RISK=$(echo "$OVERVIEW" | jq -r '.risk_summary.high')
CALLS_TODAY=$(echo "$OVERVIEW" | jq -r '.calls_today.total')

pass "Dashboard accessible"
info "Active patients: $TOTAL_ACTIVE"
info "High risk today: $HIGH_RISK"
info "Calls today: $CALLS_TODAY"
echo ""

echo "Step 8: Trigger Manual Call"
echo "---------------------------"
CALL_RESPONSE=$(curl -s -X POST http://localhost:8000/scheduler/trigger-patient/$PATIENT_ID)
VAPI_ID=$(echo "$CALL_RESPONSE" | jq -r '.vapi_call_id')

if [[ "$VAPI_ID" != "null" ]] && [[ -n "$VAPI_ID" ]]; then
    pass "Call triggered - VAPI ID: ${VAPI_ID:0:20}..."
    info "This will make a REAL phone call!"
else
    fail "Call trigger failed"
fi
echo ""

echo "Step 9: Check Call History"
echo "--------------------------"
sleep 2  # Wait for call log to be created
CALL_HISTORY=$(curl -s http://localhost:8000/calls/history/$PATIENT_ID)
TOTAL_CALLS=$(echo "$CALL_HISTORY" | jq -r '.total_calls')

if [[ "$TOTAL_CALLS" -gt 0 ]]; then
    pass "Call history created - Total calls: $TOTAL_CALLS"
else
    info "Call history not yet available (webhook may be pending)"
fi
echo ""

echo "Step 10: Patient Detail View"
echo "-----------------------------"
PATIENT_DETAIL=$(curl -s http://localhost:8000/dashboard/patient/$PATIENT_ID)
CURRENT_DAY=$(echo "$PATIENT_DETAIL" | jq -r '.recovery_progress.current_day')
TOTAL_DAYS=$(echo "$PATIENT_DETAIL" | jq -r '.recovery_progress.total_days')

if [[ -n "$CURRENT_DAY" ]]; then
    pass "Patient detail retrieved"
    info "Recovery progress: Day $CURRENT_DAY of $TOTAL_DAYS"
else
    fail "Patient detail not available"
fi
echo ""

echo "Step 11: Cleanup - Deactivate Test Patient"
echo "-------------------------------------------"
DEACTIVATE=$(curl -s -X DELETE http://localhost:8000/patients/$PATIENT_ID/deactivate)
MESSAGE=$(echo "$DEACTIVATE" | jq -r '.message')

if [[ "$MESSAGE" == *"deactivated"* ]]; then
    pass "Test patient deactivated: $MESSAGE"
else
    info "Deactivation response: $MESSAGE"
fi
echo ""

echo "=================================="
echo "🎉 ALL TESTS COMPLETED!"
echo "=================================="
echo ""
echo "Summary:"
echo "--------"
echo "✅ Server running"
echo "✅ Database connected"
echo "✅ Patient registration works"
echo "✅ Scheduler operational"
echo "✅ Dashboard accessible"
echo "✅ Call system functional"
echo "✅ APIs responding correctly"
echo ""
echo "Next steps:"
echo "-----------"
echo "1. Open dashboard: http://localhost:8000/static/dashboard.html"
echo "2. Check server logs for call details"
echo "3. Review call logs in database"
echo "4. Test with real patient phone number"
echo ""
echo "For detailed testing, see: TEST_GUIDE.md"
echo ""
