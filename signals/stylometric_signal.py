import re
import statistics


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z']+", text.lower())


def _uniformity_score(sentences: list[str]) -> float:
    """Low sentence-length variance suggests AI-like uniformity."""
    if len(sentences) < 2:
        return 0.5
    lengths = [len(s.split()) for s in sentences]
    mean_len = statistics.mean(lengths)
    if mean_len == 0:
        return 0.5
    try:
        stdev = statistics.stdev(lengths)
    except statistics.StatisticsError:
        return 0.5
    cv = stdev / mean_len  # coefficient of variation
    # Human writing often cv > 0.35; AI often cv < 0.2
    if cv >= 0.45:
        return 0.15
    if cv >= 0.30:
        return 0.35
    if cv >= 0.18:
        return 0.55
    return 0.75


def _lexical_diversity_score(words: list[str]) -> float:
    """Low type-token ratio suggests repetitive or generic AI phrasing."""
    if len(words) < 8:
        return 0.5
    ttr = len(set(words)) / len(words)
    if ttr >= 0.72:
        return 0.20
    if ttr >= 0.58:
        return 0.40
    if ttr >= 0.45:
        return 0.60
    return 0.80


_AI_TRANSITIONS = (
    "it is important to note",
    "furthermore",
    "in conclusion",
    "additionally",
    "it is essential",
    "stakeholders",
    "paradigm",
    "in today's",
    "plays a crucial role",
    "on the other hand",
)


def _transition_phrase_score(text: str) -> float:
    """Essay-like AI transitions appear more often in templated AI prose."""
    lower = text.lower()
    hits = sum(1 for phrase in _AI_TRANSITIONS if phrase in lower)
    if hits >= 3:
        return 0.85
    if hits == 2:
        return 0.70
    if hits == 1:
        return 0.55
    return 0.25


def _punctuation_score(text: str) -> float:
    """Very regular comma density can indicate templated AI prose."""
    words = _words(text)
    if len(words) < 8:
        return 0.5
    commas = text.count(",")
    ratio = commas / len(words)
    if 0.08 <= ratio <= 0.18:
        return 0.60
    if ratio < 0.04 or ratio > 0.25:
        return 0.35
    return 0.45


def score_stylometric(text: str) -> tuple[float, dict]:
    """
    Signal 2: stylometric heuristics (pure Python).
    Returns (stylometric_score 0-1, detail dict).
    """
    sentences = _sentences(text)
    words = _words(text)

    if len(words) < 20:
        return 0.5, {"note": "text too short for reliable stylometrics", "word_count": len(words)}

    uniformity = _uniformity_score(sentences)
    lexical = _lexical_diversity_score(words)
    punct = _punctuation_score(text)
    transitions = _transition_phrase_score(text)

    score = 0.30 * uniformity + 0.25 * lexical + 0.10 * punct + 0.35 * transitions
    score = max(0.0, min(1.0, score))

    return score, {
        "uniformity": round(uniformity, 3),
        "lexical_diversity": round(lexical, 3),
        "punctuation": round(punct, 3),
        "transitions": round(transitions, 3),
        "sentence_count": len(sentences),
        "word_count": len(words),
    }
