LABEL_LIKELY_AI = (
    "Transparency: This content is likely AI-generated (high confidence). "
    "Our analysis detected patterns commonly associated with AI writing. "
    "If you believe this is incorrect, you may submit an appeal for human review."
)

LABEL_LIKELY_HUMAN = (
    "Transparency: This content appears to be human-written (high confidence). "
    "Our analysis found natural variation and personal voice typical of human authorship."
)

LABEL_UNCERTAIN = (
    "Transparency: We're not confident about the origin of this content. "
    "Our checks did not agree strongly in either direction — this does not mean "
    "your work is AI-generated. You may submit an appeal if you'd like a human "
    "reviewer to take another look."
)


def build_transparency_label(attribution: str) -> str:
    if attribution == "likely_ai":
        return LABEL_LIKELY_AI
    if attribution == "likely_human":
        return LABEL_LIKELY_HUMAN
    return LABEL_UNCERTAIN
