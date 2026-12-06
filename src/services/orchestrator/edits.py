"""Apply doctor edits (path -> new_value) to SOAP notes and medical cards."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Iterable

from pydantic import ValidationError

from src.schemas.contracts import (
    BOOL_FIELDS,
    MODEL_FIELDS,
    CardField,
    Edit,
    MedicalCardData,
    S4Out,
)
from src.services.orchestrator.errors import DoctorInputError

SAVE_FAILED = "Не вдалося зберегти правки."

SOAP_TEXT_PATHS = {"subjective.text", "objective.text", "assessment.text"}
PLAN_TEXT_PATTERN = re.compile(r"plan\[(\d+)\]\.text")
PLAN_REMOVE_PATTERN = re.compile(r"plan\[(\d+)\]\.remove")
PLAN_ADD_PATH = "plan[new]"
PLAN_ADDED_ORIGIN = "doctor_added"

# Fields entered by the doctor (Appendix A of the documentation).
DOCTOR_FIELDS = frozenset({
    "scales.phq9", "scales.gad7", "scales.other",
    "hypotheses.notes", "hypotheses.risk",
    "agreements.format", "agreements.frequency",
    "agreements.cost", "agreements.initial_goals",
})
CARD_FIELDS = frozenset(MODEL_FIELDS) | DOCTOR_FIELDS
RISK_VALUES = frozenset({"low", "moderate", "high"})


def apply_soap_edits(final: S4Out | dict[str, Any], edits: Iterable[Edit]) -> S4Out:
    """Return a new S4Out with edits applied. The input is not modified.

    Supported paths: ``subjective.text``, ``subjective.source_segments``,
    ``objective.text``, ``assessment.text`` and ``plan[i].text``, plus the doctor's own plan items:
    ``plan[new]`` (new_value = text) appends an item with origin ``doctor_added``, and
    ``plan[i].remove`` deletes item ``i`` (only an item the doctor added; the rest of the plan
    comes from the session and stays).
    """
    data = final.model_dump(mode="python") if isinstance(final, S4Out) else deepcopy(final)

    for edit in edits:
        path, value = edit.path, edit.new_value

        if path == "subjective.source_segments":
            subjective = data.get("subjective")
            source_segments = (
                subjective.get("source_segments")
                if isinstance(subjective, dict)
                else None
            )
            if (
                not isinstance(value, list)
                or not isinstance(source_segments, list)
                or any(
                    type(segment_id) is not int or segment_id not in source_segments
                    for segment_id in value
                )
                or len(set(value)) != len(value)
            ):
                raise DoctorInputError(SAVE_FAILED)
            subjective["source_segments"] = value
            continue

        removed = PLAN_REMOVE_PATTERN.fullmatch(path)
        if removed:
            index = int(removed.group(1))
            plan = data.get("plan")
            if (
                not isinstance(plan, list)
                or index >= len(plan)
                or not isinstance(plan[index], dict)
                or plan[index].get("origin") != PLAN_ADDED_ORIGIN
            ):
                raise DoctorInputError(SAVE_FAILED)
            del plan[index]
            continue

        if not isinstance(value, str) or not value.strip():
            raise DoctorInputError(SAVE_FAILED)

        if path == PLAN_ADD_PATH:
            plan = data.get("plan")
            if not isinstance(plan, list):
                raise DoctorInputError(SAVE_FAILED)
            plan.append({"text": value.strip(), "origin": PLAN_ADDED_ORIGIN})
            continue

        if path in SOAP_TEXT_PATHS:
            section, field = path.split(".")
            target = data.get(section)
            if not isinstance(target, dict) or field not in target:
                raise DoctorInputError(SAVE_FAILED)
            target[field] = value
            continue

        matched = PLAN_TEXT_PATTERN.fullmatch(path)
        if matched:
            index = int(matched.group(1))
            plan = data.get("plan")
            if (
                not isinstance(plan, list)
                or index >= len(plan)
                or not isinstance(plan[index], dict)
                or "text" not in plan[index]
            ):
                raise DoctorInputError(SAVE_FAILED)
            plan[index]["text"] = value
            continue

        raise DoctorInputError(SAVE_FAILED)

    try:
        return S4Out.model_validate(data)
    except ValidationError as exc:
        raise DoctorInputError(SAVE_FAILED) from exc


def apply_card_edits(data: dict[str, Any] | MedicalCardData, edits: Iterable[Edit]) -> MedicalCardData:
    """Return a new MedicalCardData with edits applied. The input is not modified.

    The path is a ``field_id``. Contact and emergency fields live in the
    ``patients`` table and cannot be edited here.
    """
    try:
        card = MedicalCardData.model_validate(
            deepcopy(data) if isinstance(data, dict) else data.model_dump()
        )
    except ValidationError as exc:
        raise DoctorInputError(SAVE_FAILED) from exc

    fields = {field.field_id: field for field in card.fields}

    for edit in edits:
        path, value = edit.path, edit.new_value

        if path not in CARD_FIELDS:
            raise DoctorInputError(SAVE_FAILED)

        if path in BOOL_FIELDS:
            if type(value) is not bool:
                raise DoctorInputError(SAVE_FAILED)
        elif value is not None and not isinstance(value, str):
            raise DoctorInputError(SAVE_FAILED)
        elif path == "hypotheses.risk" and value not in RISK_VALUES:
            raise DoctorInputError(SAVE_FAILED)

        if path not in BOOL_FIELDS and path != "hypotheses.risk" and (value is None or not value.strip()):
            value = "-"

        field = fields.get(path)
        if field is not None:
            field.value = value
            field.edited_by_doctor = True
            # A doctor-provided value resolves "not discussed" / "contradictory".
            if field.status in ("not_discussed", "contradictory") and value not in (None, ""):
                field.status = "filled"
        else:
            field = CardField(
                field_id=path,
                status="doctor_input",
                value=value,
                edited_by_doctor=True,
            )
            card.fields.append(field)
            fields[path] = field

    try:
        return MedicalCardData.model_validate(card.model_dump())
    except ValidationError as exc:
        raise DoctorInputError(SAVE_FAILED) from exc


def apply_card_evidence(
    data: dict[str, Any] | MedicalCardData,
    evidence: dict[str, Any],
) -> MedicalCardData:
    """Return card data with selected source references removed or retained."""
    try:
        card = MedicalCardData.model_validate(
            deepcopy(data) if isinstance(data, dict) else data.model_dump()
        )
    except ValidationError as exc:
        raise DoctorInputError(SAVE_FAILED) from exc

    fields = {field.field_id: field for field in card.fields}
    updates = []
    for field_id, segment_ids in evidence.items():
        field = fields.get(field_id)
        if (
            field is None
            or not isinstance(segment_ids, list)
            or any(
                type(segment_id) is not int or segment_id not in field.evidence
                for segment_id in segment_ids
            )
            or len(set(segment_ids)) != len(segment_ids)
        ):
            raise DoctorInputError(SAVE_FAILED)
        updates.append((field, segment_ids))

    for field, segment_ids in updates:
        field.evidence = list(segment_ids)
        field.edited_by_doctor = True

    return card
