from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from db.queries import (
    get_all_active_patients,
    get_all_call_logs_for_today,
    get_all_reports,
    get_appointment_by_id,
    get_call_log,
    get_doctor,
    get_high_risk_calls_today,
    get_patient,
    get_patient_call_history,
    get_risk_trend,
    get_todays_call_for_patient,
    get_upcoming_appointments,
    update_appointment_status,
)


router = APIRouter()


class AppointmentStatusUpdate(BaseModel):
    status: Literal["completed", "cancelled"]


def _compute_recovery_day(discharge_date: date) -> int:
    return max(1, (date.today() - discharge_date).days + 1)


def _compute_recovery_progress(patient: Any) -> Dict[str, int]:
    current_day = _compute_recovery_day(patient.discharge_date)
    total_days = int(patient.recovery_days)
    percent_complete = min(100, int((current_day / total_days) * 100)) if total_days > 0 else 0
    days_remaining = max(0, total_days - current_day)
    return {
        "current_day": current_day,
        "total_days": total_days,
        "percent_complete": percent_complete,
        "days_remaining": days_remaining,
    }


def _derive_patient_status(latest_risk_level: str, called_today: bool) -> str:
    if not called_today:
        return "not_called_today"
    if latest_risk_level == "high":
        return "needs_attention"
    if latest_risk_level == "medium":
        return "monitoring"
    return "on_track"


def _extract_call_summary(transcript: str) -> str:
    clean = (transcript or "").strip()
    if not clean:
        return ""
    return clean[:200]


async def _get_upcoming_appointments_for_active_doctors() -> List[Any]:
    active_patients = await get_all_active_patients()
    doctor_ids = sorted({str(patient.doctor_id) for patient in active_patients})

    appointments_by_id: Dict[str, Any] = {}
    for doctor_id in doctor_ids:
        for appointment in await get_upcoming_appointments(doctor_id):
            appointments_by_id[str(appointment.id)] = appointment

    return list(appointments_by_id.values())


@router.get("/overview")
async def dashboard_overview() -> Dict[str, Any]:
    today_iso = date.today().isoformat()
    active_patients = await get_all_active_patients()
    todays_calls = await get_all_call_logs_for_today()
    high_risk_calls = await get_high_risk_calls_today()
    appointments = await _get_upcoming_appointments_for_active_doctors()

    completed = sum(1 for call in todays_calls if call.status == "completed")
    no_answer = sum(1 for call in todays_calls if call.status == "no_answer")
    pending = max(0, len(todays_calls) - completed - no_answer)

    risk_summary = {
        "high": sum(1 for call in todays_calls if call.risk_level == "high"),
        "medium": sum(1 for call in todays_calls if call.risk_level == "medium"),
        "low": sum(1 for call in todays_calls if call.risk_level == "low"),
    }

    patient_by_id = {str(patient.id): patient for patient in active_patients}
    patients_needing_attention = []
    for call in sorted(todays_calls, key=lambda item: item.risk_score, reverse=True):
        if call.risk_level not in {"high", "medium"}:
            continue
        patient = patient_by_id.get(str(call.patient_id))
        if patient is None:
            continue
        patients_needing_attention.append(
            {
                "patient_id": str(patient.id),
                "patient_name": patient.name,
                "risk_level": call.risk_level,
                "risk_score": call.risk_score,
                "symptoms": call.symptoms_detected,
                "recovery_day": call.recovery_day,
                "action_taken": call.action_taken,
            }
        )

    appointments_today = sum(1 for appt in appointments if appt.scheduled_at.date().isoformat() == today_iso)

    return {
        "date": today_iso,
        "total_active_patients": len(active_patients),
        "calls_today": {
            "total": len(todays_calls),
            "completed": completed,
            "no_answer": no_answer,
            "pending": pending,
        },
        "risk_summary": risk_summary,
        "appointments_today": appointments_today,
        "patients_needing_attention": patients_needing_attention,
        "high_risk_today": len(high_risk_calls),
    }


@router.get("/patients")
async def dashboard_patients() -> Dict[str, Any]:
    patients = await get_all_active_patients()
    payload = []

    for patient in patients:
        history = await get_patient_call_history(str(patient.id))
        latest_call = history[0] if history else None
        todays_call = await get_todays_call_for_patient(str(patient.id))

        progress = _compute_recovery_progress(patient)
        latest_risk_level = latest_call.risk_level if latest_call else "low"
        latest_risk_score = latest_call.risk_score if latest_call else 0.0

        payload.append(
            {
                "id": str(patient.id),
                "name": patient.name,
                "age": patient.age,
                "diagnosis": patient.diagnosis,
                "recovery_day": progress["current_day"],
                "recovery_days_total": progress["total_days"],
                "recovery_progress_pct": progress["percent_complete"],
                "latest_risk_level": latest_risk_level,
                "latest_risk_score": latest_risk_score,
                "last_called_at": latest_call.created_at.isoformat() if latest_call else None,
                "total_calls": len(history),
                "missed_calls": sum(1 for call in history if call.status == "no_answer"),
                "status": _derive_patient_status(latest_risk_level, called_today=todays_call is not None),
            }
        )

    return {"patients": payload}


@router.get("/patient/{patient_id}")
async def dashboard_patient_detail(patient_id: str) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
        doctor = await get_doctor(str(patient.doctor_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient or doctor not found") from exc

    history = await get_patient_call_history(patient_id)
    trend_logs = await get_risk_trend(patient_id)

    doctor_appointments = await get_upcoming_appointments(str(patient.doctor_id))
    upcoming_appointments = [
        appt.model_dump(mode="json")
        for appt in doctor_appointments
        if str(appt.patient_id) == patient_id
    ]

    return {
        "patient": patient.model_dump(mode="json"),
        "doctor": doctor.model_dump(mode="json"),
        "recovery_progress": _compute_recovery_progress(patient),
        "risk_trend": [
            {
                "day": log.recovery_day,
                "risk_score": log.risk_score,
                "risk_level": log.risk_level,
            }
            for log in trend_logs
        ],
        "call_history": [
            {
                "recovery_day": log.recovery_day,
                "call_date": log.call_date.isoformat(),
                "duration_seconds": log.duration_seconds,
                "risk_score": log.risk_score,
                "risk_level": log.risk_level,
                "symptoms_detected": log.symptoms_detected,
                "action_taken": log.action_taken,
                "summary": str(getattr(log, "summary", "") or "").strip() or _extract_call_summary(log.transcript),
                "transcript": log.transcript,
            }
            for log in history
        ],
        "upcoming_appointments": upcoming_appointments,
    }


@router.get("/high-risk")
async def dashboard_high_risk() -> Dict[str, Any]:
    high_risk_calls = await get_high_risk_calls_today()

    patient_cache: Dict[str, Any] = {}
    entries = []
    for call in high_risk_calls:
        patient_id = str(call.patient_id)
        if patient_id not in patient_cache:
            try:
                patient_cache[patient_id] = await get_patient(patient_id)
            except ValueError:
                continue

        patient = patient_cache[patient_id]
        entries.append(
            {
                "patient_id": patient_id,
                "patient_name": patient.name,
                "patient_phone": patient.phone,
                "risk_level": call.risk_level,
                "risk_score": call.risk_score,
                "symptoms_detected": call.symptoms_detected,
                "recovery_day": call.recovery_day,
                "action_taken": call.action_taken,
                "call_date": call.call_date.isoformat(),
            }
        )

    return {
        "high_risk_patients": entries,
        "total": len(entries),
        "generated_at": datetime.utcnow().isoformat(),
    }


@router.get("/appointments")
async def dashboard_appointments() -> Dict[str, Any]:
    appointments = await _get_upcoming_appointments_for_active_doctors()

    patient_cache: Dict[str, Any] = {}
    call_cache: Dict[str, Any] = {}
    payload = []

    for appt in appointments:
        patient_id = str(appt.patient_id)
        call_log_id = str(appt.call_log_id)

        if patient_id not in patient_cache:
            try:
                patient_cache[patient_id] = await get_patient(patient_id)
            except ValueError:
                continue

        if call_log_id not in call_cache:
            call_cache[call_log_id] = await get_call_log(call_log_id)

        patient = patient_cache[patient_id]
        call_log = call_cache.get(call_log_id)

        payload.append(
            {
                "id": str(appt.id),
                "patient_name": patient.name,
                "patient_phone": patient.phone,
                "scheduled_at": appt.scheduled_at.isoformat(),
                "reason": appt.reason,
                "recovery_day": call_log.recovery_day if call_log else None,
                "risk_score": call_log.risk_score if call_log else None,
                "status": appt.status,
            }
        )

    return {"appointments": payload, "total": len(payload)}


@router.patch("/appointments/{appointment_id}")
async def dashboard_update_appointment(appointment_id: str, body: AppointmentStatusUpdate) -> Dict[str, Any]:
    existing = await get_appointment_by_id(appointment_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Appointment not found")

    updated = await update_appointment_status(appointment_id, body.status)
    if updated is None:
        raise HTTPException(status_code=500, detail="Failed to update appointment")

    return {"appointment": updated.model_dump(mode="json")}


@router.get("/risk-trend/{patient_id}")
async def dashboard_risk_trend(patient_id: str) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    trend_logs = await get_risk_trend(patient_id)
    data_points = [
        {
            "day": log.recovery_day,
            "date": log.call_date.isoformat(),
            "score": log.risk_score,
        }
        for log in trend_logs
    ]

    scores = [float(item["score"]) for item in data_points]
    average_score = round(sum(scores) / len(scores), 2) if scores else 0.0

    last_scores = scores[-3:]
    trend = "stable"
    if len(last_scores) >= 3:
        if last_scores[0] < last_scores[1] < last_scores[2]:
            trend = "worsening"
        elif last_scores[0] > last_scores[1] > last_scores[2]:
            trend = "improving"

    return {
        "patient_name": patient.name,
        "data_points": data_points,
        "average_score": average_score,
        "trend": trend,
    }


@router.get("/reports/all")
async def dashboard_all_reports(
    doctor_id: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    days: int = Query(default=7),
    search: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    normalized_risk = None
    if risk_level is not None and str(risk_level).strip():
        normalized_risk = str(risk_level).strip().lower()
        if normalized_risk not in {"high", "medium", "low"}:
            raise HTTPException(status_code=422, detail="risk_level must be one of: high, medium, low")

    if days not in {1, 7, 30}:
        raise HTTPException(status_code=422, detail="days must be one of: 1, 7, 30")

    reports = await get_all_reports(
        doctor_id=doctor_id,
        risk_level=normalized_risk,
        days=days,
        search=search,
    )

    return {
        "reports": reports,
        "total": len(reports),
        "high_risk_count": sum(1 for item in reports if item.get("risk_level") == "high"),
        "medium_risk_count": sum(1 for item in reports if item.get("risk_level") == "medium"),
        "low_risk_count": sum(1 for item in reports if item.get("risk_level") == "low"),
    }
