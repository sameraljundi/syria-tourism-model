"""Pure-Python Arabic-normalized WER, CER, and Syrian toponym accuracy evaluator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

_DIACRITICS_RE = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u0640]")
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_for_wer(text: str) -> str:
    """Normalize Arabic/Syrian transcript for fair WER/CER scoring."""
    t = _DIACRITICS_RE.sub("", text)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ى", "ي").replace("ة", "ه")
    t = _PUNCT_RE.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t


def _levenshtein(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    if not seq_a:
        return len(seq_b)
    if not seq_b:
        return len(seq_a)
    prev = list(range(len(seq_b) + 1))
    for i, tok_a in enumerate(seq_a, start=1):
        curr = [i] + [0] * len(seq_b)
        for j, tok_b in enumerate(seq_b, start=1):
            cost = 0 if tok_a == tok_b else 1
            curr[j] = min(
                prev[j] + 1,      # deletion
                curr[j - 1] + 1,  # insertion
                prev[j - 1] + cost,  # substitution
            )
        prev = curr
    return prev[-1]


@dataclass
class EvaluationSummary:
    sample_count: int
    wer: float
    cer: float
    toponym_accuracy: float
    total_ref_words: int
    total_ref_chars: int
    total_toponyms: int
    matched_toponyms: int
    missed_toponyms: List[str] = field(default_factory=list)


def evaluate_asr_predictions(
    references: Sequence[str],
    hypotheses: Sequence[str],
    target_toponyms: Optional[Sequence[Sequence[str]]] = None,
) -> EvaluationSummary:
    """Compute corpus-level WER, CER, and Syrian toponym recall across ASR outputs."""
    if len(references) != len(hypotheses):
        raise ValueError("references and hypotheses must have identical length")

    total_word_err = 0
    total_ref_words = 0
    total_char_err = 0
    total_ref_chars = 0
    total_tops = 0
    matched_tops = 0
    missed_tops: List[str] = []

    for idx, (ref, hyp) in enumerate(zip(references, hypotheses)):
        n_ref = normalize_for_wer(ref)
        n_hyp = normalize_for_wer(hyp)
        ref_words = n_ref.split()
        hyp_words = n_hyp.split()
        total_word_err += _levenshtein(ref_words, hyp_words)
        total_ref_words += len(ref_words)

        ref_chars = list(n_ref.replace(" ", ""))
        hyp_chars = list(n_hyp.replace(" ", ""))
        total_char_err += _levenshtein(ref_chars, hyp_chars)
        total_ref_chars += len(ref_chars)

        if target_toponyms is not None and idx < len(target_toponyms):
            for top in target_toponyms[idx]:
                total_tops += 1
                if normalize_for_wer(top) in n_hyp:
                    matched_tops += 1
                else:
                    missed_tops.append(top)

    wer = total_word_err / total_ref_words if total_ref_words else 0.0
    cer = total_char_err / total_ref_chars if total_ref_chars else 0.0
    top_acc = matched_tops / total_tops if total_tops else 1.0

    return EvaluationSummary(
        sample_count=len(references),
        wer=round(wer, 4),
        cer=round(cer, 4),
        toponym_accuracy=round(top_acc, 4),
        total_ref_words=total_ref_words,
        total_ref_chars=total_ref_chars,
        total_toponyms=total_tops,
        matched_toponyms=matched_tops,
        missed_toponyms=missed_tops,
    )
