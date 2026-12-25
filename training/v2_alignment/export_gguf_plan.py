"""GGUF export command builder for Gemma-3 fine-tuned models via llama.cpp.

Note: `mlx_lm.fuse --export-gguf` does not support `gemma3`. Export fused safetensors
with `mlx_lm.fuse`, then convert and quantize using `llama.cpp`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List


def build_gguf_export_commands(
    fused_hf_dir: Path | str,
    llama_cpp_dir: Path | str,
    output_dir: Path | str,
    model_prefix: str = "syria-tourism-4b-gemma3-v2",
    quant_types: List[str] | None = None,
) -> Dict[str, List[str]]:
    """Return shell-ready argv lists for converting a fused Gemma-3 HF checkpoint to GGUF."""
    hf = str(fused_hf_dir)
    lcpp = Path(llama_cpp_dir)
    out = Path(output_dir)
    quants = quant_types or ["Q4_K_M", "Q8_0"]

    f16_path = str(out / f"{model_prefix}-f16.gguf")
    commands: Dict[str, List[str]] = {
        "convert_f16": [
            "python3",
            str(lcpp / "convert_hf_to_gguf.py"),
            hf,
            "--outfile",
            f16_path,
            "--outtype",
            "f16",
        ]
    }
    for q in quants:
        commands[f"quantize_{q.lower()}"] = [
            str(lcpp / "build" / "bin" / "llama-quantize"),
            f16_path,
            str(out / f"{model_prefix}-{q}.gguf"),
            q,
        ]
    return commands
