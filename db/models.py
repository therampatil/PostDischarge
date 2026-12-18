from datetime import date, datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID
import re

from pydantic import BaseModel, Field, field_validator


Language = Literal["hindi", "marathi"]
RiskLevel = Literal["low", "medium", "high"]
ActionTaken = Literal["none", "monitoring", "appointment_booked", "opted_out"]
CallStatus = Literal["initiated", "completed", "no_answer", "failed", "sms_sent", "sms_reply"]
AppointmentStatus = Literal["scheduled", "completed", "cancelled"]


class Patient(BaseModel):
    id: UUID
    name: str = Field(min_length=2, max_length=255)
    phone: str = Field(min_length=8, max_length=20)
    age: int = Field(ge=0, le=120)
    language: Language
    diagnosis: str = Field(min_length=2, max_length=255)
    treatment: Optional[str] = Field(default=None, max_length=255)
    family_contact_phone: Optional[str] = Field(default=None, min_length=8, max_length=20)
    address: Optional[str] = Field(default=None, max_length=500)
    discharge_date: date
    recovery_days: int = Field(ge=1, le=365)
    doctor_id: UUID
    is_active: bool = True
    daily_call_time: Optional[str] = None
    daily_calls_enabled: bool = False
    created_at: datetime

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = (value or "").strip()
        if not value.startswith("+"):
            raise ValueError("phone must include country code and start with '+'")
        digits = re.sub(r"[^0-9]", "", value[1:])
        if not digits.isdigit():
            raise ValueError("phone must contain digits after '+'")
        if not 10 <= len(digits) <= 15:
            raise ValueError("phone must be 10 to 15 digits after '+'")
        return f"+{digits}"

    @field_validator("family_contact_phone")
    @classmethod
    def validate_family_contact_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not cleaned.startswith("+"):
            raise ValueError("family_contact_phone must include country code and start with '+'")
        digits = re.sub(r"[^0-9]", "", cleaned[1:])
        if not digits.isdigit():
            raise ValueError("family_contact_phone must contain digits after '+'")
        if not 10 <= len(digits) <= 15:
            raise ValueError("family_contact_phone must be 10 to 15 digits after '+'")
        return f"+{digits}"


class Doctor(BaseModel):
    id: UUID
    name: str = Field(min_length=2, max_length=255)
    phone: str = Field(min_length=8, max_length=20)
    email: str = Field(min_length=5, max_length=320)
    specialty: str = Field(min_length=2, max_length=255)
    calendar_id: str = Field(min_length=1, max_length=255)
    created_at: datetime


class CallLog(BaseModel):
    id: UUID
    patient_id: UUID
    call_date: date
    recovery_day: int = Field(ge=1, le=365)
    vapi_call_id: str = Field(min_length=1, max_length=255)
    duration_seconds: int = Field(ge=0)
    transcript: str = Field(min_length=1)
    risk_score: float = Field(ge=0.0, le=10.0)
    risk_level: RiskLevel
    symptoms_detected: List[str] = Field(default_factory=list)
    flags: Optional[Dict[str, bool]] = None
    summary: Optional[str] = None
    action_taken: ActionTaken
    status: CallStatus
    created_at: datetime


class Appointment(BaseModel):
    id: UUID
    patient_id: UUID
    doctor_id: UUID
    call_log_id: UUID
    scheduled_at: datetime
    reason: str = Field(min_length=2)
    status: AppointmentStatus
    created_at: datetime


class PatientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    phone: str = Field(min_length=8, max_length=20)
    age: int = Field(ge=0, le=120)
    language: Language
    diagnosis: str = Field(min_length=2, max_length=255)
    treatment: Optional[str] = Field(default=None, max_length=255)
    family_contact_phone: Optional[str] = Field(default=None, min_length=8, max_length=20)
    address: Optional[str] = Field(default=None, max_length=500)
    discharge_date: date
    recovery_days: int = Field(ge=1, le=365)
    doctor_id: UUID
    is_active: bool = True
    daily_call_time: Optional[str] = None
    daily_calls_enabled: bool = False

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = (value or "").strip()
        if not value.startswith("+"):
            raise ValueError("phone must include country code and start with '+'")
        digits = re.sub(r"[^0-9]", "", value[1:])
        if not digits.isdigit():
            raise ValueError("phone must contain digits after '+'")
        if not 10 <= len(digits) <= 15:
            raise ValueError("phone must be 10 to 15 digits after '+'")
        return f"+{digits}"

    @field_validator("family_contact_phone")
    @classmethod
    def validate_family_contact_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not cleaned.startswith("+"):
            raise ValueError("family_contact_phone must include country code and start with '+'")
        digits = re.sub(r"[^0-9]", "", cleaned[1:])
        if not digits.isdigit():
            raise ValueError("family_contact_phone must contain digits after '+'")
        if not 10 <= len(digits) <= 15:
            raise ValueError("family_contact_phone must be 10 to 15 digits after '+'")
        return f"+{digits}"


class PatientResponse(Patient):
    pass


class CallLogCreate(BaseModel):
    patient_id: UUID
    call_date: date
    recovery_day: int = Field(ge=1, le=365)
    vapi_call_id: str = Field(min_length=1, max_length=255)
    duration_seconds: int = Field(ge=0)
    transcript: str = Field(min_length=1)
    risk_score: float = Field(ge=0.0, le=10.0)
    risk_level: RiskLevel
    symptoms_detected: List[str] = Field(default_factory=list)
    flags: Optional[Dict[str, bool]] = None
    summary: Optional[str] = None
    action_taken: ActionTaken
    status: CallStatus


class CallLogResponse(CallLog):
    pass


class AppointmentCreate(BaseModel):
    patient_id: UUID
    doctor_id: UUID
    call_log_id: UUID
    scheduled_at: datetime
    reason: str = Field(min_length=2)
    status: AppointmentStatus = "scheduled"


class AppointmentResponse(Appointment):
    pass


class RiskAssessment(BaseModel):
    risk_score: float = Field(ge=0.0, le=10.0)
    risk_level: RiskLevel
    symptoms: List[str] = Field(default_factory=list)
    action: ActionTaken
