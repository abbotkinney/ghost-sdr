#!/usr/bin/env python3
"""Generate deterministic little-endian complex-float32 Ghost CSS fixtures."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chirpOS.lab.dsp.ghost_css import SF, N, chirp_closed_form


def build_fixture(symbols: tuple[int, ...], inversions: tuple[bool, ...]) -> np.ndarray:
    if len(symbols) != len(inversions):
        raise ValueError("symbols and inversions must have equal lengths")
    iq = np.concatenate([
        chirp_closed_form(symbol, invert=invert)
        for symbol, invert in zip(symbols, inversions)
    ])
    return np.asarray(iq, dtype="<c8")


def write_fixture(directory: Path, name: str, symbols: tuple[int, ...],
                  inversions: tuple[bool, ...]) -> dict:
    samples = build_fixture(symbols, inversions)
    path = directory / f"{name}.cf32"
    raw = samples.tobytes(order="C")
    path.write_bytes(raw)
    return {
        "file": path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sample_count": int(samples.size),
        "byte_count": len(raw),
        "dtype": "complex64",
        "component_dtype": "float32",
        "byte_order": "little-endian",
        "layout": "interleaved I,Q",
        "sample_rate_hz": 500000,
        "bandwidth_hz": 500000,
        "spreading_factor": SF,
        "symbol_samples": N,
        "symbols": list(symbols),
        "inverted": list(inversions),
        "phase_profile": "ghost-css-sf10-closed-form-v1",
        "status": "synthetic reference vector; not an RF recording",
    }


def export_golden_fixtures(directory: str | Path = ".") -> Path:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    records = [
        write_fixture(out, "ghost_sf10_4up_40bit", (661, 431, 3, 963),
                      (False, False, False, False)),
        write_fixture(out, "ghost_sf10_2up2dn_hybrid", (128, 319, 640, 884),
                      (False, False, True, True)),
    ]
    manifest = {
        "manifest_version": 1,
        "generator": "chirpOS.lab.tools.generate_cf32_fixtures",
        "fixtures": records,
    }
    manifest_path = out / "ghost_sf10_cf32_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=".")
    args = parser.parse_args()
    print(export_golden_fixtures(args.output_dir))
