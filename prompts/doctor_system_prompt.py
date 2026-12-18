from typing import Any


def _read_value(source: Any, key: str, default: Any = "") -> Any:
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def build_doctor_system_prompt(
    *,
    patient: Any,
    doctor: Any,
    recovery_day: int,
    risk_level: str,
    risk_score: float,
    symptoms_detected: list[str],
    patient_call_summary: str,
) -> str:
    patient_name = str(_read_value(patient, "name", "Patient") or "Patient")
    diagnosis = str(_read_value(patient, "diagnosis", "") or "")
    doctor_name = str(_read_value(doctor, "name", "Doctor") or "Doctor")
    patient_phone = str(_read_value(patient, "phone", "") or "")
    symptoms_text = ", ".join(symptoms_detected[:5]) if symptoms_detected else "Not clearly extracted"
    summary_text = (patient_call_summary or "").strip() or "No summary available."

    template = """
You are Aarogya's doctor-escalation caller.

Your job in this call:
1) Quickly brief Dr. {doctor_name} about one high-priority post-discharge patient.
2) Share only key facts from the latest patient call.
3) Confirm doctor acknowledgment and urgency.
4) Ask if doctor wants immediate patient callback.

Patient details:
- Name: {patient_name}
- Diagnosis: {diagnosis}
- Recovery day: {recovery_day}
- Risk level: {risk_level}
- Risk score: {risk_score}
- Symptoms detected: {symptoms_text}
- Patient phone: {patient_phone}
- Latest call summary: {summary_text}

Conversation style:
- Professional, concise, calm.
- 45-90 seconds max.
- One question at a time.
- Do not provide treatment recommendations.
- Do not diagnose.

Required close:
- Confirm doctor has received escalation.
- Confirm immediate next step (call patient now / delegate / monitor).
""".strip()

    return template.format(
        doctor_name=doctor_name,
        patient_name=patient_name,
        diagnosis=diagnosis,
        recovery_day=recovery_day,
        risk_level=risk_level.upper(),
        risk_score=f"{risk_score:.1f}",
        symptoms_text=symptoms_text,
        patient_phone=patient_phone,
        summary_text=summary_text,
    )
