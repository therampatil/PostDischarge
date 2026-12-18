import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from agents.call_agent import RetellCallAgent
from agents.summary_risk import SummaryRiskAnalyzer
from scheduler.daily_caller import DailyCallScheduler
from utils.puter_ai_client import get_puter_client
from db.queries import (
    book_appointment,
    get_call_log_by_id,
    get_call_log_row_by_id,
    get_call_log_by_vapi_id,
    get_doctor,
    get_latest_appointment_for_patient,
    get_patient,
    get_patient_call_history,
    update_patient,
    update_patient_schedule,
    update_call_log,
    update_call_log_summary,
)


router = APIRouter()
scheduler_router = APIRouter()
logger = logging.getLogger(__name__)
call_agent = RetellCallAgent()


class TriggerPatientRequest(BaseModel):
    scheduled_at: Optional[str] = None
    schedule_type: Optional[str] = None
    note: Optional[str] = None


class SaveSummaryRequest(BaseModel):
    summary: str


class SaveRiskRequest(BaseModel):
    risk_score: float
    risk_level: str
    symptoms_detected: list[str] = []
    flags: Optional[Dict[str, bool]] = None
    action_taken: Optional[str] = None
    summary: Optional[str] = None


def _get_scheduler_from_app(request: Request) -> DailyCallScheduler:
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not initialized")
    return scheduler


def _compute_recovery_day(discharge_date: date) -> int:
    delta_days = (date.today() - discharge_date).days + 1
    return 1 if delta_days < 1 else delta_days


async def _update_call_log_with_optional_fields(call_log_id: str, fields: Dict[str, Any]) -> None:
    try:
        await update_call_log(call_log_id, **fields)
    except Exception as exc:  # noqa: BLE001
        optional_fields = {"flags", "summary"}
        fallback = {k: v for k, v in fields.items() if k not in optional_fields}
        if not fallback:
            raise
        logger.warning("Call log optional field update failed, retrying without optional fields: %s", exc)
        await update_call_log(call_log_id, **fallback)


def _build_flags_from_symptoms(symptoms: Any) -> Dict[str, bool]:
    values = [str(item).strip().lower() for item in (symptoms or []) if str(item).strip()]
    combined = " ".join(values)
    return {
        "high_pain": "pain" in combined and any(token in combined for token in ["6", "7", "8", "9", "10", "high pain"]),
        "fever": "fever" in combined or "chills" in combined or "temperature" in combined,
        "missed_medication": "missed medication" in combined or "medication missed" in combined or "missed meds" in combined,
        "confusion": "confusion" in combined or "confused" in combined or "disoriented" in combined,
        "shortness_of_breath": "shortness of breath" in combined or "breathlessness" in combined,
    }


EMERGENCY_KEYWORDS = (
    "emergency",
    "chest pain",
    "severe breathlessness",
    "not breathing",
    "unconscious",
    "loss of consciousness",
    "fainted",
    "severe bleeding",
)

OPT_OUT_KEYWORDS = (
    "stop calling",
    "don't call",
    "do not call",
    "no more calls",
    "remove my number",
    "unsubscribe",
    "mujhe call mat karo",
    "mujhe call nahi chahiye",
    "aage call mat karna",
    "mala call karu naka",
    "mala phone karu naka",
    "punha call nako",
)


def _contains_emergency_signal(*texts: str) -> bool:
    combined = " ".join(str(text or "").lower() for text in texts)
    return any(keyword in combined for keyword in EMERGENCY_KEYWORDS)


def _contains_opt_out_signal(*texts: str) -> bool:
    combined = " ".join(str(text or "").lower() for text in texts)
    return any(keyword in combined for keyword in OPT_OUT_KEYWORDS)


def _fallback_summary_from_transcript(transcript: str) -> str:
    text = str(transcript or "").strip()
    if not text or text.lower() == "call initiated":
        return ""
    compact = " ".join(text.split())
    return compact[:280]


def _build_doctor_escalation_summary(call_summary: str, risk_level: str, symptoms: Any) -> str:
    if str(call_summary or "").strip():
        return str(call_summary).strip()
    symptom_list = [str(item).strip() for item in (symptoms or []) if str(item).strip()]
    if symptom_list:
        return f"Risk {risk_level.upper()} with symptoms: {', '.join(symptom_list[:4])}."
    return f"Risk {risk_level.upper()} detected in latest follow-up call."


def _build_appointment_reason(risk_level: str, symptoms_detected: list[str], recovery_day: int) -> str:
    priority = "Urgent" if risk_level == "high" else "Priority"
    if symptoms_detected:
        symptom_text = " and ".join(symptoms_detected[:3])
        return (
            f"{priority} post-discharge follow-up: Patient reported "
            f"{symptom_text} on recovery day {recovery_day}. Clinical review needed."
        )
    return f"{priority} post-discharge follow-up needed on recovery day {recovery_day}."


async def _decide_action_for_risk(
    *,
    risk_level: str,
    patient: Any,
    call_log_id: Optional[str],
    symptoms_detected: list[str],
    recovery_day: int,
) -> str:
    if risk_level == "low":
        return "none"
    if call_log_id is None:
        return "appointment_booked"

    latest_appointment = await get_latest_appointment_for_patient(str(patient.id))
    if latest_appointment is not None and str(latest_appointment.call_log_id) == str(call_log_id):
        return "appointment_booked"

    if risk_level == "high":
        scheduled_at = datetime.utcnow() + timedelta(minutes=15)
    else:
        scheduled_at = datetime.utcnow() + timedelta(hours=4)

    await book_appointment(
        patient_id=str(patient.id),
        doctor_id=str(patient.doctor_id),
        call_log_id=call_log_id,
        scheduled_at=scheduled_at,
        reason=_build_appointment_reason(risk_level, symptoms_detected, recovery_day),
    )
    return "appointment_booked"


def _assess_from_summary_and_transcript(summary: str, transcript: str, recovery_day: int) -> Dict[str, Any]:
    assessment = SummaryRiskAnalyzer.assess(
        summary=summary,
        transcript=transcript,
        recovery_day=recovery_day,
    )
    return {
        "risk_score": assessment.risk_score,
        "risk_level": assessment.risk_level,
        "symptoms_detected": list(assessment.symptoms_detected or []),
        "flags": assessment.flags or _build_flags_from_symptoms(assessment.symptoms_detected),
        "summary": assessment.summary or summary or _fallback_summary_from_transcript(transcript),
    }


async def _assess_with_puter_or_fallback(
    *,
    transcript: str,
    summary_seed: str,
    patient: Any,
    recovery_day: int,
    call_id_for_logs: str,
) -> Dict[str, Any]:
    puter_client = get_puter_client()
    if puter_client.is_available():
        try:
            logger.info("Using Puter AI for risk analysis (call_id=%s)", call_id_for_logs)
            puter_result = await puter_client.analyze_transcript_for_risk(
                transcript=transcript,
                patient_name=patient.name,
                patient_age=patient.age,
                diagnosis=patient.diagnosis,
                recovery_day=recovery_day,
                recovery_days_total=patient.recovery_days,
            )
            assessed = {
                "risk_score": puter_result["risk_score"],
                "risk_level": puter_result["risk_level"],
                "symptoms_detected": puter_result["symptoms_detected"],
                "flags": puter_result["flags"],
                "summary": puter_result["summary"] or summary_seed,
            }
            logger.info(
                "Puter AI assessment: risk=%s, score=%s",
                assessed["risk_level"],
                assessed["risk_score"],
            )
            return assessed
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Puter AI analysis failed (call_id=%s): %s. Falling back to pattern matching.",
                call_id_for_logs,
                str(exc),
            )

    logger.info("Using pattern-based risk analysis (call_id=%s)", call_id_for_logs)
    return _assess_from_summary_and_transcript(
        summary=summary_seed,
        transcript=transcript,
        recovery_day=recovery_day,
    )


@router.post("/trigger/{patient_id}")
async def trigger_call_route(patient_id: str) -> Dict[str, Any]:
    try:
        patient = await get_patient(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found") from exc

    try:
        doctor = await get_doctor(str(patient.doctor_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Doctor not found") from exc

    recovery_day = _compute_recovery_day(patient.discharge_date)
    call_history = await get_patient_call_history(str(patient.id))
    call_id = await call_agent.initiate_call(patient, doctor, recovery_day, call_history)

    return {
        "call_id": call_id,
        "patient_name": patient.name,
        "recovery_day": recovery_day,
        "status": "initiated",
    }


@router.post("/webhook")
async def retell_webhook(request: Request) -> Dict[str, Any]:
    payload = await request.json()
    logger.info("Retell webhook payload: %s", payload)

    # TODO: verify X-Retell-Signature header after demo.
    _retell_signature = request.headers.get("X-Retell-Signature", "")

    event_type = str(payload.get("event", "")).strip().lower()
    if event_type == "call_started":
        logger.info("Retell call_started received")
        return {"received": True}
    if event_type == "call_analyzed":
        logger.info("Retell call_analyzed received")
        return {"received": True}
    if event_type != "call_ended":
        return {"received": True}

    call_data = payload.get("call", {})
    metadata = call_data.get("metadata", {}) if isinstance(call_data, dict) else {}
    call_analysis = call_data.get("call_analysis", {}) if isinstance(call_data, dict) else {}
    call_kind = str(metadata.get("call_kind", "")).strip().lower()

    if call_kind == "doctor_high_risk_escalation":
        logger.info("Doctor escalation call webhook received for call_id=%s", call_data.get("call_id"))
        return {"received": True}

    call_id = str(call_data.get("call_id", "")).strip()
    transcript = str(call_data.get("transcript", "") or "")
    duration_ms = int(call_data.get("duration_ms", 0) or 0)
    duration = duration_ms // 1000
    call_summary = str(call_analysis.get("call_summary", "") or "").strip()

    patient_id = str(metadata.get("patient_id", "")).strip()
    recovery_day_raw = metadata.get("recovery_day", 1)
    try:
        recovery_day = int(recovery_day_raw)
    except (TypeError, ValueError):
        recovery_day = 1

    if not patient_id:
        logger.warning("Retell webhook missing patient_id metadata. call_id=%s", call_id)
        return {"received": True}

    try:
        patient = await get_patient(patient_id)
    except ValueError:
        logger.warning("Webhook patient_id not found in DB. patient_id=%s call_id=%s", patient_id, call_id)
        return {"received": True}

    call_log = await get_call_log_by_vapi_id(call_id)
    if call_log is None:
        logger.warning("Call log not found for external call id=%s. Webhook ignored.", call_id)
        return {"received": True}
    if str(call_log.status).strip().lower() == "completed":
        logger.info("Duplicate call_ended webhook ignored for call_id=%s", call_id)
        return {"received": True, "duplicate_ignored": True}

    if not transcript.strip() and not call_summary:
        await _update_call_log_with_optional_fields(
            str(call_log.id),
            {
                "transcript": "",
                "duration_seconds": duration,
                "risk_score": 1.0,
                "risk_level": "low",
                "symptoms_detected": [],
                "flags": {
                    "high_pain": False,
                    "fever": False,
                    "missed_medication": False,
                    "confusion": False,
                    "shortness_of_breath": False,
                },
                "summary": "No transcript available. Call may have ended before conversation started.",
                "action_taken": "none",
                "status": "completed",
            },
        )
        return {"received": True, "risk_level": "low"}

    summary_seed = call_summary
    assessed = await _assess_with_puter_or_fallback(
        transcript=transcript,
        summary_seed=summary_seed,
        patient=patient,
        recovery_day=recovery_day,
        call_id_for_logs=call_id,
    )
    
    action_taken = await _decide_action_for_risk(
        risk_level=str(assessed["risk_level"]),
        patient=patient,
        call_log_id=str(call_log.id),
        symptoms_detected=list(assessed["symptoms_detected"]),
        recovery_day=recovery_day,
    )
    patient_opted_out = _contains_opt_out_signal(transcript, call_summary, assessed["summary"])
    action_for_log = "opted_out" if patient_opted_out else action_taken

    symptoms_for_log = list(assessed["symptoms_detected"] or [])
    summary_for_log = str(assessed["summary"] or call_summary or "").strip()
    if patient_opted_out:
        if "patient_requested_no_more_calls" not in symptoms_for_log:
            symptoms_for_log.append("patient_requested_no_more_calls")
        if summary_for_log:
            summary_for_log = f"{summary_for_log} Patient requested no further follow-up calls."
        else:
            summary_for_log = "Patient requested no further follow-up calls."

    await _update_call_log_with_optional_fields(
        str(call_log.id),
        {
            "transcript": transcript,
            "duration_seconds": duration,
            "risk_score": assessed["risk_score"],
            "risk_level": assessed["risk_level"],
            "symptoms_detected": symptoms_for_log,
            "flags": assessed["flags"],
            "summary": summary_for_log,
            "action_taken": action_for_log,
            "status": "completed",
        },
    )

    if patient_opted_out:
        try:
            await update_patient(patient_id, is_active=False)
            logger.info("Patient opted out and was deactivated patient_id=%s", patient_id)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to deactivate patient after opt-out patient_id=%s", patient_id)

        try:
            await update_patient_schedule(
                patient_id=patient_id,
                daily_call_time=None,
                daily_calls_enabled=False,
            )
        except Exception:  # noqa: BLE001
            logger.warning("Unable to disable daily schedule columns for patient_id=%s", patient_id)

        try:
            scheduler = _get_scheduler_from_app(request)
            await scheduler.cancel_patient_daily_calls(patient_id, patient_name=patient.name)
        except Exception:  # noqa: BLE001
            logger.warning("Unable to cancel in-memory scheduler job for opted-out patient_id=%s", patient_id)

    should_call_doctor = str(assessed["risk_level"]) == "high" or _contains_emergency_signal(
        transcript,
        call_summary,
        str(assessed["summary"]),
        " ".join(symptoms_for_log),
    )
    doctor_call_id = None
    if should_call_doctor:
        try:
            doctor = await get_doctor(str(patient.doctor_id))
            doctor_call_id = await call_agent.initiate_doctor_escalation_call(
                patient=patient,
                doctor=doctor,
                recovery_day=recovery_day,
                risk_level=str(assessed["risk_level"]),
                risk_score=float(assessed["risk_score"]),
                symptoms_detected=symptoms_for_log,
                patient_call_summary=_build_doctor_escalation_summary(
                    call_summary=call_summary,
                    risk_level=str(assessed["risk_level"]),
                    symptoms=symptoms_for_log,
                ),
                source_call_id=call_id,
                source_call_log_id=str(call_log.id),
            )
            if doctor_call_id:
                logger.info(
                    "✅ Doctor escalation call triggered for patient_id=%s source_call_id=%s doctor_call_id=%s",
                    patient_id,
                    call_id,
                    doctor_call_id,
                )
            else:
                logger.error(
                    "❌ Doctor escalation call failed for patient_id=%s source_call_id=%s",
                    patient_id,
                    call_id,
                )
        except Exception:  # noqa: BLE001
            logger.exception("Doctor escalation flow failed for patient_id=%s", patient_id)

    return {
        "received": True,
        "risk_level": assessed["risk_level"],
        "doctor_call_initiated": bool(doctor_call_id),
        "patient_opted_out": patient_opted_out,
    }


@router.get("/status/{call_id}")
async def get_call_status_route(call_id: str) -> Dict[str, Any]:
    return await call_agent.get_call_status(call_id)


@router.get("/history/{patient_id}")
async def get_call_history_route(patient_id: str) -> Dict[str, Any]:
    history = await get_patient_call_history(patient_id)
    enriched_calls = []
    latest_appointment = await get_latest_appointment_for_patient(patient_id)
    appointment_payload = None
    appointment_call_log_id = None
    if latest_appointment is not None:
        appointment_payload = {
            "id": str(latest_appointment.id),
            "scheduled_at": latest_appointment.scheduled_at.isoformat(),
            "status": latest_appointment.status,
            "doctor_id": str(latest_appointment.doctor_id),
            "call_log_id": str(latest_appointment.call_log_id),
        }
        appointment_call_log_id = str(latest_appointment.call_log_id)

    for item in history:
        raw = await get_call_log_row_by_id(str(item.id))
        call_payload = item.model_dump(mode="json")
        call_payload["summary"] = str((raw or {}).get("summary") or "")
        call_payload["flags"] = (raw or {}).get("flags") if isinstance((raw or {}).get("flags"), dict) else _build_flags_from_symptoms(call_payload.get("symptoms_detected", []))
        if appointment_payload and appointment_call_log_id == str(item.id):
            call_payload["appointment"] = appointment_payload
        else:
            call_payload["appointment"] = None
        enriched_calls.append(call_payload)

    return {
        "patient_id": patient_id,
        "total_calls": len(history),
        "calls": enriched_calls,
    }


@router.post("/{call_log_id}/summarize")
async def summarize_call_route(call_log_id: str) -> Dict[str, Any]:
    call_log = await get_call_log_by_id(call_log_id)
    call_row = await get_call_log_row_by_id(call_log_id)
    if call_log is None or call_row is None:
        raise HTTPException(status_code=404, detail="Call log not found")

    try:
        patient = await get_patient(str(call_log.patient_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found for call log") from exc

    transcript = str(call_row.get("transcript") or "").strip()
    summary_existing = str(call_row.get("summary") or "").strip()
    risk_score_existing = float(call_row.get("risk_score") or 0.0)
    risk_level_existing = str(call_row.get("risk_level") or "low").strip().lower() or "low"
    symptoms_existing = call_row.get("symptoms_detected") or []
    action_existing = str(call_row.get("action_taken") or "none").strip().lower() or "none"
    flags_existing = call_row.get("flags") if isinstance(call_row.get("flags"), dict) else None

    no_transcript = not transcript or transcript.lower() == "call initiated"
    if no_transcript:
        return {
            "call_log_id": str(call_log.id),
            "summary": "No transcript available.",
            "risk_score": 0.0,
            "risk_level": "low",
            "symptoms_detected": [],
            "flags": _build_flags_from_symptoms([]),
            "action_taken": "none",
            "appointment": None,
            "already_existed": True,
        }

    if risk_score_existing > 0 and summary_existing:
        latest_appointment = await get_latest_appointment_for_patient(str(patient.id))
        appointment = None
        if latest_appointment is not None:
            appointment = {
                "id": str(latest_appointment.id),
                "scheduled_at": latest_appointment.scheduled_at.isoformat(),
                "status": latest_appointment.status,
                "doctor_id": str(latest_appointment.doctor_id),
                "call_log_id": str(latest_appointment.call_log_id),
            }
        return {
            "call_log_id": str(call_log.id),
            "summary": summary_existing,
            "risk_score": risk_score_existing,
            "risk_level": risk_level_existing,
            "symptoms_detected": symptoms_existing if isinstance(symptoms_existing, list) else [],
            "flags": flags_existing or _build_flags_from_symptoms(symptoms_existing),
            "action_taken": action_existing,
            "appointment": appointment,
            "already_existed": True,
        }

    summary_seed = summary_existing
    assessed = await _assess_with_puter_or_fallback(
        transcript=transcript,
        summary_seed=summary_seed,
        patient=patient,
        recovery_day=int(call_log.recovery_day),
        call_id_for_logs=str(call_log.vapi_call_id or call_log.id),
    )
    action_taken = await _decide_action_for_risk(
        risk_level=str(assessed["risk_level"]),
        patient=patient,
        call_log_id=str(call_log.id),
        symptoms_detected=list(assessed["symptoms_detected"]),
        recovery_day=int(call_log.recovery_day),
    )

    try:
        await update_call_log_summary(
            call_log_id=str(call_log.id),
            summary=str(assessed["summary"]),
            risk_score=float(assessed["risk_score"]),
            risk_level=str(assessed["risk_level"]),
            symptoms_detected=list(assessed["symptoms_detected"]),
            action_taken=action_taken,
            flags=assessed["flags"],
        )
    except Exception:  # noqa: BLE001
        await update_call_log_summary(
            call_log_id=str(call_log.id),
            summary=str(assessed["summary"]),
            risk_score=float(assessed["risk_score"]),
            risk_level=str(assessed["risk_level"]),
            symptoms_detected=list(assessed["symptoms_detected"]),
            action_taken=action_taken,
            flags=None,
        )
    latest_appointment = await get_latest_appointment_for_patient(str(patient.id))
    appointment = None
    if latest_appointment is not None:
        appointment = {
            "id": str(latest_appointment.id),
            "scheduled_at": latest_appointment.scheduled_at.isoformat(),
            "status": latest_appointment.status,
            "doctor_id": str(latest_appointment.doctor_id),
            "call_log_id": str(latest_appointment.call_log_id),
        }

    return {
        "call_log_id": str(call_log.id),
        "summary": str(assessed["summary"]),
        "risk_score": assessed["risk_score"],
        "risk_level": assessed["risk_level"],
        "symptoms_detected": assessed["symptoms_detected"],
        "flags": assessed["flags"],
        "action_taken": action_taken,
        "appointment": appointment,
        "already_existed": False,
    }


@router.patch("/{call_log_id}/summary")
async def save_summary_route(call_log_id: str, payload: SaveSummaryRequest) -> Dict[str, Any]:
    call_log = await get_call_log_by_id(call_log_id)
    call_row = await get_call_log_row_by_id(call_log_id)
    if call_log is None or call_row is None:
        raise HTTPException(status_code=404, detail="Call log not found")

    summary = str(payload.summary or "").strip()
    if not summary:
        raise HTTPException(status_code=422, detail="summary cannot be empty")

    transcript = str(call_row.get("transcript") or "").strip()
    assessed = _assess_from_summary_and_transcript(
        summary=summary,
        transcript=transcript,
        recovery_day=int(call_log.recovery_day),
    )

    try:
        patient = await get_patient(str(call_log.patient_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Patient not found for call log") from exc

    action_taken = await _decide_action_for_risk(
        risk_level=str(assessed["risk_level"]),
        patient=patient,
        call_log_id=call_log_id,
        symptoms_detected=list(assessed["symptoms_detected"]),
        recovery_day=int(call_log.recovery_day),
    )

    try:
        updated = await update_call_log(
            call_log_id,
            summary=str(assessed["summary"]),
            risk_score=float(assessed["risk_score"]),
            risk_level=str(assessed["risk_level"]),
            symptoms_detected=list(assessed["symptoms_detected"]),
            flags=assessed["flags"],
            action_taken=action_taken,
        )
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        if "summary" in message and "call_logs" in message and "schema cache" in message:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Database schema is missing call_logs.summary. "
                    "Run db/migrations/005_call_logs_summary_flags.sql in Supabase SQL Editor."
                ),
            ) from exc
        raise

    if updated is None:
        raise HTTPException(status_code=404, detail="Call log not found")

    doctor_call_id = None
    if str(assessed["risk_level"]) == "high":
        try:
            doctor = await get_doctor(str(patient.doctor_id))
            doctor_call_id = await call_agent.initiate_doctor_escalation_call(
                patient=patient,
                doctor=doctor,
                recovery_day=int(call_log.recovery_day),
                risk_level=str(assessed["risk_level"]),
                risk_score=float(assessed["risk_score"]),
                symptoms_detected=list(assessed["symptoms_detected"]),
                patient_call_summary=str(assessed["summary"]),
                source_call_id=str(call_log.vapi_call_id),
                source_call_log_id=str(call_log.id),
            )
        except Exception:  # noqa: BLE001
            logger.exception("Summary save escalation failed for call_log_id=%s", call_log_id)

    return {
        "call_log_id": call_log_id,
        "summary": str(assessed["summary"]),
        "risk_score": assessed["risk_score"],
        "risk_level": assessed["risk_level"],
        "symptoms_detected": assessed["symptoms_detected"],
        "flags": assessed["flags"],
        "action_taken": action_taken,
        "doctor_call_initiated": bool(doctor_call_id),
        "saved": True,
    }


@router.patch("/{call_log_id}/risk")
async def save_risk_route(call_log_id: str, payload: SaveRiskRequest) -> Dict[str, Any]:
    call_log = await get_call_log_by_id(call_log_id)
    call_row = await get_call_log_row_by_id(call_log_id)
    if call_log is None or call_row is None:
        raise HTTPException(status_code=404, detail="Call log not found")

    risk_level = str(payload.risk_level or "").strip().lower()
    if risk_level not in {"low", "medium", "high"}:
        raise HTTPException(status_code=422, detail="risk_level must be one of: low, medium, high")

    risk_score = float(payload.risk_score)
    if not (0.0 <= risk_score <= 10.0):
        raise HTTPException(status_code=422, detail="risk_score must be between 0 and 10")

    symptoms = [str(item).strip() for item in (payload.symptoms_detected or []) if str(item).strip()]
    flags = payload.flags if isinstance(payload.flags, dict) else _build_flags_from_symptoms(symptoms)

    existing_action = str(call_row.get("action_taken") or "none").strip().lower() or "none"
    action_taken = str(payload.action_taken or existing_action).strip().lower() or "none"
    if action_taken not in {"none", "monitoring", "appointment_booked", "opted_out"}:
        raise HTTPException(
            status_code=422,
            detail="action_taken must be one of: none, monitoring, appointment_booked, opted_out",
        )

    summary = str(payload.summary or call_row.get("summary") or "").strip()

    fields: Dict[str, Any] = {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "symptoms_detected": symptoms,
        "flags": flags,
        "action_taken": action_taken,
    }
    if summary:
        fields["summary"] = summary

    await update_call_log(call_log_id, **fields)

    doctor_call_id = None
    appointment_booked = False

    # For medium/high risk (and not opted out), enforce appointment booking.
    # For high risk, additionally call the doctor immediately.
    if risk_level in {"medium", "high"} and action_taken != "opted_out":
        try:
            patient = await get_patient(str(call_log.patient_id))
            decided_action = await _decide_action_for_risk(
                risk_level=risk_level,
                patient=patient,
                call_log_id=call_log_id,
                symptoms_detected=symptoms,
                recovery_day=int(call_log.recovery_day),
            )
            if decided_action == "appointment_booked":
                appointment_booked = True
                action_taken = "appointment_booked"
                await update_call_log(call_log_id, action_taken="appointment_booked")

            if risk_level == "high":
                doctor = await get_doctor(str(patient.doctor_id))
                doctor_call_id = await call_agent.initiate_doctor_escalation_call(
                    patient=patient,
                    doctor=doctor,
                    recovery_day=int(call_log.recovery_day),
                    risk_level=risk_level,
                    risk_score=risk_score,
                    symptoms_detected=symptoms,
                    patient_call_summary=summary or "High-risk assessment generated from Puter risk analysis.",
                    source_call_id=str(call_log.vapi_call_id),
                    source_call_log_id=str(call_log.id),
                )
        except Exception:  # noqa: BLE001
            logger.exception("Risk save escalation failed for call_log_id=%s risk_level=%s", call_log_id, risk_level)

    return {
        "call_log_id": call_log_id,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "symptoms_detected": symptoms,
        "flags": flags,
        "action_taken": action_taken,
        "summary": summary,
        "doctor_call_initiated": bool(doctor_call_id),
        "appointment_booked": appointment_booked,
        "saved": True,
    }


@scheduler_router.get("/scheduler/status")
async def get_scheduler_status_route(request: Request) -> Dict[str, Any]:
    scheduler = _get_scheduler_from_app(request)
    return scheduler.get_scheduler_status()


@scheduler_router.post("/scheduler/trigger-now")
async def trigger_scheduler_now_route(request: Request) -> Dict[str, Any]:
    scheduler = _get_scheduler_from_app(request)
    summary = await scheduler.daily_call_job()
    return {
        "triggered": True,
        "patients_count": summary.get("total_patients_due", 0),
    }


@scheduler_router.post("/scheduler/trigger-patient/{patient_id}")
async def trigger_scheduler_patient_route(
    patient_id: str,
    request: Request,
    payload: Optional[TriggerPatientRequest] = None,
) -> Dict[str, Any]:
    scheduler = _get_scheduler_from_app(request)
    if payload and payload.scheduled_at:
        try:
            scheduled_at = datetime.fromisoformat(payload.scheduled_at)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="scheduled_at must be a valid ISO datetime") from exc

        now = datetime.now(tz=scheduled_at.tzinfo)
        if scheduled_at > now:
            scheduled = scheduler.schedule_one_time_call(patient_id, scheduled_at)
            patient = await get_patient(patient_id)
            recovery_day = _compute_recovery_day(patient.discharge_date)
            return {
                "patient_name": patient.name,
                "scheduled": True,
                "scheduled_at": scheduled["scheduled_at"],
                "job_id": scheduled["job_id"],
                "recovery_day": recovery_day,
                "schedule_type": payload.schedule_type or "one_time",
            }

    immediate = await scheduler.trigger_manual_call(patient_id)
    return {**immediate, "schedule_type": (payload.schedule_type if payload else None) or "immediate"}
