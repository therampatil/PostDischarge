import logging
from datetime import date, datetime
import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from db.models import PatientCreate
from db.queries import (
    create_patient,
    get_active_patient_by_phone,
    get_all_active_patients,
    get_doctor,
    get_latest_call_for_patient,
    get_patient,
    get_patient_call_history,
    update_patient,
    update_patient_schedule,
)
from scheduler.daily_caller import DailyCallScheduler
from utils.validators import (
    calculate_recovery_day,
    calculate_recovery_end,
    validate_language,
    validate_phone,
)


logger = logging.getLogger(__name__)
router = APIRouter()


class PatientRegistrationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    phone: str
    age: int = Field(ge=1, le=120)
    language: str
    diagnosis: str = Field(min_length=2, max_length=255)
    treatment: Optional[str] = Field(default=None, max_length=255)
    family_contact_phone: str
    address: str = Field(min_length=5, max_length=500)
    discharge_date: date
    recovery_days: int = Field(ge=1, le=365)
    doctor_id: str


class PatientUpdateRequest(BaseModel):
    phone: Optional[str] = None
    family_contact_phone: Optional[str] = None
    address: Optional[str] = Field(default=None, min_length=5, max_length=500)
    language: Optional[str] = None
    recovery_days: Optional[int] = Field(default=None, ge=1, le=365)
    is_active: Optional[bool] = None


class ExtendRecoveryRequest(BaseModel):
    additional_days: int = Field(ge=1, le=180)


class DailyScheduleRequest(BaseModel):
    call_time: str = Field(min_length=5, max_length=8)
    note: Optional[str] = None


def _get_scheduler(request: Request) -> DailyCallScheduler:
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not initialized")
    return scheduler


def _validate_call_time(raw: str) -> str:
    value = (raw or "").strip()
    if not re.fullmatch(r"^([01]\d|2[0-3]):([0-5]\d)$", value):
        raise ValueError("call_time must be in HH:MM format (00:00-23:59)")
    return value


def _format_time_12h(call_time: str) -> str:
    return datetime.strptime(call_time, "%H:%M").strftime("%I:%M %p")


@router.post("/register")
async def register_patient_route(payload: PatientRegistrationRequest, request: Request) -> Dict[str, Any]:
    try:
        phone = validate_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        family_contact_phone = validate_phone(payload.family_contact_phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"family_contact_phone: {exc}") from exc

    try:
        language = validate_language(payload.language)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if payload.discharge_date > date.today():
        raise HTTPException(status_code=422, detail="discharge_date cannot be in the future")

    duplicate = await get_active_patient_by_phone(phone)
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="Patient already active in system")

    try:
        await get_doctor(payload.doctor_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="doctor_id is invalid") from exc

    try:
        patient = await create_patient(
            PatientCreate(
                name=payload.name,
                phone=phone,
                age=payload.age,
                language=language,
                diagnosis=payload.diagnosis,
                treatment=(payload.treatment.strip() if payload.treatment else None),
                family_contact_phone=family_contact_phone,
                address=payload.address.strip(),
                discharge_date=payload.discharge_date,
                recovery_days=payload.recovery_days,
                doctor_id=payload.doctor_id,
                is_active=True,
            )
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Unable to register patient: {exc}") from exc

    first_call_triggered = False
    if payload.discharge_date == date.today():
        scheduler = _get_scheduler(request)
        try:
            await scheduler.trigger_manual_call(str(patient.id))
            first_call_triggered = True
        except Exception:  # noqa: BLE001
            logger.exception("Failed triggering first call for newly registered patient_id=%s", patient.id)

    recovery_end = calculate_recovery_end(patient.discharge_date, patient.recovery_days)

    return {
        "patient_id": str(patient.id),
        "name": patient.name,
        "message": "Patient registered successfully",
        "first_call_triggered": first_call_triggered,
        "recovery_start": patient.discharge_date.isoformat(),
        "recovery_end": recovery_end.isoformat(),
        "monitoring_days": patient.recovery_days,
    }


@router.get("/{patient_id}")
async def get_patient_route(patient_id: str) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    history = await get_patient_call_history(patient_id)
    latest_call = history[0] if history else None

    current_day = calculate_recovery_day(patient.discharge_date, patient.recovery_days)
    days_remaining = max(0, patient.recovery_days - current_day)

    return {
        "patient": patient.model_dump(mode="json"),
        "current_recovery_day": current_day,
        "days_remaining": days_remaining,
        "latest_risk_level": latest_call.risk_level if latest_call else "low",
        "total_calls_made": len(history),
        "last_call_date": latest_call.call_date.isoformat() if latest_call else None,
    }


@router.get("")
async def list_active_patients_route(
    language: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    doctor_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    patients = await get_all_active_patients()

    normalized_language = None
    if language is not None:
        try:
            normalized_language = validate_language(language)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    normalized_risk = risk_level.lower().strip() if risk_level else None
    if normalized_risk and normalized_risk not in {"low", "medium", "high"}:
        raise HTTPException(status_code=422, detail="risk_level must be one of: low, medium, high")

    filtered = []
    for patient in patients:
        if normalized_language and patient.language != normalized_language:
            continue
        if doctor_id and str(patient.doctor_id) != doctor_id:
            continue

        latest_call = await get_latest_call_for_patient(str(patient.id))
        latest_risk = latest_call.risk_level if latest_call else "low"
        latest_score = float(latest_call.risk_score) if latest_call else 0.0
        if normalized_risk and latest_risk != normalized_risk:
            continue

        history = await get_patient_call_history(str(patient.id))
        current_day = calculate_recovery_day(patient.discharge_date, patient.recovery_days)
        days_remaining = max(0, patient.recovery_days - current_day)

        filtered.append(
            {
                "id": str(patient.id),
                "name": patient.name,
                "phone": patient.phone,
                "age": patient.age,
                "language": patient.language,
                "diagnosis": patient.diagnosis,
                "treatment": patient.treatment,
                "family_contact_phone": patient.family_contact_phone,
                "address": patient.address,
                "discharge_date": patient.discharge_date.isoformat(),
                "recovery_days": patient.recovery_days,
                "current_recovery_day": current_day,
                "days_remaining": days_remaining,
                "is_active": patient.is_active,
                "daily_call_time": patient.daily_call_time,
                "daily_calls_enabled": patient.daily_calls_enabled,
                "latest_risk_level": latest_risk,
                "latest_risk_score": latest_score,
                "last_called_at": latest_call.created_at.isoformat() if latest_call else None,
                "total_calls": len(history),
            }
        )

    return {"count": len(filtered), "patients": filtered}


@router.patch("/{patient_id}")
async def update_patient_route(patient_id: str, payload: PatientUpdateRequest) -> Dict[str, Any]:
    updates: Dict[str, Any] = {}

    if payload.phone is not None:
        try:
            updates["phone"] = validate_phone(payload.phone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if payload.family_contact_phone is not None:
        try:
            updates["family_contact_phone"] = validate_phone(payload.family_contact_phone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"family_contact_phone: {exc}") from exc

    if payload.address is not None:
        updates["address"] = payload.address.strip()

    if payload.language is not None:
        try:
            updates["language"] = validate_language(payload.language)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if payload.recovery_days is not None:
        updates["recovery_days"] = payload.recovery_days

    if payload.is_active is not None:
        updates["is_active"] = payload.is_active

    updated = await update_patient(patient_id, **updates)
    if updated is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    if payload.is_active is False:
        logger.info("Patient manually_deactivated patient_id=%s", patient_id)
        return {"message": "Patient monitoring stopped"}

    return {"patient": updated.model_dump(mode="json")}


@router.delete("/{patient_id}/deactivate")
async def deactivate_patient_route(patient_id: str) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    history = await get_patient_call_history(patient_id)

    updated = await update_patient(patient_id, is_active=False)
    if updated is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    logger.info("Patient manually_deactivated patient_id=%s", patient_id)

    return {
        "message": "Patient deactivated successfully",
        "patient_name": patient.name,
        "total_calls": len(history),
    }


@router.post("/{patient_id}/extend")
async def extend_recovery_route(patient_id: str, payload: ExtendRecoveryRequest) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    new_recovery_days = patient.recovery_days + payload.additional_days
    updated = await update_patient(patient_id, recovery_days=new_recovery_days)
    if updated is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    return {
        "patient": updated.model_dump(mode="json"),
        "recovery_end": calculate_recovery_end(updated.discharge_date, updated.recovery_days).isoformat(),
    }


@router.post("/{patient_id}/schedule-daily")
async def schedule_daily_calls_route(
    patient_id: str,
    payload: DailyScheduleRequest,
    request: Request,
) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    if not patient.is_active:
        raise HTTPException(status_code=422, detail="Patient is not active")

    try:
        call_time = _validate_call_time(payload.call_time)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    updated = await update_patient_schedule(
        patient_id=patient_id,
        daily_call_time=call_time,
        daily_calls_enabled=True,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    scheduler = _get_scheduler(request)
    scheduler.schedule_patient_daily_calls(updated)

    current_day = calculate_recovery_day(updated.discharge_date, updated.recovery_days)
    calls_remaining = max(0, updated.recovery_days - current_day)
    recovery_end = calculate_recovery_end(updated.discharge_date, updated.recovery_days).isoformat()
    message = (
        "Daily calls enabled. "
        f"{updated.name} will be called at {_format_time_12h(call_time)} "
        f"for the next {calls_remaining} days."
    )

    return {
        "patient_id": str(updated.id),
        "patient_name": updated.name,
        "daily_call_time": call_time,
        "calls_remaining": calls_remaining,
        "recovery_end_date": recovery_end,
        "message": message,
        "note": payload.note,
    }


@router.delete("/{patient_id}/schedule-daily")
async def cancel_daily_calls_route(patient_id: str, request: Request) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    updated = await update_patient_schedule(
        patient_id=patient_id,
        daily_call_time=None,
        daily_calls_enabled=False,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    scheduler = _get_scheduler(request)
    await scheduler.cancel_patient_daily_calls(patient_id, patient_name=patient.name)

    return {"message": f"Daily calls stopped for {patient.name}"}
