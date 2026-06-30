import re

from groq import Groq

from config import GROQ_API_KEY, LLM_MODEL

_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

SYSTEM_PROMPT = """You are an AI-content detection judge for a writing platform.
Estimate how likely the submitted text was produced by an AI language model
versus written by a human.

Consider: generic transitions, hedging phrases, overly uniform tone, lack of
personal idiosyncrasy, essay-like structure without specific lived detail.

Return exactly two lines:
Score: <number between 0.00 and 1.00 where 1.00 = almost certainly AI-generated>
Reason: <one sentence>"""


def _parse_score(raw: str) -> float | None:
    match = re.search(r"Score:\s*([01](?:\.\d+)?)", raw, re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1))
    return max(0.0, min(1.0, value))


def score_llm(text: str) -> tuple[float, str]:
    """
    Signal 1: LLM-as-judge via Groq.
    Returns (llm_score 0-1, reason).
    Falls back to 0.5 with explanation if API unavailable or parse fails.
    """
    if not _client:
        return 0.5, "LLM signal unavailable (missing GROQ_API_KEY); neutral score applied."

    response = _client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Classify this text:\n\n{text[:4000]}"},
        ],
        temperature=0,
        max_tokens=120,
    )
    raw = response.choices[0].message.content or ""
    parsed = _parse_score(raw)
    if parsed is None:
        return 0.5, "LLM response could not be parsed; neutral score applied."
    reason_match = re.search(r"Reason:\s*(.+)", raw, re.IGNORECASE | re.DOTALL)
    reason = reason_match.group(1).strip().split("\n")[0] if reason_match else "LLM assessment complete."
    return parsed, reason
