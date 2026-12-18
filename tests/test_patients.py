import asyncio
from datetime import date
import json

import httpx


BASE_URL = "http://localhost:8000"


async def main() -> None:
    async with httpx.AsyncClient(timeout=20.0) as client:
        print("\n1) Register Dr. Sharma")
        doctor_payload = {
            "name": "Dr. Sharma",
            "phone": "+919998887776",
            "email": "dr.sharma@example.com",
            "specialty": "Orthopedics",
        }
        res = await client.post(f"{BASE_URL}/doctors/register", json=doctor_payload)
        if res.status_code == 409:
            print("Doctor already exists, fetching doctors list...")
            doctors_res = await client.get(f"{BASE_URL}/doctors")
            doctors = doctors_res.json().get("doctors", [])
            doctor = next((d for d in doctors if d.get("email") == doctor_payload["email"]), None)
            if doctor is None:
                raise RuntimeError("Doctor conflict reported but doctor not found in list")
            doctor_id = doctor["id"]
        elif res.is_success:
            doctor = res.json().get("doctor", {})
            doctor_id = doctor.get("id")
            print("Doctor registered:", json.dumps(doctor, indent=2))
        else:
            raise RuntimeError(f"Doctor registration failed: {res.status_code} {res.text}")

        print("\n2) Register patient Priya Kulkarni")
        patient_payload = {
            "name": "Priya Kulkarni",
            "phone": "+919876543210",
            "age": 47,
            "language": "marathi",
            "diagnosis": "knee surgery",
            "discharge_date": date.today().isoformat(),
            "recovery_days": 21,
            "doctor_id": doctor_id,
        }
        res = await client.post(f"{BASE_URL}/patients/register", json=patient_payload)
        if not res.is_success:
            raise RuntimeError(f"Patient registration failed: {res.status_code} {res.text}")
        registration = res.json()
        patient_id = registration["patient_id"]
        print(json.dumps(registration, indent=2))

        print("\n3) Verify patient appears in GET /patients")
        patients_res = await client.get(f"{BASE_URL}/patients")
        patients = patients_res.json().get("patients", [])
        present = any(str(p.get("id")) == patient_id for p in patients)
        print(f"Patient present in active list: {present}")

        print("\n4) Duplicate registration should return 409")
        dup_res = await client.post(f"{BASE_URL}/patients/register", json=patient_payload)
        print(f"Duplicate registration status: {dup_res.status_code}")
        if dup_res.status_code != 409:
            raise RuntimeError(f"Expected 409 for duplicate registration, got {dup_res.status_code}")

        print("\n5) Extend recovery by 7 days")
        extend_res = await client.post(
            f"{BASE_URL}/patients/{patient_id}/extend",
            json={"additional_days": 7},
        )
        if not extend_res.is_success:
            raise RuntimeError(f"Extend failed: {extend_res.status_code} {extend_res.text}")
        print(json.dumps(extend_res.json(), indent=2))

        print("\n6) Deactivate patient")
        deactivate_res = await client.delete(f"{BASE_URL}/patients/{patient_id}/deactivate")
        if not deactivate_res.is_success:
            raise RuntimeError(f"Deactivate failed: {deactivate_res.status_code} {deactivate_res.text}")
        print(json.dumps(deactivate_res.json(), indent=2))

        print("\n7) Verify patient no longer in active list")
        patients_res_after = await client.get(f"{BASE_URL}/patients")
        patients_after = patients_res_after.json().get("patients", [])
        present_after = any(str(p.get("id")) == patient_id for p in patients_after)
        print(f"Patient present after deactivation: {present_after}")


if __name__ == "__main__":
    asyncio.run(main())
