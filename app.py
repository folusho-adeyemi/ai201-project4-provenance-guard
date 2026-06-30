import os
import uuid

from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from auditor import append_audit_entry, get_audit_log
from config import SUBMIT_RATE_LIMIT
from labels import build_transparency_label
from scoring import classify_attribution, combine_signals
from signals.llm_signal import score_llm
from signals.stylometric_signal import score_stylometric
from storage import ContentRecord, content_to_dict, get_content, save_content, update_appeal

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


def _analyze_text(text: str) -> dict:
    llm_score, llm_reason = score_llm(text)
    stylometric_score, stylometric_detail = score_stylometric(text)
    confidence = combine_signals(llm_score, stylometric_score)
    attribution = classify_attribution(confidence, llm_score, stylometric_score)
    label = build_transparency_label(attribution)
    return {
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": round(llm_score, 4),
        "stylometric_score": round(stylometric_score, 4),
        "stylometric_detail": stylometric_detail,
        "llm_reason": llm_reason,
        "label": label,
    }


@app.route("/submit", methods=["POST"])
@limiter.limit(SUBMIT_RATE_LIMIT)
def submit():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    creator_id = (data.get("creator_id") or "").strip()

    if not text:
        return jsonify({"error": "text is required"}), 400
    if not creator_id:
        return jsonify({"error": "creator_id is required"}), 400
    if len(text) < 10:
        return jsonify({"error": "text must be at least 10 characters"}), 400

    content_id = str(uuid.uuid4())
    analysis = _analyze_text(text)

    record = ContentRecord(
        content_id=content_id,
        creator_id=creator_id,
        text=text,
        attribution=analysis["attribution"],
        confidence=analysis["confidence"],
        llm_score=analysis["llm_score"],
        stylometric_score=analysis["stylometric_score"],
        stylometric_detail=analysis["stylometric_detail"],
        llm_reason=analysis["llm_reason"],
        label=analysis["label"],
    )
    save_content(record)

    append_audit_entry(
        {
            "event": "classification",
            "content_id": content_id,
            "creator_id": creator_id,
            "attribution": analysis["attribution"],
            "confidence": analysis["confidence"],
            "llm_score": analysis["llm_score"],
            "stylometric_score": analysis["stylometric_score"],
            "text_preview": text[:200],
            "status": "classified",
        }
    )

    return jsonify(
        {
            "content_id": content_id,
            "attribution": analysis["attribution"],
            "confidence": analysis["confidence"],
            "llm_score": analysis["llm_score"],
            "stylometric_score": analysis["stylometric_score"],
            "label": analysis["label"],
            "status": "classified",
        }
    )


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = (data.get("content_id") or "").strip()
    creator_reasoning = (data.get("creator_reasoning") or "").strip()

    if not content_id:
        return jsonify({"error": "content_id is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning is required"}), 400

    record = get_content(content_id)
    if not record:
        return jsonify({"error": "content_id not found"}), 404

    updated = update_appeal(content_id, creator_reasoning)

    append_audit_entry(
        {
            "event": "appeal",
            "content_id": content_id,
            "creator_id": updated.creator_id,
            "appeal_reasoning": creator_reasoning,
            "original_attribution": updated.attribution,
            "original_confidence": updated.confidence,
            "llm_score": updated.llm_score,
            "stylometric_score": updated.stylometric_score,
            "status": "under_review",
        }
    )

    return jsonify(
        {
            "content_id": content_id,
            "status": "under_review",
            "message": "Appeal received. Your content is under review by a human moderator.",
        }
    )


@app.route("/log", methods=["GET"])
def log():
    return jsonify({"entries": get_audit_log()})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    app.run(debug=True, port=port)
