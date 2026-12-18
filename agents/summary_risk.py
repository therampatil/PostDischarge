from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class RiskAssessment:
    risk_score: float
    risk_level: str
    symptoms_detected: List[str]
    flags: Dict[str, bool]
    summary: str


class SummaryRiskAnalyzer:
    _HIGH_KEYWORDS = {
        "chest pain",
        "severe pain",
        "severe breathlessness",
        "not breathing",
        "unconscious",
        "fainted",
        "emergency",
        "blood in vomit",
    }
    _MEDIUM_KEYWORDS = {
        "fever",
        "chills",
        "pain",
        "breathlessness",
        "shortness of breath",
        "dizziness",
        "nausea",
        "vomiting",
        "swelling",
        "confusion",
        "missed medication",
        "medication missed",
        "missed meds",
    }
    _LOW_REASSURING_KEYWORDS = {
        "stable",
        "improving",
        "better",
        "no issues",
        "no major issue",
        "no problem",
        "taking medication on time",
        "medication on time",
    }

    @classmethod
    def assess(cls, summary: str, transcript: str, recovery_day: int) -> RiskAssessment:
        text = " ".join([str(summary or ""), str(transcript or "")]).lower()

        high_hits = sorted([k for k in cls._HIGH_KEYWORDS if k in text])
        medium_hits = sorted([k for k in cls._MEDIUM_KEYWORDS if k in text])
        low_hits = sorted([k for k in cls._LOW_REASSURING_KEYWORDS if k in text])

        if high_hits:
            level = "high"
            score = min(10.0, 8.0 + 0.4 * len(high_hits) + 0.15 * len(medium_hits))
        elif medium_hits:
            level = "medium"
            score = min(7.9, 4.8 + 0.35 * len(medium_hits))
            if len(low_hits) >= 2:
                score = max(4.0, score - 0.6)
        else:
            level = "low"
            score = 2.6
            if low_hits:
                score = max(1.5, score - 0.3 * min(3, len(low_hits)))

        symptoms = cls._normalize_symptoms(high_hits + medium_hits)
        flags = cls._flags_from_symptoms(symptoms)
        summary_text = cls._build_summary(
            level=level,
            score=score,
            symptoms=symptoms,
            recovery_day=max(1, int(recovery_day or 1)),
            fallback=summary,
        )

        return RiskAssessment(
            risk_score=round(float(score), 1),
            risk_level=level,
            symptoms_detected=symptoms,
            flags=flags,
            summary=summary_text,
        )

    @staticmethod
    def _normalize_symptoms(items: List[str]) -> List[str]:
        seen = set()
        normalized: List[str] = []
        for item in items:
            cleaned = str(item or "").strip().lower()
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            normalized.append(cleaned)
        return normalized

    @staticmethod
    def _flags_from_symptoms(symptoms: List[str]) -> Dict[str, bool]:
        text = " ".join(symptoms)
        return {
            "high_pain": ("pain" in text) and any(t in text for t in ["severe pain", "8", "9", "10"]),
            "fever": "fever" in text or "chills" in text,
            "missed_medication": "missed medication" in text or "missed meds" in text or "medication missed" in text,
            "confusion": "confusion" in text,
            "shortness_of_breath": "shortness of breath" in text or "breathlessness" in text or "not breathing" in text,
        }

    @staticmethod
    def _build_summary(level: str, score: float, symptoms: List[str], recovery_day: int, fallback: str) -> str:
        fallback_text = str(fallback or "").strip()
        lowered = fallback_text.lower()
        looks_like_transcript = any(
            token in lowered for token in ["agent:", "user:", "aarogya:", "patient:"]
        )
        if fallback_text and len(fallback_text) > 24 and not looks_like_transcript:
            return fallback_text

        if level == "high":
            if symptoms:
                return (
                    f"HIGH RISK (score {score:.1f}/10): On recovery day {recovery_day}, "
                    f"patient reports {', '.join(symptoms[:4])}. Immediate doctor escalation recommended."
                )
            return (
                f"HIGH RISK (score {score:.1f}/10): On recovery day {recovery_day}, urgent warning signals detected."
            )
        if level == "medium":
            if symptoms:
                return (
                    f"MEDIUM RISK (score {score:.1f}/10): On recovery day {recovery_day}, "
                    f"patient reports {', '.join(symptoms[:4])}. Priority clinical review recommended."
                )
            return (
                f"MEDIUM RISK (score {score:.1f}/10): On recovery day {recovery_day}, moderate concerns detected."
            )
        if symptoms:
            return (
                f"LOW RISK (score {score:.1f}/10): On recovery day {recovery_day}, "
                f"patient is largely stable with minor notes: {', '.join(symptoms[:3])}."
            )
        return (
            f"LOW RISK (score {score:.1f}/10): On recovery day {recovery_day}, "
            "patient appears clinically stable. Continue routine monitoring."
        )
