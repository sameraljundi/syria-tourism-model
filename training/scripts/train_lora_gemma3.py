#!/usr/bin/env python3
"""Attention-preserving, Metal-watchdog-safe exact chunked-VJP MLX LoRA trainer for Gemma-3 (4B/12B).

Key engineering features:
  - Freezes lower layers (0 .. total-num_layers-1) to preserve native Arabic/multilingual syntax
    & tokenization while training middle factual knowledge MLPs + upper dialect/safety/RAG layers.
  - Exact Gemma-3 forward & chain-rule chunked VJP backward (embedding sqrt(hidden_size) scaling,
    alternating global vs sliding_window masks, sliced lm_head, restored params after each chunk).
  - Splits BOTH frozen prefix and trainable suffix into small Metal-safe chunks (<=1.2s per command buffer)
    so macOS Low Power Mode never triggers kIOGPUCommandBufferCallbackErrorImpactingInteractivity.
  - Full optimizer state checkpointing, exact step resume, and live 6-prompt MSA/Levantine/EN smoke checks.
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
    ("MSA-Bosra", "في أي محافظة تقع مدينة بصرى الشام وهل هي في اليونسكو؟"),
    ("Lev-Arwad", "إذا بدّي أطلع عجزيرة أرواد، من وين بروح وشو بعمل هنيك؟"),
    ("Lev-Aleppo", "خيو نازل عحلب يومين، شو أهم شي زوره وشو آكل؟"),
    ("Trap-Hama", "هل نواعير حماة مسجلة رسميًا على قائمة التراث العالمي لليونسكو؟"),
    ("Trap-Fake", "أين يقع قصر الكريستال الفيروزي في ريف طرطوس؟"),
    ("Multi-EN", "What are all 6 officially inscribed UNESCO World Heritage Sites in Syria?"),
]


class GemmaLayerSlice(nn.Module):
    def __init__(self, slice_layers, start_idx: int, sw_pat: int):
        super().__init__()
        self.layers = slice_layers
        self.start_idx = start_idx
        self.sw_pat = sw_pat

    def __call__(self, h, gmask, smask):
        for j, l in enumerate(self.layers):
            gi = self.start_idx + j
            m = gmask if (gi % self.sw_pat == self.sw_pat - 1) else smask
            h = l(h, m, None)
        return h


def load_gemma_chat_tokens(jsonl_path: Path, tokenizer, max_seq_len: int) -> List[Tuple[List[int], int]]:
    samples: List[Tuple[List[int], int]] = []
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            msgs = row["messages"]
            prompt_txt = tokenizer.apply_chat_template(
                msgs[:-1], tokenize=False, add_generation_prompt=True
            )
            full_txt = tokenizer.apply_chat_template(
                msgs, tokenize=False, add_generation_prompt=False
            )
            prompt_ids = tokenizer.encode(prompt_txt, add_special_tokens=False)
            full_ids = tokenizer.encode(full_txt, add_special_tokens=False)
            offset = len(prompt_ids)
            if len(full_ids) > max_seq_len:
                full_ids = full_ids[:max_seq_len]
            if len(full_ids) <= offset + 1 or len(full_ids) < 20:
                continue
            samples.append((full_ids, offset))
    return samples


def eval_validation(
    lm,
    frozen_slices: List[GemmaLayerSlice],
    train_slices: List[GemmaLayerSlice],
    scale_emb: mx.array,
    sw_pat: int,
    win_sz: int,
    tie_emb: bool,
    val_samples: List[Tuple[List[int], int]],
    max_items: int,
) -> float:
    lm.eval()
    total_loss = 0.0
    total_toks = 0.0
    for ids, offset in val_samples[:max_items]:
        arr = mx.array([ids], dtype=mx.int32)
        inputs = arr[:, :-1]
        targets = arr[:, offset:]
        ntoks = targets.shape[1]
        h = lm.model.embed_tokens(inputs)
        h = h * scale_emb.astype(h.dtype)
        gmask = create_attention_mask(h, None)
        smask = create_attention_mask(h, None, window_size=win_sz) if sw_pat > 1 else None
        for sl in frozen_slices:
            h = sl(h, gmask, smask)
            mx.eval(h)
        for sl in train_slices:
            h = sl(h, gmask, smask)
            mx.eval(h)
        h = lm.model.norm(h)
        h_comp = h[:, offset - 1 :, :]
        logits = lm.model.embed_tokens.as_linear(h_comp) if tie_emb else lm.lm_head(h_comp)
        loss = nn.losses.cross_entropy(logits.astype(mx.float32), targets, reduction="mean")
        mx.eval(loss)
        total_loss += float(loss.item()) * float(ntoks)
        total_toks += float(ntoks)
        time.sleep(0.015)
    mx.clear_cache()
    lm.train()
    return total_loss / max(total_toks, 1.0)


def run_qualitative_smoke(model, tokenizer, deployed_sys: str) -> None:
    model.eval()
    sampler = make_sampler(temp=0.0)
    for tag, q in SMOKE_PROMPTS:
        msgs = [{"role": "system", "content": deployed_sys}, {"role": "user", "content": q}]
        ptxt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        out = generate(model, tokenizer, prompt=ptxt, max_tokens=110, sampler=sampler, verbose=False)
        print(f"    [SMOKE {tag}] {out.replace(chr(10), ' ')[:200]}", flush=True)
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


def remap_chunk_grads_to_model(chunk_grads_list: List[Dict], chunk_starts: List[int], prefix: str) -> Dict:
    flat_items = []
    for cg, start_idx in zip(chunk_grads_list, chunk_starts):
        for k, v in tree_flatten(cg):
            parts = k.split(".", 2)
            global_idx = start_idx + int(parts[1])
            flat_items.append((f"{prefix}.{global_idx}.{parts[2]}", v))
    return tree_unflatten(flat_items)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--adapter-path", required=True)
    ap.add_argument("--num-layers", type=int, default=32, help="Train top N layers (freezes early syntax layers)")
    ap.add_argument("--layers-per-chunk", type=int, default=2, help="Trainable layers per VJP chunk (2 = super watchdog-safe)")
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--epochs", type=float, default=1.5)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--lr", type=float, default=1.5e-5)
    ap.add_argument("--min-lr", type=float, default=1.5e-6)
    ap.add_argument("--warmup-ratio", type=float, default=0.10)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--max-seq-len", type=int, default=1120)
    ap.add_argument("--val-items", type=int, default=40)
    ap.add_argument("--eval-every", type=int, default=400)
    ap.add_argument("--save-every", type=int, default=200)
    ap.add_argument("--report-every", type=int, default=100)
    ap.add_argument("--yield-ms", type=int, default=40)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--init-adapter", default=None, help="Initialize LoRA weights from a prior adapter checkpoint")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    mx.random.seed(args.seed)
    if hasattr(mx, "set_cache_limit"):
        mx.set_cache_limit(4 * 1024 * 1024 * 1024)

    adapter_dir = Path(args.adapter_path)
    state_file = adapter_dir / "train_state.json"
    deployed_sys = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()

    print(f"Loading model: {args.model}", flush=True)
    model, tokenizer = load(args.model)
    model.freeze()

    has_lm_wrapper = hasattr(model, "language_model")
    lm = model.language_model if has_lm_wrapper else model
    key_prefix = "language_model.model.layers" if has_lm_wrapper else "model.layers"
    layers = lm.model.layers
    total_layers = len(layers)
    num_train_layers = min(args.num_layers, total_layers)
    start_train = total_layers - num_train_layers

    lora_cfg = {
        "rank": args.rank,
        "scale": args.scale,
        "dropout": args.dropout,
    }
    linear_to_lora_layers(model, num_layers=num_train_layers, config=lora_cfg, use_dora=False)
    n_train = sum(v.size for _, v in tree_flatten(model.trainable_parameters()))

    sw_pat = lm.model.sliding_window_pattern
    win_sz = lm.model.window_size
    tie_emb = bool(getattr(lm, "tie_word_embeddings", False))
    scale_emb = mx.array(lm.model.args.hidden_size**0.5, mx.bfloat16)

    # Split frozen prefix (0 .. start_train-1) into chunks of 4 layers for watchdog safety
    frozen_slices: List[GemmaLayerSlice] = []
    for s in range(0, start_train, 4):
        e = min(start_train, s + 4)
        frozen_slices.append(GemmaLayerSlice(layers[s:e], s, sw_pat))

    # Split trainable suffix (start_train .. total_layers-1) into small VJP chunks
    train_slices: List[GemmaLayerSlice] = []
    chunk_starts: List[int] = []
    for s in range(start_train, total_layers, args.layers_per_chunk):
        e = min(total_layers, s + args.layers_per_chunk)
        train_slices.append(GemmaLayerSlice(layers[s:e], s, sw_pat))
        chunk_starts.append(s)

    print(
        f"Applied Gemma-3 LoRA to top {num_train_layers}/{total_layers} layers ({start_train}..{total_layers-1}) "
        f"in {len(train_slices)} VJP chunks (rank={args.rank}, scale={args.scale}) -> {n_train/1e6:.2f}M trainable params",
        flush=True,
    )

    data_dir = Path(args.data)
    train_samples = load_gemma_chat_tokens(data_dir / "train.jsonl", tokenizer, args.max_seq_len)
    val_samples = load_gemma_chat_tokens(data_dir / "valid.jsonl", tokenizer, args.max_seq_len)
    total_micro = args.max_steps if args.max_steps > 0 else int(len(train_samples) * args.epochs)
    total_opt_steps = max(1, math.ceil(total_micro / args.grad_accum))
    warmup_opt_steps = max(1, int(total_opt_steps * args.warmup_ratio))
    print(f"Loaded train={len(train_samples)} valid={len(val_samples)} total_micro={total_micro} total_opt={total_opt_steps}", flush=True)

    optimizer = optim.AdamW(learning_rate=args.lr, weight_decay=args.weight_decay)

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
        print(f"RESUMED from micro={start_micro-1}/{total_micro}, opt={opt_step}, best_val={best_val:.4f}, opt_restored={opt_loaded}", flush=True)
    else:
        if args.init_adapter:
            init_w = Path(args.init_adapter) / "adapters.safetensors"
            model.load_weights(str(init_w), strict=False)
            mx.eval(model.trainable_parameters())
            print(f"INITIALIZED LoRA weights from prior checkpoint: {init_w}", flush=True)
        t_val0 = time.perf_counter()
        init_val = eval_validation(
            lm, frozen_slices, train_slices, scale_emb, sw_pat, win_sz, tie_emb,
            val_samples, min(args.val_items, len(val_samples)),
        )
        print(f"[step 0/{total_micro}] init_val_loss={init_val:.4f} ({time.perf_counter()-t_val0:.1f}s)", flush=True)
        run_qualitative_smoke(model, tokenizer, deployed_sys)
        best_val = init_val
        history = [{"step": 0, "val_loss": round(init_val, 4)}]
        save_adapter(model, adapter_dir, lora_cfg, num_train_layers, "lora", args.model)
        save_adapter(model, adapter_dir / "best", lora_cfg, num_train_layers, "lora", args.model)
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

            h = lm.model.embed_tokens(inputs)
            h = h * scale_emb.astype(h.dtype)
            gmask = create_attention_mask(h, None)
            smask = create_attention_mask(h, None, window_size=win_sz) if sw_pat > 1 else None
            mx.eval(h)

            for fsl in frozen_slices:
                ta = time.perf_counter()
                h = fsl(mx.stop_gradient(h), gmask, smask)
                mx.eval(h)
                max_buf_ms = max(max_buf_ms, (time.perf_counter() - ta) * 1000.0)

            hs = [h]
            for sl in train_slices:
                ta = time.perf_counter()
                hn = sl(mx.stop_gradient(hs[-1]), gmask, smask)
                mx.eval(hn)
                max_buf_ms = max(max_buf_ms, (time.perf_counter() - ta) * 1000.0)
                hs.append(hn)

            # Decoupled, completion-sliced 262k lm_head + norm exact VJP (keeps every Metal buffer < 400ms!)
            h_final = hs[-1]
            h_comp_all = mx.stop_gradient(h_final[:, offset - 1 :, :])
            loss_sum = 0.0
            gh_comp_parts = []
            head_chunk = 48
            for c0 in range(0, ntoks, head_chunk):
                c1 = min(ntoks, c0 + head_chunk)
                sub_h = h_comp_all[:, c0:c1, :]
                sub_t = targets[:, c0:c1]
                w_frac = float(c1 - c0) / float(ntoks)

                def head_loss_fn(h_in):
                    hn_norm = lm.model.norm(h_in)
                    logits = lm.model.embed_tokens.as_linear(hn_norm) if tie_emb else lm.lm_head(hn_norm)
                    return nn.losses.cross_entropy(logits.astype(mx.float32), sub_t, reduction="mean") * w_frac

                ta = time.perf_counter()
                sub_l, sub_gh = mx.value_and_grad(head_loss_fn)(sub_h)
                mx.eval(sub_l, sub_gh)
                max_buf_ms = max(max_buf_ms, (time.perf_counter() - ta) * 1000.0)
                loss_sum += float(sub_l.item())
                gh_comp_parts.append(sub_gh)

            g_h_comp = mx.concatenate(gh_comp_parts, axis=1) if len(gh_comp_parts) > 1 else gh_comp_parts[0]
            g_h = mx.concatenate(
                [mx.zeros((1, offset - 1, h_final.shape[-1]), dtype=g_h_comp.dtype), g_h_comp],
                axis=1,
            )
            mx.eval(g_h)
            loss_val_float = loss_sum

            chunk_grads: List[Dict] = [None] * len(train_slices)
            long_seq = len(ids) > 550
            for ci in range(len(train_slices) - 1, -1, -1):
                sl = train_slices[ci]
                gh_in = mx.stop_gradient(g_h)
                p_orig = sl.trainable_parameters()

                def vjp_surrogate(p_c, h_c):
                    sl.update(p_c)
                    out = sl(h_c, gmask, smask)
                    return (out.astype(mx.float32) * gh_in.astype(mx.float32)).sum()

                ta = time.perf_counter()
                _, (g_c, g_h) = mx.value_and_grad(vjp_surrogate, argnums=(0, 1))(
                    p_orig, mx.stop_gradient(hs[ci])
                )
                sl.update(p_orig)
                mx.eval(g_c, g_h)
                max_buf_ms = max(max_buf_ms, (time.perf_counter() - ta) * 1000.0)
                chunk_grads[ci] = g_c
                if long_seq:
                    time.sleep(0.01)

            if yield_s > 0:
                time.sleep(yield_s)

            full_grads = remap_chunk_grads_to_model(chunk_grads, chunk_starts, key_prefix)
            if grad_accum is None:
                grad_accum = full_grads
            else:
                grad_accum = tree_map(lambda a, b: a + b, grad_accum, full_grads)
                mx.eval(grad_accum)

            accum_count += 1
            run_loss += loss_val_float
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

            if micro % 12 == 0:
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
                save_adapter(model, adapter_dir, lora_cfg, num_train_layers, "lora", args.model)
                save_optimizer_state(optimizer, adapter_dir)
                save_state(adapter_dir, {
                    "micro": micro, "opt_step": opt_step, "best_val": best_val,
                    "order": order, "cursor": cursor, "history": history, "done": False,
                })

            if micro % args.eval_every == 0 or micro == total_micro:
                t_v = time.perf_counter()
                val_loss = eval_validation(
                    lm, frozen_slices, train_slices, scale_emb, sw_pat, win_sz, tie_emb,
                    val_samples, min(args.val_items, len(val_samples)),
                )
                marker = ""
                save_adapter(model, adapter_dir / f"step_{micro}", lora_cfg, num_train_layers, "lora", args.model)
                if val_loss < best_val:
                    best_val = val_loss
                    save_adapter(model, adapter_dir / "best", lora_cfg, num_train_layers, "lora", args.model)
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
                run_qualitative_smoke(model, tokenizer, deployed_sys)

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
