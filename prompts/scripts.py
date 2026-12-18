from typing import Any


HINDI_FIRST_MESSAGE = (
    "Namaste {{patient_name}} ! Main Aarogya bol "
    "rahi hoon, Dr. {{doctor_name}} ki health team "
    "se. Aaj aapki {{diagnosis}} ke baad ki recovery "
    "ka {{recovery_day}}va din hai. Kya aap abhi 2 "
    "minute baat kar sakte hain?"
)

MARATHI_FIRST_MESSAGE = (
    "Namaskar {{patient_name}} ! Mi Aarogya "
    "boltey, Dr. {{doctor_name}} yanchya health "
    "team kadun. Aaj tumchi {{diagnosis}} nantarchi "
    "recovery cha {{recovery_day}}va divas ahe. "
    "Ka tumhi ata 2 minute bolu shakta?"
)

HINDI_CLOSING_LOW_RISK = (
    "Bahut achha {name} , aapki recovery sahi direction mein lag rahi hai. "
    "Aaram kijiye, dava time par lijiye. Aaj ki progress doctor ko share kar di jayegi."
)

MARATHI_CLOSING_LOW_RISK = (
    "Khup chan {name} ji, tumchi recovery changlya paddhatine suru aahe. "
    "Vishranti ghya ani dava veles ghya. Aajchi progress doctorna kalavli jatil."
)

HINDI_CLOSING_HIGH_RISK = (
    "{name} , chinta mat kijiye, humne aapki baat dhyan se note kar li hai. "
    "Doctor aaj hi aapko call karenge. Kripya shaant rahiye, hum aapke saath hain."
)

MARATHI_CLOSING_HIGH_RISK = (
    "{name} , kalji करू naka, tumchi mahiti amhi lakshat ghetli aahe. "
    "Doctor aajach tumhala call karatil. Krupaya shant raha, amhi tumchya sobat aahot."
)

HINDI_CLOSING_NO_MEDICATION = (
    "{name} , dava regular lena recovery ke liye bahut zaroori hai. "
    "Aaj se time par lena shuru kijiye. Main doctor ko aapki progress bata deta hoon."
)

MARATHI_CLOSING_NO_MEDICATION = (
    "{name} , recovery sathi dava niyamit gheane khup mahatvache aahe. "
    "Aaj pasun vela var gheayla suru kara. Mi doctorna tumchi progress kalavto."
)

DOCTOR_ESCALATION_FIRST_MESSAGE = (
    "Hello Dr. {doctor_name}, this is Aarogya from your care team. "
    "I am calling with an immediate post-discharge escalation for {patient_name}. "
    "The latest patient call has been assessed as {risk_level} risk. "
    "Can I share a short 30-second summary now?"
)


def _normalized_language(language: str) -> str:
    return (language or "hindi").strip().lower()


def build_first_message(name: str, doctor_name: str, day: int, language: str) -> str:
    template = HINDI_FIRST_MESSAGE
    if _normalized_language(language) == "marathi":
        template = MARATHI_FIRST_MESSAGE
    return template.format(name=name, doctor_name=doctor_name, day=day)


def build_closing_message(name: str, language: str, risk_level: str, missed_medication: bool = False) -> str:
    normalized_language = _normalized_language(language)
    normalized_risk = (risk_level or "low").strip().lower()

    if missed_medication:
        template = HINDI_CLOSING_NO_MEDICATION
        if normalized_language == "marathi":
            template = MARATHI_CLOSING_NO_MEDICATION
        return template.format(name=name)

    if normalized_risk == "high":
        template = HINDI_CLOSING_HIGH_RISK
        if normalized_language == "marathi":
            template = MARATHI_CLOSING_HIGH_RISK
        return template.format(name=name)

    template = HINDI_CLOSING_LOW_RISK
    if normalized_language == "marathi":
        template = MARATHI_CLOSING_LOW_RISK
    return template.format(name=name)


def build_doctor_escalation_first_message(doctor_name: str, patient_name: str, risk_level: str) -> str:
    return DOCTOR_ESCALATION_FIRST_MESSAGE.format(
        doctor_name=doctor_name,
        patient_name=patient_name,
        risk_level=(risk_level or "high").strip().upper(),
    )


def get_script_templates() -> dict[str, Any]:
    return {
        "first_message": {
            "hindi": HINDI_FIRST_MESSAGE,
            "marathi": MARATHI_FIRST_MESSAGE,
        },
        "closing_low_risk": {
            "hindi": HINDI_CLOSING_LOW_RISK,
            "marathi": MARATHI_CLOSING_LOW_RISK,
        },
        "closing_high_risk": {
            "hindi": HINDI_CLOSING_HIGH_RISK,
            "marathi": MARATHI_CLOSING_HIGH_RISK,
        },
        "closing_no_medication": {
            "hindi": HINDI_CLOSING_NO_MEDICATION,
            "marathi": MARATHI_CLOSING_NO_MEDICATION,
        },
        "doctor_escalation_first_message": DOCTOR_ESCALATION_FIRST_MESSAGE,
    }
