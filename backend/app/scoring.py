"""Deterministic weighted readiness scoring engine.

Scores are always computed in backend application code rather than trusted from
an LLM response.
"""

from .schemas import (
    ImportanceLevel,
    ScoreBreakdown,
    SkillAssessment,
    SkillStatus,
    SkillVerificationSummary,
)

IMPORTANCE_WEIGHTS: dict[ImportanceLevel, int] = {
    "critical": 3,
    "important": 2,
    "nice_to_have": 1,
}

# Conservative match mapping: unverified skills count as 0.0 until substantiated.
STATUS_MATCH_VALUES: dict[SkillStatus, float] = {
    "matched": 1.0,
    "partial": 0.5,
    "missing": 0.0,
    "unverified": 0.0,
}

SCORE_LABEL = (
    "This is an estimate of requirement coverage based on the information "
    "provided, not a hiring prediction."
)


def normalize_skill_match_values(skills: list[SkillAssessment]) -> list[SkillAssessment]:
    """Return skills with deterministic conservative match_value per status."""
    normalized: list[SkillAssessment] = []
    for skill in skills:
        canonical_value = STATUS_MATCH_VALUES[skill.status]
        normalized.append(
            skill.model_copy(update={"match_value": canonical_value})
        )
    return normalized


def compute_readiness_score(
    skills: list[SkillAssessment],
) -> tuple[int, list[SkillAssessment], ScoreBreakdown]:
    """Compute integer readiness percentage (0-100) and breakdown from skills.

    Raises ValueError if no skills are present, preventing fabricated scores.
    """
    if not skills:
        raise ValueError(
            "No job requirements could be extracted from the supplied job description."
        )

    normalized_skills = normalize_skill_match_values(skills)

    total_weight = 0
    achieved_weight = 0.0
    counts: dict[SkillStatus, int] = {
        "matched": 0,
        "partial": 0,
        "missing": 0,
        "unverified": 0,
    }

    for skill in normalized_skills:
        weight = IMPORTANCE_WEIGHTS[skill.importance]
        total_weight += weight
        achieved_weight += weight * skill.match_value
        counts[skill.status] += 1

    if total_weight <= 0:
        raise ValueError("Total requirement weight must be positive.")

    raw_score = (achieved_weight / total_weight) * 100.0
    readiness_score = max(0, min(100, round(raw_score)))

    breakdown = ScoreBreakdown(
        total_weight=total_weight,
        achieved_weight=round(achieved_weight, 2),
        matched_count=counts["matched"],
        partial_count=counts["partial"],
        missing_count=counts["missing"],
        unverified_count=counts["unverified"],
    )
    return readiness_score, normalized_skills, breakdown


def apply_assessment_verification(
    skills: list[SkillAssessment],
    skill_outcomes: dict[str, tuple[int, int]],
) -> tuple[
    int,
    int,
    list[SkillAssessment],
    ScoreBreakdown,
    list[SkillVerificationSummary],
]:
    """Update skill verification statuses from quiz results and recompute readiness score.

    `skill_outcomes` maps skill name -> (correct_count, total_count).
    """
    initial_score, normalized_initial, _ = compute_readiness_score(skills)

    updated_skills: list[SkillAssessment] = []
    verifications: list[SkillVerificationSummary] = []

    for skill in normalized_initial:
        outcome = skill_outcomes.get(skill.name)
        if outcome is None or outcome[1] <= 0:
            updated_skills.append(skill)
            continue

        correct, total = outcome
        accuracy = correct / total
        prev = skill.status
        next_status: SkillStatus = prev
        note = ""

        if prev == "matched":
            if accuracy >= 0.5:
                next_status = "matched"
                note = f"Cross-verified via assessment ({correct}/{total} correct)."
            else:
                next_status = "unverified"
                note = (
                    f"Resume claim could not be verified in assessment ({correct}/{total} correct); "
                    "reclassified as unverified for review."
                )
        elif prev == "unverified":
            if accuracy >= 1.0:
                next_status = "matched"
                note = f"Verified via assessment ({correct}/{total} correct); promoted from unverified."
            elif accuracy >= 0.5:
                next_status = "partial"
                note = f"Partially verified via assessment ({correct}/{total} correct)."
            else:
                next_status = "unverified"
                note = f"Assessment check did not pass ({correct}/{total} correct); remains unverified."
        elif prev == "partial":
            if accuracy >= 1.0:
                next_status = "matched"
                note = f"Demonstrated strong applied grasp in assessment ({correct}/{total} correct); promoted to matched."
            elif accuracy >= 0.5:
                next_status = "partial"
                note = f"Partial understanding confirmed in assessment ({correct}/{total} correct)."
            else:
                next_status = "partial"
                note = f"Assessment check did not pass ({correct}/{total} correct); deeper practice recommended."
        elif prev == "missing":
            if accuracy >= 1.0:
                next_status = "partial"
                note = f"Demonstrated foundational grasp in assessment ({correct}/{total} correct) despite omission on resume."
            else:
                next_status = "missing"
                note = f"Not demonstrated in resume or assessment ({correct}/{total} correct)."

        updated_explanation = f"{skill.explanation.rstrip('. ')}. Verification: {note}"
        updated_skills.append(
            skill.model_copy(
                update={
                    "status": next_status,
                    "explanation": updated_explanation[:400],
                }
            )
        )
        verifications.append(
            SkillVerificationSummary(
                skill_name=skill.name,
                previous_status=prev,
                verified_status=next_status,
                correct_count=correct,
                total_count=total,
                note=note,
            )
        )

    verified_score, final_skills, updated_breakdown = compute_readiness_score(updated_skills)
    return initial_score, verified_score, final_skills, updated_breakdown, verifications
