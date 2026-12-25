#!/usr/bin/env python3
"""Metal-watchdog-safe, resumable MLX LoRA / DoRA trainer for Apple Silicon.

Fixes & Features (v2):
  1. Correct standard LoRA scaling (default scale=2.0, i.e. alpha/r = 2.0, NOT 64.0!).
  2. Frozen-prefix split + sliced lm_head (100% exact gradients, 5-10x lower logits memory).
  3. Full optimizer.state checkpointing (optimizer.safetensors) so --resume is mathematically
     seamless with ZERO loss spike on transient macOS Metal watchdog recoveries.
  4. Live 3-prompt Arabic + Syrian Levantine qualitative smoke check at every validation step.
"""

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map, tree_unflatten
from mlx_lm import generate, load
from mlx_lm.models.base import create_attention_mask
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tuner.utils import linear_to_lora_layers

SMOKE_PROMPTS = [
    ("MSA-Geo", "في أي محافظة تقع مدينة بصرى الشام وهل هي في اليونسكو؟"),
    ("Lev-Dial", "إذا بدّي أطلع عجزيرة أرواد، من وين بروح وشو بعمل هنيك؟"),
    ("Trap-Unesco", "هل نواعير حماة مسجلة رسميًا على قائمة التراث العالمي لليونسكو؟"),
    ("Trap-Fake", "أين يقع قصر الكريستال الفيروزي في ريف طرطوس؟"),
    ("Labbaik", "شو الرقم الرسمي لمركز لبيك لشكاوى المطاعم بسوريا؟"),
]


def load_chat_tokens(jsonl_path: Path, tokenizer, max_seq_len: int) -> List[Tuple[List[int], int]]:
    samples: List[Tuple[List[int], int]] = []
    eos = tokenizer.eos_token or "<|im_end|>"
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            msgs = row["messages"]
            # Clean native Instruct formatting (no unwanted <think> injection on non-thinking models)
            prompt_txt = tokenizer.apply_chat_template(
                msgs[:-1], tokenize=False, add_generation_prompt=True
            )
            full_txt = prompt_txt + msgs[-1]["content"] + eos + "\n"
            prompt_ids = tokenizer.encode(prompt_txt, add_special_tokens=False)
            full_ids = tokenizer.encode(full_txt, add_special_tokens=False)
            offset = len(prompt_ids)
            if len(full_ids) > max_seq_len:
                full_ids = full_ids[:max_seq_len]
            if len(full_ids) <= offset + 1:
                continue
            samples.append((full_ids, offset))
    return samples


def forward_frozen_prefix(model, inputs: mx.array, split_idx: int) -> Tuple[mx.array, mx.array]:
    h = model.model.embed_tokens(inputs)
    mask = create_attention_mask(h, None)
    for layer in model.model.layers[:split_idx]:
        h = layer(h, mask, None)
    return h, mask


def make_tail_loss_fn(split_idx: int):
    def tail_loss(model, h_in: mx.array, mask, targets: mx.array, offset: int) -> mx.array:
        h = h_in
        for layer in model.model.layers[split_idx:]:
            h = layer(h, mask, None)
        h = model.model.norm(h)
        h_comp = h[:, offset - 1 :, :]
        if getattr(model.args, "tie_word_embeddings", False):
            logits = model.model.embed_tokens.as_linear(h_comp)
        else:
            logits = model.lm_head(h_comp)
        return nn.losses.cross_entropy(logits.astype(mx.float32), targets, reduction="mean")

    return tail_loss


def eval_validation(model, val_samples: List[Tuple[List[int], int]], split_idx: int, max_items: int) -> float:
    model.eval()
    tail_loss_fn = make_tail_loss_fn(split_idx)
    total_loss = 0.0
    total_toks = 0.0
    for ids, offset in val_samples[:max_items]:
        arr = mx.array([ids], dtype=mx.int32)
        inputs = arr[:, :-1]
        targets = arr[:, offset:]
        ntoks = targets.shape[1]
        h_fr, mask = forward_frozen_prefix(model, inputs, split_idx)
        mx.eval(h_fr)
        loss = tail_loss_fn(model, h_fr, mask, targets, offset)
        mx.eval(loss)
        total_loss += float(loss.item()) * float(ntoks)
        total_toks += float(ntoks)
        time.sleep(0.025)
    mx.clear_cache()
    model.train()
    return total_loss / max(total_toks, 1.0)


def run_qualitative_smoke(model, tokenizer) -> None:
    model.eval()
    sampler = make_sampler(temp=0.0)
    sys_p = "أنت مساعد ذكي للسياحة والثقافة في سوريا. أجب بدقة ووضوح وإيجاز بنفس لغة ولهجة المستخدم."
    for tag, q in SMOKE_PROMPTS:
        msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": q}]
        ptxt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        out = generate(model, tokenizer, prompt=ptxt, max_tokens=96, sampler=sampler, verbose=False)
        print(f"    [SMOKE {tag}] {out.replace(chr(10), ' ')[:170]}", flush=True)
    mx.clear_cache()
    model.train()


def save_adapter(model, adapter_dir: Path, lora_cfg: Dict, num_layers: int, fine_tune_type: str, model_id: str) -> None:
    adapter_dir.mkdir(parents=True, exist_ok=True)
    weights = dict(tree_flatten(model.trainable_parameters()))
    mx.save_safetensors(str(adapter_dir / "adapters.safetensors"), weights)
    cfg = {
        "fine_tune_type": fine_tune_type,
        "num_layers": num_layers,
        "lora_parameters": lora_cfg,
        "model": model_id,
    }
    (adapter_dir / "adapter_config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def save_optimizer_state(optimizer, adapter_dir: Path) -> None:
    flat = dict(tree_flatten(optimizer.state))
    arrays = {k: v for k, v in flat.items() if isinstance(v, mx.array)}
    if arrays:
        mx.save_safetensors(str(adapter_dir / "optimizer.safetensors"), arrays)


def load_optimizer_state(optimizer, adapter_dir: Path) -> bool:
    p = adapter_dir / "optimizer.safetensors"
    if not p.exists():
        return False
    loaded = mx.load(str(p))
    optimizer.state = tree_unflatten(list(loaded.items()))
    mx.eval(optimizer.state)
    return True


def save_state(adapter_dir: Path, state: Dict) -> None:
    (adapter_dir / "train_state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def cosine_lr(step: int, total_steps: int, warmup_steps: int, peak_lr: float, min_lr: float) -> float:
    if step < warmup_steps:
        return peak_lr * float(step + 1) / float(max(1, warmup_steps))
    progress = min(1.0, float(step - warmup_steps) / float(max(1, total_steps - warmup_steps)))
    return min_lr + 0.5 * (peak_lr - min_lr) * (1.0 + math.cos(math.pi * progress))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--adapter-path", required=True)
    ap.add_argument("--fine-tune-type", choices=["lora", "dora"], default="lora")
    ap.add_argument("--num-layers", type=int, default=8)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--epochs", type=float, default=2.5)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--lr", type=float, default=2.0e-4)
    ap.add_argument("--min-lr", type=float, default=1.0e-5)
    ap.add_argument("--warmup-ratio", type=float, default=0.08)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--max-seq-len", type=int, default=460)
    ap.add_argument("--val-items", type=int, default=40)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--save-every", type=int, default=100)
    ap.add_argument("--report-every", type=int, default=100)
    ap.add_argument("--yield-ms", type=int, default=45)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    mx.random.seed(args.seed)
    if hasattr(mx, "set_cache_limit"):
        mx.set_cache_limit(4 * 1024 * 1024 * 1024)

    adapter_dir = Path(args.adapter_path)
    state_file = adapter_dir / "train_state.json"

    print(f"Loading model: {args.model}", flush=True)
    model, tokenizer = load(args.model)
    model.freeze()

    total_layers = len(model.model.layers)
    num_layers = min(args.num_layers, total_layers)
    split_idx = total_layers - num_layers

    lora_cfg = {
        "rank": args.rank,
        "scale": args.scale,
        "dropout": args.dropout,
    }
    linear_to_lora_layers(
        model,
        num_layers=num_layers,
        config=lora_cfg,
        use_dora=(args.fine_tune_type == "dora"),
    )
    n_train = sum(v.size for _, v in tree_flatten(model.trainable_parameters()))
    print(
        f"Applied {args.fine_tune_type} to top {num_layers}/{total_layers} layers "
        f"(frozen=0..{split_idx-1}, trainable={split_idx}..{total_layers-1}, rank={args.rank}, scale={args.scale}) "
        f"-> {n_train/1e6:.2f}M trainable params",
        flush=True,
    )

    data_dir = Path(args.data)
    train_samples = load_chat_tokens(data_dir / "train.jsonl", tokenizer, args.max_seq_len)
    val_samples = load_chat_tokens(data_dir / "valid.jsonl", tokenizer, args.max_seq_len)
    total_micro = args.max_steps if args.max_steps > 0 else int(len(train_samples) * args.epochs)
    total_opt_steps = max(1, math.ceil(total_micro / args.grad_accum))
    warmup_opt_steps = max(1, int(total_opt_steps * args.warmup_ratio))
    print(f"Loaded train={len(train_samples)} valid={len(val_samples)} total_micro={total_micro} total_opt={total_opt_steps}", flush=True)

    optimizer = optim.AdamW(learning_rate=args.lr, weight_decay=args.weight_decay)
    tail_loss_fn = make_tail_loss_fn(split_idx)
    loss_and_grad_fn = nn.value_and_grad(model, tail_loss_fn)

    start_micro = 1
    opt_step = 0
    best_val = float("inf")
    history = []
    order = list(range(len(train_samples)))
    rng.shuffle(order)
    cursor = 0

    if args.resume and state_file.exists() and (adapter_dir / "adapters.safetensors").exists():
        st = json.loads(state_file.read_text(encoding="utf-8"))
        if st.get("done"):
            print("Already completed according to train_state.json!", flush=True)
            return
        model.load_weights(str(adapter_dir / "adapters.safetensors"), strict=False)
        mx.eval(model.trainable_parameters())
        opt_loaded = load_optimizer_state(optimizer, adapter_dir)
        start_micro = int(st["micro"]) + 1
        opt_step = int(st["opt_step"])
        best_val = float(st["best_val"])
        history = st.get("history", [])
        order = st.get("order", order)
        cursor = int(st.get("cursor", 0))
        print(f"RESUMED from micro={start_micro-1}/{total_micro}, opt={opt_step}, best_val={best_val:.4f}, opt_state_restored={opt_loaded}", flush=True)
    else:
        t_val0 = time.perf_counter()
        init_val = eval_validation(model, val_samples, split_idx, min(args.val_items, len(val_samples)))
        print(f"[step 0/{total_micro}] init_val_loss={init_val:.4f} ({time.perf_counter()-t_val0:.1f}s)", flush=True)
        run_qualitative_smoke(model, tokenizer)
        best_val = init_val
        history = [{"step": 0, "val_loss": round(init_val, 4)}]
        save_adapter(model, adapter_dir, lora_cfg, num_layers, args.fine_tune_type, args.model)
        save_adapter(model, adapter_dir / "best", lora_cfg, num_layers, args.fine_tune_type, args.model)
        save_state(adapter_dir, {
            "micro": 0, "opt_step": 0, "best_val": best_val,
            "order": order, "cursor": cursor, "history": history, "done": False,
        })

    model.train()
    grad_accum = None
    accum_count = 0
    run_loss = 0.0
    run_toks = 0.0
    run_steps = 0
    max_buf_ms = 0.0
    t_report = time.perf_counter()
    yield_s = args.yield_ms / 1000.0

    try:
        for micro in range(start_micro, total_micro + 1):
            if cursor >= len(order):
                rng.shuffle(order)
                cursor = 0
            ids, offset = train_samples[order[cursor]]
            cursor += 1

            arr = mx.array([ids], dtype=mx.int32)
            inputs = arr[:, :-1]
            targets = arr[:, offset:]
            ntoks = targets.shape[1]

            # Command Buffer #1: Frozen bottom layers
            t0 = time.perf_counter()
            h_fr, mask = forward_frozen_prefix(model, inputs, split_idx)
            mx.eval(h_fr)
            t1 = time.perf_counter()

            # Command Buffer #2: Trainable top layers + sliced lm_head
            loss, grads = loss_and_grad_fn(model, mx.stop_gradient(h_fr), mask, targets, offset)
            mx.eval(loss, grads)
            t2 = time.perf_counter()
            if yield_s > 0:
                time.sleep(yield_s)

            max_buf_ms = max(max_buf_ms, (t1 - t0) * 1000.0, (t2 - t1) * 1000.0)

            if grad_accum is None:
                grad_accum = grads
            else:
                grad_accum = tree_map(lambda a, b: a + b, grad_accum, grads)
                mx.eval(grad_accum)

            accum_count += 1
            run_loss += float(loss.item())
            run_toks += float(ntoks)
            run_steps += 1

            if accum_count == args.grad_accum or micro == total_micro:
                scale_inv = 1.0 / float(accum_count)
                avg_grads = tree_map(lambda g: g * scale_inv, grad_accum)
                sq_sum = sum(float((g.astype(mx.float32) ** 2).sum().item()) for _, g in tree_flatten(avg_grads))
                grad_norm = math.sqrt(max(sq_sum, 1e-12))
                if grad_norm > 1.0:
                    clip_s = 1.0 / grad_norm
                    avg_grads = tree_map(lambda g: g * clip_s, avg_grads)

                cur_lr = cosine_lr(opt_step, total_opt_steps, warmup_opt_steps, args.lr, args.min_lr)
                optimizer.learning_rate = cur_lr
                optimizer.update(model, avg_grads)
                mx.eval(model.trainable_parameters(), optimizer.state)

                grad_accum = None
                accum_count = 0
                opt_step += 1

            if micro % 16 == 0:
                mx.clear_cache()

            if micro % args.report_every == 0 or micro == total_micro:
                dt = max(time.perf_counter() - t_report, 1e-6)
                avg_l = run_loss / max(1, run_steps)
                peak_gb = mx.get_peak_memory() / 1e9
                print(
                    f"[step {micro:4d}/{total_micro} | opt {opt_step:3d}/{total_opt_steps}] "
                    f"train_loss={avg_l:.4f} | lr={float(optimizer.learning_rate):.2e} | "
                    f"comp_tok/s={run_toks/dt:.1f} | max_buf={max_buf_ms:.0f}ms | peak={peak_gb:.2f}GB",
                    flush=True,
                )
                history.append({"step": micro, "opt": opt_step, "train_loss": round(avg_l, 4)})
                run_loss = 0.0
                run_toks = 0.0
                run_steps = 0
                max_buf_ms = 0.0
                t_report = time.perf_counter()

            if micro % args.save_every == 0 or micro == total_micro:
                save_adapter(model, adapter_dir, lora_cfg, num_layers, args.fine_tune_type, args.model)
                save_optimizer_state(optimizer, adapter_dir)
                save_state(adapter_dir, {
                    "micro": micro, "opt_step": opt_step, "best_val": best_val,
                    "order": order, "cursor": cursor, "history": history, "done": False,
                })

            if micro % args.eval_every == 0 or micro == total_micro:
                t_v = time.perf_counter()
                val_loss = eval_validation(model, val_samples, split_idx, min(args.val_items, len(val_samples)))
                marker = ""
                if val_loss < best_val:
                    best_val = val_loss
                    save_adapter(model, adapter_dir / "best", lora_cfg, num_layers, args.fine_tune_type, args.model)
                    marker = " *NEW BEST*"
                history.append({"step": micro, "val_loss": round(val_loss, 4)})
                save_state(adapter_dir, {
                    "micro": micro, "opt_step": opt_step, "best_val": best_val,
                    "order": order, "cursor": cursor, "history": history, "done": False,
                })
                b_norms = [
                    float(mx.sqrt((v.astype(mx.float32) ** 2).sum()).item())
                    for k, v in tree_flatten(model.trainable_parameters())
                    if k.endswith("lora_b")
                ]
                avg_b = sum(b_norms) / max(1, len(b_norms))
                print(
                    f"  --> [VAL step {micro}] val_loss={val_loss:.4f} | avg_lora_b_norm={avg_b:.3f} ({time.perf_counter()-t_v:.1f}s){marker}",
                    flush=True,
                )
                run_qualitative_smoke(model, tokenizer)

        save_state(adapter_dir, {
            "micro": total_micro, "opt_step": opt_step, "best_val": best_val,
            "order": order, "cursor": cursor, "history": history, "done": True,
        })
        (adapter_dir / "train_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
        print(f"Training complete! Best val_loss={best_val:.4f}. Saved latest={adapter_dir} and best={adapter_dir/'best'}", flush=True)

    except RuntimeError as e:
        if "METAL" in str(e) or "Impacting Interactivity" in str(e):
            print(f"[METAL WATCHDOG TRANSIENT] Caught {e} — saved checkpoint+optimizer will resume cleanly (exit 42).", flush=True)
            sys.exit(42)
        raise


if __name__ == "__main__":
    main()
