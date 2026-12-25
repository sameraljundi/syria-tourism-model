"""Schema, PII-redaction gate, and scorer for the real Syrian Receipt OCR benchmark."""

from __future__ import annotations

from typing import Dict, List, Literal, Optional, Sequence

from pydantic import BaseModel, Field, model_validator

ALLOWED_RECEIPT_TAGS: tuple[str, ...] = (
    "shadows",
    "oblique_angle",
    "crumpled",
    "thermal_fade",
    "handwritten_total",
    "mixed_digits",
    "eastern_digits",
    "western_digits",
    "multi_column",
    "service_fee_trap",
    "dual_currency",
)


class ReceiptLineItem(BaseModel):
    name_ar: str = Field(..., min_length=1)
    qty: float = Field(default=1.0, gt=0)
    unit_price: float = Field(..., ge=0)


class ReceiptGroundTruth(BaseModel):
    """Canonical ground-truth annotation for a real photographed Syrian restaurant bill."""

    receipt_id: str = Field(..., pattern=r"^rcpt_[a-z0-9_]+$")
    restaurant_group_id: str = Field(..., pattern=r"^grp_[a-z0-9_]+$")
    tags: List[str] = Field(default_factory=list)
    currency: Literal["SYP", "USD"] = "SYP"
    items: List[ReceiptLineItem] = Field(..., min_length=1)
    subtotal: float = Field(..., ge=0)
    service_or_tax: float = Field(default=0.0, ge=0)
    discount: float = Field(default=0.0, ge=0)
    total: float = Field(..., ge=0)
    redacted: bool = Field(..., description="Must be True before committing any bill image/metadata")

    @model_validator(mode="after")
    def _enforce_redaction_and_math(self) -> "ReceiptGroundTruth":
        if not self.redacted:
            raise ValueError("Receipt PII must be redacted (`redacted: true`) before commit")
        for tag in self.tags:
            if tag not in ALLOWED_RECEIPT_TAGS:
                raise ValueError(f"Unknown receipt tag '{tag}'; allowed: {ALLOWED_RECEIPT_TAGS}")
        return self


def check_entity_split_isolation(
    train_ids: Sequence[str],
    val_ids: Sequence[str],
    test_ids: Sequence[str],
) -> List[str]:
    """Ensure zero entity leakage across train/val/test splits."""
    s_train, s_val, s_test = set(train_ids), set(val_ids), set(test_ids)
    errors: List[str] = []
    for label, overlap in (
        ("train∩val", s_train & s_val),
        ("train∩test", s_train & s_test),
        ("val∩test", s_val & s_test),
    ):
        if overlap:
            errors.append(f"Entity split leakage detected in {label}: {sorted(overlap)[:5]}")
    return errors


def score_receipt_predictions(
    gold_items: Sequence[ReceiptGroundTruth],
    predictions: Sequence[Dict[str, object]],
) -> Dict[str, float]:
    """Compute exact total match % (zero tolerance on dropped SYP zeros) and Line-Item F1."""
    pred_by_id = {str(p["receipt_id"]): p for p in predictions}
    if not gold_items:
        return {"count": 0.0, "exact_total_match_rate": 0.0, "line_item_f1": 0.0}

    exact_totals = 0
    f1_sum = 0.0
    for gold in gold_items:
        pred = pred_by_id.get(gold.receipt_id)
        if not pred:
            continue
        if float(pred.get("total", -1.0)) == float(gold.total):
            exact_totals += 1
        gold_names = {it.name_ar.strip() for it in gold.items}
        pred_names = {str(it.get("name_ar", "")).strip() for it in pred.get("items", [])}  # type: ignore[union-attr]
        if gold_names and pred_names:
            tp = len(gold_names & pred_names)
            prec = tp / len(pred_names)
            rec = tp / len(gold_names)
            f1_sum += (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    n = len(gold_items)
    return {
        "count": float(n),
        "exact_total_match_rate": round(exact_totals / n, 4),
        "line_item_f1": round(f1_sum / n, 4),
    }
