"""End-to-end Gemma-3 MLX adapter -> dequantized HF safetensors -> GGUF Q4_K_M/Q8_0 exporter.

Uses `mlx_lm fuse --dequantize`, `llama.cpp/convert_hf_to_gguf.py`, and `llama-quantize`.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from training.v2_alignment.export_gguf_plan import build_gguf_export_commands


def run_step(argv: list[str]) -> None:
    print("+", " ".join(argv), flush=True)
    proc = subprocess.run(argv, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed (exit {proc.returncode}): {' '.join(argv)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Export fine-tuned MLX Gemma-3 adapter to GGUF")
    ap.add_argument("--model", default="mlx-community/gemma-3-4b-it-4bit")
    ap.add_argument("--adapter-path", default="outputs/release/syria-tourism-4b-gemma3-adapter")
    ap.add_argument("--hf-dir", type=Path, default=Path("outputs/gguf_build/syria-tourism-4b-gemma3-hf"))
    ap.add_argument("--out-dir", type=Path, default=Path("outputs/gguf_build"))
    ap.add_argument("--prefix", default="syria-tourism-4b-gemma3")
    ap.add_argument("--convert-script", type=Path, default=None, help="Path to convert_hf_to_gguf.py")
    ap.add_argument("--quants", nargs="+", default=["Q4_K_M"])
    ap.add_argument("--skip-fuse", action="store_true")
    ap.add_argument("--keep-f16", action="store_true")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_fuse:
        run_step(
            [
                sys.executable,
                "-m",
                "mlx_lm",
                "fuse",
                "--model",
                args.model,
                "--adapter-path",
                args.adapter_path,
                "--save-path",
                str(args.hf_dir),
                "--dequantize",
            ]
        )

    convert_py = args.convert_script
    if convert_py is None:
        raise RuntimeError("Pass --convert-script /path/to/convert_hf_to_gguf.py from llama.cpp")

    quantize_bin = shutil.which("llama-quantize")
    if not quantize_bin:
        raise RuntimeError("llama-quantize not found on PATH (brew install llama.cpp)")

    plan = build_gguf_export_commands(
        fused_hf_dir=args.hf_dir,
        llama_cpp_dir=convert_py.parent,
        output_dir=args.out_dir,
        model_prefix=args.prefix,
        quant_types=args.quants,
    )
    f16_path = args.out_dir / f"{args.prefix}-f16.gguf"
    conv_cmd = [sys.executable, str(convert_py), str(args.hf_dir), "--outfile", str(f16_path), "--outtype", "f16"]
    run_step(conv_cmd)

    for q in args.quants:
        q_path = args.out_dir / f"{args.prefix}-{q}.gguf"
        run_step([quantize_bin, str(f16_path), str(q_path), q])
        print(f"Exported: {q_path} ({q_path.stat().st_size / (1024**3):.2f} GiB)")

    if not args.keep_f16 and f16_path.exists():
        f16_path.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
