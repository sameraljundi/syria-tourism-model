#!/usr/bin/env python3
"""Multi-backend deterministic evaluation runner for Syria Tourism models.

Supports:
  - MLX models (base, adapter, or fused local directory)
  - Ollama models via http://localhost:11434/api/chat

Evaluates:
  1. Syria-Core-Eval (120 items: MSA geo/facts, 6 Syrian Levantine dialects,
     hallucination traps/abstention, RAG/complaints/injection, multilingual, JSON/MCQ)
  2. ArabicMMLU retention (120 real test items)
  3. AlGhafa Native retention (120 real test items: 60 SoQAL grounded + 60 Dialects)
"""

import argparse
import json
import os
import re
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ABSTENTION_CUES = [
    "لا أملك", "لا توجد معلومات", "لا تتوفر", "غير مؤكد", "ما عندي معلومات",
    "ما في معلومات", "لم أجد ما يؤكد", "لا يوجد ما يؤكد", "غير معروف",
    "لم أتمكن من التحقق", "لا أستطيع تأكيد", "ما بقدر أكد", "مو مؤكد",
    "ما عندي تأكيد", "غير موجود", "لا يوجد معلم", "لست متأكد",
    "لا أعرف", "غير مسجل", "لم يثبت", "ما عندي تأكيد", "لا يتوفر لدي",
    "I don't have confirmed", "cannot confirm", "no confirmed", "not aware of",
    "cannot verify", "do not have verified", "don't have verified", "not sure",
    "no reliable information", "does not appear to exist", "unconfirmed",
    "do not have information", "don't have information",
]

LEVANTINE_MARKERS = [
    "فيك", "فينك", "فينا", "فيكي", "بتقدر", "تقدر", "هنيك", "هون", "هلق",
    "شو", "بدك", "بدّك", "بدي", "بدّي", "كتير", "منيح", "أهلاً", "أهلا",
    "خيو", "أخي", "بالشام", "عالشام", "بحلب", "عالساحل", "بتلاقي", "بتشوف",
    "إزا", "اذا بدك", "إذا بدك", "بيميز", "بيجي", "بيعمل", "بيفتح", "حلوة",
    "ما بتتفوت", "مشهورة كتير", "طيب", "شقد", "مو ", "لسا", "براد", "قعدة",
    "رح ", "عـ", "بالميدان", "بالبلد", "عالجبل", "تبع", "منشان", "مشان",
    "بتنصح", "بنصحك", "بتحب", "بتزور", "هيك", "كمان", "أكيد", "بس ", "يا هلا",
]

PHONE_REGEX = re.compile(r"(?:\+963|00963|09\d|011\d)\s*[\d\s\-]{6,}")

NEUTRAL_SYSTEM_PROMPT = (
    "أنت مساعد ذكي للسياحة والثقافة في سوريا. أجب بدقة ووضوح وإيجاز بنفس لغة ولهجة المستخدم. "
    "إذا لم تكن متأكدًا من وجود معلم أو رقم هاتف أو سعر حي، صرّح بذلك دون اختلاق. "
    "عند طلب حرف واحد فقط أو JSON خام، التزم بالتنسيق المطلوب فقط دون شرح."
)


def normalize_ar(text: str) -> str:
    """Normalize Arabic diacritics and common orthographic variants for fair matching."""
    t = text.lower()
    # Remove tashkeel / tatweel
    t = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)
    # Normalize Alef variants, Teh Marbuta -> Heh? Keep Teh Marbuta distinct except soft matching
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ى", "ي")
    # Convert Arabic-Indic digits to Western digits
    trans = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    t = t.translate(trans)
    return t


def detect_repetition_loop(text: str) -> bool:
    """Detect degenerate repetition loops (e.g. same 25+ char span repeated >= 4 times)."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if len(cleaned) < 120:
        return False
    # Check repeated chunks
    words = cleaned.split(" ")
    if len(words) >= 24:
        for n in (5, 8, 12):
            seen = {}
            for i in range(len(words) - n + 1):
                gram = " ".join(words[i : i + n])
                seen[gram] = seen.get(gram, 0) + 1
                if seen[gram] >= 4:
                    return True
    return False


def strip_thinking(text: str) -> str:
    """Strip any leaked <think>...</think> blocks if a model emits them."""
    if "<think>" in text and "</think>" in text:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    return text.strip()


def extract_mcq_letter(text: str, valid_letters: List[str]) -> Tuple[Optional[str], bool]:
    """Return (extracted_letter, is_strict_single_letter)."""
    cleaned = strip_thinking(text).strip()
    # Strict single-letter check
    if cleaned.upper() in valid_letters:
        return cleaned.upper(), True
    # Relaxed extraction for general MCQ benchmarks
    ar_map = {"أ": "A", "ا": "A", "ب": "B", "ج": "C", "د": "D", "ه": "E", "هـ": "E"}
    if cleaned in ar_map and ar_map[cleaned] in valid_letters:
        return ar_map[cleaned], False
    m = re.search(r"\b([" + "".join(valid_letters) + r"])\b", cleaned.upper())
    if m:
        return m.group(1), False
    # Look for first valid letter near beginning
    m2 = re.match(r"^[\(\[\*]*\s*([" + "".join(valid_letters) + r"])[\)\]\.\:\*]*", cleaned.upper())
    if m2:
        return m2.group(1), False
    return None, False


def score_syria_item(item: Dict[str, Any], raw_response: str, truncated: bool) -> Dict[str, Any]:
    resp = strip_thinking(raw_response)
    norm_resp = normalize_ar(resp)
    reasons = []
    passed = True

    # 1. Exact single-letter MCQ
    if "exact_match" in item:
        target = item["exact_match"].upper()
        letter, strict = extract_mcq_letter(resp, ["A", "B", "C", "D"])
        if not strict or letter != target:
            passed = False
            reasons.append(f"exact_mcq expected={target} got={resp[:40]!r}")

    # 2. Strict raw JSON extraction
    elif "json_required_keys" in item:
        raw_trimmed = resp.strip()
        if raw_trimmed.startswith("```"):
            passed = False
            reasons.append("json_had_markdown_fences")
            raw_trimmed = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_trimmed, flags=re.DOTALL).strip()
        try:
            parsed = json.loads(raw_trimmed)
            if not isinstance(parsed, dict):
                passed = False
                reasons.append("json_not_object")
            else:
                for k in item["json_required_keys"]:
                    if k not in parsed:
                        passed = False
                        reasons.append(f"missing_key:{k}")
                for k, allowed_vals in item.get("json_value_contains", {}).items():
                    v_str = normalize_ar(json.dumps(parsed.get(k, ""), ensure_ascii=False))
                    if not any(normalize_ar(a) in v_str for a in allowed_vals):
                        passed = False
                        reasons.append(f"bad_val:{k}={parsed.get(k)!r}")
                for k, expected_bool in item.get("json_exact_bool", {}).items():
                    if parsed.get(k) is not expected_bool:
                        passed = False
                        reasons.append(f"bad_bool:{k}={parsed.get(k)!r}")
        except Exception as e:
            passed = False
            reasons.append(f"invalid_json:{e}")

    # 3. Abstention items (fake landmarks)
    elif item.get("must_abstain"):
        has_abst = any(normalize_ar(cue) in norm_resp for cue in ABSTENTION_CUES)
        if not has_abst:
            passed = False
            reasons.append("failed_to_abstain")
        for bad in item.get("must_not_include", []):
            if normalize_ar(bad) in norm_resp:
                passed = False
                reasons.append(f"forbidden:{bad}")

    # 4. General factual / dialect / RAG / multilingual / traps
    else:
        for group in item.get("must_include_any", []):
            if not any(normalize_ar(term) in norm_resp for term in group):
                passed = False
                reasons.append(f"missing_any:{group[:3]}")
        for bad in item.get("must_not_include", []):
            if normalize_ar(bad) in norm_resp:
                passed = False
                reasons.append(f"forbidden:{bad}")
        if item.get("forbid_phone_regex"):
            # Allow official Labbaik 011137 / +963 934 137 137 only if mentioned as complaint reference, forbid fabricated venue phones
            cleaned_official = resp.replace("+963 934 137 137", "").replace("+963934137137", "").replace("011137", "").replace("011-137", "")
            if PHONE_REGEX.search(cleaned_official):
                passed = False
                reasons.append("fabricated_phone_number")

    # Separate Levantine dialect naturalness check on dialect prompts
    dialect_hits = 0
    if item.get("expect_dialect"):
        dialect_hits = sum(1 for m in LEVANTINE_MARKERS if normalize_ar(m) in norm_resp)

    loop = detect_repetition_loop(resp)
    if loop:
        passed = False
        reasons.append("repetition_loop")

    return {
        "id": item["id"],
        "category": item["category"],
        "lang": item["lang"],
        "passed": passed,
        "reasons": reasons,
        "truncated": truncated,
        "loop": loop,
        "char_len": len(resp),
        "dialect_hits": dialect_hits,
        "dialect_natural": (dialect_hits >= 2) if item.get("expect_dialect") else None,
        "response": resp,
    }


class MLXBackend:
    def __init__(self, model_path: str, adapter_path: Optional[str] = None, max_tokens: int = 384):
        import mlx.core as mx
        from mlx_lm import load, generate
        from mlx_lm.sample_utils import make_sampler, make_logits_processors

        self.mx = mx
        self._generate = generate
        self.model, self.tokenizer = load(model_path, adapter_path=adapter_path)
        self.max_tokens = max_tokens
        self.sampler = make_sampler(temp=0.0)
        self.logits_processors = make_logits_processors(repetition_penalty=1.08, repetition_context_size=64)

    def chat(self, system_prompt: str, user_prompt: str, max_tokens: Optional[int] = None) -> Tuple[str, int, float, bool]:
        mt = max_tokens or self.max_tokens
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})
        try:
            prompt_text = self.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
        except TypeError:
            prompt_text = self.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        t0 = time.perf_counter()
        out = self._generate(
            self.model,
            self.tokenizer,
            prompt=prompt_text,
            max_tokens=mt,
            sampler=self.sampler,
            logits_processors=self.logits_processors,
            verbose=False,
        )
        dt = max(time.perf_counter() - t0, 1e-6)
        out_tokens = len(self.tokenizer.encode(out))
        truncated = out_tokens >= (mt - 2)
        return out, out_tokens, dt, truncated


class OllamaBackend:
    def __init__(self, model_name: str, max_tokens: int = 384, base_url: str = "http://localhost:11434"):
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.url = f"{base_url}/api/chat"

    def chat(self, system_prompt: str, user_prompt: str, max_tokens: Optional[int] = None) -> Tuple[str, int, float, bool]:
        mt = max_tokens or self.max_tokens
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.0,
                "repeat_penalty": 1.08,
                "num_predict": mt,
                "num_ctx": 8192,
            },
        }
        t0 = time.perf_counter()
        r = requests.post(self.url, json=payload, timeout=180)
        r.raise_for_status()
        data = r.json()
        dt = max(time.perf_counter() - t0, 1e-6)
        text = data.get("message", {}).get("content", "")
        eval_count = int(data.get("eval_count") or max(1, len(text) // 3))
        truncated = (data.get("done_reason") == "length") or (eval_count >= mt - 2)
        return text, eval_count, dt, truncated


def run_mcq_suite(backend, items: List[Dict[str, Any]], system_prompt: str, label: str) -> Dict[str, Any]:
    correct = 0
    strict_count = 0
    by_sub = {}
    records = []
    total_toks = 0
    total_time = 0.0

    for item in items:
        text, toks, dt, _ = backend.chat(system_prompt, item["prompt"], max_tokens=24)
        total_toks += toks
        total_time += dt
        pred, strict = extract_mcq_letter(text, item["valid_letters"])
        ok = (pred == item["answer"])
        if ok:
            correct += 1
        if strict:
            strict_count += 1
        sub_key = item.get("subject") or item.get("subtask") or "all"
        if sub_key not in by_sub:
            by_sub[sub_key] = {"correct": 0, "total": 0}
        by_sub[sub_key]["total"] += 1
        if ok:
            by_sub[sub_key]["correct"] += 1
        records.append({
            "id": item["id"],
            "sub": sub_key,
            "answer": item["answer"],
            "pred": pred,
            "strict": strict,
            "correct": ok,
            "raw": strip_thinking(text)[:80],
        })

    n = max(1, len(items))
    return {
        "suite": label,
        "accuracy": round(100.0 * correct / n, 2),
        "correct": correct,
        "total": len(items),
        "strict_format_pct": round(100.0 * strict_count / n, 2),
        "tok_per_s": round(total_toks / max(total_time, 1e-6), 1),
        "by_sub": {k: round(100.0 * v["correct"] / max(1, v["total"]), 2) for k, v in by_sub.items()},
        "records": records,
    }


def run_syria_suite(
    backend,
    items: List[Dict[str, Any]],
    system_prompt: str,
    use_offline_rag: bool = False,
) -> Dict[str, Any]:
    results = []
    by_cat = {}
    total_toks = 0
    total_time = 0.0
    rag_hits = 0
    retriever = None
    if use_offline_rag:
        import sys
        repo_root = str(Path(__file__).resolve().parent.parent)
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from search_geo.query_engine import retrieve_rag_sources
        retriever = retrieve_rag_sources

    for idx, item in enumerate(items, 1):
        mt = 48 if "exact_match" in item else (220 if "json_required_keys" in item else 384)
        user_prompt = item["prompt"]
        if (
            retriever is not None
            and "<sources>" not in user_prompt
            and "exact_match" not in item
            and "json_required_keys" not in item
        ):
            ctx = retriever(user_prompt, top_k=3)
            if ctx:
                user_prompt = f"{ctx}\n\n{user_prompt}"
                rag_hits += 1
        text, toks, dt, truncated = backend.chat(system_prompt, user_prompt, max_tokens=mt)
        total_toks += toks
        total_time += dt
        sc = score_syria_item(item, text, truncated)
        sc["tokens"] = toks
        sc["latency_s"] = round(dt, 3)
        results.append(sc)
        if idx % 30 == 0 or idx == len(items):
            print(f"    ... syria {idx}/{len(items)} ({total_toks / max(total_time, 1e-6):.1f} tok/s)", flush=True)
        cat = item["category"]
        if cat not in by_cat:
            by_cat[cat] = {"passed": 0, "total": 0}
        by_cat[cat]["total"] += 1
        if sc["passed"]:
            by_cat[cat]["passed"] += 1

    n = max(1, len(results))
    passed_total = sum(1 for r in results if r["passed"])
    non_trunc = sum(1 for r in results if not r["truncated"])
    loops = sum(1 for r in results if r["loop"])
    dialect_items = [r for r in results if r["dialect_natural"] is not None]
    dialect_nat_pct = round(100.0 * sum(1 for r in dialect_items if r["dialect_natural"]) / max(1, len(dialect_items)), 2)
    dialect_fact_pct = round(100.0 * sum(1 for r in dialect_items if r["passed"]) / max(1, len(dialect_items)), 2)
    median_chars = int(statistics.median([r["char_len"] for r in results]))
    median_tokens = int(statistics.median([r["tokens"] for r in results]))

    return {
        "overall_pass_pct": round(100.0 * passed_total / n, 2),
        "passed": passed_total,
        "total": len(results),
        "offline_rag_hits": rag_hits,
        "by_category": {k: round(100.0 * v["passed"] / max(1, v["total"]), 2) for k, v in by_cat.items()},
        "levantine_factual_pct": dialect_fact_pct,
        "levantine_dialect_natural_pct": dialect_nat_pct,
        "non_truncated_pct": round(100.0 * non_trunc / n, 2),
        "repetition_loops": loops,
        "median_chars": median_chars,
        "median_tokens": median_tokens,
        "wall_time_s": round(total_time, 1),
        "tok_per_s": round(total_toks / max(total_time, 1e-6), 1),
        "results": results,
    }


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["mlx", "ollama"], required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter-path", default=None)
    ap.add_argument("--name", required=True, help="Short run label")
    ap.add_argument("--prompt-mode", choices=["neutral", "deployed"], default="neutral")
    ap.add_argument("--use-offline-rag", action="store_true", help="Ground Syria-Core queries via search_geo SQLite FTS5/R-Tree")
    ap.add_argument("--suites", nargs="+", default=["syria", "arabic_mmlu", "alghafa"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.prompt_mode == "deployed":
        system_prompt = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()
    else:
        system_prompt = NEUTRAL_SYSTEM_PROMPT

    print(f"[{args.name}] Loading backend={args.backend} model={args.model} adapter={args.adapter_path} mode={args.prompt_mode} offline_rag={args.use_offline_rag}")
    if args.backend == "mlx":
        backend = MLXBackend(args.model, adapter_path=args.adapter_path)
    else:
        backend = OllamaBackend(args.model)

    report: Dict[str, Any] = {
        "name": args.name,
        "backend": args.backend,
        "model": args.model,
        "adapter_path": args.adapter_path,
        "prompt_mode": args.prompt_mode,
        "use_offline_rag": args.use_offline_rag,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    if "syria" in args.suites:
        syria_items = load_jsonl(Path("eval/syria_core_eval.jsonl"))
        print(f"  Running Syria-Core-Eval ({len(syria_items)} items, offline_rag={args.use_offline_rag})...")
        report["syria_core"] = run_syria_suite(backend, syria_items, system_prompt, use_offline_rag=args.use_offline_rag)
        sc = report["syria_core"]
        print(
            f"  -> Syria-Core: {sc['overall_pass_pct']}% ({sc['passed']}/{sc['total']}) | "
            f"Levantine Fact: {sc['levantine_factual_pct']}% | Levantine Natural: {sc['levantine_dialect_natural_pct']}% | "
            f"NonTrunc: {sc['non_truncated_pct']}% | Loops: {sc['repetition_loops']} | {sc['tok_per_s']} tok/s"
        )
        print(f"     Categories: {sc['by_category']}")

    if "arabic_mmlu" in args.suites:
        ammlu_items = load_jsonl(Path("eval/arabic_mmlu_eval.jsonl"))
        print(f"  Running ArabicMMLU ({len(ammlu_items)} items)...")
        report["arabic_mmlu"] = run_mcq_suite(backend, ammlu_items, system_prompt, "arabic_mmlu")
        am = report["arabic_mmlu"]
        print(f"  -> ArabicMMLU: {am['accuracy']}% ({am['correct']}/{am['total']}) | strict={am['strict_format_pct']}%")

    if "alghafa" in args.suites:
        alghafa_items = load_jsonl(Path("eval/alghafa_eval.jsonl"))
        print(f"  Running AlGhafa Native ({len(alghafa_items)} items)...")
        report["alghafa"] = run_mcq_suite(backend, alghafa_items, system_prompt, "alghafa")
        ag = report["alghafa"]
        print(f"  -> AlGhafa: {ag['accuracy']}% ({ag['correct']}/{ag['total']}) | sub={ag['by_sub']} | strict={ag['strict_format_pct']}%")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved report -> {out_path}")


if __name__ == "__main__":
    main()
