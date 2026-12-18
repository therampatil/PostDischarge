import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from fastapi import HTTPException
from zoneinfo import ZoneInfo

from config import settings
from db.models import CallLogCreate
from db.queries import (
    create_call_log,
    get_doctor,
    get_patient,
    get_patient_call_history,
    update_call_log,
)
from prompts.doctor_system_prompt import build_doctor_system_prompt
from prompts.scripts import build_doctor_escalation_first_message, build_first_message
from utils.emergency_contacts import EmergencyContactLookup

logger = logging.getLogger(__name__)


class RetellCallAgent:

    RETELL_CREATE_CALL_URL = "https://api.retellai.com/v2/create-phone-call"
    RETELL_GET_CALL_URL    = "https://api.retellai.com/v2/get-call"
    RETELL_LIST_CALLS_URL  = "https://api.retellai.com/v2/list-calls"

    _retry_scheduler: Optional[BackgroundScheduler] = None

    def __init__(self) -> None:
        self.api_key = settings.retell_api_key
        self.phone_number = settings.retell_phone_number
        self.agent_id = settings.retell_agent_id
        self.emergency_contact_lookup = EmergencyContactLookup()

    # ------------------------------------------------------------------ #
    #  Helpers                                                             #
    # ------------------------------------------------------------------ #

    @property
    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type":  "application/json",
        }

    @staticmethod
    def _compute_recovery_day(discharge_date: date) -> int:
        delta = (date.today() - discharge_date).days + 1
        return max(1, delta)

    @classmethod
    def _get_retry_scheduler(cls) -> BackgroundScheduler:
        if cls._retry_scheduler and cls._retry_scheduler.running:
            return cls._retry_scheduler
        cls._retry_scheduler = BackgroundScheduler(timezone=ZoneInfo("UTC"))
        cls._retry_scheduler.start()
        return cls._retry_scheduler

    @staticmethod
    def _normalize_language(language: Any) -> str:
        value = str(language or "").strip().lower()
        mapping = {
            "hindi": "hindi",
            "hi": "hindi",
            "marathi": "marathi",
            "mr": "marathi",
        }
        return mapping.get(value, "hindi")

    @classmethod
    def _language_instruction(cls, language: Any) -> str:
        normalized = cls._normalize_language(language)
        if normalized == "marathi":
            return (
                "Speak only in simple conversational Marathi throughout the call. "
                "Do not switch to Hindi unless the patient explicitly asks to switch language."
            )
        return (
            "Speak only in simple conversational Hindi/Hindustani throughout the call. "
            "Do not switch to Marathi unless the patient explicitly asks to switch language."
        )

    @staticmethod
    def _get_last_call_summary(call_history: List[Any]) -> str:
        """
        Returns a short summary of the most recent call.
        Aarogya uses this as context so it remembers the last conversation.
        """
        if not call_history:
            return "Pehli baar call ho raha hai aaj."

        latest = call_history[0]

        def _get(obj: Any, key: str) -> str:
            if isinstance(obj, dict):
                return str(obj.get(key, "") or "").strip()
            return str(getattr(obj, key, "") or "").strip()

        summary    = _get(latest, "summary")
        risk_level = _get(latest, "risk_level") or "unknown"
        status     = _get(latest, "status")     or "unknown"
        transcript = _get(latest, "transcript")

        content = summary or (transcript[:400] if transcript else "")

        if not content or content == "Call initiated":
            return "Pichli call ka koi record nahi mila."

        return (
            f"Pichli call: status={status}, risk={risk_level}. "
            f"Summary: {content}"
        )

    @staticmethod
    def _build_prior_calls_context(call_history: List[Any], recovery_day: int) -> Dict[str, str]:
        if not call_history:
            return {
                "previous_day_summary": "No previous call summary available.",
                "previous_calls_summary": "No prior calls found. Treat this as baseline assessment.",
                "conversation_planning_hint": (
                    "Ask baseline recovery questions and establish symptom baseline for upcoming follow-ups."
                ),
            }

        def _get(obj: Any, key: str, default: str = "") -> str:
            if isinstance(obj, dict):
                return str(obj.get(key, default) or "").strip()
            return str(getattr(obj, key, default) or "").strip()

        latest = call_history[0]
        previous_day_summary = _get(latest, "summary") or _get(latest, "transcript")[:220] or "No summary available."

        lines: List[str] = []
        recent = call_history[:3]
        for idx, call in enumerate(recent, start=1):
            day = _get(call, "recovery_day", "unknown")
            risk = _get(call, "risk_level", "unknown")
            status = _get(call, "status", "unknown")
            summary = _get(call, "summary") or _get(call, "transcript")[:180] or "No summary"
            lines.append(f"- Call {idx}: Day {day}, status={status}, risk={risk}, summary={summary}")

        previous_calls_summary = "\n".join(lines)

        if recovery_day <= 1:
            planning_hint = "Establish baseline and capture clear symptom status for tomorrow comparison."
        else:
            planning_hint = (
                "First analyze Day-1/previous summaries, compare trend (better/same/worse), "
                "then ask targeted follow-up questions on unresolved or worsening symptoms."
            )

        return {
            "previous_day_summary": previous_day_summary,
            "previous_calls_summary": previous_calls_summary,
            "conversation_planning_hint": planning_hint,
        }

    @staticmethod
    def _clean_phone(phone: str) -> str:
        """
        Ensures phone starts with + and has only digits after.
        Auto-prepends +91 for bare 10-digit Indian numbers.
        """
        phone = phone.strip()
        if not phone.startswith("+"):
            if len(phone) == 10:
                phone = "+91" + phone
            else:
                phone = "+" + phone
        return phone

    # ------------------------------------------------------------------ #
    #  Core: initiate call                                                 #
    # ------------------------------------------------------------------ #

    async def initiate_call(
        self,
        patient:      Any,
        doctor:       Any,
        recovery_day: int,
        call_history: List[Any],
    ) -> str:
        """
        Initiates an outbound AI voice call via Retell AI.
        The Retell agent uses the global prompt set in the dashboard
        with {{variables}} injected from retell_llm_dynamic_variables.
        Returns the Retell call_id on success.
        """

        phone        = self._clean_phone(patient.phone)
        normalized_language = self._normalize_language(getattr(patient, "language", "hindi"))
        last_summary = self._get_last_call_summary(call_history)
        prior_context = self._build_prior_calls_context(call_history, recovery_day)

        first_message = build_first_message(
            name=patient.name,
            doctor_name=doctor.name,
            day=recovery_day,
            language=normalized_language,
        )
        emergency_contacts = await self.emergency_contact_lookup.build_dynamic_variables(
            str(getattr(patient, "address", "") or "")
        )

        payload: Dict[str, Any] = {
            "from_number":       self.phone_number,
            "to_number":         phone,
            "override_agent_id": self.agent_id,

            # These values are injected into {{variable}} placeholders
            # in the Retell dashboard global prompt
            "retell_llm_dynamic_variables": {
                "patient_name":        patient.name,
                "patient_age":         str(patient.age),
                "diagnosis":           patient.diagnosis,
                "language":            normalized_language,
                "language_instruction": self._language_instruction(normalized_language),
                "recovery_day":        str(recovery_day),
                "recovery_days_total": str(patient.recovery_days),
                "doctor_name":         doctor.name,
                "last_call_summary":   last_summary,
                "previous_day_summary": prior_context["previous_day_summary"],
                "previous_calls_summary": prior_context["previous_calls_summary"],
                "conversation_planning_hint": prior_context["conversation_planning_hint"],
                "patient_address": emergency_contacts["patient_address"],
                "nearby_ambulance_contacts": emergency_contacts["nearby_ambulance_contacts"],
                "nearby_hospital_names": emergency_contacts["nearby_hospital_names"],
                "nearby_hospitals_contacts": emergency_contacts["nearby_hospitals_contacts"],
                "emergency_contacts_block": emergency_contacts["emergency_contacts_block"],
            },

            # Override first spoken message per patient
            "override_agent_config": {
                "begin_message": first_message,
            },

            # Passed back in Retell webhook payload
            "metadata": {
                "patient_id":   str(patient.id),
                "recovery_day": recovery_day,
            },
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                self.RETELL_CREATE_CALL_URL,
                headers=self._headers,
                json=payload,
            )

        # ── Detailed error logging ──────────────────────────────────── #
        if response.status_code not in (200, 201):
            logger.error(
                "❌ Retell %s — %s\nPayload: %s",
                response.status_code,
                response.text,
                payload,
            )
            print(f"\n❌ Retell returned {response.status_code}")
            print(f"❌ Error body  : {response.text}\n")
            raise HTTPException(
                status_code=502,
                detail=f"Retell call failed: {response.text}",
            )

        response_json = response.json()
        call_id = str(response_json.get("call_id") or "").strip()

        if not call_id:
            logger.error(
                "Retell response missing call_id: %s", response_json
            )
            raise HTTPException(
                status_code=502,
                detail=f"Retell response missing call_id. "
                       f"Full response: {response_json}",
            )

        # ── Persist call log in Supabase ────────────────────────────── #
        await create_call_log(
            CallLogCreate(
                patient_id=patient.id,
                call_date=date.today(),
                recovery_day=recovery_day,
                vapi_call_id=call_id,       # column stores Retell call_id
                duration_seconds=0,
                transcript="Call initiated",
                risk_score=0.0,
                risk_level="low",
                symptoms_detected=[],
                action_taken="none",
                status="initiated",
            )
        )

        logger.info(
            "✅ Call initiated — call_id=%s patient=%s day=%s",
            call_id, patient.name, recovery_day,
        )
        print(f"\n✅ Call initiated for {patient.name}!")
        print(f"   call_id      = {call_id}")
        print(f"   to_number    = {phone}")
        print(f"   recovery_day = {recovery_day}\n")

        return call_id

    async def initiate_doctor_escalation_call(
        self,
        *,
        patient: Any,
        doctor: Any,
        recovery_day: int,
        risk_level: str,
        risk_score: float,
        symptoms_detected: List[str],
        patient_call_summary: str,
        source_call_id: str,
        source_call_log_id: str,
    ) -> Optional[str]:
        doctor_phone = self._clean_phone(str(doctor.phone))
        begin_message = build_doctor_escalation_first_message(
            doctor_name=str(doctor.name),
            patient_name=str(patient.name),
            risk_level=risk_level,
        )
        doctor_system_prompt = build_doctor_system_prompt(
            patient=patient,
            doctor=doctor,
            recovery_day=recovery_day,
            risk_level=risk_level,
            risk_score=risk_score,
            symptoms_detected=symptoms_detected,
            patient_call_summary=patient_call_summary,
        )

        payload: Dict[str, Any] = {
            "from_number": self.phone_number,
            "to_number": doctor_phone,
            "override_agent_id": self.agent_id,
            "retell_llm_dynamic_variables": {
                "doctor_name": str(doctor.name),
                "patient_name": str(patient.name),
                "patient_phone": str(patient.phone),
                "diagnosis": str(patient.diagnosis),
                "recovery_day": str(recovery_day),
                "risk_level": str(risk_level).lower(),
                "risk_score": f"{risk_score:.1f}",
                "symptoms_detected": ", ".join(symptoms_detected[:5]) if symptoms_detected else "",
                "patient_call_summary": patient_call_summary,
                "doctor_system_prompt": doctor_system_prompt,
            },
            "override_agent_config": {
                "begin_message": begin_message,
            },
            "metadata": {
                "call_kind": "doctor_high_risk_escalation",
                "patient_id": str(patient.id),
                "doctor_id": str(doctor.id),
                "source_call_id": source_call_id,
                "source_call_log_id": source_call_log_id,
                "risk_level": str(risk_level).lower(),
            },
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.RETELL_CREATE_CALL_URL,
                    headers=self._headers,
                    json=payload,
                )
        except Exception:  # noqa: BLE001
            logger.exception("❌ Doctor escalation call request failed before response")
            return None

        if response.status_code not in (200, 201):
            logger.error(
                "❌ Doctor escalation Retell %s — %s\nPayload: %s",
                response.status_code,
                response.text,
                payload,
            )
            return None

        response_json = response.json()
        doctor_call_id = str(response_json.get("call_id") or "").strip()
        if not doctor_call_id:
            logger.error("Doctor escalation response missing call_id: %s", response_json)
            return None

        logger.info(
            "🚨 Doctor escalation call initiated — doctor_call_id=%s patient=%s doctor=%s risk=%s",
            doctor_call_id,
            patient.name,
            doctor.name,
            risk_level,
        )
        return doctor_call_id

    # ------------------------------------------------------------------ #
    #  Get call status                                                     #
    # ------------------------------------------------------------------ #

    async def get_call_status(self, call_id: str) -> Dict[str, Any]:
        """
        Fetches current status of a Retell call.

        Retell call_status values:
          registered → queued, not started yet
          ongoing    → call in progress
          ended      → call finished normally
          error      → call failed
        """
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                f"{self.RETELL_GET_CALL_URL}/{call_id}",
                headers=self._headers,
            )
            response.raise_for_status()
            data = response.json()

        duration_ms = int(data.get("duration_ms", 0) or 0)

        return {
            "call_id":          call_id,
            "status":           data.get("call_status", "unknown"),
            "duration_seconds": duration_ms // 1000,
            "transcript":       data.get("transcript", ""),
            "call_summary":     (
                data.get("call_analysis", {}) or {}
            ).get("call_summary", ""),
            "raw":              data,
        }

    # ------------------------------------------------------------------ #
    #  Handle no answer                                                    #
    # ------------------------------------------------------------------ #

    async def handle_no_answer(
        self, patient: Any, call_log_id: str
    ) -> Dict[str, Any]:
        """
        Called when patient does not pick up.
        Updates DB status and schedules a retry call in 1 hour.
        """
        await update_call_log(call_log_id, status="no_answer")

        # TODO: SMS fallback — agents/sms_agent.py (Prompt 8)

        retry_at  = datetime.utcnow() + timedelta(hours=1)
        scheduler = self._get_retry_scheduler()
        scheduler.add_job(
            func=lambda: asyncio.run(
                self._retry_call_after_no_answer(str(patient.id))
            ),
            trigger=DateTrigger(run_date=retry_at),
            id=f"retry-call-{call_log_id}",
            replace_existing=True,
        )
        logger.info(
            "📅 Retry scheduled at %s for %s",
            retry_at.isoformat(), patient.name,
        )

        return {
            "patient_id":          str(patient.id),
            "call_log_id":         call_log_id,
            "updated_status":      "no_answer",
            "sms_fallback":        "pending — Prompt 8",
            "retry_scheduled_for": retry_at.isoformat() + "Z",
        }

    # ------------------------------------------------------------------ #
    #  End call (not natively supported by Retell)                        #
    # ------------------------------------------------------------------ #

    async def end_call(self, call_id: str) -> Dict[str, Any]:
        """
        Retell does not expose a force-end-call endpoint.
        Calls terminate naturally when the conversation ends.
        Use only for emergencies / testing.
        """
        logger.warning(
            "end_call requested for %s — Retell has no force-end API. "
            "Call will end naturally.",
            call_id,
        )
        return {
            "call_id": call_id,
            "message": (
                "Retell does not support force-ending calls. "
                "The call will end naturally when the conversation completes."
            ),
        }

    # ------------------------------------------------------------------ #
    #  Private retry helper                                                #
    # ------------------------------------------------------------------ #

    async def _retry_call_after_no_answer(self, patient_id: str) -> None:
        patient      = await get_patient(patient_id)
        doctor       = await get_doctor(str(patient.doctor_id))
        call_history = await get_patient_call_history(str(patient.id))
        recovery_day = self._compute_recovery_day(patient.discharge_date)
        await self.initiate_call(patient, doctor, recovery_day, call_history)


# ------------------------------------------------------------------ #
#  Backward-compatible helper for api/calls.py and scheduler         #
# ------------------------------------------------------------------ #

async def trigger_followup_call(
    patient: Any, doctor: Any, recovery_day: int
) -> Dict[str, Any]:
    agent        = RetellCallAgent()
    call_history = await get_patient_call_history(str(patient.id))
    call_id      = await agent.initiate_call(
        patient, doctor, recovery_day, call_history
    )
    return {"id": call_id, "status": "initiated"}
