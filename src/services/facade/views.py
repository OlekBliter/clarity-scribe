"""Pure functions that transform raw database dicts into UI-ready screen models."""
from datetime import date
import math
from typing import Any

from src.schemas.contracts import SOAP_METRICS
from .registry import mmss, age, fmt_date

_DOCTOR_FIELDS = (
    "scales.phq9",
    "scales.gad7",
    "scales.other",
    "hypotheses.notes",
    "hypotheses.risk",
    "agreements.format",
    "agreements.frequency",
    "agreements.cost",
    "agreements.initial_goals",
)


def _biomarker_value(biomarkers: dict[str, Any], metric: str) -> Any:
    for section in (biomarkers, biomarkers.get("raw_dsp_features"), biomarkers.get("inferred_indices")):
        if isinstance(section, dict) and metric in section:
            value = section[metric]
            return value if isinstance(value, (float, int)) and math.isfinite(value) else None
    return None


def build_sources(segment_ids: list[int], segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Maps raw segment IDs to quote dictionaries for the UI."""
    seg_map = {s["segment_id"]: s for s in segments}
    result = []
    for sid in segment_ids:
        if sid in seg_map:
            seg = seg_map[sid]
            result.append({
                "segment_id": sid,
                "time": mmss(seg["start_time"]),
                "quote": seg["text_raw"]
            })
    return result


def build_soap_view(
    soap: dict[str, Any], session: dict[str, Any], patient: dict[str, Any],
    first_session: dict[str, Any] | None, segments: list[dict[str, Any]],
    card_approved: bool = True,
) -> dict[str, Any]:
    """Builds the dictionary for the SOAP note screen.

    ``card_approved`` tells whether the patient's medical card is approved; session #1
    is approved only together with it, so it drives ``awaits_card``.
    """
    soap_data = soap["final"]
    biomarkers = session.get("biomarkers") or {}
    first_biomarkers = (first_session.get("biomarkers") or {}) if first_session else {}

    chips = []
    for metric in soap_data.get("objective", {}).get("biomarker_refs", []):
        if metric not in SOAP_METRICS:
            continue
        val = _biomarker_value(biomarkers, metric)
        baseline = (
            _biomarker_value(first_biomarkers, metric)
            if session["session_number"] > 1
            else None
        )
        arrow = None
        if val is not None and baseline is not None and not math.isclose(val, baseline):
            arrow = "up" if val > baseline else "down"
        
        chips.append({
            "metric": metric,
            "value": val,
            "baseline": baseline,
            "arrow": arrow
        })

    approved = soap["status"] == "approved"
    session_date = session["session_date"]
    dt = date.fromisoformat(session_date[:10])

    return {
        "session_id": session["session_id"],
        "patient_id": session["patient_id"],
        "patient_name": patient["preferred_name"] or "Без імені",
        "number": session["session_number"],
        "date": fmt_date(dt),
        "status": soap["status"],
        "badge": "approved" if approved else "review",
        "editable": soap["status"] == "draft",
        "awaits_card": session["session_number"] == 1 and not card_approved,
        "subjective": {
            "text": soap_data.get("subjective", {}).get("text", ""),
            "sources": build_sources(soap_data.get("subjective", {}).get("source_segments", []), segments)
        },
        "objective": {
            "text": soap_data.get("objective", {}).get("text", ""),
            "chips": chips
        },
        "assessment": dict(soap_data.get("assessment", {})),
        "plan": [{"text": item["text"], "origin": item["origin"]}
            for item in soap_data.get("plan", [])],
    }


def build_card_view(
    card: dict[str, Any], patient: dict[str, Any], segments: list[dict[str, Any]], session_date: str,
    first_soap_approved: bool = True,
) -> dict[str, Any]:
    """Builds the dictionary for the Medical Card screen.

    ``first_soap_approved`` tells whether the SOAP note of session #1 is approved;
    session #1 is approved only together with the card, so it drives ``awaits_soap``.
    """
    draft_fields = {f["field_id"]: f for f in card["draft"]["fields"]}
    data_fields = {f["field_id"]: f for f in card["data"]["fields"]}
    for field_id in _DOCTOR_FIELDS:
        data_fields.setdefault(
            field_id,
            {
                "field_id": field_id,
                "status": "doctor_input",
                "value": None,
                "edited_by_doctor": False,
            },
        )

    fields = []
    for field_id, d_field in data_fields.items():
        dr_field = draft_fields.get(field_id, {})
        
        # Determine the state (normal, from_conversation, attention, contradictory)
        if dr_field.get("attention"):
            state = "attention"
        elif d_field.get("status", dr_field.get("status")) == "contradictory":
            state = "contradictory"
        elif d_field.get("status", dr_field.get("status")) == "filled" and not d_field.get("edited_by_doctor"):
            state = "from_conversation"
        else:
            state = "normal"

        fields.append({
            "field_id": field_id,
            "state": state,
            "value": d_field.get("value"),
            "contradiction_text": dr_field.get("contradiction_text")
            if d_field.get("status", dr_field.get("status")) == "contradictory" else None,
            "sources": build_sources(
                d_field.get("evidence", dr_field.get("evidence", [])), segments
            ),
            "edited_by_doctor": d_field.get("edited_by_doctor", False)
        })

    dt = date.fromisoformat(session_date[:10])
    emergency_consent = patient.get("emergency_consent")

    return {
        "patient_id": patient["patient_id"],
        "patient_name": patient["preferred_name"] or "Без імені",
        "date": fmt_date(dt),
        "status": card["status"],
        "badge": "approved" if card["status"] == "approved" else "review",
        "editable": card["status"] != "approved",
        "awaits_soap": not first_soap_approved,
        "contacts": {
            "preferred_name": patient.get("preferred_name"),
            "birth_date": patient.get("birth_date"),
            "age": age(patient.get("birth_date")),
            "phone": patient.get("phone"),
            "email": patient.get("email"),
            "preferred_channel": patient.get("preferred_channel"),
            "emergency_name": patient.get("emergency_name"),
            "emergency_relation": patient.get("emergency_relation"),
            "emergency_phone": patient.get("emergency_phone"),
            "emergency_consent": bool(emergency_consent) if emergency_consent is not None else None,
        },
        "fields": fields
    }