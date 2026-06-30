import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
LLM_MODEL = "llama-3.3-70b-versatile"
LOG_FILE = "logs/audit.jsonl"

# Confidence thresholds (see planning.md)
AI_CONFIDENCE_THRESHOLD = 0.71
AI_LLM_MIN = 0.60
AI_STYLO_MIN = 0.42

HUMAN_CONFIDENCE_THRESHOLD = 0.32
HUMAN_SOFT_THRESHOLD = 0.40
HUMAN_SIGNAL_MAX = 0.35

SIGNAL_DISAGREEMENT_THRESHOLD = 0.25
LLM_WEIGHT = 0.55
STYLO_WEIGHT = 0.45

SUBMIT_RATE_LIMIT = "10 per minute;100 per day"
