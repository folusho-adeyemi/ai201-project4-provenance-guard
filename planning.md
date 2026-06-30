# Provenance Guard — Planning Spec

**AI201 Project 4 — AI Content Attribution & Production Safety**

---

## Problem Statement

Provenance Guard is a writing-platform attribution service. When a creator submits text, the system estimates whether it is human-written or AI-generated, communicates that estimate honestly (including uncertainty), logs every decision, rate-limits abuse, and lets creators appeal contested classifications.

**False-positive asymmetry:** Labeling human work as AI-generated is more harmful than missing AI content. Our thresholds and labels bias toward **uncertain** when signals disagree or scores sit in a gray band — we only show high-confidence AI labels when both signals strongly agree.

---

## Architecture

### Narrative

**Submission flow:** A creator POSTs text and `creator_id` to `/submit`. The API validates input, runs **Signal 1 (LLM)** and **Signal 2 (stylometric heuristics)** independently, combines them into a single **confidence score** (0–1, higher = more likely AI), maps the score to an **attribution** (`likely_ai`, `likely_human`, `uncertain`) and a **transparency label** (plain-language string), stores the record in memory, appends a structured line to `logs/audit.jsonl`, and returns JSON with `content_id`, scores, attribution, confidence, and label.

**Appeal flow:** The creator POSTs `content_id` and `creator_reasoning` to `/appeal`. The system verifies the content exists, updates its status to `under_review`, appends an appeal record to the audit log (linking to the original classification), and returns confirmation. No automated re-classification — a human reviewer would use the log queue.

### Diagram

```
SUBMISSION FLOW
===============

  POST /submit { text, creator_id }
           │
           ▼
    ┌──────────────┐
    │   Validate   │  raw text, creator_id
    └──────┬───────┘
           │
     ┌─────┴─────┐
     ▼           ▼
┌─────────┐ ┌──────────────┐
│Signal 1 │ │  Signal 2    │
│LLM judge│ │ Stylometrics │  → llm_score (0–1)
│  (Groq) │ │  (pure Py)   │  → stylometric_score (0–1)
└────┬────┘ └──────┬───────┘
     │             │
     └──────┬──────┘
            ▼
    ┌───────────────┐
    │   Scoring     │  weighted combine + disagreement penalty
    └───────┬───────┘  → confidence (0–1), attribution
            ▼
    ┌───────────────┐
    │ Label builder │  → transparency_label (plain text)
    └───────┬───────┘
            ▼
    ┌───────────────┐
    │ Storage +     │  content record + audit.jsonl entry
    │ Audit log     │
    └───────┬───────┘
            ▼
    JSON response { content_id, attribution, confidence, label, ... }


APPEAL FLOW
===========

  POST /appeal { content_id, creator_reasoning }
           │
           ▼
    ┌──────────────┐
    │ Lookup content│
    └──────┬───────┘
           ▼
    ┌──────────────┐
    │ status →     │  "under_review"
    │ under_review │
    └──────┬───────┘
           ▼
    ┌──────────────┐
    │ Audit log    │  appeal entry + original decision ref
    └──────┬───────┘
           ▼
    JSON confirmation
```

### API Surface

| Endpoint | Method | Input | Output |
|----------|--------|-------|--------|
| `/submit` | POST | `{ "text": str, "creator_id": str }` | `{ content_id, attribution, confidence, label, llm_score, stylometric_score, status }` |
| `/appeal` | POST | `{ "content_id": str, "creator_reasoning": str }` | `{ content_id, status, message }` |
| `/log` | GET | — | `{ "entries": [...] }` (most recent audit entries) |

---

## 1. Detection Signals

### Signal 1: LLM-as-judge (Groq)

| | |
|---|---|
| **Measures** | Semantic and stylistic coherence holistically — phrasing smoothness, generic transitions, “essay voice,” lack of idiosyncrasy |
| **Output** | `llm_score` float 0.0–1.0 (probability text is AI-generated) |
| **Why it differs** | LLM text tends toward uniform polish, hedging phrases (“it is important to note”), and topic-generic structure |
| **Blind spots** | Formal human academics; non-native speakers coached to write “properly”; lightly edited AI that a human touched up |

**Prompt contract:** Model returns two lines:
```
Score: 0.XX
Reason: one sentence
```

### Signal 2: Stylometric heuristics (pure Python)

| | |
|---|---|
| **Measures** | Structural variation: sentence-length variance, type-token ratio (vocabulary diversity), punctuation density |
| **Output** | `stylometric_score` float 0.0–1.0 (higher = more AI-like uniformity) |
| **Why it differs** | Human writing varies sentence length and word choice; AI output is often more uniform |
| **Blind spots** | Deliberately minimalist poetry; repetitive human rants; texts under ~40 words (insufficient sample) |

**Sub-metrics (normalized 0–1, averaged):**
- **Uniformity:** low sentence-length variance → higher AI score
- **Lexical diversity:** low type-token ratio → higher AI score  
- **Punctuation regularity:** mid-range predictable punctuation → slight AI bump

### Combination

```
base = 0.55 * llm_score + 0.45 * stylometric_score
if signals point opposite ways (LLM high + stylometric low, or reverse) with gap > 0.25:
    confidence = base * 0.85 + 0.5 * 0.15   # pull toward uncertainty (false-positive protection)
else:
    confidence = base
confidence = clamp(confidence, 0.0, 1.0)
```

LLM weighted slightly higher because semantic judgment matters for attribution, but stylometrics anchor structural evidence. Disagreement pulls score toward center — reflects false-positive asymmetry.

---

## 2. Uncertainty Representation

**What 0.5 means:** “We genuinely don’t know — signals conflict or text is ambiguous.” Not “50% AI / 50% human” in a literal probabilistic sense, but **maximum epistemic humility**.

| Confidence range | Attribution | Label variant |
|------------------|-------------|---------------|
| ≥ 0.71 **and** llm ≥ 0.60 **and** stylometric ≥ 0.42 | `likely_ai` | High-confidence AI |
| ≤ 0.32 **or** (≤ 0.40 **and** both signals ≤ 0.35) | `likely_human` | High-confidence human |
| Everything else | `uncertain` | Uncertain |

**High-confidence AI requires both signals** — prevents LLM-only false positives on formal human prose.

**Calibration test plan:** Run four canonical inputs (clearly AI, clearly casual human, formal human, lightly edited AI). Expect: AI > 0.72, casual human < 0.38, borderline cases in 0.40–0.65 band.

---

## 3. Transparency Label Design

Exact strings returned by `/submit` (also in README):

**High-confidence AI** (`likely_ai`):
> Transparency: This content is likely AI-generated (high confidence). Our analysis detected patterns commonly associated with AI writing. If you believe this is incorrect, you may submit an appeal for human review.

**High-confidence human** (`likely_human`):
> Transparency: This content appears to be human-written (high confidence). Our analysis found natural variation and personal voice typical of human authorship.

**Uncertain** (`uncertain`):
> Transparency: We're not confident about the origin of this content. Our checks did not agree strongly in either direction — this does not mean your work is AI-generated. You may submit an appeal if you'd like a human reviewer to take another look.

---

## 4. Appeals Workflow

| Question | Answer |
|----------|--------|
| **Who can appeal?** | Any creator with a valid `content_id` from a prior `/submit` response |
| **What they provide** | `creator_reasoning` — free text explaining why the classification is wrong |
| **System actions** | (1) Update content `status` → `under_review`; (2) append audit entry with `event: "appeal"`, original scores, appeal text; (3) return confirmation |
| **Reviewer view** | Audit log entry shows: original attribution, confidence, both signal scores, appeal reasoning, timestamp, creator_id |

No automated re-classification. Status stays `under_review` until a hypothetical human resolves it.

---

## 5. Anticipated Edge Cases

1. **Minimalist poetry with repetition** — short lines, repeated words → low type-token ratio → stylometric false AI signal. Mitigation: disagreement penalty + uncertain label; appeal path.

2. **Formal academic human prose** — LLM may score high on “essay voice” → likely lands in **uncertain** unless stylometrics also high; high-confidence AI blocked unless both signals agree.

3. **Very short submissions (< 40 words)** — stylometrics unreliable → weight effectively LLM-heavy; document as limitation.

4. **Non-native English, formal register** — resembles AI polish → system should prefer uncertain over likely_ai (threshold asymmetry).

---

## Rate Limiting (planned)

`POST /submit`: **10 per minute; 100 per day** per IP (`Flask-Limiter`, `memory://`).

**Reasoning:** A writer might submit a few drafts while editing (5–10/hour burst) but not 10/minute sustained. Daily cap prevents scripted flooding while allowing legitimate heavy users. Appeals endpoint not rate-limited as tightly (creators appeal rarely).

---

## AI Tool Plan

### M3 — Submission endpoint + Signal 1

- **Spec sections:** Detection signals (Signal 1), Architecture diagram, API surface
- **Ask AI to generate:** Flask skeleton, `llm_signal.py`, basic audit log, GET `/log`
- **Verify:** curl `/submit` returns `content_id`; log entry has `llm_score`; function tested standalone on AI vs human sample

### M4 — Signal 2 + confidence scoring

- **Spec sections:** Detection signals (Signal 2), Uncertainty representation, Architecture diagram
- **Ask AI to generate:** `stylometric_signal.py`, `scoring.py`, update audit log fields
- **Verify:** Four test inputs produce spread of scores; print both signals separately on borderline cases

### M5 — Production layer

- **Spec sections:** Transparency labels, Appeals workflow, Rate limiting, Architecture diagram
- **Ask AI to generate:** `labels.py`, POST `/appeal`, Flask-Limiter on `/submit`
- **Verify:** All three label variants reachable; appeal updates status + log; 429 after 11 rapid submits

---

## Status

- [x] Milestone 1 — Architecture narrative + diagram + API contract
- [x] Milestone 2 — This planning spec (five questions + AI tool plan)
- [x] Milestone 3 — Flask + Signal 1 + audit log + GET /log
- [x] Milestone 4 — Signal 2 + confidence scoring (four test inputs validated)
- [x] Milestone 5 — Labels, appeals, rate limiting, complete audit log
- [x] Milestone 6 — README + portfolio walkthrough (video: user)


##Video
https://www.loom.com/share/9c716aff3c2b465da28122475bde919d
