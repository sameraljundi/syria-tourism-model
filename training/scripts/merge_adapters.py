#!/usr/bin/env python3
"""Create a linear model soup (weighted average) of two mode-connected MLX LoRA adapters."""

import argparse
import json
import shutil
from pathlib import Path
import mlx.core as mx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="Adapter A dir")
    ap.add_argument("--b", required=True, help="Adapter B dir")
    ap.add_argument("--wa", type=float, default=0.55, help="Weight for Adapter A")
    ap.add_argument("--out", required=True, help="Output merged adapter dir")
    args = ap.parse_args()

    dir_a, dir_b, out_dir = Path(args.a), Path(args.b), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    wa = args.wa
    wb = 1.0 - wa

    w_a = mx.load(str(dir_a / "adapters.safetensors"))
    w_b = mx.load(str(dir_b / "adapters.safetensors"))
    assert set(w_a.keys()) == set(w_b.keys()), "Adapter key mismatch!"

    merged = {}
    for k in w_a:
        merged[k] = (wa * w_a[k].astype(mx.float32) + wb * w_b[k].astype(mx.float32)).astype(w_a[k].dtype)
    mx.eval(merged)
    mx.save_safetensors(str(out_dir / "adapters.safetensors"), merged)
    shutil.copy(dir_a / "adapter_config.json", out_dir / "adapter_config.json")
    print(f"Saved {wa:.2f}*A + {wb:.2f}*B soup ({len(merged)} tensors) -> {out_dir}")


if __name__ == "__main__":
    main()
