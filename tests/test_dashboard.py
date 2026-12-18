import asyncio
import json

import httpx


BASE_URL = "http://localhost:8000"


async def main() -> None:
    async with httpx.AsyncClient(timeout=20.0) as client:
        overview = (await client.get(f"{BASE_URL}/dashboard/overview")).json()
        print("\n1) /dashboard/overview")
        print(json.dumps(overview, indent=2))

        patients = (await client.get(f"{BASE_URL}/dashboard/patients")).json()
        print("\n2) /dashboard/patients")
        print(json.dumps(patients, indent=2))

        high_risk = (await client.get(f"{BASE_URL}/dashboard/high-risk")).json()
        print("\n3) /dashboard/high-risk")
        print(json.dumps(high_risk, indent=2))

        appointments = (await client.get(f"{BASE_URL}/dashboard/appointments")).json()
        print("\n4) /dashboard/appointments")
        print(json.dumps(appointments, indent=2))

        patient_id = None
        patient_list = patients.get("patients", [])
        for patient in patient_list:
            if "ramesh" in str(patient.get("name", "")).lower():
                patient_id = patient.get("id")
                break

        if patient_id is None and patient_list:
            patient_id = patient_list[0].get("id")

        if not patient_id:
            print("\n5) /dashboard/risk-trend/{patient_id}")
            print("No patients found; skipping risk trend call.")
            return

        risk_trend = (await client.get(f"{BASE_URL}/dashboard/risk-trend/{patient_id}")).json()
        print("\n5) /dashboard/risk-trend/{patient_id}")
        print(json.dumps(risk_trend, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
