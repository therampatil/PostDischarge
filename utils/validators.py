from datetime import date, timedelta
import re
from typing import Optional


def validate_phone(phone: str) -> str:
    cleaned = (phone or "").strip().replace(" ", "").replace("-", "")

    if re.fullmatch(r"9\d{9}", cleaned):
        cleaned = f"+91{cleaned}"
    elif re.fullmatch(r"0\d{10}", cleaned):
        cleaned = f"+91{cleaned[1:]}"

    if not cleaned.startswith("+"):
        raise ValueError("Phone number must start with '+' and include country code")

    digits = cleaned[1:]
    if not digits.isdigit():
        raise ValueError("Phone number must contain digits only after '+'")
    if not 10 <= len(digits) <= 15:
        raise ValueError("Phone number must be 10 to 15 digits after '+'")

    return f"+{digits}"


def validate_language(language: str) -> str:
    normalized = (language or "").strip().lower()
    mapping = {
        "hindi": "hindi",
        "hi": "hindi",
        "marathi": "marathi",
        "mr": "marathi",
    }
    if normalized not in mapping:
        raise ValueError("Language must be one of: hindi, marathi, hi, mr")
    return mapping[normalized]


def calculate_recovery_end(discharge_date: date, recovery_days: int) -> date:
    return discharge_date + timedelta(days=recovery_days)


def calculate_recovery_day(discharge_date: date, recovery_days: Optional[int] = None) -> int:
    day = (date.today() - discharge_date).days + 1
    day = max(1, day)
    if recovery_days is not None:
        day = min(day, int(recovery_days))
    return day
