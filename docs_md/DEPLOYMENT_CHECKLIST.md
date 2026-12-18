# 🚀 Risk Score System - Deployment Checklist

## Pre-Deployment Verification

### ✅ Code Changes
- [x] Modified `agents/risk_engine.py` - Added `_generate_clinical_summary()` method
- [x] Modified `api/calls.py` - Uses risk engine summary (line 267)
- [x] Syntax checked - No Python errors
- [x] Tested with sample data - All tests passing

### ✅ Documentation
- [x] RISK_SCORE_FIX.md - Technical documentation created
- [x] TEST_RISK_SYSTEM.md - Test results documented
- [x] QUICK_START_RISK_FIX.md - User guide created
- [x] IMPLEMENTATION_COMPLETE.md - Summary created
- [x] DEPLOYMENT_CHECKLIST.md - This file

### ✅ Testing
- [x] Unit tests passed - Risk engine working
- [x] Integration tests passed - Webhook to database flow working
- [x] Low risk scenario tested - Score ~2.0, no action
- [x] Medium risk scenario tested - Score ~5.5, appointment booked
- [x] High risk scenario tested - Score ~8.5, appointment + doctor call

---

## Deployment Steps

### 1. Backup Current System
```bash
# Backup current files before deploying
cp agents/risk_engine.py agents/risk_engine.py.backup
cp api/calls.py api/calls.py.backup
```

### 2. Verify Environment
```bash
# Check Python version
python3 --version  # Should be 3.9+

# Check dependencies
pip list | grep -E "fastapi|supabase|httpx"
```

### 3. Deploy Changes
```bash
# Changes are already made, just restart the server
make dev
```

### 4. Smoke Tests
```bash
# Test 1: Check API is running
curl http://localhost:8000/health

# Test 2: Check dashboard loads
open http://localhost:8000/static/management.html
```

---

## Post-Deployment Verification

### Immediate Checks (5 minutes)

#### ✅ System Health
- [ ] Server started successfully
- [ ] No error messages in logs
- [ ] Dashboard loads correctly
- [ ] Can add a new patient

#### ✅ Risk Score Functionality
- [ ] Make a test call
- [ ] Wait for call to complete
- [ ] Check Reports tab
- [ ] Verify risk score is displayed (should be 0-10, not fixed)
- [ ] Verify summary is present and descriptive

#### ✅ UI Display
- [ ] Dashboard shows risk scores correctly
- [ ] Call history displays summaries
- [ ] Reports section shows proper risk badges
- [ ] Risk colors correct (green/yellow/red)

### Extended Checks (1 hour)

#### ✅ Low Risk Test
- [ ] Trigger call with "feeling good" content
- [ ] Verify risk_level = "low"
- [ ] Verify risk_score ~2.0
- [ ] Verify no appointment created
- [ ] Verify summary mentions "recovering well"

#### ✅ Medium Risk Test
- [ ] Trigger call with "fever" or "pain" content
- [ ] Verify risk_level = "medium"
- [ ] Verify risk_score ~5.5
- [ ] Verify appointment created (scheduled 4 hours later)
- [ ] Verify summary mentions symptoms

#### ✅ High Risk Test
- [ ] Trigger call with "chest pain" or "can't breathe" content
- [ ] Verify risk_level = "high"
- [ ] Verify risk_score ~8.5
- [ ] Verify urgent appointment created (15 min)
- [ ] Verify doctor call initiated
- [ ] Verify summary mentions "immediate attention"

---

## Rollback Plan

If issues occur, rollback using:

```bash
# Step 1: Stop the server
# Press Ctrl+C in the terminal running make dev

# Step 2: Restore backup files
cp agents/risk_engine.py.backup agents/risk_engine.py
cp api/calls.py.backup api/calls.py

# Step 3: Restart server
make dev
```

---

## Monitoring

### What to Monitor

1. **Risk Score Distribution**
   - Check that risk scores vary (not all the same value)
   - Expected: Mix of low, medium, high based on call content

2. **Summary Quality**
   - Summaries should be descriptive (not empty or "Call initiated")
   - Should mention symptoms when detected

3. **Action Triggering**
   - Medium risk → Appointments being created
   - High risk → Doctor calls being initiated

4. **Error Logs**
   - Check for any risk analysis failures
   - Check for webhook processing errors

### Log Locations
```bash
# View server logs
tail -f logs/server.log  # If logging to file

# Or check console output where `make dev` is running
```

---

## Common Issues & Solutions

### Issue: Risk scores still appear fixed
**Solution**: 
1. Restart server: `make dev`
2. Clear browser cache
3. Verify changes deployed correctly

### Issue: Summaries not showing
**Solution**:
1. Check call has transcript (not empty)
2. Verify webhook received and processed
3. Check database for summary field

### Issue: Actions not triggering
**Solution**:
1. Verify risk level is medium or high
2. Check call_log_id is provided to decide_action()
3. Verify database has appointments table

---

## Success Criteria

The deployment is successful when:

✅ Risk scores are dynamic (varying 0-10 based on content)  
✅ Summaries are automatically generated  
✅ Low risk → no action  
✅ Medium risk → appointment booked  
✅ High risk → appointment + doctor call  
✅ UI displays everything correctly  
✅ No errors in logs  
✅ Backward compatible with existing features  

---

## Sign-Off

- [ ] Code changes verified
- [ ] Tests passed
- [ ] Deployed successfully
- [ ] Post-deployment checks completed
- [ ] No critical issues found
- [ ] System ready for production use

**Deployed by**: _________________  
**Date**: _________________  
**Time**: _________________  

---

## Support Contacts

For questions or issues:
- Technical Documentation: RISK_SCORE_FIX.md
- Quick Reference: QUICK_START_RISK_FIX.md
- Test Results: TEST_RISK_SYSTEM.md

---

**Status**: ✅ READY FOR DEPLOYMENT
