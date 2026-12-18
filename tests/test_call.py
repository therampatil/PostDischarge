import asyncio
from datetime import date

from agents.call_agent import RetellCallAgent
from db.queries import get_doctor, get_patient_by_name, get_patient_call_history


def _compute_recovery_day(discharge_date: date) -> int:
    delta_days = (date.today() - discharge_date).days + 1
    return 1 if delta_days < 1 else delta_days


async def main() -> None:
    patient = await get_patient_by_name("Ramesh Patil")
    if patient is None:
        raise RuntimeError("Seed patient 'Ramesh Patil' not found. Run db/migrations/002_seed.sql first.")

    doctor = await get_doctor(str(patient.doctor_id))
    call_history = await get_patient_call_history(str(patient.id))
    recovery_day = _compute_recovery_day(patient.discharge_date)

    agent = RetellCallAgent()
    call_id = await agent.initiate_call(patient, doctor, recovery_day, call_history)
    print("✅ Retell call initiated!")
    print(f"call_id = {call_id}")

    status = await agent.get_call_status(call_id)
    print(f"Status: {status}")


if __name__ == "__main__":
    asyncio.run(main())
