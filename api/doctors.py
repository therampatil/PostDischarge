from datetime import date
from typing import Any, Dict
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from db.queries import (
    create_doctor,
    get_all_active_patients,
    get_all_doctors,
    get_doctor,
    get_doctor_by_email,
    get_high_risk_calls_today,
)
from utils.validators import validate_phone


router = APIRouter()


class DoctorRegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    phone: str
    email: str = Field(min_length=5, max_length=320)
    specialty: str = Field(min_length=2, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("name must not be empty")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("email must be a valid format")
        return cleaned


@router.post("/register")
async def register_doctor_route(payload: DoctorRegisterRequest) -> Dict[str, Any]:
    try:
        cleaned_phone = validate_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = await get_doctor_by_email(payload.email)
    if existing is not None:
        raise HTTPException(status_code=409, detail="Doctor already exists")

    doctor = await create_doctor(
        name=payload.name,
        phone=cleaned_phone,
        email=payload.email,
        specialty=payload.specialty,
        calendar_id=f"calendar-{uuid4()}",
    )
    return {
        "id": str(doctor.id),
        "name": doctor.name,
        "phone": doctor.phone,
        "email": doctor.email,
        "specialty": doctor.specialty,
    }


@router.get("")
async def list_doctors_route() -> Dict[str, Any]:
    doctors = await get_all_doctors()
    active_patients = await get_all_active_patients()

    patients_per_doctor: Dict[str, int] = {}
    for patient in active_patients:
        doctor_id = str(patient.doctor_id)
        patients_per_doctor[doctor_id] = patients_per_doctor.get(doctor_id, 0) + 1

    payload = []
    for item in doctors:
        payload.append(
            {
                "id": str(item.id),
                "name": item.name,
                "phone": item.phone,
                "email": item.email,
                "specialty": item.specialty,
                "active_patients_count": patients_per_doctor.get(str(item.id), 0),
            }
        )

    return {"doctors": payload, "count": len(payload)}


@router.get("/{doctor_id}")
async def get_doctor_route(doctor_id: str) -> Dict[str, Any]:
    try:
        doctor = await get_doctor(doctor_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Doctor not found") from exc

    active_patients = await get_all_active_patients()
    doctor_patient_ids = {str(patient.id) for patient in active_patients if str(patient.doctor_id) == doctor_id}

    today_high_risk_calls = await get_high_risk_calls_today()
    high_risk_count = sum(1 for call in today_high_risk_calls if str(call.patient_id) in doctor_patient_ids)

    return {
        "doctor": doctor.model_dump(mode="json"),
        "active_patients_count": len(doctor_patient_ids),
        "today_high_risk_patients_count": high_risk_count,
        "date": date.today().isoformat(),
    }
