from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict

import httpx
from anthropic import AsyncAnthropic

from config import settings
from agents.summary_risk import SummaryRiskAnalyzer


logger = logging.getLogger(__name__)


class PuterAIClient:
    """
    Backend AI client for transcript risk analysis.

    Priority:
    1) Puter HTTP API (if PUTER_API_KEY is configured)
    2) Anthropic API (if ANTHROPIC_API_KEY is configured)
    3) Caller fallback (SummaryRiskAnalyzer in api/calls.py)
    """

    def __init__(self) -> None:
        self.puter_api_key = str(os.getenv("PUTER_API_KEY", "")).strip()
        self.puter_model = str(os.getenv("PUTER_MODEL", "claude-sonnet-4-6")).strip() or "claude-sonnet-4-6"
        self.anthropic_model = str(os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")).strip() or "claude-3-5-sonnet-latest"
        self.anthropic_key = str(getattr(settings, "anthropic_api_key", "") or "").strip()
        self._anthropic = AsyncAnthropic(api_key=self.anthropic_key) if self.anthropic_key else None

    def is_available(self) -> bool:
        return bool(self.puter_api_key or self._anthropic)

    async def analyze_transcript_for_risk(
        self,
        *,
        transcript: str,
        patient_name: str,
        patient_age: int,
        diagnosis: str,
        recovery_day: int,
        recovery_days_total: int,
    ) -> Dict[str, Any]:
        prompt = self._build_prompt(
            transcript=transcript,
            patient_name=patient_name,
            patient_age=patient_age,
            diagnosis=diagnosis,
            recovery_day=recovery_day,
            recovery_days_total=recovery_days_total,
        )

        raw = ""
        if self.puter_api_key:
            raw = await self._chat_with_puter(prompt)
            if raw.strip():
                return self._normalize_result(raw, transcript, recovery_day)

        if self._anthropic:
            raw = await self._chat_with_anthropic(prompt)
            if raw.strip():
                return self._normalize_result(raw, transcript, recovery_day)

        assessment = SummaryRiskAnalyzer.assess(
            summary="",
            transcript=transcript,
            recovery_day=recovery_day,
        )
        return {
            "risk_score": assessment.risk_score,
            "risk_level": assessment.risk_level,
            "symptoms_detected": assessment.symptoms_detected,
            "flags": assessment.flags,
            "summary": assessment.summary,
        }

    def _build_prompt(
        self,
        *,
        transcript: str,
        patient_name: str,
        patient_age: int,
        diagnosis: str,
        recovery_day: int,
        recovery_days_total: int,
    ) -> str:
        return "\n".join(
            [
                "You are a clinical risk analysis assistant for post-discharge follow-up calls.",
                "Return ONLY valid JSON. No markdown and no extra text.",
                "",
                "Required JSON schema:",
                "{",
                '  "risk_score": number_between_0_and_10,',
                '  "risk_level": "low" | "medium" | "high",',
                '  "symptoms_detected": ["symptom1", "symptom2"],',
                '  "flags": {',
                '    "high_pain": boolean,',
                '    "fever": boolean,',
                '    "missed_medication": boolean,',
                '    "confusion": boolean,',
                '    "shortness_of_breath": boolean',
                "  },",
                '  "summary": "1-3 sentence concise clinical summary"',
                "}",
                "",
                f"Patient Name: {patient_name}",
                f"Age: {patient_age}",
                f"Diagnosis: {diagnosis}",
                f"Recovery day: {recovery_day} of {recovery_days_total}",
                "",
                "TRANSCRIPT:",
                str(transcript or "").strip(),
            ]
        )

    async def _chat_with_puter(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.puter_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.puter_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post("https://api.puter.com/v2/ai/chat", headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

        message = data.get("message") if isinstance(data, dict) else None
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, list) and content:
                first = content[0]
                if isinstance(first, dict) and isinstance(first.get("text"), str):
                    return first["text"]
            if isinstance(content, str):
                return content
        if isinstance(data, dict) and isinstance(data.get("text"), str):
            return data["text"]
        return json.dumps(data)

    async def _chat_with_anthropic(self, prompt: str) -> str:
        assert self._anthropic is not None
        message = await self._anthropic.messages.create(
            model=self.anthropic_model,
            max_tokens=700,
            temperature=0.0,
            system="Return only valid JSON matching the requested schema.",
            messages=[{"role": "user", "content": prompt}],
        )
        text_parts = [part.text for part in message.content if getattr(part, "type", "") == "text"]
        return "\n".join(text_parts).strip()

    def _normalize_result(self, raw: str, transcript: str, recovery_day: int) -> Dict[str, Any]:
        parsed = self._parse_json(raw)

        risk_level = str(parsed.get("risk_level") or "low").strip().lower()
        if risk_level not in {"low", "medium", "high"}:
            raise ValueError("Invalid risk_level returned by AI")

        risk_score = float(parsed.get("risk_score", 0.0))
        if risk_score < 0:
            risk_score = 0.0
        if risk_score > 10:
            risk_score = 10.0

        symptoms_raw = parsed.get("symptoms_detected")
        symptoms = (
            [str(item).strip() for item in symptoms_raw if str(item).strip()]
            if isinstance(symptoms_raw, list)
            else []
        )

        flags_raw = parsed.get("flags")
        flags = flags_raw if isinstance(flags_raw, dict) else {}
        summary = str(parsed.get("summary") or "").strip()
        if not summary:
            fallback = SummaryRiskAnalyzer.assess(summary="", transcript=transcript, recovery_day=recovery_day)
            summary = fallback.summary
            if not symptoms:
                symptoms = fallback.symptoms_detected
            if not flags:
                flags = fallback.flags

        return {
            "risk_score": round(risk_score, 1),
            "risk_level": risk_level,
            "symptoms_detected": symptoms,
            "flags": {
                "high_pain": bool(flags.get("high_pain", False)),
                "fever": bool(flags.get("fever", False)),
                "missed_medication": bool(flags.get("missed_medication", False)),
                "confusion": bool(flags.get("confusion", False)),
                "shortness_of_breath": bool(flags.get("shortness_of_breath", False)),
            },
            "summary": summary,
        }

    @staticmethod
    def _parse_json(raw: str) -> Dict[str, Any]:
        text = str(raw or "").strip()
        if not text:
            raise ValueError("Empty AI response")
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        cleaned = text.replace("```json", "").replace("```", "").strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("AI response was not a JSON object")
        return parsed


_PUTER_CLIENT: PuterAIClient | None = None


def get_puter_client() -> PuterAIClient:
    global _PUTER_CLIENT
    if _PUTER_CLIENT is None:
        _PUTER_CLIENT = PuterAIClient()
    return _PUTER_CLIENT
