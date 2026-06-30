from config import (
    AI_CONFIDENCE_THRESHOLD,
    AI_LLM_MIN,
    AI_STYLO_MIN,
    HUMAN_CONFIDENCE_THRESHOLD,
    HUMAN_SIGNAL_MAX,
    HUMAN_SOFT_THRESHOLD,
    LLM_WEIGHT,
    SIGNAL_DISAGREEMENT_THRESHOLD,
    STYLO_WEIGHT,
)


def combine_signals(llm_score: float, stylometric_score: float) -> float:
    """Combine signal scores into a single confidence (higher = more likely AI)."""
    base = LLM_WEIGHT * llm_score + STYLO_WEIGHT * stylometric_score
    disagreement = abs(llm_score - stylometric_score)

    # Only dampen when signals point opposite ways across the 0.5 midpoint
    # (e.g., LLM says AI but stylometrics say human — false-positive protection)
    opposite = (
        llm_score >= 0.65 and stylometric_score <= 0.35
    ) or (
        llm_score <= 0.35 and stylometric_score >= 0.65
    )
    if opposite and disagreement > SIGNAL_DISAGREEMENT_THRESHOLD:
        confidence = base * 0.85 + 0.5 * 0.15
    else:
        confidence = base
    return max(0.0, min(1.0, round(confidence, 4)))


def classify_attribution(
    confidence: float, llm_score: float, stylometric_score: float
) -> str:
    """
    Map confidence + individual signals to attribution category.
    Returns: likely_ai | likely_human | uncertain
    """
    if (
        confidence >= AI_CONFIDENCE_THRESHOLD
        and llm_score >= AI_LLM_MIN
        and stylometric_score >= AI_STYLO_MIN
    ):
        return "likely_ai"

    if confidence <= HUMAN_CONFIDENCE_THRESHOLD or (
        confidence <= HUMAN_SOFT_THRESHOLD
        and llm_score <= HUMAN_SIGNAL_MAX
        and stylometric_score <= HUMAN_SIGNAL_MAX
    ):
        return "likely_human"

    return "uncertain"
