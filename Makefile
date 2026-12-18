run:
	uvicorn main:app --reload --port 8000

test-call:
	PYTHONPATH=. python3 tests/test_call.py

test-risk:
	PYTHONPATH=. python3 -m pytest tests/test_summary_risk.py -q

test-scheduler:
	PYTHONPATH=. python3 tests/test_scheduler.py

test-dashboard:
	PYTHONPATH=. python3 tests/test_dashboard.py

test-patients:
	PYTHONPATH=. python3 tests/test_patients.py

trigger-now:
	curl -X POST http://localhost:8000/scheduler/trigger-now

open-dashboard:
	open http://localhost:8000/static/dashboard.html

open-management:
	open http://localhost:8000/manage
