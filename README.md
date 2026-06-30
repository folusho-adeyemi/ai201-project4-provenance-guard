# Provenance Guard

Provenance Guard is a Flask API that estimates whether submitted writing is human-authored or AI-generated. It uses **two independent detection signals**, returns a **calibrated confidence score**, shows a **plain-language transparency label**, supports **creator appeals**, **rate-limits** submissions, and **audits** every decision to `logs/audit.jsonl`.

---

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add GROQ_API_KEY
python app.py          # default port 5001 (set PORT=5000 if preferred)
```

```bash
curl -s -X POST http://localhost:5001/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your text here...", "creator_id": "user-123"}' | python -m json.tool
```

See [`planning.md`](planning.md) for full architecture and design decisions.

---

## Architecture overview

A submission follows this path:

1. **POST `/submit`** receives `text` + `creator_id`
2. **Signal 1 (LLM judge, Groq)** returns `llm_score` (0–1, higher = more AI-like)
3. **Signal 2 (stylometric heuristics)** returns `stylometric_score` (0–1)
4. **Scoring** combines signals; applies opposite-direction dampening to protect against false positives
5. **Attribution** maps confidence → `likely_ai` | `likely_human` | `uncertain`
6. **Label builder** returns the transparency string shown to readers
7. **Storage + audit log** persist the record; JSON response returned

An appeal:

1. **POST `/appeal`** with `content_id` + `creator_reasoning`
2. Content **status → `under_review`**
3. Appeal appended to **audit log** with original scores
4. Confirmation returned (no automated re-classification)

Diagram in [`planning.md`](planning.md) § Architecture.

---

## Detection signals

### Signal 1: LLM-as-judge (Groq `llama-3.3-70b-versatile`)

| | |
|---|---|
| **Measures** | Semantic/stylistic coherence — generic transitions, essay voice, lack of idiosyncrasy |
| **Output** | `llm_score` float 0.0–1.0 |
| **Why chosen** | Captures holistic “reads like ChatGPT” patterns that pure statistics miss |
| **Blind spots** | Formal academic human prose; non-native writers with polished register |

### Signal 2: Stylometric heuristics (pure Python)

| | |
|---|---|
| **Measures** | Sentence-length variance, type-token ratio, punctuation density, AI transition-phrase frequency |
| **Output** | `stylometric_score` float 0.0–1.0 |
| **Why chosen** | Independent structural evidence — AI text is often more uniform |
| **Blind spots** | Short texts (<20 words); minimalist poetry; deliberate repetition |

**Why two signals:** One is semantic (LLM), one is structural (stats). They can disagree — and that disagreement is informative, especially for false-positive protection on formal human writing.

---

## Confidence scoring

**Combined score:** `0.55 × llm_score + 0.45 × stylometric_score`, with dampening toward 0.5 only when signals point **opposite ways** (e.g., LLM ≥ 0.65 and stylometric ≤ 0.35 — the classic false-positive pattern for formal human text).

**Thresholds:**

| Range / rule | Attribution | Label |
|--------------|-------------|-------|
| confidence ≥ 0.71 **and** llm ≥ 0.60 **and** stylometric ≥ 0.42 | `likely_ai` | High-confidence AI |
| confidence ≤ 0.32 **or** (≤ 0.40 with both signals ≤ 0.35) | `likely_human` | High-confidence human |
| Otherwise | `uncertain` | Uncertain |

**False-positive asymmetry:** High-confidence AI requires **both** signals elevated — LLM alone cannot force a “likely AI” label. Formal human writing that triggers the LLM often lands in **uncertain**, not likely AI.

### Validation (four test inputs)

| Input | confidence | llm | stylometric | attribution |
|-------|------------|-----|-------------|-------------|
| Clearly AI (essay template) | **0.719** | 0.95 | 0.44 | `likely_ai` |
| Casual human (ramen review) | **0.208** | 0.20 | 0.22 | `likely_human` |
| Formal human (economics prose) | **0.602** | 0.90 | 0.28 | `uncertain` |
| Lightly edited AI | **0.345** | 0.40 | 0.28 | `uncertain` |

**Example 1 — high confidence AI:** Essay-style AI paragraph → confidence **0.719**, label: high-confidence AI.

**Example 2 — lower confidence / uncertain:** Formal human economics paragraph → confidence **0.602**, label: uncertain (LLM high, stylometrics low — dampened, not labeled AI).

---

## Transparency label

Exact text returned in the API `label` field:

### High-confidence AI (`likely_ai`)

> Transparency: This content is likely AI-generated (high confidence). Our analysis detected patterns commonly associated with AI writing. If you believe this is incorrect, you may submit an appeal for human review.

### High-confidence human (`likely_human`)

> Transparency: This content appears to be human-written (high confidence). Our analysis found natural variation and personal voice typical of human authorship.

### Uncertain (`uncertain`)

> Transparency: We're not confident about the origin of this content. Our checks did not agree strongly in either direction — this does not mean your work is AI-generated. You may submit an appeal if you'd like a human reviewer to take another look.

| Variant | When shown |
|---------|------------|
| High-confidence AI | confidence ≥ 0.71 with both signals supporting AI |
| High-confidence human | confidence ≤ 0.32, or low scores on both signals |
| Uncertain | Gray band or conflicting signals (e.g., formal human prose) |

---

## Appeals workflow

```bash
curl -s -X POST http://localhost:5001/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "<from /submit>", "creator_reasoning": "I wrote this myself..."}'
```

- Updates content **status → `under_review`**
- Logs appeal with original attribution, confidence, and both signal scores
- Returns confirmation; no automated re-classification

---

## Rate limiting

**Limit:** `10 per minute; 100 per day` per IP on `POST /submit` (Flask-Limiter, `memory://`).

**Reasoning:**
- **10/minute:** A creator might submit several drafts while editing, but sustained >10/min suggests scripting or abuse.
- **100/day:** Allows heavy legitimate use (workshop, revision loops) while capping automated flooding.

**Evidence (12 rapid requests after prior traffic in the same window):**

```
200
200
200
200
200
429
429
429
429
429
429
429
```

HTTP **429** confirms the limiter blocks excess submissions.

---

## Audit log

Every classification and appeal appends to `logs/audit.jsonl`. Inspect via **GET `/log`**.

**Sample entries (abbreviated):**

```json
{
  "event": "classification",
  "content_id": "288fa45d-86c6-4bbc-907a-f0c863841d3c",
  "creator_id": "demo-ai",
  "attribution": "likely_ai",
  "confidence": 0.7194,
  "llm_score": 0.95,
  "stylometric_score": 0.4375,
  "status": "classified",
  "timestamp": "2026-06-30T01:13:xx+00:00"
}
```

```json
{
  "event": "classification",
  "content_id": "6951c251-3126-45f6-9016-90b5c5b991e5",
  "creator_id": "demo-formal",
  "attribution": "uncertain",
  "confidence": 0.6019,
  "llm_score": 0.9,
  "stylometric_score": 0.2775,
  "status": "classified"
}
```

```json
{
  "event": "appeal",
  "content_id": "ef8e8782-397d-454d-8bc6-3ae34c7eeb8d",
  "creator_id": "appeal-test",
  "appeal_reasoning": "I wrote this myself from personal experience...",
  "original_attribution": "uncertain",
  "original_confidence": 0.6019,
  "status": "under_review"
}
```

---

## Known limitations

**Formal academic human prose** (e.g., economics/policy writing) often scores high on the LLM signal because it resembles “essay voice,” while stylometrics stay moderate. Our system **downgrades to uncertain** rather than labeling it likely AI — but a creator may still find that unfair without reading the label carefully. Root cause: LLM signal conflates register with origin; stylometrics cannot distinguish disciplined human formality from AI polish.

**Short submissions** (<20 words) return neutral stylometric scores — confidence relies almost entirely on the LLM.

---

## Spec reflection

**How the spec helped:** Writing thresholds and label text in `planning.md` before coding forced explicit decisions about what 0.5 means and how to handle signal disagreement. Without that, it would have been tempting to average scores naively and over-label formal humans as AI.

**Where implementation diverged:** Initial spec used blanket disagreement dampening whenever signals differed by >0.25. Testing showed that penalized clearly AI text when stylometrics were moderate. Implementation was revised to dampen only when signals point **opposite directions** across the 0.5 midpoint — preserving false-positive protection for formal human text while allowing high-confidence AI when both signals lean AI.

---

## AI usage

1. **Architecture + Flask skeleton:** Directed Cursor to generate the multi-file layout (`app.py`, `signals/`, `scoring.py`) from `planning.md` § Architecture. **Revised:** disagreement dampening logic and human threshold tuning after Milestone 4 test inputs did not match intuition.

2. **Stylometric heuristics:** AI suggested type-token ratio and sentence variance only. **Added:** transition-phrase detector (`"furthermore"`, `"it is important to note"`, etc.) after the canonical AI sample scored too low on structure-only metrics.

---

## Project structure

| Path | Purpose |
|------|---------|
| `app.py` | Flask routes: `/submit`, `/appeal`, `/log` |
| `signals/llm_signal.py` | Signal 1 (Groq) |
| `signals/stylometric_signal.py` | Signal 2 (heuristics) |
| `scoring.py` | Combine signals + attribution |
| `labels.py` | Transparency label strings |
| `storage.py` | In-memory content store |
| `auditor.py` | JSONL audit log |
| `config.py` | Thresholds, rate limits, API config |
| `planning.md` | Design spec (written before implementation) |
| `logs/audit.jsonl` | Append-only audit trail |

---

## API reference

| Endpoint | Method | Body | Response |
|----------|--------|------|----------|
| `/submit` | POST | `{ "text", "creator_id" }` | `{ content_id, attribution, confidence, label, llm_score, stylometric_score, status }` |
| `/appeal` | POST | `{ "content_id", "creator_reasoning" }` | `{ content_id, status, message }` |
| `/log` | GET | — | `{ "entries": [...] }` |

---

