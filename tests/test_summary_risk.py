from agents.summary_risk import SummaryRiskAnalyzer


def test_high_risk_from_emergency_keywords() -> None:
    assessment = SummaryRiskAnalyzer.assess(
        summary="Patient reports severe breathlessness and chest pain.",
        transcript="Patient: I am having chest pain since morning.",
        recovery_day=3,
    )
    assert assessment.risk_level == "high"
    assert assessment.risk_score >= 7.0


def test_low_risk_from_stable_summary() -> None:
    assessment = SummaryRiskAnalyzer.assess(
        summary="Patient is stable, improving, and taking medication on time.",
        transcript="Patient says no major issue.",
        recovery_day=5,
    )
    assert assessment.risk_level == "low"
    assert assessment.risk_score <= 3.9
