import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from postgrest.exceptions import APIError

from db import supabase
from db.models import (
    AppointmentCreate,
    AppointmentResponse,
    CallLogCreate,
    CallLogResponse,
    Doctor,
    PatientCreate,
    PatientResponse,
)


PATIENTS_TABLE = "patients"
DOCTORS_TABLE = "doctors"
CALL_LOGS_TABLE = "call_logs"
APPOINTMENTS_TABLE = "appointments"


def _is_missing_column_error(exc: APIError, column_name: str) -> bool:
    if str(getattr(exc, "code", "")).strip() != "42703":
        return False
    message = str(getattr(exc, "message", "")).lower()
    return column_name.lower() in message


def _single_row(response: Any) -> Dict[str, Any]:
    data = getattr(response, "data", None)
    if not data:
        raise ValueError("No rows returned from database")
    if isinstance(data, list):
        return data[0]
    return data


def _rows(response: Any) -> List[Dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None:
        return []
    if isinstance(data, list):
        return data
    return [data]


def _to_patient_response(row: Dict[str, Any]) -> PatientResponse:
    return PatientResponse.model_validate(row)


def _to_call_log_response(row: Dict[str, Any]) -> CallLogResponse:
    return CallLogResponse.model_validate(row)


def _to_appointment_response(row: Dict[str, Any]) -> AppointmentResponse:
    return AppointmentResponse.model_validate(row)


def _to_doctor(row: Dict[str, Any]) -> Doctor:
    return Doctor.model_validate(row)


async def create_patient(patient: PatientCreate) -> PatientResponse:
    payload = patient.model_dump(mode="json")
    try:
        response = supabase.table(PATIENTS_TABLE).insert(payload).execute()
    except APIError as exc:
        # Backward compatibility for databases that have not yet applied
        # optional patient detail columns.
        fallback_payload = dict(payload)
        trimmed = False
        for optional_column in ("treatment", "family_contact_phone", "address"):
            if optional_column in fallback_payload and _is_missing_column_error(exc, optional_column):
                fallback_payload.pop(optional_column, None)
                trimmed = True
        if not trimmed:
            raise
        response = supabase.table(PATIENTS_TABLE).insert(fallback_payload).execute()
    return _to_patient_response(_single_row(response))


async def get_patient(patient_id: str) -> PatientResponse:
    response = (
        supabase.table(PATIENTS_TABLE)
        .select("*")
        .eq("id", patient_id)
        .limit(1)
        .execute()
    )
    return _to_patient_response(_single_row(response))


async def get_patient_by_name(name: str) -> Optional[PatientResponse]:
    response = (
        supabase.table(PATIENTS_TABLE)
        .select("*")
        .eq("name", name)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_patient_response(rows[0])


async def get_active_patient_by_phone(phone: str) -> Optional[PatientResponse]:
    response = (
        supabase.table(PATIENTS_TABLE)
        .select("*")
        .eq("phone", phone)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_patient_response(rows[0])


async def get_patient_by_phone(phone: str) -> Optional[PatientResponse]:
    response = (
        supabase.table(PATIENTS_TABLE)
        .select("*")
        .eq("phone", phone)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_patient_response(rows[0])


async def get_doctor(doctor_id: str) -> Doctor:
    response = (
        supabase.table(DOCTORS_TABLE)
        .select("*")
        .eq("id", doctor_id)
        .limit(1)
        .execute()
    )
    return _to_doctor(_single_row(response))


async def get_doctor_by_email(email: str) -> Optional[Doctor]:
    response = (
        supabase.table(DOCTORS_TABLE)
        .select("*")
        .eq("email", email)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_doctor(rows[0])


async def create_doctor(
    name: str,
    phone: str,
    email: str,
    specialty: str,
    calendar_id: str,
) -> Doctor:
    payload = {
        "name": name,
        "phone": phone,
        "email": email,
        "specialty": specialty,
        "calendar_id": calendar_id,
    }
    response = supabase.table(DOCTORS_TABLE).insert(payload).execute()
    return _to_doctor(_single_row(response))


async def get_all_doctors() -> List[Doctor]:
    response = (
        supabase.table(DOCTORS_TABLE)
        .select("*")
        .order("created_at", desc=False)
        .execute()
    )
    return [_to_doctor(row) for row in _rows(response)]


async def get_all_active_patients() -> List[PatientResponse]:
    response = (
        supabase.table(PATIENTS_TABLE)
        .select("*")
        .eq("is_active", True)
        .order("created_at", desc=False)
        .execute()
    )
    return [_to_patient_response(row) for row in _rows(response)]


def _within_recovery_window(patient: PatientResponse, today: date) -> bool:
    recovery_end_date = patient.discharge_date + timedelta(days=patient.recovery_days)
    return recovery_end_date >= today


async def get_patients_with_daily_calls_enabled() -> List[PatientResponse]:
    try:
        response = (
            supabase.table(PATIENTS_TABLE)
            .select("*")
            .eq("is_active", True)
            .eq("daily_calls_enabled", True)
            .order("created_at", desc=False)
            .execute()
        )
    except APIError as exc:
        # Backward compatibility for databases that have not applied the
        # migration introducing daily scheduling columns yet.
        if str(getattr(exc, "code", "")) == "42703":
            message = str(getattr(exc, "message", "")).lower()
            if "daily_calls_enabled" in message:
                return []
        raise

    today = date.today()
    patients = [_to_patient_response(row) for row in _rows(response)]
    return [patient for patient in patients if _within_recovery_window(patient, today)]


async def get_patients_due_for_call_today() -> List[PatientResponse]:
    today = date.today()
    active_patients = await get_all_active_patients()
    custom_daily_patients = await get_patients_with_daily_calls_enabled()

    due_map: Dict[str, PatientResponse] = {}
    for patient in active_patients:
        if _within_recovery_window(patient, today):
            due_map[str(patient.id)] = patient

    for patient in custom_daily_patients:
        due_map[str(patient.id)] = patient

    return list(due_map.values())


async def update_patient_status(patient_id: str, is_active: bool) -> Optional[PatientResponse]:
    response = (
        supabase.table(PATIENTS_TABLE)
        .update({"is_active": is_active})
        .eq("id", patient_id)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_patient_response(rows[0])


async def update_patient(patient_id: str, **fields: Any) -> Optional[PatientResponse]:
    if not fields:
        return await get_patient(patient_id)

    try:
        response = (
            supabase.table(PATIENTS_TABLE)
            .update(fields)
            .eq("id", patient_id)
            .execute()
        )
    except APIError as exc:
        trimmed_fields = dict(fields)
        trimmed = False
        for optional_column in ("treatment", "family_contact_phone", "address"):
            if optional_column in trimmed_fields and _is_missing_column_error(exc, optional_column):
                trimmed_fields.pop(optional_column, None)
                trimmed = True
        if not trimmed:
            raise
        if not trimmed_fields:
            return await get_patient(patient_id)
        response = (
            supabase.table(PATIENTS_TABLE)
            .update(trimmed_fields)
            .eq("id", patient_id)
            .execute()
        )
    rows = _rows(response)
    if not rows:
        try:
            return await get_patient(patient_id)
        except ValueError:
            return None
    return _to_patient_response(rows[0])


async def update_patient_schedule(
    patient_id: str,
    daily_call_time: Optional[str],
    daily_calls_enabled: bool,
) -> Optional[PatientResponse]:
    fields: Dict[str, Any] = {
        "daily_call_time": daily_call_time,
        "daily_calls_enabled": daily_calls_enabled,
    }
    response = (
        supabase.table(PATIENTS_TABLE)
        .update(fields)
        .eq("id", patient_id)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_patient_response(rows[0])


async def create_call_log(log: CallLogCreate) -> CallLogResponse:
    payload = log.model_dump(mode="json")
    response = supabase.table(CALL_LOGS_TABLE).insert(payload).execute()
    return _to_call_log_response(_single_row(response))


async def get_call_log(call_log_id: str) -> Optional[CallLogResponse]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("id", call_log_id)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_call_log_response(rows[0])


async def get_call_log_by_id(call_log_id: str) -> Optional[CallLogResponse]:
    return await get_call_log(call_log_id)


async def get_call_log_row_by_id(call_log_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("id", call_log_id)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return rows[0]


async def get_call_log_by_vapi_id(vapi_call_id: str) -> Optional[CallLogResponse]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("vapi_call_id", vapi_call_id)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_call_log_response(rows[0])


async def update_call_log(call_log_id: str, **fields: Any) -> Optional[CallLogResponse]:
    if not fields:
        return await get_call_log(call_log_id)

    response = (
        supabase.table(CALL_LOGS_TABLE)
        .update(fields)
        .eq("id", call_log_id)
        .execute()
    )

    rows = _rows(response)
    if not rows:
        return None
    return _to_call_log_response(rows[0])


async def update_call_log_summary(
    call_log_id: str,
    summary: str,
    risk_score: float,
    risk_level: str,
    symptoms_detected: List[str],
    action_taken: str,
    flags: Optional[Dict[str, bool]] = None,
) -> Optional[CallLogResponse]:
    fields: Dict[str, Any] = {
        "summary": summary,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "symptoms_detected": symptoms_detected,
        "action_taken": action_taken,
    }
    if flags is not None:
        fields["flags"] = flags
    return await update_call_log(call_log_id, **fields)


async def get_patient_call_history(patient_id: str) -> List[CallLogResponse]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("patient_id", patient_id)
        .order("call_date", desc=True)
        .execute()
    )
    return [_to_call_log_response(row) for row in _rows(response)]


async def get_latest_call_for_patient(patient_id: str) -> Optional[CallLogResponse]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("patient_id", patient_id)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_call_log_response(rows[0])


async def get_todays_calls() -> List[CallLogResponse]:
    today_iso = date.today().isoformat()
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("call_date", today_iso)
        .order("created_at", desc=True)
        .execute()
    )
    return [_to_call_log_response(row) for row in _rows(response)]


async def get_all_call_logs_for_today() -> List[CallLogResponse]:
    return await get_todays_calls()


async def get_todays_call_for_patient(patient_id: str) -> Optional[CallLogResponse]:
    today_iso = date.today().isoformat()
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("patient_id", patient_id)
        .eq("call_date", today_iso)
        .neq("status", "failed")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_call_log_response(rows[0])


async def get_high_risk_calls_today() -> List[CallLogResponse]:
    today_iso = date.today().isoformat()
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("call_date", today_iso)
        .eq("risk_level", "high")
        .order("created_at", desc=True)
        .execute()
    )
    return [_to_call_log_response(row) for row in _rows(response)]


async def get_risk_trend(patient_id: str) -> List[CallLogResponse]:
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .eq("patient_id", patient_id)
        .eq("status", "completed")
        .order("recovery_day", desc=False)
        .execute()
    )
    return [_to_call_log_response(row) for row in _rows(response)]


async def create_appointment(
    patient_id: str,
    doctor_id: str,
    call_log_id: str,
    scheduled_at: Optional[datetime] = None,
    reason: str = "",
) -> AppointmentResponse:
    scheduled = scheduled_at or (
        datetime.utcnow().replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)
    )
    payload = AppointmentCreate(
        patient_id=patient_id,
        doctor_id=doctor_id,
        call_log_id=call_log_id,
        scheduled_at=scheduled,
        reason=reason or "Post-discharge follow-up review",
        status="scheduled",
    ).model_dump(mode="json")
    response = supabase.table(APPOINTMENTS_TABLE).insert(payload).execute()
    return _to_appointment_response(_single_row(response))


async def get_upcoming_appointments(doctor_id: str) -> List[AppointmentResponse]:
    now_iso = datetime.utcnow().isoformat()
    response = (
        supabase.table(APPOINTMENTS_TABLE)
        .select("*")
        .eq("doctor_id", doctor_id)
        .gte("scheduled_at", now_iso)
        .order("scheduled_at", desc=False)
        .execute()
    )
    return [_to_appointment_response(row) for row in _rows(response)]


async def book_appointment(
    patient_id: str,
    doctor_id: str,
    call_log_id: str,
    scheduled_at: Optional[datetime] = None,
    reason: str = "",
) -> AppointmentResponse:
    return await create_appointment(
        patient_id=patient_id,
        doctor_id=doctor_id,
        call_log_id=call_log_id,
        scheduled_at=scheduled_at,
        reason=reason,
    )


async def get_pending_appointments(doctor_id: str) -> List[AppointmentResponse]:
    response = (
        supabase.table(APPOINTMENTS_TABLE)
        .select("*")
        .eq("doctor_id", doctor_id)
        .eq("status", "scheduled")
        .order("scheduled_at", desc=False)
        .execute()
    )
    return [_to_appointment_response(row) for row in _rows(response)]


async def get_appointment_by_id(appointment_id: str) -> Optional[AppointmentResponse]:
    response = (
        supabase.table(APPOINTMENTS_TABLE)
        .select("*")
        .eq("id", appointment_id)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_appointment_response(rows[0])


async def get_latest_appointment_for_patient(patient_id: str) -> Optional[AppointmentResponse]:
    response = (
        supabase.table(APPOINTMENTS_TABLE)
        .select("*")
        .eq("patient_id", patient_id)
        .order("scheduled_at", desc=True)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_appointment_response(rows[0])


async def update_appointment_status(appointment_id: str, status: str) -> Optional[AppointmentResponse]:
    response = (
        supabase.table(APPOINTMENTS_TABLE)
        .update({"status": status})
        .eq("id", appointment_id)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    return _to_appointment_response(rows[0])


def _normalize_risk_level(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"high", "medium", "low"}:
        return normalized
    return None


def _normalize_symptoms(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return False


def _build_flags_from_symptoms(symptoms: List[str]) -> Dict[str, bool]:
    joined = " ".join(symptoms).lower()
    return {
        "high_pain": ("pain" in joined and any(token in joined for token in ["6", "7", "8", "9", "10"])) or "high pain" in joined,
        "fever": "fever" in joined or "temperature" in joined or "chills" in joined,
        "missed_medication": "missed medication" in joined or "missed meds" in joined or "medication missed" in joined,
        "confusion": "confusion" in joined or "confused" in joined or "disoriented" in joined,
        "shortness_of_breath": "shortness of breath" in joined or "breathlessness" in joined,
    }


def _extract_flags(raw_flags: Any, symptoms: List[str]) -> Dict[str, bool]:
    default_flags = {
        "high_pain": False,
        "fever": False,
        "missed_medication": False,
        "confusion": False,
        "shortness_of_breath": False,
    }

    parsed: Dict[str, Any] = {}
    if isinstance(raw_flags, dict):
        parsed = raw_flags
    elif isinstance(raw_flags, str):
        try:
            loaded = json.loads(raw_flags)
            if isinstance(loaded, dict):
                parsed = loaded
        except Exception:  # noqa: BLE001
            parsed = {}

    if not parsed:
        return _build_flags_from_symptoms(symptoms)

    for key in default_flags:
        if key in parsed:
            default_flags[key] = _parse_bool(parsed.get(key))
    return default_flags


def _coerce_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _fallback_summary(transcript: str) -> str:
    text = (transcript or "").strip()
    if not text or text.lower() == "call initiated":
        return "No assessment summary available for this call yet."
    return text[:280]


async def get_all_reports(
    doctor_id: Optional[str] = None,
    risk_level: Optional[str] = None,
    days: int = 7,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    valid_days = {1, 7, 30}
    safe_days = days if days in valid_days else 7
    risk = _normalize_risk_level(risk_level)
    search_text = (search or "").strip().lower()

    from_date = (date.today() - timedelta(days=safe_days - 1)).isoformat()
    response = (
        supabase.table(CALL_LOGS_TABLE)
        .select("*")
        .gte("call_date", from_date)
        .order("created_at", desc=True)
        .execute()
    )
    call_rows = _rows(response)

    reports: List[Dict[str, Any]] = []
    patient_cache: Dict[str, Optional[PatientResponse]] = {}
    doctor_cache: Dict[str, Optional[Doctor]] = {}

    patient_ids = sorted(
        {
            str(row.get("patient_id") or "").strip()
            for row in call_rows
            if str(row.get("patient_id") or "").strip()
        }
    )

    if patient_ids:
        try:
            patient_rows = (
                supabase.table(PATIENTS_TABLE)
                .select("*")
                .in_("id", patient_ids)
                .execute()
            )
            for row in _rows(patient_rows):
                patient_obj = _to_patient_response(row)
                patient_cache[str(patient_obj.id)] = patient_obj
        except Exception:  # noqa: BLE001
            for patient_id in patient_ids:
                try:
                    patient_cache[patient_id] = await get_patient(patient_id)
                except Exception:  # noqa: BLE001
                    patient_cache[patient_id] = None

    doctor_ids = sorted(
        {
            str(patient.doctor_id)
            for patient in patient_cache.values()
            if patient is not None
        }
    )
    if doctor_ids:
        try:
            doctor_rows = (
                supabase.table(DOCTORS_TABLE)
                .select("*")
                .in_("id", doctor_ids)
                .execute()
            )
            for row in _rows(doctor_rows):
                doctor_obj = _to_doctor(row)
                doctor_cache[str(doctor_obj.id)] = doctor_obj
        except Exception:  # noqa: BLE001
            for doctor_id_item in doctor_ids:
                try:
                    doctor_cache[doctor_id_item] = await get_doctor(doctor_id_item)
                except Exception:  # noqa: BLE001
                    doctor_cache[doctor_id_item] = None

    for row in call_rows:
        row_risk = _normalize_risk_level(row.get("risk_level")) or "low"
        if risk is not None and row_risk != risk:
            continue

        patient_id = str(row.get("patient_id") or "").strip()
        if not patient_id:
            continue

        patient = patient_cache.get(patient_id)
        if patient is None:
            continue

        doctor_id_for_patient = str(patient.doctor_id)
        if doctor_id and doctor_id_for_patient != doctor_id:
            continue

        doctor = doctor_cache.get(doctor_id_for_patient)
        doctor_name = doctor.name if doctor else "Unknown Doctor"

        if search_text and search_text not in patient.name.lower():
            continue

        symptoms = _normalize_symptoms(row.get("symptoms_detected"))
        flags = _extract_flags(row.get("flags"), symptoms)

        summary = str(row.get("summary") or "").strip()
        transcript = str(row.get("transcript") or "")
        if not summary:
            summary = _fallback_summary(transcript)

        created_at = _coerce_datetime(row.get("created_at"))
        call_date = _coerce_datetime(row.get("call_date")) or created_at

        appointment_payload: Optional[Dict[str, Any]] = None
        call_log_id = str(row.get("id") or "").strip()
        if call_log_id:
            appt_resp = (
                supabase.table(APPOINTMENTS_TABLE)
                .select("scheduled_at,status")
                .eq("call_log_id", call_log_id)
                .order("scheduled_at", desc=True)
                .limit(1)
                .execute()
            )
            appt_rows = _rows(appt_resp)
            if appt_rows:
                appointment_payload = {
                    "scheduled_at": appt_rows[0].get("scheduled_at"),
                    "status": appt_rows[0].get("status"),
                }

        reports.append(
            {
                "call_log_id": call_log_id,
                "patient_id": patient_id,
                "patient_name": patient.name,
                "patient_age": int(patient.age),
                "diagnosis": str(patient.diagnosis),
                "treatment": str(patient.treatment or ""),
                "doctor_name": doctor_name,
                "doctor_id": doctor_id_for_patient,
                "call_date": call_date.date().isoformat() if call_date else None,
                "call_time": (created_at or call_date).time().strftime("%H:%M:%S") if (created_at or call_date) else None,
                "created_at": created_at.isoformat() if created_at else None,
                "recovery_day": int(row.get("recovery_day") or 1),
                "recovery_days_total": int(patient.recovery_days),
                "duration_seconds": int(row.get("duration_seconds") or 0),
                "status": str(row.get("status") or "unknown"),
                "risk_score": float(row.get("risk_score") or 0.0),
                "risk_level": row_risk,
                "symptoms_detected": symptoms,
                "flags": flags,
                "action_taken": str(row.get("action_taken") or "none"),
                "summary": summary,
                "transcript": transcript,
                "vapi_call_id": str(row.get("vapi_call_id") or ""),
                "appointment": appointment_payload,
            }
        )

    return reports
