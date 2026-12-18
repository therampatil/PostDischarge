import asyncio
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

sys.path.append(str(Path(__file__).resolve().parents[1]))

from db.models import CallLogResponse, Doctor, PatientResponse
from scheduler import daily_caller as scheduler_module
from scheduler.daily_caller import DailyCallScheduler


logging.basicConfig(level=logging.INFO)


def _fake_patients() -> list[PatientResponse]:
    now = datetime.utcnow()
    return [
        PatientResponse(
            id=uuid4(),
            name="Ramesh Patil",
            phone="+919999999999",
            age=58,
            language="hindi",
            diagnosis="Post-op hernia repair",
            discharge_date=date.today() - timedelta(days=5),
            recovery_days=14,
            doctor_id=uuid4(),
            is_active=True,
            created_at=now,
        ),
        PatientResponse(
            id=uuid4(),
            name="Sunita Deshmukh",
            phone="+918888888888",
            age=64,
            language="marathi",
            diagnosis="Post-op knee replacement",
            discharge_date=date.today() - timedelta(days=3),
            recovery_days=21,
            doctor_id=uuid4(),
            is_active=True,
            created_at=now,
        ),
    ]


async def _fake_get_patients_due_for_call_today() -> list[PatientResponse]:
    return _fake_patients()


async def _fake_get_doctor(doctor_id: str) -> Doctor:
    return Doctor(
        id=doctor_id,
        name="Dr. Priya Shah",
        phone="+917777777777",
        email="priya.shah@hospital.com",
        specialty="General Surgery",
        calendar_id="cal_123",
        created_at=datetime.utcnow(),
    )


async def _fake_get_patient_call_history(patient_id: str):
    return []


async def _fake_get_todays_call_for_patient(patient_id: str):
    return None


async def _fake_get_todays_calls() -> list[CallLogResponse]:
    return []


async def _fake_get_patient(patient_id: str) -> PatientResponse:
    for p in _fake_patients():
        if str(p.id) == patient_id:
            return p
    return _fake_patients()[0]


async def _fake_initiate_call(patient, doctor, recovery_day, call_history):
    return f"mock-vapi-{patient.name.lower().replace(' ', '-')}-{recovery_day}"


async def main() -> None:
    scheduler_module.get_patients_due_for_call_today = _fake_get_patients_due_for_call_today
    scheduler_module.get_doctor = _fake_get_doctor
    scheduler_module.get_patient_call_history = _fake_get_patient_call_history
    scheduler_module.get_todays_call_for_patient = _fake_get_todays_call_for_patient
    scheduler_module.get_todays_calls = _fake_get_todays_calls
    scheduler_module.get_patient = _fake_get_patient

    scheduler = DailyCallScheduler()
    scheduler.agent.initiate_call = _fake_initiate_call
    scheduler.start()

    summary = await scheduler.daily_call_job()
    status = scheduler.get_scheduler_status()

    print("\nScheduler test run complete")
    print(f"patients_called: {summary.get('calls_initiated', 0)}")
    print(f"patients_due: {summary.get('total_patients_due', 0)}")
    print(f"next_run_time: {status.get('next_daily_call')}")
    print(f"scheduler_running: {status.get('running')}")

    scheduler.stop()


if __name__ == "__main__":
    asyncio.run(main())
